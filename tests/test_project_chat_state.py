import unittest
import time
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
    def test_portfolio_requests_optional_details_once_after_required_validation(self):
        complete_data = {
            "name": "Alex Example",
            "location": "Toronto",
            "email": "alex@example.test",
            "education": [{"institution": "Example University"}],
            "projects": [{"name": "Portfolio Builder"}],
            "skills": ["Python", "Writing", "Teamwork"],
        }
        state = SessionState({
            "project_type": "student_portfolio",
            "portfolio_data": complete_data,
            "conversation": [{"role": "user", "content": "Here are my details"}],
            "chat_history": [],
            "selected_template_id": None,
            "template_selection_pending": False,
            "active_project": None,
            "llm": object(),
        })

        with (
            patch.object(streamlit_app.st, "session_state", state),
            patch.object(
                streamlit_app.portfolio,
                "extract_portfolio_json",
                return_value=complete_data,
            ),
        ):
            optional_message = streamlit_app.run_bot_reply()
            state["conversation"].append(
                {"role": "assistant", "content": optional_message}
            )
            ready_message = streamlit_app.run_bot_reply()

        self.assertIn("Your required portfolio details are complete.", optional_message)
        self.assertIn("another project", optional_message)
        self.assertIn("additional skills", optional_message)
        self.assertIn("portfolio details are ready", ready_message)
        self.assertTrue(state["template_selection_pending"])

    def test_portfolio_publish_waits_for_optional_details_invitation(self):
        complete_data = {
            "name": "Alex Example",
            "location": "Toronto",
            "email": "alex@example.test",
            "education": [{"institution": "Example University"}],
            "projects": [{"name": "Portfolio Builder"}],
            "skills": ["Python", "Writing", "Teamwork"],
        }
        state = SessionState({
            "project_type": "student_portfolio",
            "portfolio_data": complete_data,
            "conversation": [],
            "chat_history": [],
            "selected_template_id": None,
            "template_selection_pending": False,
            "active_project": None,
            "llm": object(),
        })

        with (
            patch.object(streamlit_app.st, "session_state", state),
            patch.object(
                streamlit_app.portfolio,
                "extract_portfolio_json",
                return_value=complete_data,
            ),
            patch.object(streamlit_app, "run_publish") as run_publish,
        ):
            streamlit_app.handle_user_input("publish")

        run_publish.assert_not_called()
        self.assertIn(
            streamlit_app.portfolio.PORTFOLIO_OPTIONAL_PROMPT_PREFIX,
            state["chat_history"][-1][1],
        )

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

    def test_paid_callback_reveals_saved_http_netlify_deployment(self):
        project = {
            "project_id": "project-1",
            "user_id": "user-1",
            "deployment": {
                "is_published": True,
                "live_url": "http://portfolio.netlify.app",
            },
        }
        state = SessionState({
            "active_project": project,
            "auth_user": {"user_id": "user-1"},
            "chat_history": [],
            "conversation": [],
        })

        with (
            patch.object(streamlit_app.st, "session_state", state),
            patch.object(streamlit_app.st, "success"),
            patch.object(streamlit_app.mdb, "complete_publish_payment") as complete_payment,
            patch.object(streamlit_app.mdb, "update_project"),
        ):
            streamlit_app._append_paid_portfolio_link(
                project,
                {"reference_id": "payment-1"},
                "user-1",
            )

        complete_payment.assert_called_once_with("payment-1", "user-1")
        self.assertIn(
            "[View your site](https://portfolio.netlify.app)",
            state["chat_history"][-1][1],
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

    def test_landing_page_is_readable_without_opening_login_dialog(self):
        with (
            patch.object(streamlit_app.st, "title") as title,
            patch.object(streamlit_app.st, "header") as header,
            patch.object(streamlit_app.st, "subheader") as subheader,
            patch.object(streamlit_app.st, "markdown") as markdown,
            patch.object(streamlit_app.st, "columns", return_value=(
                MagicMock(), MagicMock(), MagicMock()
            )),
            patch.object(streamlit_app.st, "button", return_value=False),
            patch.object(streamlit_app, "_show_login_dialog") as show_login,
        ):
            streamlit_app.screen_landing()

        title.assert_called_once_with("Chat2Site")
        header.assert_called_once()
        rendered_copy = "\n".join(call.args[0] for call in markdown.call_args_list)
        self.assertIn("Chat2Site turns a conversation into a custom website.", rendered_copy)
        subheader.assert_any_call("How it works")
        show_login.assert_not_called()

    def test_landing_get_started_opens_modal_without_starting_oauth(self):
        state = SessionState({"auth_phase": "landing"})

        def clicked(label, **kwargs):
            return kwargs.get("key") == "btn_landing_get_started"

        with (
            patch.object(streamlit_app.st, "session_state", state),
            patch.object(streamlit_app.st, "title"),
            patch.object(streamlit_app.st, "header"),
            patch.object(streamlit_app.st, "subheader"),
            patch.object(streamlit_app.st, "markdown"),
            patch.object(streamlit_app.st, "columns", return_value=(
                MagicMock(), MagicMock(), MagicMock()
            )),
            patch.object(streamlit_app.st, "button", side_effect=clicked),
            patch.object(streamlit_app, "_show_login_dialog") as show_login,
            patch.object(streamlit_app.st, "login") as start_oauth,
        ):
            streamlit_app.screen_landing()

        self.assertEqual(state["login_return_phase"], "landing")
        show_login.assert_called_once_with()
        start_oauth.assert_not_called()

    def test_first_free_portfolio_notice_confetti_and_dismissible_timer(self):
        state = SessionState({
            "first_free_portfolio_notice_until": time.time() + 15,
            "first_free_portfolio_notice_pending": True,
        })
        with (
            patch.object(streamlit_app.st, "session_state", state),
            patch.object(streamlit_app.st, "balloons") as balloons,
            patch.object(streamlit_app.st, "markdown") as markdown,
            patch.object(streamlit_app.st, "container") as container,
            patch.object(streamlit_app.st, "columns", return_value=(
                MagicMock(), MagicMock()
            )),
            patch.object(streamlit_app.st, "button", return_value=False),
        ):
            container.return_value.__enter__.return_value = MagicMock()
            streamlit_app._render_first_free_portfolio_notice()

        balloons.assert_called_once_with()
        self.assertFalse(state["first_free_portfolio_notice_pending"])
        self.assertIn(
            "free-project-notice-fade",
            "\n".join(call.args[0] for call in markdown.call_args_list),
        )


if __name__ == "__main__":
    unittest.main()
