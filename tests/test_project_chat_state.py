import unittest
from unittest.mock import MagicMock, patch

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
            "[View your site](https://portfolio.netlify.app)",
            message,
        )

    def test_completed_payment_uses_current_projects_verified_session_url(self):
        project = {
            "project_id": "project-1",
            "deployment": {
                "is_published": True,
                "netlify_site_id": "site-1",
            },
        }
        state = SessionState({
            "active_project": {"project_id": "project-1"},
            "publish_url": "https://portfolio.netlify.app",
        })

        with patch.object(streamlit_app.st, "session_state", state):
            message = streamlit_app._completed_portfolio_payment_message(project)

        self.assertIn(
            "[View your site](https://portfolio.netlify.app)",
            message,
        )

    def test_portfolio_message_renders_link_and_copyable_url(self):
        link_column = MagicMock()
        copy_column = MagicMock()
        message = (
            "Thanks for your purchase! Here is your portfolio: "
            "[View your portfolio](https://portfolio.netlify.app)"
        )

        with (
            patch.object(streamlit_app.st, "markdown") as markdown,
            patch.object(
                streamlit_app.st, "columns", return_value=(link_column, copy_column)
            ),
            patch.object(streamlit_app.st, "link_button") as link_button,
            patch.object(streamlit_app.st, "caption") as caption,
            patch.object(streamlit_app.st, "code") as code,
        ):
            streamlit_app.format_message("assistant", message, key="message_1")

        markdown.assert_called_once_with(
            "**Chat2Site:** Thanks for your purchase! Here is your portfolio:"
        )
        link_button.assert_called_once_with(
            "View your portfolio",
            "https://portfolio.netlify.app",
            key="message_1_portfolio_link",
        )
        caption.assert_called_once_with("Copy link")
        code.assert_called_once_with("https://portfolio.netlify.app", language=None)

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

    def test_open_project_synchronizes_mismatched_persisted_transcripts(self):
        project = {
            "project_id": "project-1",
            "user_id": "user-1",
            "project_name": "Saved site",
            "project_type": "business",
            "chat_history": [["assistant", "Welcome"]],
            "conversation": [
                {"role": "assistant", "content": "Welcome"},
                {"role": "user", "content": "Keep this message"},
            ],
        }
        state = SessionState({"auth_user": {"user_id": "user-1"}})
        with (
            patch.object(streamlit_app.st, "session_state", state),
            patch.object(streamlit_app.core, "setup_llm", return_value=object()),
            patch.object(streamlit_app.mdb, "update_project") as update_project,
        ):
            streamlit_app._start_chat_for_project(project)

        updates = update_project.call_args.args[2]
        self.assertEqual(
            updates["chat_history"],
            [["assistant", "Welcome"], ["user", "Keep this message"]],
        )
        self.assertEqual(updates["conversation"][-1]["content"], "Keep this message")

    def test_restart_chat_persists_fresh_history_without_old_messages(self):
        project = {
            "project_id": "project-1",
            "user_id": "user-1",
            "project_name": "Saved site",
            "project_type": "business",
            "site_data": {},
            "chat_history": [["user", "Old conversation"]],
            "conversation": [{"role": "user", "content": "Old conversation"}],
        }
        state = SessionState({"auth_user": {"user_id": "user-1"}})
        with (
            patch.object(streamlit_app.st, "session_state", state),
            patch.object(streamlit_app.core, "setup_llm", return_value=object()),
            patch.object(streamlit_app.mdb, "update_project") as update_project,
        ):
            streamlit_app._start_chat_for_project(project, restore_history=False)

        updates = update_project.call_args.args[2]
        self.assertNotIn("Old conversation", [text for _, text in updates["chat_history"]])
        self.assertEqual(updates["chat_history"][0][0], "assistant")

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
            patch.object(streamlit_app.mdb, "is_first_project", return_value=False),
            patch.object(streamlit_app.mdb, "get_paid_publish_payment", return_value=None),
        ):
            self.assertFalse(streamlit_app._has_paid_portfolio_access(project))

        with (
            patch.object(streamlit_app, "_is_saved_project", return_value=True),
            patch.object(streamlit_app.mdb, "is_first_project", return_value=False),
            patch.object(streamlit_app.mdb, "get_paid_publish_payment", return_value={"status": "completed"}),
        ):
            self.assertTrue(streamlit_app._has_paid_portfolio_access(project))

        with (
            patch.object(streamlit_app, "_is_saved_project", return_value=True),
            patch.object(streamlit_app.mdb, "is_first_project", return_value=True),
            patch.object(streamlit_app.mdb, "get_paid_publish_payment") as get_payment,
        ):
            self.assertTrue(streamlit_app._has_paid_portfolio_access(project))

        get_payment.assert_not_called()

        business_project = {"project_type": "business", "resume_uploaded": False}
        with patch.object(streamlit_app.mdb, "get_paid_publish_payment") as get_payment:
            self.assertTrue(streamlit_app._has_paid_portfolio_access(business_project))

        get_payment.assert_not_called()

    def test_chat_transcripts_restore_as_one_chronological_history(self):
        state = SessionState({
            "chat_history": [["assistant", "Welcome"], ["user", "Build my site"]],
            "conversation": [
                {"role": "assistant", "content": "Welcome"},
                {"role": "user", "content": "Build my site"},
                {"role": "assistant", "content": "What is the name?"},
            ],
        })
        with patch.object(streamlit_app.st, "session_state", state):
            history, conversation = streamlit_app._synchronized_chat_transcripts()

        self.assertEqual(
            history,
            [
                ["assistant", "Welcome"],
                ["user", "Build my site"],
                ["assistant", "What is the name?"],
            ],
        )
        self.assertEqual(
            conversation,
            [
                {"role": "assistant", "content": "Welcome"},
                {"role": "user", "content": "Build my site"},
                {"role": "assistant", "content": "What is the name?"},
            ],
        )

    def test_publish_text_starts_workflow_without_confirmation(self):
        project = {
            "project_id": "guest-project",
            "user_id": None,
            "project_name": "Guest",
            "site_data": {},
        }
        state = SessionState({
            "active_project": project,
            "auth_user": None,
            "chat_history": [],
            "conversation": [],
            "project_type": "business",
        })
        with (
            patch.object(streamlit_app.st, "session_state", state),
            patch.object(streamlit_app, "run_publish") as run_publish,
        ):
            streamlit_app.handle_user_input("publish")

        run_publish.assert_called_once_with()
        self.assertFalse(
            any("Are you sure you want to publish?" in text for _, text in state["chat_history"])
        )

    def test_publish_skips_payment_for_first_project_and_uses_payment_later(self):
        website_data = {
            "business_name": "Acme",
            "services": ["Design"],
        }

        for is_first_project in (True, False):
            project = {
                "project_id": f"project-{is_first_project}",
                "user_id": "user-1",
                "project_name": "Acme",
                "project_type": "business",
                "site_data": website_data,
                "deployment": {},
            }
            state = SessionState({
                "active_project": project,
                "auth_user": {"user_id": "user-1"},
                "project_type": "business",
                "selected_template_id": 1,
                "chat_history": [("user", "Build my site")],
                "conversation": [{"role": "user", "content": "Build my site"}],
            })
            with (
                patch.object(streamlit_app.st, "session_state", state),
                patch.object(streamlit_app.core, "extract_website_json", return_value=website_data),
                patch.object(streamlit_app.core, "is_website_data_complete", return_value=True),
                patch.object(streamlit_app, "combine_json", return_value=website_data),
                patch.object(streamlit_app, "render_page"),
                patch.object(
                    streamlit_app, "deploy_site",
                    return_value=("https://acme.example", "site-1"),
                ),
                patch.object(streamlit_app.mdb, "update_project"),
                patch.object(streamlit_app.mdb, "get_project", return_value=project),
                patch.object(streamlit_app.mdb, "set_project_deployment"),
                patch.object(
                    streamlit_app.mdb, "is_first_project",
                    return_value=is_first_project,
                ),
                patch.object(
                    streamlit_app, "_get_or_create_portfolio_payment",
                    return_value=({"status": "pending"}, False),
                ) as get_payment,
            ):
                streamlit_app.run_publish()

            if is_first_project:
                get_payment.assert_not_called()
                self.assertIn("[View your site]", state["chat_history"][-1][1])
            else:
                get_payment.assert_called_once_with("user-1", project["project_id"])
                self.assertIn("₹9 publishing payment", state["chat_history"][-1][1])


if __name__ == "__main__":
    unittest.main()
