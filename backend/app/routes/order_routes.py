from flask import Blueprint, g, request

from app.middleware.auth_middleware import require_auth
from app.services.order_service import (
    create_notification,
    format_slot_label,
    generate_qr_svg,
    generate_verification_code,
    get_system_settings_map,
    restore_order_stock,
    validate_pickup_window,
)
from app.services.supabase_client import SupabaseClient, SupabaseError
from app.utils.validators import (
    error_response,
    generate_uuid,
    is_valid_uuid,
    parse_positive_int,
    sanitize_text,
    success_response,
)

order_bp = Blueprint("orders", __name__, url_prefix="/api")


def _hydrate_orders(sb: SupabaseClient, orders: list):
    """Attach order_items, payments, and pickup_verifications to a list of orders."""
    if not orders:
        return []
    order_ids = ",".join(o["id"] for o in orders)
    items = sb.select(
        "order_items",
        params={"order_id": f"in.({order_ids})", "select": "*,food_items(id,name,image_url)"},
    ) or []
    payments = sb.select(
        "payments",
        params={"order_id": f"in.({order_ids})", "select": "*"},
    ) or []
    verifications = sb.select(
        "pickup_verifications",
        params={"order_id": f"in.({order_ids})", "select": "*"},
    ) or []

    items_by_order = {}
    for it in items:
        items_by_order.setdefault(it["order_id"], []).append(it)
    pay_by_order = {p["order_id"]: p for p in payments}
    ver_by_order = {v["order_id"]: v for v in verifications}

    for order in orders:
        order["items"] = items_by_order.get(order["id"], [])
        order["payment"] = pay_by_order.get(order["id"])
        order["verification"] = ver_by_order.get(order["id"])
    return orders


@order_bp.get("/orders")
@require_auth
def list_my_orders():
    """List all orders belonging to the authenticated user."""
    sb = SupabaseClient.from_app_config()
    try:
        orders = sb.select(
            "orders",
            params={
                "user_id": f"eq.{g.current_user['id']}",
                "select": "*",
                "order": "created_at.desc",
            },
        ) or []
        orders = _hydrate_orders(sb, orders)
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"orders": orders})


@order_bp.get("/orders/<order_id>")
@require_auth
def get_order_detail(order_id):
    """Fetch a single order if owned by the current user or viewed by staff/admin."""
    if not is_valid_uuid(order_id):
        return error_response("Invalid order ID.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        order = sb.select("orders", params={"id": f"eq.{order_id}", "select": "*"}, single=True)
        if not order:
            return error_response("Order not found.", 404)
        if order["user_id"] != g.current_user["id"] and g.current_user["role"] not in ("staff", "admin"):
            return error_response("You do not have permission to view this order.", 403)
        order = _hydrate_orders(sb, [order])[0]
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"order": order})


@order_bp.post("/orders")
@require_auth
def create_order():
    """Validate cart, calculate authoritative totals, reserve stock, and create Pending order."""
    body = request.get_json(silent=True) or {}
    cart_items = body.get("items")
    pickup_date_str = sanitize_text(body.get("pickup_date"), 20)
    pickup_slot_id = sanitize_text(body.get("pickup_slot_id"), 64)
    idempotency_key = sanitize_text(body.get("idempotency_key"), 120) or generate_uuid()

    if not isinstance(cart_items, list) or len(cart_items) == 0:
        return error_response("Cart cannot be empty.", 400)
    if not is_valid_uuid(pickup_slot_id):
        return error_response("Please select a valid pickup slot.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        # 1. Prevent duplicate submission with idempotency_key
        existing_order = sb.select(
            "orders",
            params={"idempotency_key": f"eq.{idempotency_key}", "select": "*"},
            single=True,
        )
        if existing_order:
            hydrated = _hydrate_orders(sb, [existing_order])[0]
            return success_response({"order": hydrated}, message="Order already created.", status_code=200)

        # 2. Verify canteen is open and pickup slot/date rules pass
        settings = get_system_settings_map(sb)
        if str(settings.get("canteen_open", "true")).lower() != "true":
            return error_response("Pre-ordering is currently paused by the canteen.", 400)

        slot_row = sb.select(
            "pickup_slots",
            params={"id": f"eq.{pickup_slot_id}", "is_active": "eq.true", "select": "*"},
            single=True,
        )
        if not slot_row:
            return error_response("Selected pickup slot is not available.", 404)

        try:
            validate_pickup_window(pickup_date_str, slot_row, settings, cutoff_key="preorder_cutoff_minutes")
        except ValueError as exc:
            return error_response(str(exc), 400)

        # 3. Check slot capacity for that date
        slot_orders = sb.select(
            "orders",
            params={
                "pickup_date": f"eq.{pickup_date_str}",
                "pickup_slot_id": f"eq.{pickup_slot_id}",
                "order_status": "neq.Cancelled",
                "select": "id",
            },
        ) or []
        if len(slot_orders) >= int(slot_row["max_capacity"]):
            return error_response("This pickup slot is full. Please choose another slot or date.", 400)

        # 4. Merge duplicate item IDs and fetch authoritative DB prices & stock
        requested_qty_by_id = {}
        for entry in cart_items:
            fid = sanitize_text(entry.get("food_item_id"), 64)
            if not is_valid_uuid(fid):
                return error_response("Invalid food item in cart.", 400)
            try:
                qty = parse_positive_int(entry.get("quantity"), "quantity", min_val=1, max_val=20)
            except ValueError as exc:
                return error_response(str(exc), 400)
            requested_qty_by_id[fid] = requested_qty_by_id.get(fid, 0) + qty

        food_ids = ",".join(requested_qty_by_id.keys())
        db_foods = sb.select(
            "food_items",
            params={"id": f"in.({food_ids})", "select": "*"},
        ) or []
        food_map = {f["id"]: f for f in db_foods}

        if len(food_map) != len(requested_qty_by_id):
            return error_response("One or more selected food items no longer exist.", 404)

        line_items_payload = []
        total_amount = 0.0
        for fid, qty in requested_qty_by_id.items():
            food = food_map[fid]
            if not food["is_available"] or int(food["stock_quantity"]) < qty:
                return error_response(
                    f"'{food['name']}' does not have enough stock (available: {food['stock_quantity']}).",
                    400,
                )
            unit_price = round(float(food["price"]), 2)
            subtotal = round(unit_price * qty, 2)
            total_amount = round(total_amount + subtotal, 2)
            line_items_payload.append(
                {
                    "food_item_id": fid,
                    "quantity": qty,
                    "unit_price": unit_price,
                    "subtotal": subtotal,
                }
            )

        # 5. Deduct stock for each item
        deducted = []
        try:
            for item in line_items_payload:
                food = food_map[item["food_item_id"]]
                new_stock = int(food["stock_quantity"]) - item["quantity"]
                sb.update(
                    "food_items",
                    params={"id": f"eq.{food['id']}"},
                    payload={
                        "stock_quantity": new_stock,
                        "is_available": new_stock > 0,
                    },
                )
                deducted.append((food["id"], int(food["stock_quantity"]), bool(food["is_available"])))
        except Exception:
            for fid, prev_stock, prev_avail in deducted:
                sb.update(
                    "food_items",
                    params={"id": f"eq.{fid}"},
                    payload={"stock_quantity": prev_stock, "is_available": prev_avail},
                )
            raise

        # 6. Insert Pending Order, Order Items, and Pickup Verification Code
        order = sb.insert(
            "orders",
            payload={
                "user_id": g.current_user["id"],
                "pickup_slot_id": pickup_slot_id,
                "total_amount": total_amount,
                "order_status": "Pending",
                "pickup_date": pickup_date_str,
                "pickup_slot": format_slot_label(slot_row),
                "idempotency_key": idempotency_key,
            },
            single=True,
        )

        for li in line_items_payload:
            li["order_id"] = order["id"]
        sb.insert("order_items", payload=line_items_payload)

        verification_code = generate_verification_code()
        sb.insert(
            "pickup_verifications",
            payload={
                "order_id": order["id"],
                "verification_code": verification_code,
            },
            single=True,
        )

        create_notification(
            sb,
            g.current_user["id"],
            f"Pre-order created for {order['pickup_date']} ({order['pickup_slot']}). Complete payment to confirm.",
        )

        hydrated = _hydrate_orders(sb, [order])[0]
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"order": hydrated}, message="Pre-order created.", status_code=201)


@order_bp.post("/orders/<order_id>/cancel")
@require_auth
def cancel_order(order_id):
    """Cancel an eligible student order according to status and 30-min cutoff rules."""
    if not is_valid_uuid(order_id):
        return error_response("Invalid order ID.", 400)

    body = request.get_json(silent=True) or {}
    reason = sanitize_text(body.get("reason"), 250) or "Cancelled by student"

    sb = SupabaseClient.from_app_config()
    try:
        order = sb.select("orders", params={"id": f"eq.{order_id}", "select": "*"}, single=True)
        if not order:
            return error_response("Order not found.", 404)
        if order["user_id"] != g.current_user["id"]:
            return error_response("You can only cancel your own orders.", 403)
        if order["order_status"] not in ("Pending", "Confirmed"):
            return error_response(
                f"Cannot cancel an order that is already '{order['order_status']}'.",
                400,
            )

        if order.get("pickup_slot_id"):
            slot_row = sb.select(
                "pickup_slots",
                params={"id": f"eq.{order['pickup_slot_id']}", "select": "*"},
                single=True,
            )
            if slot_row:
                settings = get_system_settings_map(sb)
                try:
                    validate_pickup_window(
                        order["pickup_date"],
                        slot_row,
                        settings,
                        cutoff_key="cancellation_cutoff_minutes",
                    )
                except ValueError as exc:
                    return error_response(str(exc), 400)

        updated_order = sb.update(
            "orders",
            params={"id": f"eq.{order_id}"},
            payload={"order_status": "Cancelled", "cancellation_reason": reason},
            single=True,
        )
        restore_order_stock(sb, order_id)

        # Update associated payment records cleanly on cancellation
        payments = sb.select("payments", params={"order_id": f"eq.{order_id}", "select": "*"}) or []
        for p in payments:
            if p["payment_status"] == "paid":
                sb.update("payments", params={"id": f"eq.{p['id']}"}, payload={"payment_status": "refunded"})
            elif p["payment_status"] == "pending":
                sb.update("payments", params={"id": f"eq.{p['id']}"}, payload={"payment_status": "failed"})

        create_notification(
            sb,
            g.current_user["id"],
            f"Order for {order['pickup_date']} ({order['pickup_slot']}) has been cancelled.",
        )
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"order": updated_order}, message="Order cancelled successfully.")


@order_bp.get("/orders/<order_id>/qr")
@require_auth
def get_order_qr(order_id):
    """Return pickup verification code and inline SVG QR for an order."""
    if not is_valid_uuid(order_id):
        return error_response("Invalid order ID.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        order = sb.select("orders", params={"id": f"eq.{order_id}", "select": "*"}, single=True)
        if not order:
            return error_response("Order not found.", 404)
        if order["user_id"] != g.current_user["id"] and g.current_user["role"] not in ("staff", "admin"):
            return error_response("Access denied.", 403)

        ver = sb.select(
            "pickup_verifications",
            params={"order_id": f"eq.{order_id}", "select": "*"},
            single=True,
        )
        if not ver:
            return error_response("Pickup verification record not found.", 404)

        qr_svg = generate_qr_svg(ver["verification_code"])
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response(
        {
            "order_id": order_id,
            "verification_code": ver["verification_code"],
            "verified_at": ver.get("verified_at"),
            "qr_svg": qr_svg,
        }
    )


@order_bp.get("/notifications")
@require_auth
def list_notifications():
    """Return notifications for the authenticated user."""
    sb = SupabaseClient.from_app_config()
    try:
        notifications = sb.select(
            "notifications",
            params={
                "user_id": f"eq.{g.current_user['id']}",
                "select": "*",
                "order": "created_at.desc",
                "limit": "30",
            },
        ) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    return success_response({"notifications": notifications})


@order_bp.patch("/notifications/<notif_id>/read")
@require_auth
def mark_notification_read(notif_id):
    """Mark a single notification as read."""
    if not is_valid_uuid(notif_id):
        return error_response("Invalid notification ID.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        notif = sb.select("notifications", params={"id": f"eq.{notif_id}", "select": "*"}, single=True)
        if not notif or notif["user_id"] != g.current_user["id"]:
            return error_response("Notification not found.", 404)
        updated = sb.update(
            "notifications",
            params={"id": f"eq.{notif_id}"},
            payload={"is_read": True},
            single=True,
        )
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    return success_response({"notification": updated})
