import unittest
from unittest.mock import patch

import streamlit_app


class SessionState(dict):
    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError as exc:
            raise AttributeError(key) from exc

    def __setattr__(self, key, value):
        self[key] = value


class ProjectChatStateTests(unittest.TestCase):
    def test_completed_payment_chat_message_contains_live_portfolio_link(self):
        message = streamlit_app._completed_portfolio_payment_message({
            "deployment": {
                "live_url": "https://portfolio.netlify.app",
            },
        })

        self.assertIn(
            "[View your portfolio](https://portfolio.netlify.app)",
            message,
        )

    def test_open_project_restores_saved_chat_and_conversation(self):
        project = {
            "project_id": "project-1",
            "user_id": "user-1",
            "project_name": "Saved site",
            "project_type": "business",
            "site_data": {"business_name": "Saved business"},
            "chat_history": [["assistant", "Welcome"], ["user", "My details"]],
            "conversation": [
                {"role": "assistant", "content": "Welcome"},
                {"role": "user", "content": "My details"},
            ],
        }
        state = SessionState()
        with (
            patch.object(streamlit_app.st, "session_state", state),
            patch.object(streamlit_app.core, "setup_llm", return_value=object()),
        ):
            streamlit_app._start_chat_for_project(project)

        self.assertEqual(
            state["chat_history"],
            [("assistant", "Welcome"), ("user", "My details")],
        )
        self.assertEqual(
            state["conversation"],
            [
                {"role": "assistant", "content": "Welcome"},
                {"role": "user", "content": "My details"},
            ],
        )

    def test_persist_active_project_saves_chat_transcript(self):
        project = {"project_id": "project-1", "user_id": "user-1"}
        state = SessionState({
            "active_project": project,
            "auth_user": {"user_id": "user-1"},
            "chat_history": [("user", "Details"), ("assistant", "Got it")],
            "conversation": [
                {"role": "user", "content": "Details"},
                {"role": "assistant", "content": "Got it"},
            ],
        })
        with (
            patch.object(streamlit_app.st, "session_state", state),
            patch.object(streamlit_app.mdb, "update_project") as update_project,
        ):
            streamlit_app._persist_active_project()

        updates = update_project.call_args.args[2]
        self.assertEqual(updates["chat_history"], [["user", "Details"], ["assistant", "Got it"]])
        self.assertEqual(updates["conversation"], state["conversation"])

    def test_existing_project_payment_is_reused_and_paid_projects_are_not_charged_again(self):
        pending = {"status": "pending", "short_url": "https://rzp.io/existing"}
        paid = {"status": "completed", "short_url": "https://rzp.io/paid"}

        with (
            patch.object(streamlit_app.mdb, "get_paid_publish_payment", return_value=None),
            patch.object(streamlit_app.mdb, "get_project_publish_payment", return_value=pending),
            patch.object(streamlit_app.payments, "create_publish_payment_link") as create_link,
        ):
            reused, is_paid = streamlit_app._get_or_create_portfolio_payment("user-1", "project-1")

        self.assertIs(reused, pending)
        self.assertFalse(is_paid)
        create_link.assert_not_called()

        with (
            patch.object(streamlit_app.mdb, "get_paid_publish_payment", return_value=paid),
            patch.object(streamlit_app.mdb, "get_project_publish_payment") as get_project_payment,
            patch.object(streamlit_app.payments, "create_publish_payment_link") as create_link,
        ):
            reused, is_paid = streamlit_app._get_or_create_portfolio_payment("user-1", "project-1")

        self.assertIs(reused, paid)
        self.assertTrue(is_paid)
        get_project_payment.assert_not_called()
        create_link.assert_not_called()

    def test_only_unpaid_resume_portfolios_hide_their_live_link(self):
        project = {
            "project_id": "project-1",
            "user_id": "user-1",
            "resume_uploaded": True,
        }
        with (
            patch.object(streamlit_app, "_is_saved_project", return_value=True),
            patch.object(streamlit_app.mdb, "get_paid_publish_payment", return_value=None),
        ):
            self.assertFalse(streamlit_app._has_paid_portfolio_access(project))

        with (
            patch.object(streamlit_app, "_is_saved_project", return_value=True),
            patch.object(streamlit_app.mdb, "get_paid_publish_payment", return_value={"status": "completed"}),
        ):
            self.assertTrue(streamlit_app._has_paid_portfolio_access(project))

        business_project = {"project_type": "business", "resume_uploaded": False}
        with patch.object(streamlit_app.mdb, "get_paid_publish_payment") as get_payment:
            self.assertTrue(streamlit_app._has_paid_portfolio_access(business_project))

        get_payment.assert_not_called()


if __name__ == "__main__":
    unittest.main()
