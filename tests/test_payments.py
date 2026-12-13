import hashlib
import hmac
import unittest
from unittest.mock import Mock, patch

import payments


class PaymentLinkTests(unittest.TestCase):
    def test_create_payment_link_uses_fixed_amount_and_persists_reference(self):
        response = Mock()
        response.json.return_value = {
            "id": "plink_test",
            "short_url": "https://rzp.io/i/test",
        }
        with (
            patch.object(payments, "_setting", side_effect=lambda name: {
                "RAZORPAY_CALLBACK_URL": "https://chat2site.example/",
            }.get(name, "")),
            patch.object(payments, "_credentials", return_value=("key_id", "secret")),
            patch.object(payments.requests, "post", return_value=response) as post,
            patch.object(payments.mdb, "create_publish_payment") as save_payment,
        ):
            result = payments.create_publish_payment_link("user-1", "project-1")

        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["amount"], 900)
        self.assertEqual(payload["currency"], "INR")
        self.assertFalse(payload["accept_partial"])
        self.assertEqual(result["payment_link_id"], "plink_test")
        self.assertEqual(result["status"], "pending")
        self.assertEqual(
            save_payment.call_args.kwargs["reference_id"],
            payload["reference_id"],
        )

    def test_callback_requires_valid_signature_and_paid_server_record(self):
        secret = "test_secret"
        callback = {
            "razorpay_payment_id": "pay_test",
            "razorpay_payment_link_id": "plink_test",
            "razorpay_payment_link_reference_id": "publish_test",
            "razorpay_payment_link_status": "paid",
        }
        signed_values = (
            callback["razorpay_payment_link_id"],
            callback["razorpay_payment_link_reference_id"],
            callback["razorpay_payment_link_status"],
            callback["razorpay_payment_id"],
        )
        callback["razorpay_signature"] = hmac.new(
            secret.encode(),
            "|".join(signed_values).encode(),
            hashlib.sha256,
        ).hexdigest()

        payment = {
            "reference_id": "publish_test",
            "user_id": "user-1",
            "project_id": "project-1",
            "payment_link_id": "plink_test",
            "amount_paise": 900,
            "status": "pending",
        }
        response = Mock()
        response.json.return_value = {
            "id": "plink_test",
            "reference_id": "publish_test",
            "status": "paid",
            "amount": 900,
            "currency": "INR",
        }
        with (
            patch.object(payments, "_credentials", return_value=("key_id", secret)),
            patch.object(payments.mdb, "get_publish_payment", return_value=payment),
            patch.object(payments.mdb, "mark_publish_payment_paid") as mark_paid,
            patch.object(payments.requests, "get", return_value=response),
        ):
            verified = payments.verify_publish_callback(callback, "user-1")

        self.assertEqual(verified["project_id"], "project-1")
        mark_paid.assert_called_once_with(
            reference_id="publish_test",
            user_id="user-1",
            payment_id="pay_test",
        )

    def test_callback_rejects_modified_signature_without_api_lookup(self):
        callback = {
            "razorpay_payment_id": "pay_test",
            "razorpay_payment_link_id": "plink_test",
            "razorpay_payment_link_reference_id": "publish_test",
            "razorpay_payment_link_status": "paid",
            "razorpay_signature": "invalid",
        }
        payment = {
            "user_id": "user-1",
            "payment_link_id": "plink_test",
            "amount_paise": 900,
        }
        with (
            patch.object(payments, "_credentials", return_value=("key_id", "secret")),
            patch.object(payments.mdb, "get_publish_payment", return_value=payment),
            patch.object(payments.requests, "get") as get_payment_link,
        ):
            with self.assertRaisesRegex(ValueError, "signature"):
                payments.verify_publish_callback(callback, "user-1")

        get_payment_link.assert_not_called()

    def test_manual_check_marks_server_confirmed_payment_paid(self):
        payment = {
            "reference_id": "publish_test",
            "user_id": "user-1",
            "project_id": "project-1",
            "payment_link_id": "plink_test",
            "amount_paise": 900,
            "status": "pending",
        }
        response = Mock()
        response.json.return_value = {
            "id": "plink_test",
            "reference_id": "publish_test",
            "status": "paid",
            "amount": 900,
            "amount_paid": 900,
            "currency": "INR",
            "payments": [{"payment_id": "pay_test"}],
        }
        with (
            patch.object(payments, "_credentials", return_value=("key_id", "secret")),
            patch.object(payments.mdb, "get_project_publish_payment", return_value=payment),
            patch.object(payments.mdb, "mark_publish_payment_paid", return_value=True) as mark_paid,
            patch.object(payments.requests, "get", return_value=response),
        ):
            verified = payments.verify_existing_publish_payment("user-1", "project-1")

        self.assertEqual(verified["status"], "paid")
        mark_paid.assert_called_once_with(
            reference_id="publish_test",
            user_id="user-1",
            payment_id="pay_test",
        )

    def test_manual_check_does_not_mark_unpaid_link(self):
        payment = {
            "reference_id": "publish_test",
            "user_id": "user-1",
            "project_id": "project-1",
            "payment_link_id": "plink_test",
            "amount_paise": 900,
            "status": "pending",
        }
        response = Mock()
        response.json.return_value = {
            "id": "plink_test",
            "reference_id": "publish_test",
            "status": "created",
            "amount": 900,
            "currency": "INR",
        }
        with (
            patch.object(payments, "_credentials", return_value=("key_id", "secret")),
            patch.object(payments.mdb, "get_project_publish_payment", return_value=payment),
            patch.object(payments.mdb, "mark_publish_payment_paid") as mark_paid,
            patch.object(payments.requests, "get", return_value=response),
        ):
            verified = payments.verify_existing_publish_payment("user-1", "project-1")

        self.assertEqual(verified["status"], "pending")
        self.assertEqual(verified["gateway_status"], "created")
        mark_paid.assert_not_called()


if __name__ == "__main__":
    unittest.main()
