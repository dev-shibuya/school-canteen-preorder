from functools import wraps
from flask import g, request

from app.services.supabase_client import SupabaseClient, SupabaseError
from app.utils.validators import error_response


def _extract_bearer_token():
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    return token or None


def require_auth(fn):
    """Verify Supabase JWT token and load authoritative user profile from DB."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        token = _extract_bearer_token()
        if not token:
            return error_response("Authentication required. Missing Bearer token.", 401)

        sb = SupabaseClient.from_app_config()
        try:
            auth_user = sb.get_user(token)
        except SupabaseError:
            return error_response("Invalid or expired session token.", 401)

        user_id = auth_user.get("id")
        if not user_id:
            return error_response("Unable to identify authenticated user.", 401)

        profile = sb.select(
            "profiles",
            params={"id": f"eq.{user_id}", "select": "*"},
            single=True,
        )
        if not profile:
            return error_response("User profile not found.", 404)
        if not profile.get("is_active", True):
            return error_response("Your account has been deactivated. Contact an administrator.", 403)

        g.access_token = token
        g.current_user = profile
        return fn(*args, **kwargs)

    return wrapper


def require_roles(*allowed_roles):
    """Restrict access to users whose authoritative DB role is in allowed_roles."""

    def decorator(fn):
        @wraps(fn)
        @require_auth
        def wrapper(*args, **kwargs):
            role = g.current_user.get("role")
            if role not in allowed_roles:
                return error_response(
                    f"Access denied. Required role: {', '.join(allowed_roles)}.",
                    403,
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator
