import secrets
import string
from datetime import date, datetime, time, timedelta, timezone
from flask import current_app
import qrcode
import qrcode.image.svg

from app.services.supabase_client import SupabaseClient


VALID_STATUS_TRANSITIONS = {
    "Pending": {"Confirmed", "Cancelled"},
    "Confirmed": {"Preparing", "Cancelled"},
    "Preparing": {"Ready for Pickup", "Cancelled"},
    "Ready for Pickup": {"Completed", "Cancelled"},
    "Completed": set(),
    "Cancelled": set(),
}


def get_school_now() -> datetime:
    """Return current datetime in the school's configured local timezone."""
    offset_mins = current_app.config.get("TIMEZONE_OFFSET_MINUTES", 330)
    tz = timezone(timedelta(minutes=offset_mins))
    return datetime.now(tz)


def get_system_settings_map(sb: SupabaseClient) -> dict:
    """Fetch all system_settings rows as a flat dict."""
    rows = sb.select("system_settings", params={"select": "key,value"}) or []
    return {row["key"]: row["value"] for row in rows}


def generate_verification_code() -> str:
    """Generate a high-entropy readable pickup code such as SC-7F9A2C."""
    alphabet = string.ascii_uppercase + string.digits
    token = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"SC-{token}"


def generate_qr_svg(payload_text: str) -> str:
    """Generate a crisp inline SVG QR code string without requiring Pillow."""
    img = qrcode.make(payload_text, image_factory=qrcode.image.svg.SvgPathImage)
    return img.to_string().decode("utf-8")


def create_notification(sb: SupabaseClient, user_id: str, message: str):
    """Insert an in-app notification for a user."""
    sb.insert(
        "notifications",
        {"user_id": user_id, "message": message, "is_read": False},
        single=True,
    )


def _parse_slot_time(time_str: str) -> time:
    parts = [int(p) for p in str(time_str).split(":")]
    return time(hour=parts[0], minute=parts[1], second=parts[2] if len(parts) > 2 else 0)


def validate_pickup_window(
    pickup_date_str: str,
    slot_row: dict,
    settings: dict,
    cutoff_key: str = "preorder_cutoff_minutes",
):
    """Validate pickup date and cutoff timing against school local time."""
    try:
        pickup_dt = date.fromisoformat(pickup_date_str)
    except (TypeError, ValueError):
        raise ValueError("pickup_date must be in YYYY-MM-DD format.")

    now = get_school_now()
    today = now.date()
    max_days = int(settings.get("max_advance_days", 7))

    if cutoff_key == "preorder_cutoff_minutes":
        if pickup_dt < today:
            raise ValueError("Pickup date cannot be in the past.")
        if pickup_dt > today + timedelta(days=max_days):
            raise ValueError(f"Pre-orders can only be placed up to {max_days} days in advance.")

    slot_start_t = _parse_slot_time(slot_row["start_time"])
    slot_start_dt = datetime.combine(pickup_dt, slot_start_t, tzinfo=now.tzinfo)
    cutoff_minutes = int(settings.get(cutoff_key, 15))

    if now > slot_start_dt - timedelta(minutes=cutoff_minutes):
        if cutoff_key == "preorder_cutoff_minutes":
            raise ValueError(
                f"Orders for this slot close {cutoff_minutes} minutes before its start time."
            )
        raise ValueError(
            f"Cancellation window closed. Orders must be cancelled at least {cutoff_minutes} minutes before pickup."
        )

    return pickup_dt


def format_slot_label(slot_row: dict) -> str:
    """Format human-friendly pickup slot label."""
    start_t = _parse_slot_time(slot_row["start_time"]).strftime("%I:%M %p")
    end_t = _parse_slot_time(slot_row["end_time"]).strftime("%I:%M %p")
    return f"{slot_row['slot_name']} ({start_t} - {end_t})"


def restore_order_stock(sb: SupabaseClient, order_id: str):
    """Restore food item stock quantities when an order is cancelled or rejected."""
    items = sb.select(
        "order_items",
        params={"order_id": f"eq.{order_id}", "select": "food_item_id,quantity"},
    ) or []
    for item in items:
        food = sb.select(
            "food_items",
            params={"id": f"eq.{item['food_item_id']}", "select": "id,stock_quantity"},
            single=True,
        )
        if food:
            new_stock = int(food["stock_quantity"]) + int(item["quantity"])
            sb.update(
                "food_items",
                params={"id": f"eq.{food['id']}"},
                payload={"stock_quantity": new_stock, "is_available": True},
            )
