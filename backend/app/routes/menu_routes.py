from flask import Blueprint, g, request

from app.middleware.auth_middleware import require_auth
from app.services.supabase_client import SupabaseClient, SupabaseError
from app.utils.validators import (
    error_response,
    is_valid_uuid,
    parse_positive_int,
    sanitize_text,
    success_response,
)

menu_bp = Blueprint("menu", __name__, url_prefix="/api/menu")


@menu_bp.get("/categories")
def list_categories():
    """List active food categories."""
    sb = SupabaseClient.from_app_config()
    include_inactive = request.args.get("include_inactive") == "true"
    params = {"select": "*", "order": "category_name.asc"}
    if not include_inactive:
        params["is_active"] = "eq.true"
    try:
        categories = sb.select("categories", params=params) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    return success_response({"categories": categories})


@menu_bp.get("/items")
def list_food_items():
    """List food items with optional category, search, and availability filters."""
    sb = SupabaseClient.from_app_config()
    category_id = sanitize_text(request.args.get("category_id"), 64)
    search = sanitize_text(request.args.get("search"), 100)
    available_only = request.args.get("available_only") == "true"

    params = {
        "select": "*,categories(id,category_name)",
        "order": "created_at.desc",
    }
    if category_id and category_id != "all":
        if not is_valid_uuid(category_id):
            return error_response("Invalid category_id.", 400)
        params["category_id"] = f"eq.{category_id}"
    if available_only:
        params["is_available"] = "eq.true"
        params["stock_quantity"] = "gt.0"
    if search:
        params["or"] = f"(name.ilike.*{search}*,description.ilike.*{search}*)"

    try:
        items = sb.select("food_items", params=params) or []
        reviews = sb.select("reviews", params={"select": "food_item_id,rating"}) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    rating_map = {}
    for rev in reviews:
        fid = rev["food_item_id"]
        rating_map.setdefault(fid, []).append(rev["rating"])

    for item in items:
        scores = rating_map.get(item["id"], [])
        item["average_rating"] = round(sum(scores) / len(scores), 1) if scores else 0
        item["review_count"] = len(scores)

    return success_response({"items": items})


@menu_bp.get("/items/<item_id>")
def get_food_item(item_id):
    """Fetch a single food item along with its customer reviews."""
    if not is_valid_uuid(item_id):
        return error_response("Invalid food item ID.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        item = sb.select(
            "food_items",
            params={"id": f"eq.{item_id}", "select": "*,categories(id,category_name)"},
            single=True,
        )
        if not item:
            return error_response("Food item not found.", 404)
        reviews = sb.select(
            "reviews",
            params={
                "food_item_id": f"eq.{item_id}",
                "select": "id,rating,comment,created_at,profiles(full_name)",
                "order": "created_at.desc",
            },
        ) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    scores = [r["rating"] for r in reviews]
    item["average_rating"] = round(sum(scores) / len(scores), 1) if scores else 0
    item["review_count"] = len(scores)
    item["reviews"] = reviews
    return success_response({"item": item})


@menu_bp.post("/items/<item_id>/reviews")
@require_auth
def upsert_review(item_id):
    """Allow students who ordered an item to rate and review it."""
    if not is_valid_uuid(item_id):
        return error_response("Invalid food item ID.", 400)

    body = request.get_json(silent=True) or {}
    try:
        rating = parse_positive_int(body.get("rating"), "rating", min_val=1, max_val=5)
    except ValueError as exc:
        return error_response(str(exc), 400)
    comment = sanitize_text(body.get("comment"), 500)

    sb = SupabaseClient.from_app_config()
    try:
        food = sb.select("food_items", params={"id": f"eq.{item_id}", "select": "id"}, single=True)
        if not food:
            return error_response("Food item not found.", 404)

        # Ensure the user has placed at least one non-cancelled order containing this item
        user_orders = sb.select(
            "orders",
            params={
                "user_id": f"eq.{g.current_user['id']}",
                "order_status": "neq.Cancelled",
                "select": "id",
            },
        ) or []
        order_ids = [o["id"] for o in user_orders]
        has_ordered = False
        if order_ids:
            matched_items = sb.select(
                "order_items",
                params={
                    "food_item_id": f"eq.{item_id}",
                    "order_id": f"in.({','.join(order_ids)})",
                    "select": "id",
                },
            ) or []
            has_ordered = len(matched_items) > 0

        if not has_ordered and g.current_user["role"] == "student":
            return error_response("You can only review items you have ordered.", 403)

        review = sb.upsert(
            "reviews",
            payload={
                "user_id": g.current_user["id"],
                "food_item_id": item_id,
                "rating": rating,
                "comment": comment,
            },
            on_conflict="user_id,food_item_id",
            single=True,
        )
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"review": review}, message="Review saved.", status_code=201)


@menu_bp.get("/pickup-slots")
def list_pickup_slots():
    """List active pickup slots."""
    sb = SupabaseClient.from_app_config()
    try:
        slots = sb.select(
            "pickup_slots",
            params={"is_active": "eq.true", "select": "*", "order": "start_time.asc"},
        ) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    return success_response({"pickup_slots": slots})


@menu_bp.get("/settings/public")
def get_public_settings():
    """Return non-sensitive ordering rules for frontend display."""
    sb = SupabaseClient.from_app_config()
    try:
        rows = sb.select("system_settings", params={"select": "key,value,description"}) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    settings = {r["key"]: r["value"] for r in rows}
    return success_response({"settings": settings})
