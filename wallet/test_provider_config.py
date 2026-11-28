import unittest

from provider_config import all_provider_status, provider_status


class ProviderConfigTests(unittest.TestCase):
    def test_all_providers_disabled_by_default(self):
        statuses = all_provider_status({})
        self.assertEqual(set(statuses), {"paymongo", "maya", "xendit"})
        for status in statuses.values():
            self.assertFalse(status["enabled"])
            self.assertFalse(status["ready_for_operator_review"])
            self.assertEqual(status["status"], "DISABLED")

    def test_credentials_do_not_imply_merchant_approval(self):
        env = {
            "OMEGA_LIVE_PAYMENTS": "true",
            "OMEGA_PAYMONGO_SECRET_KEY": "placeholder",
            "OMEGA_PAYMONGO_WEBHOOK_SECRET": "placeholder",
        }
        status = provider_status("paymongo", env)
        self.assertTrue(status["credentials_configured"])
        self.assertFalse(status["merchant_approved"])
        self.assertFalse(status["ready_for_operator_review"])
        self.assertFalse(status["enabled"])

    def test_approval_without_live_switch_is_not_ready(self):
        env = {
            "OMEGA_PAYMONGO_MERCHANT_APPROVED": "true",
            "OMEGA_PAYMONGO_SECRET_KEY": "placeholder",
            "OMEGA_PAYMONGO_WEBHOOK_SECRET": "placeholder",
        }
        status = provider_status("paymongo", env)
        self.assertTrue(status["merchant_approved"])
        self.assertFalse(status["live_switch"])
        self.assertFalse(status["ready_for_operator_review"])

    def test_complete_config_only_marks_ready_for_review(self):
        env = {
            "OMEGA_LIVE_PAYMENTS": "true",
            "OMEGA_PAYMONGO_MERCHANT_APPROVED": "true",
            "OMEGA_PAYMONGO_SECRET_KEY": "placeholder",
            "OMEGA_PAYMONGO_WEBHOOK_SECRET": "placeholder",
        }
        status = provider_status("paymongo", env)
        self.assertTrue(status["ready_for_operator_review"])
        self.assertFalse(status["enabled"])
        self.assertEqual(status["status"], "READY_FOR_REVIEW")

    def test_unknown_provider_rejected(self):
        with self.assertRaises(ValueError):
            provider_status("unknown", {})


if __name__ == "__main__":
    unittest.main()
