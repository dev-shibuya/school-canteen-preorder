import hashlib
import hmac
import unittest
from datetime import timedelta
from unittest.mock import MagicMock, patch

from app import create_app
from app.services.order_service import get_school_now, validate_pickup_window


class Phases6To9TestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.app.config["RAZORPAY_KEY_ID"] = "rzp_test_demo123"
        self.app.config["RAZORPAY_KEY_SECRET"] = "secret_demo_123"
        self.client = self.app.test_client()

    # ------------------------------------------------------------------
    # Phase 6: Authentication & Role-Based Authorization
    # ------------------------------------------------------------------
    def test_protected_routes_require_token(self):
        for method, path in [
            ("GET", "/api/auth/me"),
            ("GET", "/api/orders"),
            ("POST", "/api/orders"),
            ("GET", "/api/staff/orders"),
            ("GET", "/api/admin/dashboard"),
        ]:
            resp = self.client.open(path, method=method)
            self.assertEqual(resp.status_code, 401)

    @patch("app.services.supabase_client.SupabaseClient.from_app_config")
    def test_student_blocked_from_staff_and_admin_routes(self, mock_sb_factory):
        mock_sb = MagicMock()
        mock_sb.get_user.return_value = {"id": "11111111-1111-1111-1111-111111111111"}
        mock_sb.select.return_value = {
            "id": "11111111-1111-1111-1111-111111111111",
            "full_name": "Student One",
            "email": "student@school.edu",
            "role": "student",
            "is_active": True,
        }
        mock_sb_factory.return_value = mock_sb

        headers = {"Authorization": "Bearer valid_student_token"}
        self.assertEqual(self.client.get("/api/staff/orders", headers=headers).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/dashboard", headers=headers).status_code, 403)

    @patch("app.services.supabase_client.SupabaseClient.from_app_config")
    def test_inactive_account_blocked(self, mock_sb_factory):
        mock_sb = MagicMock()
        mock_sb.get_user.return_value = {"id": "11111111-1111-1111-1111-111111111111"}
        mock_sb.select.return_value = {
            "id": "11111111-1111-1111-1111-111111111111",
            "role": "student",
            "is_active": False,
        }
        mock_sb_factory.return_value = mock_sb

        resp = self.client.get("/api/auth/me", headers={"Authorization": "Bearer tok"})
        self.assertEqual(resp.status_code, 403)

    # ------------------------------------------------------------------
    # Phase 8: Order Management, Cutoffs, Stock & Cancellation
    # ------------------------------------------------------------------
    def test_pickup_window_cutoff_rules(self):
        with self.app.app_context():
            now = get_school_now()
            settings = {
                "preorder_cutoff_minutes": "15",
                "cancellation_cutoff_minutes": "30",
                "max_advance_days": "7",
            }
            if now.hour < 21:
                future_start = (now + timedelta(hours=2)).strftime("%H:%M:%S")
                slot = {"start_time": future_start, "end_time": "23:59:00"}
                validate_pickup_window(now.date().isoformat(), slot, settings, "preorder_cutoff_minutes")
                validate_pickup_window(now.date().isoformat(), slot, settings, "cancellation_cutoff_minutes")

            slot_any = {"start_time": "12:15:00", "end_time": "12:45:00"}
            past_date = (now.date() - timedelta(days=1)).isoformat()
            with self.assertRaises(ValueError):
                validate_pickup_window(past_date, slot_any, settings, "preorder_cutoff_minutes")

            too_far = (now.date() + timedelta(days=8)).isoformat()
            with self.assertRaises(ValueError):
                validate_pickup_window(too_far, slot_any, settings, "preorder_cutoff_minutes")

    @patch("app.services.supabase_client.SupabaseClient.from_app_config")
    def test_cannot_cancel_preparing_order(self, mock_sb_factory):
        user_id = "11111111-1111-1111-1111-111111111111"
        order_id = "22222222-2222-2222-2222-222222222222"

        mock_sb = MagicMock()
        mock_sb.get_user.return_value = {"id": user_id}

        def select_by_table(table, params=None, single=False):
            if table == "profiles":
                return {"id": user_id, "role": "student", "is_active": True}
            if table == "orders":
                return {
                    "id": order_id,
                    "user_id": user_id,
                    "order_status": "Preparing",
                    "pickup_date": "2026-12-08",
                }
            return None

        mock_sb.select.side_effect = select_by_table
        mock_sb_factory.return_value = mock_sb

        resp = self.client.post(
            f"/api/orders/{order_id}/cancel",
            headers={"Authorization": "Bearer valid_tok"},
            json={"reason": "Changed mind"},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Preparing", resp.get_json()["error"])

    # ------------------------------------------------------------------
    # Phase 9: Razorpay Payment Signature Verification
    # ------------------------------------------------------------------
    @patch("app.services.supabase_client.SupabaseClient.from_app_config")
    def test_payment_verify_success_and_tampered_rejection(self, mock_sb_factory):
        user_id = "11111111-1111-1111-1111-111111111111"
        order_id = "33333333-3333-3333-3333-333333333333"
        rzp_order_id = "order_test_999"
        rzp_payment_id = "pay_test_888"

        mock_sb = MagicMock()
        mock_sb.get_user.return_value = {"id": user_id}

        def select_by_table(table, params=None, single=False):
            if table == "profiles":
                return {"id": user_id, "role": "student", "is_active": True}
            if table == "payments":
                return {
                    "id": "44444444-4444-4444-4444-444444444444",
                    "order_id": order_id,
                    "user_id": user_id,
                    "payment_status": "pending",
                    "razorpay_order_id": rzp_order_id,
                }
            return None

        mock_sb.select.side_effect = select_by_table
        mock_sb.update.side_effect = [
            {"id": "44444444-4444-4444-4444-444444444444", "payment_status": "paid"},
            {"id": order_id, "order_status": "Confirmed", "pickup_date": "2026-12-08", "pickup_slot": "Morning Break"},
        ]
        mock_sb_factory.return_value = mock_sb

        valid_sig = hmac.new(
            b"secret_demo_123",
            f"{rzp_order_id}|{rzp_payment_id}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        ok_resp = self.client.post(
            "/api/payments/verify",
            headers={"Authorization": "Bearer valid_tok"},
            json={
                "order_id": order_id,
                "razorpay_order_id": rzp_order_id,
                "razorpay_payment_id": rzp_payment_id,
                "razorpay_signature": valid_sig,
            },
        )
        self.assertEqual(ok_resp.status_code, 200)
        self.assertEqual(ok_resp.get_json()["data"]["order"]["order_status"], "Confirmed")

        # Now test tampered signature
        mock_sb.update.side_effect = None
        bad_resp = self.client.post(
            "/api/payments/verify",
            headers={"Authorization": "Bearer valid_tok"},
            json={
                "order_id": order_id,
                "razorpay_order_id": rzp_order_id,
                "razorpay_payment_id": rzp_payment_id,
                "razorpay_signature": "forged_signature_xyz",
            },
        )
        self.assertEqual(bad_resp.status_code, 400)


if __name__ == "__main__":
    unittest.main()
