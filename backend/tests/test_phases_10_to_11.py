import unittest
from unittest.mock import MagicMock, patch

from app import create_app


class Phases10To11TestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    # ------------------------------------------------------------------
    # Error Handling & CORS
    # ------------------------------------------------------------------
    def test_404_and_405_json_error_handlers(self):
        r404 = self.client.get("/api/does-not-exist")
        self.assertEqual(r404.status_code, 404)
        self.assertFalse(r404.get_json()["ok"])

        r405 = self.client.delete("/api/health")
        self.assertEqual(r405.status_code, 405)
        self.assertFalse(r405.get_json()["ok"])

    # ------------------------------------------------------------------
    # Phase 10: Staff Order Transitions, Pickup Verification & Menu CRUD
    # ------------------------------------------------------------------
    @patch("app.services.supabase_client.SupabaseClient.from_app_config")
    def test_staff_invalid_and_valid_status_transitions(self, mock_sb_factory):
        staff_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        order_id = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"

        mock_sb = MagicMock()
        mock_sb.get_user.return_value = {"id": staff_id}

        def select_by_table(table, params=None, single=False):
            if table == "profiles":
                return {"id": staff_id, "role": "staff", "is_active": True}
            if table == "orders":
                return {
                    "id": order_id,
                    "user_id": "11111111-1111-1111-1111-111111111111",
                    "order_status": "Confirmed",
                    "pickup_date": "2026-12-08",
                    "pickup_slot": "Morning Break",
                }
            return None

        mock_sb.select.side_effect = select_by_table
        mock_sb.update.return_value = {"id": order_id, "order_status": "Preparing"}
        mock_sb_factory.return_value = mock_sb

        headers = {"Authorization": "Bearer staff_tok"}

        # Invalid jump: Confirmed -> Completed directly should fail with 400
        bad = self.client.patch(
            f"/api/staff/orders/{order_id}/status",
            headers=headers,
            json={"order_status": "Completed"},
        )
        self.assertEqual(bad.status_code, 400)

        # Valid transition: Confirmed -> Preparing
        ok = self.client.patch(
            f"/api/staff/orders/{order_id}/status",
            headers=headers,
            json={"order_status": "Preparing"},
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.get_json()["data"]["order"]["order_status"], "Preparing")

    @patch("app.services.supabase_client.SupabaseClient.from_app_config")
    def test_staff_pickup_verification_and_reuse_block(self, mock_sb_factory):
        staff_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        order_id = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"

        mock_sb = MagicMock()
        mock_sb.get_user.return_value = {"id": staff_id}

        def select_unverified(table, params=None, single=False):
            if table == "profiles":
                return {"id": staff_id, "role": "staff", "is_active": True}
            if table == "pickup_verifications":
                return {"id": "ver-1", "order_id": order_id, "verification_code": "SC-ABC123", "verified_at": None}
            if table == "orders":
                return {"id": order_id, "user_id": "stu-1", "order_status": "Ready for Pickup"}
            return None

        mock_sb.select.side_effect = select_unverified
        mock_sb.update.side_effect = [
            {"id": "ver-1", "verified_at": "2026-12-08T04:00:00Z"},
            {"id": order_id, "order_status": "Completed"},
        ]
        mock_sb_factory.return_value = mock_sb

        headers = {"Authorization": "Bearer staff_tok"}
        ok = self.client.post("/api/staff/verify-pickup", headers=headers, json={"verification_code": "SC-ABC123"})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.get_json()["data"]["order"]["order_status"], "Completed")

        # Already verified code must be rejected
        def select_already_verified(table, params=None, single=False):
            if table == "profiles":
                return {"id": staff_id, "role": "staff", "is_active": True}
            if table == "pickup_verifications":
                return {"id": "ver-1", "order_id": order_id, "verification_code": "SC-ABC123", "verified_at": "2026-12-08T04:00:00Z"}
            return None

        mock_sb.select.side_effect = select_already_verified
        mock_sb.update.side_effect = None
        dup = self.client.post("/api/staff/verify-pickup", headers=headers, json={"verification_code": "SC-ABC123"})
        self.assertEqual(dup.status_code, 400)

    @patch("app.services.supabase_client.SupabaseClient.from_app_config")
    def test_staff_soft_deactivates_ordered_item(self, mock_sb_factory):
        staff_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
        item_id = "cccccccc-cccc-cccc-cccc-cccccccccccc"

        mock_sb = MagicMock()
        mock_sb.get_user.return_value = {"id": staff_id}
        mock_sb.select.side_effect = lambda table, params=None, single=False: (
            {"id": staff_id, "role": "staff", "is_active": True}
            if table == "profiles"
            else [{"id": "order-item-1"}]
        )
        mock_sb.update.return_value = {"id": item_id, "is_available": False, "stock_quantity": 0}
        mock_sb_factory.return_value = mock_sb

        resp = self.client.delete(
            f"/api/staff/menu/items/{item_id}",
            headers={"Authorization": "Bearer staff_tok"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.get_json()["data"]["deactivated"])

    # ------------------------------------------------------------------
    # Phase 10: Admin Analytics, Role Safety & Settings Validation
    # ------------------------------------------------------------------
    @patch("app.services.supabase_client.SupabaseClient.from_app_config")
    def test_admin_cannot_self_demote_and_settings_validated(self, mock_sb_factory):
        admin_id = "dddddddd-dddd-dddd-dddd-dddddddddddd"
        mock_sb = MagicMock()
        mock_sb.get_user.return_value = {"id": admin_id}
        mock_sb.select.return_value = {"id": admin_id, "role": "admin", "is_active": True}
        mock_sb_factory.return_value = mock_sb

        headers = {"Authorization": "Bearer admin_tok"}

        # Self-demotion blocked
        demote = self.client.patch(
            f"/api/admin/users/{admin_id}/role",
            headers=headers,
            json={"role": "student"},
        )
        self.assertEqual(demote.status_code, 400)

        # Invalid numeric setting blocked
        bad_setting = self.client.put(
            "/api/admin/settings",
            headers=headers,
            json={"settings": {"cancellation_cutoff_minutes": "not-a-number"}},
        )
        self.assertEqual(bad_setting.status_code, 400)

    @patch("app.services.supabase_client.SupabaseClient.from_app_config")
    def test_admin_dashboard_analytics_aggregation(self, mock_sb_factory):
        admin_id = "dddddddd-dddd-dddd-dddd-dddddddddddd"
        mock_sb = MagicMock()
        mock_sb.get_user.return_value = {"id": admin_id}

        def select_by_table(table, params=None, single=False):
            if table == "profiles" and single:
                return {"id": admin_id, "role": "admin", "is_active": True}
            if table == "profiles":
                return [
                    {"id": "s1", "role": "student", "is_active": True},
                    {"id": "st1", "role": "staff", "is_active": True},
                    {"id": admin_id, "role": "admin", "is_active": True},
                ]
            if table == "orders":
                return [
                    {"id": "o1", "total_amount": 130.0, "order_status": "Completed", "pickup_date": "2099-01-01", "created_at": "2026-12-06"},
                    {"id": "o2", "total_amount": 70.0, "order_status": "Cancelled", "pickup_date": "2099-01-01", "created_at": "2026-12-06"},
                ]
            if table == "order_items":
                return [
                    {"order_id": "o1", "food_item_id": "f1", "quantity": 2, "subtotal": 130.0, "food_items": {"name": "Panini"}},
                ]
            if table == "food_items":
                return [
                    {"id": "f1", "name": "Panini", "stock_quantity": 20, "is_available": True, "price": 65.0},
                    {"id": "f2", "name": "Overstocked Salad", "stock_quantity": 45, "is_available": True, "price": 50.0},
                ]
            return []

        mock_sb.select.side_effect = select_by_table
        mock_sb_factory.return_value = mock_sb

        resp = self.client.get("/api/admin/dashboard", headers={"Authorization": "Bearer admin_tok"})
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()["data"]
        self.assertEqual(data["popular_items"][0]["name"], "Panini")
        self.assertEqual(data["users_summary"]["student"], 1)
        self.assertEqual(len(data["wastage_and_stock_alerts"]), 1)
        self.assertEqual(data["wastage_and_stock_alerts"][0]["name"], "Overstocked Salad")


if __name__ == "__main__":
    unittest.main()
