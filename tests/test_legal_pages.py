import unittest
from unittest.mock import patch

import legal_pages


class LegalPageTests(unittest.TestCase):
    def test_refund_page_states_no_refunds_and_preserves_legal_remedies(self):
        configured = {
            "BUSINESS_LEGAL_NAME": "Example Studio Ltd",
            "BUSINESS_ADDRESS": "1 Example Street",
            "SUPPORT_EMAIL": "help@example.test",
            "SUPPORT_PHONE": "+15550000000",
        }
        with (
            patch.object(
                legal_pages,
                "_setting",
                side_effect=lambda name: configured.get(name, ""),
            ),
            patch.object(legal_pages.st, "set_page_config"),
            patch.object(legal_pages.st, "title"),
            patch.object(legal_pages.st, "warning") as warning,
            patch.object(legal_pages.st, "markdown") as markdown,
            patch.object(legal_pages.st, "page_link"),
        ):
            legal_pages.render_policy_page("refunds")

        page_text = "\n".join(call.args[0] for call in markdown.call_args_list)
        self.assertIn("Payments are non-refundable once completed.", page_text)
        self.assertIn("applicable law requires", page_text)
        self.assertIn("Example Studio Ltd", page_text)
        warning.assert_not_called()

    def test_contact_page_warns_when_merchant_details_are_missing(self):
        with (
            patch.object(legal_pages, "_setting", return_value=""),
            patch.object(legal_pages.st, "set_page_config"),
            patch.object(legal_pages.st, "title"),
            patch.object(legal_pages.st, "warning") as warning,
            patch.object(legal_pages.st, "markdown"),
            patch.object(legal_pages.st, "page_link"),
        ):
            legal_pages.render_policy_page("contact")

        warning.assert_called_once()
        self.assertIn("BUSINESS_LEGAL_NAME", warning.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
