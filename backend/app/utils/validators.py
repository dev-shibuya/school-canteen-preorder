import re
import uuid
from flask import jsonify


UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def success_response(data=None, message: str = "Success", status_code: int = 200):
    """Return a consistent JSON success envelope."""
    payload = {"ok": True, "message": message}
    if data is not None:
        payload["data"] = data
    return jsonify(payload), status_code


def error_response(message: str, status_code: int = 400, details=None):
    """Return a consistent JSON error envelope."""
    payload = {"ok": False, "error": message}
    if details is not None:
        payload["details"] = details
    return jsonify(payload), status_code


def sanitize_text(value, max_len: int = 500) -> str:
    """Trim whitespace and limit string length safely."""
    if value is None:
        return ""
    text = str(value).strip()
    return text[:max_len]


def is_valid_uuid(value) -> bool:
    """Check whether value is a valid UUID string."""
    if not value:
        return False
    return bool(UUID_RE.match(str(value).strip()))


def is_valid_email(value) -> bool:
    """Validate basic email format."""
    if not value:
        return False
    return bool(EMAIL_RE.match(str(value).strip()))


def parse_positive_int(value, field_name: str = "value", min_val: int = 1, max_val: int = 10000):
    """Parse and validate a bounded integer."""
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} must be an integer.")
    if parsed < min_val or parsed > max_val:
        raise ValueError(f"{field_name} must be between {min_val} and {max_val}.")
    return parsed


def parse_non_negative_float(value, field_name: str = "amount"):
    """Parse and validate a non-negative monetary amount rounded to 2 decimals."""
    try:
        parsed = round(float(value), 2)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} must be a valid number.")
    if parsed < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    return parsed


def generate_uuid() -> str:
    """Generate a new UUID4 string."""
    return str(uuid.uuid4())
