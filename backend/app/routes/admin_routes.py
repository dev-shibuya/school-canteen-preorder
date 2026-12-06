from datetime import datetime, timedelta
from flask import Blueprint, g, request

from app.middleware.auth_middleware import require_roles
from app.services.order_service import get_school_now
from app.services.supabase_client import SupabaseClient, SupabaseError
from app.utils.validators import (
    error_response,
    is_valid_uuid,
    parse_positive_int,
    sanitize_text,
    success_response,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@admin_bp.get("/dashboard")
@require_roles("admin")
def admin_dashboard_metrics():
    """Return daily/weekly/monthly stats, popular items, and demand/wastage alerts."""
    sb = SupabaseClient.from_app_config()
    now = get_school_now()
    today = now.date()
    week_ago = (today - timedelta(days=7)).isoformat()
    month_ago = (today - timedelta(days=30)).isoformat()

    try:
        orders = sb.select("orders", params={"select": "id,total_amount,order_status,pickup_date,created_at"}) or []
        order_items = sb.select("order_items", params={"select": "order_id,food_item_id,quantity,subtotal,food_items(name)"}) or []
        foods = sb.select("food_items", params={"select": "id,name,stock_quantity,is_available,price"}) or []
        profiles = sb.select("profiles", params={"select": "id,role,is_active"}) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    valid_orders = [o for o in orders if o["order_status"] not in ("Cancelled", "Pending")]
    valid_ids = {o["id"] for o in valid_orders}

    def sum_since(start_date_str: str):
        matched = [o for o in valid_orders if str(o["pickup_date"]) >= start_date_str]
        return {
            "orders": len(matched),
            "revenue": round(sum(float(o["total_amount"]) for o in matched), 2),
        }

    today_stats = sum_since(today.isoformat())
    weekly_stats = sum_since(week_ago)
    monthly_stats = sum_since(month_ago)

    # Popular items & demand metrics
    item_demand = {}
    for li in order_items:
        if li["order_id"] not in valid_ids:
            continue
        fid = li["food_item_id"]
        entry = item_demand.setdefault(
            fid,
            {
                "food_item_id": fid,
                "name": (li.get("food_items") or {}).get("name", "Item"),
                "total_ordered": 0,
                "revenue": 0.0,
            },
        )
        entry["total_ordered"] += int(li["quantity"])
        entry["revenue"] = round(entry["revenue"] + float(li["subtotal"]), 2)

    popular_items = sorted(item_demand.values(), key=lambda x: x["total_ordered"], reverse=True)[:5]

    # Wastage & availability watch: high stock with zero/low demand, or low stock alerts
    wastage_alerts = []
    for food in foods:
        ordered_qty = item_demand.get(food["id"], {}).get("total_ordered", 0)
        stock = int(food["stock_quantity"])
        if stock >= 30 and ordered_qty <= 2:
            wastage_alerts.append(
                {
                    "food_item_id": food["id"],
                    "name": food["name"],
                    "stock_quantity": stock,
                    "recent_orders": ordered_qty,
                    "alert": "High stock with low pre-order demand (potential wastage)",
                }
            )
        elif stock <= 5:
            wastage_alerts.append(
                {
                    "food_item_id": food["id"],
                    "name": food["name"],
                    "stock_quantity": stock,
                    "recent_orders": ordered_qty,
                    "alert": "Low stock / Sold out",
                }
            )

    role_counts = {"student": 0, "staff": 0, "admin": 0}
    for p in profiles:
        r = p.get("role", "student")
        role_counts[r] = role_counts.get(r, 0) + 1

    return success_response(
        {
            "stats": {
                "daily": today_stats,
                "weekly": weekly_stats,
                "monthly": monthly_stats,
                "total_orders_all_time": len(orders),
            },
            "users_summary": role_counts,
            "popular_items": popular_items,
            "wastage_and_stock_alerts": wastage_alerts,
        }
    )


@admin_bp.get("/users")
@require_roles("admin")
def list_users():
    """List all registered user accounts."""
    sb = SupabaseClient.from_app_config()
    try:
        users = sb.select("profiles", params={"select": "*", "order": "created_at.desc"}) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    return success_response({"users": users})


@admin_bp.patch("/users/<user_id>/role")
@require_roles("admin")
def assign_user_role(user_id):
    """Assign a role ('student', 'staff', or 'admin') securely."""
    if not is_valid_uuid(user_id):
        return error_response("Invalid user ID.", 400)

    body = request.get_json(silent=True) or {}
    new_role = sanitize_text(body.get("role"), 20).lower()
    if new_role not in ("student", "staff", "admin"):
        return error_response("Role must be 'student', 'staff', or 'admin'.", 400)
    if user_id == g.current_user["id"] and new_role != "admin":
        return error_response("You cannot demote your own admin account.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        updated = sb.update(
            "profiles",
            params={"id": f"eq.{user_id}"},
            payload={"role": new_role},
            single=True,
        )
        if not updated:
            return error_response("User not found.", 404)
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"user": updated}, message=f"User role updated to {new_role}.")


@admin_bp.patch("/users/<user_id>/status")
@require_roles("admin")
def toggle_user_status(user_id):
    """Activate or deactivate a user account."""
    if not is_valid_uuid(user_id):
        return error_response("Invalid user ID.", 400)
    if user_id == g.current_user["id"]:
        return error_response("You cannot deactivate your own admin account.", 400)

    body = request.get_json(silent=True) or {}
    is_active = bool(body.get("is_active", True))

    sb = SupabaseClient.from_app_config()
    try:
        updated = sb.update(
            "profiles",
            params={"id": f"eq.{user_id}"},
            payload={"is_active": is_active},
            single=True,
        )
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"user": updated}, message="Account status updated.")


@admin_bp.get("/orders")
@require_roles("admin")
def list_all_orders():
    """List all orders across the platform."""
    sb = SupabaseClient.from_app_config()
    try:
        orders = sb.select(
            "orders",
            params={
                "select": "*,profiles(full_name,email),order_items(*,food_items(name))",
                "order": "created_at.desc",
            },
        ) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    return success_response({"orders": orders})


@admin_bp.get("/payments")
@require_roles("admin")
def list_all_payments():
    """Monitor all payment transactions."""
    sb = SupabaseClient.from_app_config()
    try:
        payments = sb.select(
            "payments",
            params={
                "select": "*,profiles(full_name,email),orders(pickup_date,pickup_slot,order_status)",
                "order": "created_at.desc",
            },
        ) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    return success_response({"payments": payments})


@admin_bp.get("/reviews")
@require_roles("admin")
def list_all_reviews():
    """View all customer feedback and reviews."""
    sb = SupabaseClient.from_app_config()
    try:
        reviews = sb.select(
            "reviews",
            params={
                "select": "*,profiles(full_name,email),food_items(name)",
                "order": "created_at.desc",
            },
        ) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    return success_response({"reviews": reviews})


@admin_bp.delete("/reviews/<review_id>")
@require_roles("admin")
def delete_review(review_id):
    """Remove an inappropriate review."""
    if not is_valid_uuid(review_id):
        return error_response("Invalid review ID.", 400)
    sb = SupabaseClient.from_app_config()
    try:
        sb.delete("reviews", params={"id": f"eq.{review_id}"})
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    return success_response(message="Review deleted.")


@admin_bp.get("/settings")
@require_roles("admin")
def get_settings():
    """View all system settings."""
    sb = SupabaseClient.from_app_config()
    try:
        rows = sb.select("system_settings", params={"select": "*", "order": "key.asc"}) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    return success_response({"settings": rows})


@admin_bp.put("/settings")
@require_roles("admin")
def update_settings():
    """Update system settings (cutoffs, max advance days, canteen_open)."""
    body = request.get_json(silent=True) or {}
    updates = body.get("settings")
    if not isinstance(updates, dict) or not updates:
        return error_response("Provide a 'settings' object of key-value pairs.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        for key, val in updates.items():
            clean_key = sanitize_text(key, 60)
            clean_val = sanitize_text(val, 100)
            if clean_key in ("cancellation_cutoff_minutes", "preorder_cutoff_minutes", "max_advance_days"):
                parse_positive_int(clean_val, clean_key, min_val=0, max_val=1440)
            sb.upsert(
                "system_settings",
                payload={"key": clean_key, "value": clean_val},
                on_conflict="key",
            )
        rows = sb.select("system_settings", params={"select": "*", "order": "key.asc"}) or []
    except ValueError as exc:
        return error_response(str(exc), 400)
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"settings": rows}, message="System settings updated.")


@admin_bp.get("/pickup-slots")
@require_roles("admin")
def list_all_slots():
    """List all pickup slots including inactive ones."""
    sb = SupabaseClient.from_app_config()
    try:
        slots = sb.select("pickup_slots", params={"select": "*", "order": "start_time.asc"}) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    return success_response({"pickup_slots": slots})


@admin_bp.post("/pickup-slots")
@require_roles("admin")
def create_pickup_slot():
    """Add a new pickup slot."""
    body = request.get_json(silent=True) or {}
    slot_name = sanitize_text(body.get("slot_name"), 60)
    start_time = sanitize_text(body.get("start_time"), 20)
    end_time = sanitize_text(body.get("end_time"), 20)
    try:
        max_capacity = parse_positive_int(body.get("max_capacity", 80), "max_capacity", min_val=1, max_val=2000)
        datetime.strptime(start_time[:5], "%H:%M")
        datetime.strptime(end_time[:5], "%H:%M")
    except ValueError:
        return error_response("Provide valid HH:MM start/end times and positive max_capacity.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        slot = sb.insert(
            "pickup_slots",
            payload={
                "slot_name": slot_name,
                "start_time": start_time,
                "end_time": end_time,
                "max_capacity": max_capacity,
                "is_active": bool(body.get("is_active", True)),
            },
            single=True,
        )
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"pickup_slot": slot}, message="Pickup slot created.", status_code=201)


@admin_bp.put("/pickup-slots/<slot_id>")
@require_roles("admin")
def update_pickup_slot(slot_id):
    """Update pickup slot timing, capacity, or active status."""
    if not is_valid_uuid(slot_id):
        return error_response("Invalid slot ID.", 400)

    body = request.get_json(silent=True) or {}
    payload = {}
    if "slot_name" in body:
        payload["slot_name"] = sanitize_text(body["slot_name"], 60)
    if "start_time" in body:
        payload["start_time"] = sanitize_text(body["start_time"], 20)
    if "end_time" in body:
        payload["end_time"] = sanitize_text(body["end_time"], 20)
    if "max_capacity" in body:
        try:
            payload["max_capacity"] = parse_positive_int(body["max_capacity"], "max_capacity", min_val=1, max_val=2000)
        except ValueError as exc:
            return error_response(str(exc), 400)
    if "is_active" in body:
        payload["is_active"] = bool(body["is_active"])

    sb = SupabaseClient.from_app_config()
    try:
        updated = sb.update("pickup_slots", params={"id": f"eq.{slot_id}"}, payload=payload, single=True)
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"pickup_slot": updated}, message="Pickup slot updated.")
