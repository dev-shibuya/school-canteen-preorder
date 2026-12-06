from datetime import datetime, timezone
from flask import Blueprint, g, request

from app.middleware.auth_middleware import require_roles
from app.services.order_service import (
    VALID_STATUS_TRANSITIONS,
    create_notification,
    get_school_now,
    restore_order_stock,
)
from app.services.supabase_client import SupabaseClient, SupabaseError
from app.utils.validators import (
    error_response,
    generate_uuid,
    is_valid_uuid,
    parse_non_negative_float,
    parse_positive_int,
    sanitize_text,
    success_response,
)

staff_bp = Blueprint("staff", __name__, url_prefix="/api/staff")


@staff_bp.get("/orders")
@require_roles("staff", "admin")
def list_staff_orders():
    """View incoming and daily orders with optional status/date/slot filters."""
    sb = SupabaseClient.from_app_config()
    status = sanitize_text(request.args.get("status"), 40)
    pickup_date = sanitize_text(request.args.get("pickup_date"), 20)
    pickup_slot_id = sanitize_text(request.args.get("pickup_slot_id"), 64)

    params = {
        "select": "*,profiles(id,full_name,email),order_items(*,food_items(id,name)),pickup_verifications(verification_code,verified_at)",
        "order": "created_at.desc",
    }
    if status and status != "all":
        params["order_status"] = f"eq.{status}"
    if pickup_date:
        params["pickup_date"] = f"eq.{pickup_date}"
    if pickup_slot_id and pickup_slot_id != "all":
        if not is_valid_uuid(pickup_slot_id):
            return error_response("Invalid pickup_slot_id.", 400)
        params["pickup_slot_id"] = f"eq.{pickup_slot_id}"

    try:
        orders = sb.select("orders", params=params) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"orders": orders})


@staff_bp.patch("/orders/<order_id>/status")
@require_roles("staff", "admin")
def update_order_status(order_id):
    """Advance or cancel an order status according to workflow rules."""
    if not is_valid_uuid(order_id):
        return error_response("Invalid order ID.", 400)

    body = request.get_json(silent=True) or {}
    new_status = sanitize_text(body.get("order_status"), 40)
    reason = sanitize_text(body.get("cancellation_reason"), 250)

    sb = SupabaseClient.from_app_config()
    try:
        order = sb.select("orders", params={"id": f"eq.{order_id}", "select": "*"}, single=True)
        if not order:
            return error_response("Order not found.", 404)

        current_status = order["order_status"]
        allowed = VALID_STATUS_TRANSITIONS.get(current_status, set())
        if new_status not in allowed:
            return error_response(
                f"Cannot transition order from '{current_status}' to '{new_status}'.",
                400,
            )

        payload = {"order_status": new_status}
        if new_status == "Cancelled":
            payload["cancellation_reason"] = reason or "Rejected/Cancelled by canteen staff"

        updated = sb.update("orders", params={"id": f"eq.{order_id}"}, payload=payload, single=True)

        if new_status == "Cancelled":
            restore_order_stock(sb, order_id)

        create_notification(
            sb,
            order["user_id"],
            f"Your order for {order['pickup_date']} ({order['pickup_slot']}) is now '{new_status}'.",
        )
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"order": updated}, message=f"Order updated to {new_status}.")


@staff_bp.post("/verify-pickup")
@require_roles("staff", "admin")
def verify_pickup_code():
    """Verify student pickup code / QR payload and mark order Completed."""
    body = request.get_json(silent=True) or {}
    code = sanitize_text(body.get("verification_code"), 40).upper()
    if not code:
        return error_response("Verification code is required.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        ver = sb.select(
            "pickup_verifications",
            params={"verification_code": f"eq.{code}", "select": "*"},
            single=True,
        )
        if not ver:
            return error_response("Invalid verification code.", 404)
        if ver.get("verified_at"):
            return error_response("This pickup code has already been verified.", 400)

        order = sb.select("orders", params={"id": f"eq.{ver['order_id']}", "select": "*"}, single=True)
        if not order:
            return error_response("Associated order not found.", 404)
        if order["order_status"] == "Cancelled":
            return error_response("Cannot verify a cancelled order.", 400)
        if order["order_status"] == "Pending":
            return error_response("Order payment has not been confirmed yet.", 400)

        now_iso = datetime.now(timezone.utc).isoformat()
        sb.update(
            "pickup_verifications",
            params={"id": f"eq.{ver['id']}"},
            payload={"verified_at": now_iso, "verified_by": g.current_user["id"]},
        )
        updated_order = sb.update(
            "orders",
            params={"id": f"eq.{order['id']}"},
            payload={"order_status": "Completed"},
            single=True,
        )
        create_notification(
            sb,
            order["user_id"],
            f"Order {code} collected! Enjoy your meal.",
        )
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"order": updated_order, "verification_code": code}, message="Pickup verified!")


@staff_bp.post("/menu/items")
@require_roles("staff", "admin")
def create_food_item():
    """Add a new food item to the menu."""
    body = request.get_json(silent=True) or {}
    category_id = sanitize_text(body.get("category_id"), 64)
    name = sanitize_text(body.get("name"), 120)
    description = sanitize_text(body.get("description"), 500)
    image_url = sanitize_text(body.get("image_url"), 500)
    is_available = bool(body.get("is_available", True))

    if not is_valid_uuid(category_id):
        return error_response("Valid category_id is required.", 400)
    if len(name) < 2:
        return error_response("Food name must be at least 2 characters.", 400)

    try:
        price = parse_non_negative_float(body.get("price"), "price")
        stock_quantity = parse_positive_int(body.get("stock_quantity", 0), "stock_quantity", min_val=0, max_val=10000)
    except ValueError as exc:
        return error_response(str(exc), 400)

    sb = SupabaseClient.from_app_config()
    try:
        item = sb.insert(
            "food_items",
            payload={
                "category_id": category_id,
                "name": name,
                "description": description,
                "price": price,
                "image_url": image_url,
                "is_available": is_available and stock_quantity > 0,
                "stock_quantity": stock_quantity,
            },
            single=True,
        )
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"item": item}, message="Food item added.", status_code=201)


@staff_bp.put("/menu/items/<item_id>")
@require_roles("staff", "admin")
def update_food_item(item_id):
    """Update an existing food item's details, availability, or stock."""
    if not is_valid_uuid(item_id):
        return error_response("Invalid food item ID.", 400)

    body = request.get_json(silent=True) or {}
    payload = {}

    if "category_id" in body:
        if not is_valid_uuid(body["category_id"]):
            return error_response("Invalid category_id.", 400)
        payload["category_id"] = body["category_id"]
    if "name" in body:
        name = sanitize_text(body["name"], 120)
        if len(name) < 2:
            return error_response("Food name must be at least 2 characters.", 400)
        payload["name"] = name
    if "description" in body:
        payload["description"] = sanitize_text(body["description"], 500)
    if "image_url" in body:
        payload["image_url"] = sanitize_text(body["image_url"], 500)
    if "price" in body:
        try:
            payload["price"] = parse_non_negative_float(body["price"], "price")
        except ValueError as exc:
            return error_response(str(exc), 400)
    if "stock_quantity" in body:
        try:
            payload["stock_quantity"] = parse_positive_int(body["stock_quantity"], "stock_quantity", min_val=0, max_val=10000)
        except ValueError as exc:
            return error_response(str(exc), 400)
    if "is_available" in body:
        payload["is_available"] = bool(body["is_available"])

    if not payload:
        return error_response("No fields provided to update.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        updated = sb.update("food_items", params={"id": f"eq.{item_id}"}, payload=payload, single=True)
        if not updated:
            return error_response("Food item not found.", 404)
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"item": updated}, message="Food item updated.")


@staff_bp.delete("/menu/items/<item_id>")
@require_roles("staff", "admin")
def delete_or_deactivate_food_item(item_id):
    """Delete an unreferenced food item or deactivate it if historical orders exist."""
    if not is_valid_uuid(item_id):
        return error_response("Invalid food item ID.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        referenced = sb.select(
            "order_items",
            params={"food_item_id": f"eq.{item_id}", "select": "id", "limit": "1"},
        ) or []
        if referenced:
            updated = sb.update(
                "food_items",
                params={"id": f"eq.{item_id}"},
                payload={"is_available": False, "stock_quantity": 0},
                single=True,
            )
            return success_response(
                {"item": updated, "deactivated": True},
                message="Item has past orders, so it was deactivated instead of deleted.",
            )

        sb.delete("food_items", params={"id": f"eq.{item_id}"})
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"deleted": True}, message="Food item deleted.")


@staff_bp.post("/menu/categories")
@require_roles("staff", "admin")
def create_category():
    """Add a new food category."""
    body = request.get_json(silent=True) or {}
    category_name = sanitize_text(body.get("category_name"), 80)
    description = sanitize_text(body.get("description"), 250)
    if len(category_name) < 2:
        return error_response("Category name must be at least 2 characters.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        cat = sb.insert(
            "categories",
            payload={"category_name": category_name, "description": description, "is_active": True},
            single=True,
        )
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"category": cat}, message="Category created.", status_code=201)


@staff_bp.put("/menu/categories/<cat_id>")
@require_roles("staff", "admin")
def update_category(cat_id):
    """Update a food category."""
    if not is_valid_uuid(cat_id):
        return error_response("Invalid category ID.", 400)

    body = request.get_json(silent=True) or {}
    payload = {}
    if "category_name" in body:
        name = sanitize_text(body["category_name"], 80)
        if len(name) < 2:
            return error_response("Category name must be at least 2 characters.", 400)
        payload["category_name"] = name
    if "description" in body:
        payload["description"] = sanitize_text(body["description"], 250)
    if "is_active" in body:
        payload["is_active"] = bool(body["is_active"])

    sb = SupabaseClient.from_app_config()
    try:
        updated = sb.update("categories", params={"id": f"eq.{cat_id}"}, payload=payload, single=True)
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    return success_response({"category": updated}, message="Category updated.")


@staff_bp.post("/menu/upload-image")
@require_roles("staff", "admin")
def upload_food_image():
    """Upload a food image to Supabase Storage bucket 'food-images'."""
    if "file" not in request.files:
        return error_response("No image file provided.", 400)
    file = request.files["file"]
    if not file.filename:
        return error_response("Empty filename.", 400)

    allowed_types = {"image/jpeg", "image/png", "image/webp"}
    if file.mimetype not in allowed_types:
        return error_response("Only JPEG, PNG, and WEBP images are allowed.", 400)

    ext = file.filename.rsplit(".", 1)[-1].lower()
    path = f"items/{generate_uuid()}.{ext}"
    sb = SupabaseClient.from_app_config()
    try:
        public_url = sb.upload_storage_file("food-images", path, file.read(), file.mimetype)
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"image_url": public_url}, message="Image uploaded.")


@staff_bp.get("/sales-summary")
@require_roles("staff", "admin")
def daily_sales_summary():
    """Basic daily sales overview for canteen staff."""
    today_str = get_school_now().date().isoformat()
    sb = SupabaseClient.from_app_config()
    try:
        todays_orders = sb.select(
            "orders",
            params={"pickup_date": f"eq.{today_str}", "select": "id,total_amount,order_status"},
        ) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    active_orders = [o for o in todays_orders if o["order_status"] != "Cancelled"]
    completed_orders = [o for o in todays_orders if o["order_status"] == "Completed"]
    daily_revenue = round(
        sum(float(o["total_amount"]) for o in active_orders if o["order_status"] != "Pending"),
        2,
    )

    return success_response(
        {
            "date": today_str,
            "total_orders_today": len(active_orders),
            "completed_orders_today": len(completed_orders),
            "pending_or_active_today": len(active_orders) - len(completed_orders),
            "estimated_revenue_today": daily_revenue,
        }
    )
