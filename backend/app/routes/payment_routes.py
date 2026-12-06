import hashlib
import hmac
import requests
from flask import Blueprint, current_app, g, request

from app.middleware.auth_middleware import require_auth
from app.services.order_service import create_notification
from app.services.supabase_client import SupabaseClient, SupabaseError
from app.utils.validators import error_response, is_valid_uuid, sanitize_text, success_response

payment_bp = Blueprint("payments", __name__, url_prefix="/api/payments")


def _get_razorpay_credentials():
    key_id = current_app.config.get("RAZORPAY_KEY_ID", "")
    key_secret = current_app.config.get("RAZORPAY_KEY_SECRET", "")
    if not key_id or not key_secret or "your_key_id" in key_id or "your_razorpay" in key_secret:
        return None, None
    return key_id, key_secret


def verify_razorpay_hmac(order_id: str, payment_id: str, signature: str, secret: str) -> bool:
    """Verify Razorpay payment signature using HMAC-SHA256."""
    message = f"{order_id}|{payment_id}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


@payment_bp.post("/create-order")
@require_auth
def create_razorpay_order():
    """Create a pending payment record and Razorpay Test Mode order from DB total."""
    body = request.get_json(silent=True) or {}
    order_id = sanitize_text(body.get("order_id"), 64)
    if not is_valid_uuid(order_id):
        return error_response("Valid order_id is required.", 400)

    key_id, key_secret = _get_razorpay_credentials()
    if not key_id:
        return error_response(
            "Razorpay test keys are not configured yet. Configure RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET in Phase 9.",
            503,
        )

    sb = SupabaseClient.from_app_config()
    try:
        order = sb.select("orders", params={"id": f"eq.{order_id}", "select": "*"}, single=True)
        if not order:
            return error_response("Order not found.", 404)
        if order["user_id"] != g.current_user["id"]:
            return error_response("Access denied.", 403)
        if order["order_status"] == "Cancelled":
            return error_response("Cannot pay for a cancelled order.", 400)

        existing_paid = sb.select(
            "payments",
            params={"order_id": f"eq.{order_id}", "payment_status": "eq.paid", "select": "*"},
            single=True,
        )
        if existing_paid:
            return error_response("Order is already paid.", 400)

        amount_inr = round(float(order["total_amount"]), 2)
        amount_paise = int(round(amount_inr * 100))

        rzp_resp = requests.post(
            "https://api.razorpay.com/v1/orders",
            auth=(key_id, key_secret),
            json={
                "amount": amount_paise,
                "currency": "INR",
                "receipt": f"order_{order_id[:12]}",
                "notes": {"order_id": order_id, "user_id": g.current_user["id"]},
            },
            timeout=15,
        )
        if not rzp_resp.ok:
            return error_response(f"Razorpay API error: {rzp_resp.text}", 502)
        rzp_order = rzp_resp.json()

        payment = sb.insert(
            "payments",
            payload={
                "order_id": order_id,
                "user_id": g.current_user["id"],
                "amount": amount_inr,
                "payment_method": "razorpay",
                "payment_status": "pending",
                "razorpay_order_id": rzp_order["id"],
            },
            single=True,
        )
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)
    except requests.RequestException as exc:
        return error_response(f"Razorpay connection error: {exc}", 502)

    return success_response(
        {
            "razorpay_key_id": key_id,
            "razorpay_order_id": rzp_order["id"],
            "amount_paise": amount_paise,
            "currency": "INR",
            "payment": payment,
            "prefill": {
                "name": g.current_user.get("full_name", ""),
                "email": g.current_user.get("email", ""),
            },
        },
        message="Razorpay order initialized.",
    )


@payment_bp.post("/verify")
@require_auth
def verify_payment():
    """Verify Razorpay HMAC-SHA256 signature on backend before confirming order."""
    body = request.get_json(silent=True) or {}
    order_id = sanitize_text(body.get("order_id"), 64)
    razorpay_order_id = sanitize_text(body.get("razorpay_order_id"), 120)
    razorpay_payment_id = sanitize_text(body.get("razorpay_payment_id"), 120)
    razorpay_signature = sanitize_text(body.get("razorpay_signature"), 256)

    if not is_valid_uuid(order_id) or not razorpay_order_id or not razorpay_payment_id or not razorpay_signature:
        return error_response("Missing required payment verification fields.", 400)

    key_id, key_secret = _get_razorpay_credentials()
    if not key_id:
        return error_response("Razorpay test keys are not configured.", 503)

    sb = SupabaseClient.from_app_config()
    try:
        payment = sb.select(
            "payments",
            params={"razorpay_order_id": f"eq.{razorpay_order_id}", "select": "*"},
            single=True,
        )
        if not payment or payment["order_id"] != order_id:
            return error_response("Payment record not found for this order.", 404)
        if payment["user_id"] != g.current_user["id"]:
            return error_response("Access denied.", 403)
        if payment["payment_status"] == "paid":
            return success_response({"payment": payment}, message="Payment already verified.")

        if not verify_razorpay_hmac(razorpay_order_id, razorpay_payment_id, razorpay_signature, key_secret):
            sb.update(
                "payments",
                params={"id": f"eq.{payment['id']}"},
                payload={"payment_status": "failed"},
            )
            return error_response("Payment signature verification failed.", 400)

        updated_payment = sb.update(
            "payments",
            params={"id": f"eq.{payment['id']}"},
            payload={
                "payment_status": "paid",
                "razorpay_payment_id": razorpay_payment_id,
                "razorpay_signature": razorpay_signature,
            },
            single=True,
        )
        updated_order = sb.update(
            "orders",
            params={"id": f"eq.{order_id}"},
            payload={"order_status": "Confirmed"},
            single=True,
        )
        create_notification(
            sb,
            g.current_user["id"],
            f"Payment verified! Order for {updated_order['pickup_date']} ({updated_order['pickup_slot']}) is Confirmed.",
        )
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response(
        {"payment": updated_payment, "order": updated_order},
        message="Payment verified and order confirmed.",
    )


@payment_bp.post("/failure")
@require_auth
def record_payment_failure():
    """Record a failed or cancelled Razorpay checkout attempt."""
    body = request.get_json(silent=True) or {}
    razorpay_order_id = sanitize_text(body.get("razorpay_order_id"), 120)
    if not razorpay_order_id:
        return error_response("razorpay_order_id is required.", 400)

    sb = SupabaseClient.from_app_config()
    try:
        payment = sb.select(
            "payments",
            params={"razorpay_order_id": f"eq.{razorpay_order_id}", "select": "*"},
            single=True,
        )
        if payment and payment["user_id"] == g.current_user["id"] and payment["payment_status"] == "pending":
            sb.update(
                "payments",
                params={"id": f"eq.{payment['id']}"},
                payload={"payment_status": "failed"},
            )
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response(message="Payment failure recorded.")


@payment_bp.get("/history")
@require_auth
def payment_history():
    """Return payment history for the authenticated user."""
    sb = SupabaseClient.from_app_config()
    try:
        payments = sb.select(
            "payments",
            params={
                "user_id": f"eq.{g.current_user['id']}",
                "select": "*,orders(pickup_date,pickup_slot,order_status)",
                "order": "created_at.desc",
            },
        ) or []
    except SupabaseError as exc:
        return error_response(exc.message, exc.status_code)

    return success_response({"payments": payments})
