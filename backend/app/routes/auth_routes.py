from flask import Blueprint, g, request

from app.middleware.auth_middleware import require_auth
from app.services.supabase_client import SupabaseClient, SupabaseError
from app.utils.validators import (
    error_response,
    is_valid_email,
    sanitize_text,
    success_response,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.post("/register")
def register():
    """Public student registration endpoint. Role is always enforced as 'student'."""
    body = request.get_json(silent=True) or {}
    full_name = sanitize_text(body.get("full_name"), 120)
    email = sanitize_text(body.get("email"), 180).lower()
    password = str(body.get("password") or "")

    if len(full_name) < 2:
        return error_response("Full name must be at least 2 characters.", 400)
    if not is_valid_email(email):
        return error_response("Please provide a valid email address.", 400)
    if len(password) < 6:
        return error_response("Password must be at least 6 characters.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        result = sb.sign_up(email=email, password=password, full_name=full_name)
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    user_obj = result.get("user") or {}
    session_obj = {
        "access_token": result.get("access_token"),
        "refresh_token": result.get("refresh_token"),
        "expires_in": result.get("expires_in"),
    }

    profile = None
    if user_obj.get("id"):
        profile = sb.select(
            "profiles",
            params={"id": f"eq.{user_obj['id']}", "select": "*"},
            single=True,
        )

    return success_response(
        {
            "user": profile or {"id": user_obj.get("id"), "email": email, "full_name": full_name, "role": "student"},
            "session": session_obj,
            "email_confirmation_required": session_obj["access_token"] is None,
        },
        message="Registration successful."
        + (" Please verify your email before logging in." if session_obj["access_token"] is None else ""),
        status_code=201,
    )


@auth_bp.post("/login")
def login():
    """Authenticate user via Supabase Auth and return session + authoritative profile."""
    body = request.get_json(silent=True) or {}
    email = sanitize_text(body.get("email"), 180).lower()
    password = str(body.get("password") or "")

    if not is_valid_email(email) or not password:
        return error_response("Email and password are required.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        result = sb.sign_in_with_password(email=email, password=password)
    except SupabaseError as exc:
        return error_response(exc.message, 401)

    user_obj = result.get("user") or {}
    user_id = user_obj.get("id")
    profile = sb.select(
        "profiles",
        params={"id": f"eq.{user_id}", "select": "*"},
        single=True,
    )
    if not profile:
        return error_response("Profile record missing for this account.", 404)
    if not profile.get("is_active", True):
        return error_response("Account is deactivated. Please contact the administrator.", 403)

    return success_response(
        {
            "user": profile,
            "session": {
                "access_token": result.get("access_token"),
                "refresh_token": result.get("refresh_token"),
                "expires_in": result.get("expires_in"),
            },
        },
        message="Login successful.",
    )


@auth_bp.post("/logout")
@require_auth
def logout():
    """Invalidate current user's Supabase session."""
    sb = SupabaseClient.from_app_config()
    try:
        sb.sign_out(g.access_token)
    except SupabaseError:
        pass
    return success_response(message="Logged out successfully.")


@auth_bp.post("/forgot-password")
def forgot_password():
    """Trigger Supabase password reset email."""
    body = request.get_json(silent=True) or {}
    email = sanitize_text(body.get("email"), 180).lower()
    redirect_to = sanitize_text(body.get("redirect_to"), 300) or None

    if not is_valid_email(email):
        return error_response("Please provide a valid email address.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        sb.recover_password(email=email, redirect_to=redirect_to)
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response(
        message="If an account exists for that email, a password reset link has been sent."
    )


@auth_bp.post("/refresh")
def refresh_token():
    """Exchange a valid refresh token for a fresh access token and profile."""
    body = request.get_json(silent=True) or {}
    token = sanitize_text(body.get("refresh_token"), 500)
    if not token:
        return error_response("refresh_token is required.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        result = sb.refresh_session(token)
    except SupabaseError as exc:
        return error_response(exc.message, 401)

    user_obj = result.get("user") or {}
    profile = None
    if user_obj.get("id"):
        profile = sb.select(
            "profiles",
            params={"id": f"eq.{user_obj['id']}", "select": "*"},
            single=True,
        )

    return success_response(
        {
            "user": profile,
            "session": {
                "access_token": result.get("access_token"),
                "refresh_token": result.get("refresh_token"),
                "expires_in": result.get("expires_in"),
            },
        },
        message="Session refreshed.",
    )


@auth_bp.post("/update-password")
@require_auth
def update_password():
    """Update password for an authenticated or recovery-token user."""
    body = request.get_json(silent=True) or {}
    new_password = str(body.get("password") or "")
    if len(new_password) < 6:
        return error_response("Password must be at least 6 characters.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        sb.update_user_password(g.access_token, new_password)
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response(message="Password updated successfully.")


@auth_bp.get("/me")
@require_auth
def get_me():
    """Return the authenticated user's profile."""
    return success_response({"user": g.current_user})


@auth_bp.put("/me")
@require_auth
def update_me():
    """Update only safe profile fields (full_name) for the current user."""
    body = request.get_json(silent=True) or {}
    full_name = sanitize_text(body.get("full_name"), 120)
    if len(full_name) < 2:
        return error_response("Full name must be at least 2 characters.", 400)

    sb = SupabaseClient.from_app_config()
    updated = sb.update(
        "profiles",
        params={"id": f"eq.{g.current_user['id']}"},
        payload={"full_name": full_name},
        single=True,
    )
    return success_response({"user": updated}, message="Profile updated.")
