"""
streamlit_app.py  -  Chat2Site  (v3 with Phone Login + Project Dashboard + Portfolio)

User journey:
  1. Sign in with Google or use phone number -> Send OTP
  2. Project dashboard -> see saved projects / create new (business or portfolio)
  3. Project chat -> build / edit website data; upload PDF resume or business image
  4. Choose template from numbered card catalog
  5. Publish -> deploy (new site) or update in-place (existing site)
  6. Logout
"""

import os
import re
import uuid
import datetime
import time
from urllib.parse import urlsplit, urlunsplit
from dotenv import load_dotenv
import streamlit as st

import chat2site_core as core
import portfolio_core as portfolio
from combiner import combine_json
from renderer3 import render_page
from deployer import deploy_site, deploy_to_existing_site
from template_catalog import (
    get_templates_by_category,
    get_preview_path,
    recommend_portfolio_template,
    validate_template_id,
    get_template,
)
import mdb
import auth
import voice
import payments
from template_chooser import choose_template

st.set_page_config(
    page_title="Chat2Site – AI Conversational Website & Portfolio Generator",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="auto",
)

load_dotenv()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PUBLISH_TRIGGERS = {"publish", "generate", "go ahead", "launch", "create site", "update site"}

# ---------------------------------------------------------------------------
# Session-state helpers
# ---------------------------------------------------------------------------

def _s(key, default=None):
    """Get session_state value with a default."""
    return st.session_state.get(key, default)


def _set(key, value):
    st.session_state[key] = value


def _init_auth_state():
    """Initialise authentication-related session keys."""
    for key, default in {
        "auth_phase": "landing",
        "auth_phone": "",
        "auth_session_token": "",
        "auth_user": None,
        "auth_provider": "",
        "auth_google_sub": "",
        "auth_otp_delivery": "",
        "auth_error": "",
        "pending_guest_project": None,
        "login_return_phase": "landing",
    }.items():
        if key not in st.session_state:
            st.session_state[key] = default


def _init_project_state():
    """Initialise project / chat session keys."""
    for key, default in {
        "active_project": None,
        "conversation": [],
        "chat_history": [],
        "style_asked": False,
        "status": "",
        "publish_url": "",
        "last_error": "",
        "voice_call_mode": False,
        "voice_last_audio": None,
        "voice_last_recording_id": "",
        "voice_error": "",
        # --- NEW ---
        "project_type": "business",           # "business" | "student_portfolio"
        "selected_template_id": None,         # int | None
        "template_selection_pending": False,  # True when cards are showing
        "portfolio_data": {},                 # extracted portfolio data dict
        "resume_processed": False,            # True after PDF extraction done
        "resume_pdf_bytes": None,             # Original PDF, kept only in the active session
    }.items():
        if key not in st.session_state:
            st.session_state[key] = default

    # LLM singleton
    if "llm" not in st.session_state:
        st.session_state.llm = core.setup_llm()
        core.llm = st.session_state.llm


def _reset_chat():
    """Clear the chat / project state so a fresh chat can start."""
    for key in [
        "conversation", "chat_history", "style_asked", "status", "publish_url",
        "last_error", "voice_last_audio",
        "voice_last_recording_id", "voice_error",
        "project_type", "selected_template_id", "template_selection_pending",
        "portfolio_data", "resume_processed", "resume_pdf_bytes",
        "portfolio_payment_url", "portfolio_payment_terms_agreed",
        "show_portfolio_payment_dialog",
    ]:
        if key in st.session_state:
            del st.session_state[key]


def _is_authenticated() -> bool:
    return bool(_s("auth_user"))


def _sync_google_auth() -> None:
    """Load the signed-in Google identity into the app's MongoDB user model."""
    if not st.user.is_logged_in:
        if _s("auth_provider") == "google":
            _set("auth_user", None)
            _set("auth_provider", "")
            _set("auth_google_sub", "")
        return

    google_sub = st.user.get("sub")
    if not google_sub:
        raise RuntimeError("Google sign-in did not provide a user subject.")

    same_google_user = (
        _s("auth_provider") == "google"
        and _s("auth_google_sub") == google_sub
        and _is_authenticated()
    )
    if same_google_user:
        return

    previous_user = _is_authenticated()
    guest_project = _s("active_project")
    if guest_project and not guest_project.get("user_id"):
        _set("pending_guest_project", guest_project)
    elif previous_user:
        _reset_chat()
        _set("active_project", None)
        _set("pending_guest_project", None)

    user = mdb.get_or_create_google_user(
        google_sub=google_sub,
        email=st.user.get("email"),
        display_name=st.user.get("name"),
    )

    _set("auth_user", user)
    _set("auth_provider", "google")
    _set("auth_google_sub", google_sub)
    _set("auth_phase", "dashboard")


def _logout() -> None:
    """Log out of Google OIDC or clear the phone-authenticated app session."""
    for key in list(st.session_state.keys()):
        del st.session_state[key]

    if st.user.is_logged_in:
        st.logout()
        return
    st.rerun()


def _is_saved_project(project: dict | None) -> bool:
    user = _s("auth_user") or {}
    return bool(
        project
        and project.get("user_id")
        and project["user_id"] == user.get("user_id")
        and _is_authenticated()
    )


def _persist_active_project() -> None:
    project = _s("active_project")
    if not project:
        return

    history, conversation = _synchronized_chat_transcripts()
    st.session_state.chat_history = [(role, text) for role, text in history]
    st.session_state.conversation = conversation
    project["chat_history"] = history
    project["conversation"] = conversation
    if _is_saved_project(project):
        mdb.update_project(
            project["project_id"],
            project["user_id"],
            {
                "chat_history": history,
                "conversation": conversation,
                "resume_uploaded": bool(project.get("resume_uploaded")),
            },
        )


def _synchronized_chat_transcripts() -> tuple[list[list[str]], list[dict]]:
    """Keep the rendered transcript and chronological LLM context aligned."""
    history = [
        [message[0], message[1]]
        for message in (_s("chat_history", []) or [])
        if isinstance(message, (list, tuple)) and len(message) >= 2
    ]
    conversation = [
        {"role": message.get("role", "assistant"), "content": message.get("content", "")}
        for message in (_s("conversation", []) or [])
        if isinstance(message, dict)
    ]
    if len(conversation) > len(history):
        history = [[message["role"], message["content"]] for message in conversation]
    else:
        conversation = [
            {"role": role, "content": text}
            for role, text in history
        ]
    return history, conversation


def _get_or_create_portfolio_payment(user_id: str, project_id: str) -> tuple[dict, bool]:
    paid_payment = mdb.get_paid_publish_payment(user_id, project_id)
    if paid_payment:
        return paid_payment, True

    existing_payment = mdb.get_project_publish_payment(user_id, project_id)
    if existing_payment:
        return existing_payment, False

    return payments.create_publish_payment_link(user_id, project_id), False


def _has_paid_portfolio_access(project: dict) -> bool:
    if not _is_saved_project(project):
        return True
    if mdb.is_first_project(project["user_id"], project["project_id"]):
        return True
    return bool(
        mdb.get_paid_publish_payment(project["user_id"], project["project_id"])
    )


def _create_guest_project() -> dict:
    return {
        "project_id": f"guest-{uuid.uuid4()}",
        "user_id": None,
        "project_name": "Guest Project",
        "status": "draft",
        "site_data": {},
        "project_type": "business",
        "template_id": None,
        "deployment": {
            "live_url": "",
            "netlify_site_id": "",
            "is_published": False,
            "updated_in_place": False,
        },
        "version": 1,
    }


def _ensure_guest_project() -> None:
    if not _is_authenticated() and not _s("active_project"):
        _start_chat_for_project(_create_guest_project())


def _render_auth_controls() -> None:
    """Render account actions and prompt unauthenticated visitors to log in."""
    if _is_authenticated():
        left, right = st.columns([5, 1])
        with right:
            if st.button("Log out", key="btn_logout_top", width="stretch"):
                _logout()
        return

    _, right = st.columns([5, 1])
    with right:
        login_clicked = st.button("Log in", key="btn_login_top", width="stretch")

    if login_clicked:
        current_phase = _s("auth_phase", "chat")
        return_phase = (
            _s("login_return_phase", "chat")
            if current_phase in {"login", "otp"}
            else current_phase
        )
        _set("login_return_phase", return_phase)
        _show_login_dialog()


def _start_chat_for_project(project: dict, restore_history: bool = True):
    """Open a project and set up chat state."""
    _reset_chat()
    _set("active_project", project)
    _set("auth_phase", "chat")

    _init_project_state()

    # Restore project_type and template_id from saved project
    ptype = project.get("project_type", "business")
    _set("project_type", ptype)
    tid = project.get("template_id")
    if tid:
        _set("selected_template_id", tid)

    site_data = project.get("site_data") or {}
    if ptype == "student_portfolio":
        _set("portfolio_data", site_data)
    _set("resume_processed", bool(project.get("resume_uploaded")))

    saved_history = (project.get("chat_history") or []) if restore_history else []
    saved_conversation = (project.get("conversation") or []) if restore_history else []
    needs_persist = not restore_history or not (saved_history or saved_conversation)
    if saved_history or saved_conversation:
        st.session_state.chat_history = saved_history
        st.session_state.conversation = saved_conversation
        history, conversation = _synchronized_chat_transcripts()
        st.session_state.chat_history = [tuple(message) for message in history]
        st.session_state.conversation = conversation
        needs_persist = (
            history != saved_history
            or conversation != saved_conversation
        )
    else:
        greeting = portfolio.PORTFOLIO_START if ptype == "student_portfolio" else core.SYSTEM_START
        st.session_state.conversation.append({"role": "assistant", "content": greeting})
        st.session_state.chat_history.append(("assistant", greeting))

        # If editing an existing project, inject context
        if site_data:
            existing_info = (
                f"You are editing *{project['project_name']}*. "
                f"The current details are:\n{_format_site_data(site_data)}\n\n"
                "You can update any details or say 'publish' / 'update site' to redeploy."
            )
            st.session_state.chat_history.append(("assistant", existing_info))
            st.session_state.conversation.append({"role": "assistant", "content": existing_info})

    if needs_persist:
        _persist_active_project()


def _format_site_data(sd: dict) -> str:
    skip = {"project_type", "template_id"}
    lines = []
    for k, v in sd.items():
        if v and k not in skip:
            lines.append(f"- **{k.replace('_', ' ').title()}**: {v}")
    return "\n".join(lines) if lines else "_(no details yet)_"


# ---------------------------------------------------------------------------
# Chat helpers
# ---------------------------------------------------------------------------

def format_message(role: str, content: str, key: str | None = None) -> None:
    if role == "assistant":
        portfolio_link = re.search(
            r"\[View your (portfolio|site)\]\((https?://[^)\s]+)\)",
            content,
        )
        if portfolio_link:
            label = portfolio_link.group(1)
            url = portfolio_link.group(2)
            message = (
                content[:portfolio_link.start()].rstrip()
                + content[portfolio_link.end():]
            ).strip()
            st.markdown(f"**Chat2Site:** {message}")
            link_column, copy_column = st.columns([1, 2])
            with link_column:
                st.link_button(
                    f"View your {label}",
                    url,
                    key=f"{key}_portfolio_link" if key else None,
                )
            with copy_column:
                st.caption("Copy link")
                st.code(url, language=None)
        else:
            st.markdown(f"**Chat2Site:** {content}")
    else:
        st.markdown(f"**You:** {content}")


def get_user_transcript() -> list[str]:
    return [msg[1] for msg in st.session_state.chat_history if msg[0] == "user"]


# ---------------------------------------------------------------------------
# Template card rendering
# ---------------------------------------------------------------------------

def _render_template_cards(category: str) -> None:
    """Render template picker cards for the given category."""
    templates = get_templates_by_category(category)
    id_range = "1-20" if category == "business" else "21-30"
    st.markdown(f"### Choose your template ({id_range})")
    st.caption("Click a card to select it, or type the template number in the chat.")

    cols_per_row = 3
    for row_start in range(0, len(templates), cols_per_row):
        row = templates[row_start: row_start + cols_per_row]
        cols = st.columns(len(row))
        for col, tmpl in zip(cols, row):
            with col:
                with st.container(border=True):
                    preview = get_preview_path(tmpl["id"])
                    if os.path.exists(preview):
                        st.image(preview, width="stretch")
                    else:
                        st.markdown(
                            f"<div style='height:100px;background:#1e293b;border-radius:8px;"
                            f"display:flex;align-items:center;justify-content:center;"
                            f"color:#94a3b8;font-size:0.85rem;'>Preview #{tmpl['id']}</div>",
                            unsafe_allow_html=True,
                        )
                    st.markdown(f"**#{tmpl['id']} {tmpl['name']}**")
                    st.caption(tmpl["description"])
                    if st.button(
                        f"Select #{tmpl['id']}",
                        key=f"tmpl_btn_{tmpl['id']}",
                        width="stretch",
                    ):
                        _select_template(tmpl["id"])


# ---------------------------------------------------------------------------
# Bot logic
# ---------------------------------------------------------------------------

def _select_template(template_id: int) -> None:
    """Persist a user-selected template and clear the selection-pending flag."""
    ptype = _s("project_type", "business")
    ok, err = validate_template_id(template_id, expected_category=ptype)
    if not ok:
        st.session_state.chat_history.append(("assistant", f"Sorry: {err}"))
        st.rerun()
        return

    _set("selected_template_id", template_id)
    _set("template_selection_pending", False)

    # Persist to saved project
    proj = _s("active_project")
    if _is_saved_project(proj):
        mdb.update_project(proj["project_id"], proj["user_id"], {"template_id": template_id})
        st.session_state.active_project["template_id"] = template_id
    elif proj:
        proj["template_id"] = template_id

    tmpl = get_template(template_id)
    name = tmpl["name"] if tmpl else str(template_id)
    msg = f"Template **#{template_id} - {name}** selected! Say 'publish' when you're ready to deploy."
    st.session_state.chat_history.append(("assistant", msg))
    st.session_state.conversation.append({"role": "assistant", "content": msg})
    _persist_active_project()
    st.rerun()


def _merge_portfolio_data(existing: dict, extracted: dict) -> dict:
    merged = dict(existing or {})
    for key, value in (extracted or {}).items():
        if value not in ("", None, []):
            merged[key] = value
        elif key not in merged:
            merged[key] = value
    merged["project_type"] = "student_portfolio"
    return merged


def _portfolio_optional_details_were_offered() -> bool:
    return any(
        message.get("role") == "assistant"
        and portfolio.PORTFOLIO_OPTIONAL_PROMPT_PREFIX in message.get("content", "")
        for message in st.session_state.conversation
    )


def _fallback_chat_question(missing_fields: list[str], project_type: str) -> str:
    if project_type == "student_portfolio":
        questions = {
            "your name": "your name",
            "your location": "your city or location",
            "at least one education entry": (
                "your education details, such as your degree, field of study, "
                "institution, and graduation year"
            ),
            "at least one contact method (email, phone, or a profile/website link)": (
                "a contact method, such as your email, phone number, or a profile link"
            ),
            "at least 3 technical or soft skills": "at least three of your skills",
            "at least one named project": "one project you've worked on",
        }
        detail = questions.get(missing_fields[0], missing_fields[0]) if missing_fields else None
        if detail:
            return f"Thanks for sharing that! Could you also tell me {detail}?"
        return "Your portfolio details are ready. Choose a template card below, or say 'publish'."

    questions = {
        "business_name": "What is the name of your business?",
        "business_type": "What kind of business do you run?",
        "services": "What products or services does your business offer?",
        "city": "Which city is your business based in?",
        "contact": "What email address or phone number should customers use to contact you?",
    }
    detail = questions.get(missing_fields[0], missing_fields[0]) if missing_fields else None
    if detail:
        return detail
    return "Your business details are ready. Choose a template card below, or say 'publish'."


def _invoke_chat_reply(messages: list[dict], fallback_reply: str) -> str:
    try:
        response = st.session_state.llm.invoke(messages)
    except Exception as exc:
        error = str(exc).casefold()
        if "tool_use_failed" not in error and "tool choice is none" not in error:
            raise
        _set(
            "last_error",
            "The AI provider returned an unsupported tool-style reply. "
            "A follow-up question was shown instead.",
        )
        return fallback_reply

    if getattr(response, "tool_calls", None):
        _set(
            "last_error",
            "The AI provider returned an unsupported tool-style reply. "
            "A follow-up question was shown instead.",
        )
        return fallback_reply

    content = response.content
    if isinstance(content, list):
        content = "\n".join(
            block["text"]
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
            and isinstance(block.get("text"), str)
        )
    if not isinstance(content, str) or not content.strip():
        _set("last_error", "The AI provider returned an empty chat reply. A follow-up question was shown instead.")
        return fallback_reply
    return content.strip()


def run_bot_reply() -> str:
    ptype = _s("project_type", "business")

    if ptype == "student_portfolio":
        # Portfolio bot
        try:
            transcript = get_user_transcript()
            pd_data = portfolio.extract_portfolio_json(transcript, st.session_state.llm)
            pd_data = _merge_portfolio_data(_s("portfolio_data", {}), pd_data)
            _set("portfolio_data", pd_data)
            proj = _s("active_project")
            if _is_saved_project(proj):
                merged = {**proj.get("site_data", {}), **pd_data}
                mdb.update_project(proj["project_id"], proj["user_id"], {"site_data": merged})
                st.session_state.active_project["site_data"] = merged
            elif proj:
                proj["site_data"] = {**proj.get("site_data", {}), **pd_data}
        except Exception as exc:
            st.session_state.last_error = f"Extraction error: {exc}"
            return f"I couldn't extract your portfolio details just now: {exc}. Please try again."

        if portfolio.is_portfolio_data_complete(pd_data):
            optional_prompt = portfolio.portfolio_optional_details_prompt(pd_data)
            if optional_prompt and not _portfolio_optional_details_were_offered():
                _set("template_selection_pending", False)
                return optional_prompt
            if not _s("selected_template_id"):
                _set("template_selection_pending", True)
            return (
                "Your portfolio details are ready. Choose a template card below, "
                "or say 'publish' and I'll pick a suitable one."
            )

        missing_fields = portfolio.portfolio_missing_required_fields(pd_data)
        messages = [
            {"role": "system", "content": portfolio.PORTFOLIO_CONVO_PROMPT},
            {
                "role": "system",
                "content": (
                    "Required-field validation is incomplete. Ask only for these missing items: "
                    + ", ".join(missing_fields)
                    + ". Do not ask for fields already present."
                ),
            },
            *st.session_state.conversation[-18:],
        ]
        fallback_reply = _fallback_chat_question(missing_fields, ptype)
        return _invoke_chat_reply(messages, fallback_reply)

    else:
        # Business bot (original logic)
        try:
            transcript = get_user_transcript()
            website_data = core.extract_website_json(transcript)
            proj = _s("active_project")
            if _is_saved_project(proj):
                existing = proj.get("site_data") or {}
                merged_site_data = {**existing, **(website_data or {})}
                mdb.update_project(proj["project_id"], proj["user_id"], {"site_data": merged_site_data})
                st.session_state.active_project["site_data"] = merged_site_data
            elif proj:
                proj["site_data"] = {**(proj.get("site_data") or {}), **(website_data or {})}
        except Exception as exc:
            st.session_state.last_error = f"Extraction error: {exc}"
            return f"I couldn't extract the website details just now: {exc}. Please try again."

        extra_system = []
        if core.is_website_data_complete(website_data):
            # Show business template cards when data is ready
            if not _s("template_selection_pending") and not _s("selected_template_id"):
                _set("template_selection_pending", True)
            extra_system.append({
                "role": "system",
                "content": (
                    "All required website details have been collected. "
                    "Do NOT ask any more questions about the business. "
                    "Tell the user their info is ready and that template options are shown below. "
                    "They can pick one or say 'publish' to use the smart recommendation."
                ),
            })
        else:
            style_filled = bool(website_data.get("color_theme")) or bool(website_data.get("design_style"))
            core_mostly_done = bool(website_data.get("business_name")) and bool(website_data.get("services"))

            if core_mostly_done and not style_filled and not st.session_state.style_asked:
                st.session_state.style_asked = True
                _set("template_selection_pending", True)
                extra_system.append({
                    "role": "system",
                    "content": (
                        "Core business info is mostly collected. "
                        "Tell the user their template options are shown below. "
                        "They can pick one or just share their preferred style/colour and you'll recommend one."
                    ),
                })

        messages = [
            {"role": "system", "content": core.CONVO_PROMPT},
            *extra_system,
            *st.session_state.conversation[-18:],
        ]
        missing_fields = []
        if not website_data.get("business_name"):
            missing_fields.append("business_name")
        if not website_data.get("business_type"):
            missing_fields.append("business_type")
        if not website_data.get("services"):
            missing_fields.append("services")
        if not website_data.get("city"):
            missing_fields.append("city")
        if not website_data.get("phone") and not website_data.get("email"):
            missing_fields.append("contact")
        fallback_reply = _fallback_chat_question(missing_fields, ptype)
        return _invoke_chat_reply(messages, fallback_reply)


def run_publish() -> None:
    """Build, deploy, and verify the site (new site or in-place update)."""
    proj = _s("active_project")
    ptype = _s("project_type", "business")
    template_id = _s("selected_template_id")

    try:
        if ptype == "student_portfolio":
            st.session_state.status = "Step 1/3: Preparing portfolio data..."
            data = _s("portfolio_data") or {}
            proj_data = (proj or {}).get("site_data") or {}
            merged = {**proj_data, **data, "project_type": "student_portfolio"}
            if not portfolio.is_portfolio_data_complete(merged):
                raise ValueError("Please complete your portfolio details before publishing.")
            template_id = template_id or recommend_portfolio_template(merged)
            _set("selected_template_id", template_id)

            # Persist
            if _is_saved_project(proj):
                mdb.update_project(proj["project_id"], proj["user_id"], {"site_data": merged, "project_type": "student_portfolio"})
                proj = mdb.get_project(proj["project_id"], proj["user_id"])
                st.session_state.active_project = proj
            elif proj:
                proj["site_data"] = merged
                proj["project_type"] = "student_portfolio"
                proj["template_id"] = template_id

            st.session_state.status = "Step 2/3: Rendering portfolio template..."
            output_dir = render_page(
                merged,
                output_dir="site_output",
                strategy="smart",
                template_id=template_id,
                project_type="student_portfolio",
                resume_pdf=_s("resume_pdf_bytes"),
            )
        else:
            st.session_state.status = "Step 1/4: Extracting business details..."
            transcript = get_user_transcript()
            website_json = core.extract_website_json(transcript)

            # Merge new data over stored data
            if proj and proj.get("site_data"):
                merged = {**proj["site_data"], **website_json}
                website_json = merged

            if not core.is_website_data_complete(website_json):
                raise ValueError("Please complete your business details before publishing.")

            st.session_state.status = "Step 2/4: Generating detailed site content..."
            website_json = combine_json(website_json)
            website_json["project_type"] = "business"
            if template_id is None:
                chosen_path = choose_template(website_json, index=0, strategy="smart")
                match = re.search(r"template(\d+)", os.path.basename(os.path.dirname(chosen_path)))
                if match is None:
                    raise ValueError(f"Could not determine template ID from {chosen_path!r}.")
                template_id = int(match.group(1))
                _set("selected_template_id", template_id)

            if _is_saved_project(proj):
                mdb.update_project(proj["project_id"], proj["user_id"], {"site_data": website_json})
                proj = mdb.get_project(proj["project_id"], proj["user_id"])
                st.session_state.active_project = proj
            elif proj:
                proj["site_data"] = website_json
                proj["project_type"] = "business"
                proj["template_id"] = template_id

            st.session_state.status = "Step 3/4: Rendering template..."
            output_dir = render_page(
                website_json,
                output_dir="site_output",
                strategy="smart",
                template_id=template_id,
                project_type="business",
            )

        step_deploy = "Step 3/3" if ptype == "student_portfolio" else "Step 4/4"
        st.session_state.status = f"{step_deploy}: Deploying..."

        site_name = (
            (_s("portfolio_data") or {}).get("name")
            or ((proj or {}).get("site_data") or {}).get("business_name")
            or (proj or {}).get("project_name")
            or ""
        )

        existing_netlify_id = (proj or {}).get("deployment", {}).get("netlify_site_id", "")

        if existing_netlify_id:
            live_url = deploy_to_existing_site(existing_netlify_id, output_dir)
            action_word = "updated"
            netlify_site_id = existing_netlify_id
        else:
            live_url, netlify_site_id = deploy_site(output_dir, business_name=site_name)
            action_word = "published"
        live_url = _https_netlify_url(live_url) or live_url
        deployment_verified = bool(
            netlify_site_id and not live_url.startswith("Local preview")
        )
        if _is_saved_project(proj) and deployment_verified:
            mdb.set_project_deployment(
                proj["project_id"], proj["user_id"], live_url, netlify_site_id
            )

        if proj and deployment_verified:
            proj.setdefault("deployment", {})
            proj["deployment"].update({
                "live_url": live_url,
                "netlify_site_id": netlify_site_id,
                "is_published": deployment_verified,
                "updated_in_place": True,
            })
            proj["template_id"] = template_id
            proj["project_type"] = ptype

        # Persist template_id on saved project
        if _is_saved_project(proj) and template_id:
            mdb.update_project(proj["project_id"], proj["user_id"], {"template_id": template_id})
            st.session_state.active_project["template_id"] = template_id

        st.session_state.publish_url = live_url

        if live_url.startswith("Local preview"):
            message = f"Your site was generated locally.\n{live_url}"
        elif deployment_verified and _is_saved_project(proj):
            user = _s("auth_user") or {}
            payment = None
            paid_payment = None
            is_free_project = mdb.is_first_project(
                user["user_id"], proj["project_id"]
            )
            if not is_free_project:
                payment, payment_complete = _get_or_create_portfolio_payment(
                    user["user_id"], proj["project_id"]
                )
                if payment_complete:
                    paid_payment = payment

            if is_free_project or paid_payment:
                message = (
                    f"Your site has been {action_word} and verified!\n"
                    f"[View your site]({live_url})"
                )
            elif payment and payment.get("status") == "pending":
                message = (
                    "Your site is created and verified on Netlify. "
                    "Complete the one-time ₹9 publishing payment to reveal its live link "
                    "using the **Complete payment** button below."
                )
                expires_at = payment.get("expires_at")
                if expires_at and expires_at <= datetime.datetime.utcnow():
                    message = (
                        "Your site is created and verified, but its existing "
                        "payment link has expired. No replacement link will be created; "
                        "please contact support for help."
                    )
            else:
                message = (
                    "Your site is created and verified, but no new payment link "
                    "was created for this project. Please contact support for help."
                )
        elif deployment_verified:
            message = f"Your website has been {action_word} and verified!\n{live_url}"
        else:
            message = f"Your site deployment could not be verified.\n{live_url}"

        st.session_state.chat_history.append(("assistant", message))
        st.session_state.conversation.append({"role": "assistant", "content": message})

    except Exception as exc:
        st.session_state.last_error = str(exc)
        message = f"Sorry, something went wrong:\n{exc}"
        st.session_state.chat_history.append(("assistant", message))
        st.session_state.conversation.append({"role": "assistant", "content": message})
    finally:
        st.session_state.status = ""
        _persist_active_project()


def handle_user_input(user_text: str) -> None:
    user_text = user_text.strip()
    if not user_text:
        return

    # Handle template selection by number while pending
    if _s("template_selection_pending"):
        m = re.fullmatch(r"\s*(\d+)\s*", user_text)
        if m:
            tid = int(m.group(1))
            _select_template(tid)
            return

    st.session_state.chat_history.append(("user", user_text))
    st.session_state.conversation.append({"role": "user", "content": user_text})

    if any(trigger in user_text.lower() for trigger in PUBLISH_TRIGGERS):
        other_details = re.sub(
            r"\b(?:publish|generate|go ahead|launch|create site|update site)\b",
            "",
            user_text,
            flags=re.IGNORECASE,
        ).strip(" .,!?:;")
        if (
            other_details
            or len(get_user_transcript()) > 1
            or _s("project_type") == "student_portfolio"
        ):
            try:
                bot_text = run_bot_reply()
            except Exception as exc:
                bot_text = f"Chat2Site error: {exc}"
                st.session_state.last_error = str(exc)
            st.session_state.chat_history.append(("assistant", bot_text))
            st.session_state.conversation.append({"role": "assistant", "content": bot_text})

            if (
                _s("project_type") == "student_portfolio"
                and bot_text.startswith("I couldn't extract your portfolio details just now:")
            ):
                _persist_active_project()
                return

            if bot_text.startswith(portfolio.PORTFOLIO_OPTIONAL_PROMPT_PREFIX):
                _persist_active_project()
                return

            proj = _s("active_project") or {}
            site_data = proj.get("site_data") or {}
            is_ready = (
                portfolio.is_portfolio_data_complete(_s("portfolio_data", {}))
                if _s("project_type") == "student_portfolio"
                else core.is_website_data_complete(site_data)
            )
            if not is_ready:
                _persist_active_project()
                return

        proj = _s("active_project") or {}
        if _is_authenticated() and not _is_saved_project(proj):
            response = (
                "Save this project to your account before publishing. Open the dashboard "
                "and choose **Save guest project**, then publish it from there."
            )
            st.session_state.chat_history.append(("assistant", response))
            st.session_state.conversation.append({"role": "assistant", "content": response})
            _persist_active_project()
            return
        st.session_state.voice_call_mode = False
        run_publish()
        _persist_active_project()
        return

    try:
        bot_text = run_bot_reply()
    except Exception as exc:
        bot_text = f"Chat2Site error: {exc}"
        st.session_state.last_error = str(exc)

    st.session_state.chat_history.append(("assistant", bot_text))
    st.session_state.conversation.append({"role": "assistant", "content": bot_text})
    _persist_active_project()


# ---------------------------------------------------------------------------
# Upload handlers
# ---------------------------------------------------------------------------

def _handle_resume_upload(uploaded_file) -> None:
    """Process a PDF resume upload."""
    proj = _s("active_project")
    if _s("resume_processed") or (proj and proj.get("resume_uploaded")):
        st.session_state.chat_history.append(
            ("assistant", "A resume has already been uploaded for this project.")
        )
        _persist_active_project()
        return
    text, err = portfolio.validate_and_extract_pdf(uploaded_file)
    if err:
        st.session_state.chat_history.append(("assistant", f"Error: {err}"))
        st.session_state.conversation.append({"role": "assistant", "content": f"Error: {err}"})
        _persist_active_project()
        return

    try:
        pd_data = portfolio.extract_portfolio_json([text], st.session_state.llm)
        pd_data = _merge_portfolio_data(_s("portfolio_data", {}), pd_data)
        if _is_saved_project(proj):
            mdb.update_project(proj["project_id"], proj["user_id"], {
                "site_data": pd_data,
                "project_type": "student_portfolio",
                "template_id": None,
                "resume_uploaded": True,
            })
    except Exception as exc:
        message = f"Resume extraction failed: {exc}. The PDF was not marked as processed; please retry or enter your details in chat."
        st.session_state.last_error = message
        st.session_state.chat_history.append(("assistant", message))
        st.session_state.conversation.append({"role": "assistant", "content": message})
        _persist_active_project()
        return

    _set("project_type", "student_portfolio")
    _set("selected_template_id", None)
    _set("template_selection_pending", False)
    _set("portfolio_data", pd_data)
    _set("resume_processed", True)
    _set("resume_pdf_bytes", uploaded_file.getvalue())
    if _is_saved_project(proj):
        st.session_state.active_project["site_data"] = pd_data
        st.session_state.active_project["project_type"] = "student_portfolio"
        st.session_state.active_project["template_id"] = None
        st.session_state.active_project["resume_uploaded"] = True
    elif proj:
        proj["site_data"] = pd_data
        proj["project_type"] = "student_portfolio"
        proj["template_id"] = None
        proj["resume_uploaded"] = True

    notice = "Resume received. I extracted the details below."
    st.session_state.chat_history.append(("assistant", notice))

    # Build summary for user
    name = pd_data.get("name", "")
    title = pd_data.get("title", "")
    skills = pd_data.get("skills", [])
    education = pd_data.get("education", [])
    experience = pd_data.get("experience", [])
    projects = pd_data.get("projects", [])
    certifications = pd_data.get("certifications", [])
    awards = pd_data.get("awards", [])
    spoken_languages = pd_data.get("spoken_languages", [])
    summary_lines = ["Here's what I found in your resume:"]
    if name:
        summary_lines.append(f"- **Name:** {name}")
    if title:
        summary_lines.append(f"- **Title:** {title}")
    contact = [
        value for value in (
            pd_data.get("location", ""),
            pd_data.get("email", ""),
            pd_data.get("phone", ""),
        ) if value
    ]
    if contact:
        summary_lines.append(f"- **Contact:** {' | '.join(contact)}")
    profiles = [
        f"{label}: {pd_data[field]}"
        for field, label in (
            ("linkedin", "LinkedIn"),
            ("github", "GitHub"),
            ("leetcode", "LeetCode"),
            ("website", "Website"),
        )
        if pd_data.get(field)
    ]
    if profiles:
        summary_lines.append(f"- **Profiles:** {' | '.join(profiles)}")
    if skills:
        summary_lines.append(f"- **Skills:** {', '.join(skills)}")
    if education:
        education_summaries = []
        for item in education:
            qualification = " ".join(
                str(value) for value in (item.get("degree", ""), item.get("field", "")) if value
            )
            description = " — ".join(
                str(value) for value in (item.get("institution", ""), qualification) if value
            )
            if description:
                education_summaries.append(description)
        if education_summaries:
            summary_lines.append(f"- **Education:** {', '.join(education_summaries)}")
    if experience:
        experience_summaries = []
        for item in experience:
            position = " — ".join(
                str(value) for value in (item.get("role", ""), item.get("company", "")) if value
            )
            if item.get("duration"):
                position = " — ".join(str(value) for value in (position, item["duration"]) if value)
            if item.get("description"):
                position = " — ".join(str(value) for value in (position, item["description"]) if value)
            if position:
                experience_summaries.append(position)
        if experience_summaries:
            summary_lines.append(f"- **Experience:** {', '.join(experience_summaries)}")
    if projects:
        project_summaries = []
        for project in projects:
            name_and_tech = " — ".join(
                str(value) for value in (
                    project.get("name", ""),
                    ", ".join(str(item) for item in project.get("tech", [])),
                    project.get("url", ""),
                    project.get("description", ""),
                ) if value
            )
            if name_and_tech:
                project_summaries.append(name_and_tech)
        if project_summaries:
            summary_lines.append(f"- **Projects:** {'; '.join(project_summaries)}")
    if certifications:
        summary_lines.append(
            f"- **Certifications:** {', '.join(str(item) for item in certifications)}"
        )
    if awards:
        summary_lines.append(f"- **Awards:** {', '.join(str(item) for item in awards)}")
    if spoken_languages:
        summary_lines.append(f"- **Languages:** {', '.join(spoken_languages)}")

    summary_lines.append("")
    ready = portfolio.is_portfolio_data_complete(pd_data)
    if not ready:
        _set("template_selection_pending", False)
        missing = portfolio.portfolio_missing_required_fields(pd_data)
        summary_lines.append(
            f"To continue, please share {' and '.join(missing)}."
        )
    else:
        optional_prompt = portfolio.portfolio_optional_details_prompt(pd_data)
        if optional_prompt and not _portfolio_optional_details_were_offered():
            _set("template_selection_pending", False)
            summary_lines.append(optional_prompt)
        else:
            _set("template_selection_pending", True)
            summary_lines.append(
                "Your portfolio details are ready. Choose a template below, "
                "or say 'publish' and I'll pick one for you."
            )

    summary = "\n".join(summary_lines)
    st.session_state.chat_history.append(("assistant", summary))
    st.session_state.conversation.append({"role": "assistant", "content": summary})
    _persist_active_project()


# ---------------------------------------------------------------------------
# UI Screens
# ---------------------------------------------------------------------------

def screen_landing() -> None:
    """Render the public landing page before offering sign-in."""
    st.title("Chat2Site")
    st.header("Build a website or portfolio by simply chatting")
    st.markdown(
        """
Chat2Site turns a conversation into a custom website. Describe your business,
services, audience, and preferred style in everyday language; the AI helps
organize those details into clear website content and guides you through choosing
a design. Students and professionals can also create a portfolio, with optional
resume upload to help prepare their profile. You can review your information,
select a template, and publish a live site without needing to write code.

The service is designed for small businesses, independent professionals,
creators, students, and anyone who needs a straightforward way to establish an
online presence. Your project remains editable: return to the conversation to
refine your copy, update details, choose another template, or redeploy changes.
Sign in to save projects to your account and open them later. You can also try
the builder as a guest before deciding whether to create an account.

Business owners can explain their services and audience, then review generated
copy before publishing. Portfolio creators can organize their background, skills,
education, and projects into a focused personal site. Template choices help match
the presentation to each goal, while chat keeps updates approachable: ask for a
change, check the result, and publish again. Chat2Site is built for people who
want a professional starting point without designing pages or writing code.
"""
    )
    st.subheader("What you can create")
    st.markdown(
        "- Business websites shaped around your services and contact details.\n"
        "- Student and personal portfolios with selectable, responsive templates.\n"
        "- A published site that you can revisit and update from your project chat."
    )
    st.subheader("How it works")
    st.markdown(
        "1. Tell Chat2Site what you want to build.\n"
        "2. Review the details and choose a template.\n"
        "3. Publish your site, then return to edit it whenever you need."
    )

    get_started, sign_in, guest = st.columns(3)
    with get_started:
        if st.button("Get Started", key="btn_landing_get_started", type="primary"):
            _set("login_return_phase", "landing")
            _show_login_dialog()
    with sign_in:
        if st.button("Sign In", key="btn_landing_sign_in"):
            _set("login_return_phase", "landing")
            _show_login_dialog()
    with guest:
        if st.button("Continue as guest", key="btn_landing_guest"):
            _set("auth_phase", "chat")
            _ensure_guest_project()
            st.rerun()


def screen_login():
    """Google and phone-number login options."""
    st.markdown("## Sign in to save your projects")
    st.button(
        "Continue with Google",
        key="btn_google_login",
        width="stretch",
        on_click=st.login,
    )
    st.divider()
    st.markdown("### Or log in with your phone number")
    st.markdown("Enter your phone number to receive a one-time password (OTP).")

    phone = st.text_input(
        "Phone number (with country code, e.g. +2348012345678)",
        key="login_phone_input",
        value=_s("auth_phone", ""),
    )

    col1, col2 = st.columns([1, 3])
    with col1:
        send_clicked = st.button("Send OTP", key="btn_send_otp", width="stretch")

    if send_clicked:
        phone = phone.strip()
        if not phone or not phone.startswith("+"):
            st.error("Please enter a valid phone number starting with + and country code.")
            return

        with st.spinner("Sending OTP..."):
            result = auth.send_otp(phone)

        if result["ok"]:
            _set("auth_phone", phone)
            _set("auth_session_token", result["session_token"])
            _set("auth_otp_delivery", result.get("delivery", ""))
            _set("auth_error", "")
            _set("auth_phase", "otp")
            st.session_state["otp_code_input"] = ""
            screen_otp()
            return
        else:
            st.error(result.get("reason", "Failed to send OTP. Please try again."))

    if _s("auth_error"):
        st.error(_s("auth_error"))


def screen_otp():
    """OTP verification screen."""
    phone = _s("auth_phone", "")
    delivery = _s("auth_otp_delivery", "")

    st.markdown(f"## Enter the OTP sent to `{phone}`")

    if delivery == "sms":
        st.info("OTP sent via SMS. Please check your phone messages.")
    elif delivery == "console":
        st.warning(
            "Twilio SMS is not configured. "
            "The OTP was printed to the **server console** for testing."
        )
    else:
        st.info("OTP sent. Please check your messages.")

    otp_input = st.text_input("Enter your 6-digit OTP", key="otp_code_input", max_chars=6)

    col1, col2, col3 = st.columns([1, 1, 3])
    with col1:
        verify_clicked = st.button("Verify", key="btn_verify_otp", width="stretch")
    with col2:
        back_clicked = st.button("Back", key="btn_otp_back", width="stretch")

    if back_clicked:
        return_phase = _s("login_return_phase", "landing")
        _set("auth_phase", return_phase if return_phase in {"chat", "landing"} else "landing")
        st.rerun()

    if verify_clicked:
        if not otp_input.strip():
            st.error("Please enter the OTP.")
            return

        token = _s("auth_session_token", "")
        result = auth.check_otp(token, otp_input.strip())

        if result["ok"]:
            phone_number = result["phone_number"]
            user = mdb.get_or_create_user(phone_number)
            mdb.update_last_login(user["user_id"])
            guest_project = _s("active_project")
            if guest_project and not guest_project.get("user_id"):
                _set("pending_guest_project", guest_project)
            _set("auth_user", user)
            _set("auth_provider", "phone")
            _set("auth_error", "")
            _set("auth_phase", "dashboard")
            st.rerun()
        else:
            st.error(result.get("reason", "OTP verification failed."))

    if _s("auth_error"):
        st.error(_s("auth_error"))


@st.dialog("Log in")
def _show_login_dialog():
    if _s("auth_phase") == "otp":
        screen_otp()
    else:
        screen_login()


def screen_dashboard():
    """Project dashboard screen."""
    user = _s("auth_user")
    if not user:
        _set("auth_phase", "landing")
        st.rerun()
        return

    display_name = (
        user.get("display_name")
        or user.get("email")
        or user.get("phone_number")
        or "there"
    )
    st.markdown("## Welcome back")
    st.write(display_name)
    st.markdown("Your saved projects:")

    pending_guest = _s("pending_guest_project")
    if pending_guest:
        st.info("You have an unsaved guest project from before login.")
        if st.button("Save guest project", key="btn_save_guest_project"):
            try:
                saved_project = mdb.create_project(
                    user_id=user["user_id"],
                    project_name=pending_guest.get("project_name", "Guest Project"),
                    site_data=pending_guest.get("site_data") or {},
                    project_type=pending_guest.get("project_type", "business"),
                    template_id=pending_guest.get("template_id"),
                    deployment=pending_guest.get("deployment"),
                )
                mdb.update_project(
                    saved_project["project_id"],
                    user["user_id"],
                    {
                        "chat_history": pending_guest.get("chat_history", []),
                        "conversation": pending_guest.get("conversation", []),
                        "resume_uploaded": bool(pending_guest.get("resume_uploaded")),
                    },
                )
                saved_project.update({
                    "chat_history": pending_guest.get("chat_history", []),
                    "conversation": pending_guest.get("conversation", []),
                    "resume_uploaded": bool(pending_guest.get("resume_uploaded")),
                })
            except Exception as exc:
                st.error(f"Could not save the guest project: {exc}")
            else:
                _set("pending_guest_project", None)
                _start_chat_for_project(saved_project)
                st.rerun()

    projects = mdb.get_projects_by_user(user["user_id"])

    if projects:
        for proj in projects:
            with st.container(border=True):
                col1, col2, col3 = st.columns([4, 2, 1])
                with col1:
                    ptype = proj.get("project_type", "business")
                    ptype_badge = "Portfolio" if ptype == "student_portfolio" else "Business"
                    st.markdown(f"### {proj['project_name']} ({ptype_badge})")
                    created = proj.get("created_at", "")
                    updated = proj.get("updated_at", "")
                    status_badge = "Published" if proj.get("deployment", {}).get("is_published") else "Draft"
                    tmpl_id = proj.get("template_id")
                    tmpl_badge = f"  |  Template #{tmpl_id}" if tmpl_id else ""
                    st.caption(
                        f"{status_badge}  |  Created: {_fmt_date(created)}  |  Updated: {_fmt_date(updated)}  |  v{proj.get('version', 1)}{tmpl_badge}"
                    )
                    live_url = proj.get("deployment", {}).get("live_url", "")
                    if (
                        live_url
                        and not live_url.startswith("Local")
                        and _has_paid_portfolio_access(proj)
                    ):
                        st.markdown(f"[{live_url}]({live_url})")

                with col2:
                    if st.button("Edit / Open", key=f"open_{proj['project_id']}", width="stretch"):
                        _start_chat_for_project(proj)
                        st.rerun()

                with col3:
                    if st.button("Delete", key=f"del_{proj['project_id']}", help="Delete this project"):
                        mdb.delete_project(proj["project_id"], user["user_id"])
                        st.rerun()
    else:
        st.info("You don't have any projects yet. Create one below!")

    st.divider()
    st.markdown("### Create a new project")
    st.caption(
        "Your first saved project is free to publish. Publishing links for later "
        "projects require a one-time ₹9 payment after deployment."
    )

    new_name = st.text_input("Project name", key="new_project_name", placeholder="e.g. My Bakery Website")

    _, col_port, _ = st.columns([1, 2, 1])
    with col_port:
        if st.button("Student portfolio", key="btn_new_portfolio", width="stretch"):
            name = new_name.strip() or "My Portfolio"
            new_proj = mdb.create_project(
                user_id=user["user_id"],
                project_name=name,
                project_type="student_portfolio",
            )
            if mdb.is_first_project(user["user_id"], new_proj["project_id"]):
                st.session_state["first_free_portfolio_notice_until"] = time.time() + 15
                st.session_state["first_free_portfolio_notice_pending"] = True
            _start_chat_for_project(new_proj)
            st.rerun()


def _fmt_date(dt) -> str:
    if not dt:
        return "-"
    try:
        return dt.strftime("%d %b %Y, %H:%M")
    except Exception:
        return str(dt)[:16]


def _latest_assistant_message() -> str:
    for role, text in reversed(st.session_state.chat_history):
        if role == "assistant":
            return text
    return ""


def _render_first_free_portfolio_notice() -> None:
    expires_at = _s("first_free_portfolio_notice_until")
    if not expires_at:
        return

    remaining = expires_at - time.time()
    if remaining <= 0:
        st.session_state.pop("first_free_portfolio_notice_until", None)
        st.session_state.pop("first_free_portfolio_notice_pending", None)
        return

    if _s("first_free_portfolio_notice_pending"):
        st.balloons()
        st.session_state["first_free_portfolio_notice_pending"] = False

    st.markdown(
        f"""
        <style>
        @keyframes free-project-notice-fade {{
            0%, 82% {{ opacity: 1; transform: translateY(0); }}
            100% {{ opacity: 0; transform: translateY(-8px); }}
        }}
        .st-key-first_free_portfolio_notice {{
            animation: free-project-notice-fade {remaining:.2f}s ease-out forwards;
            background: #d32f2f;
            color: #ffeb3b;
            border: 1px solid #f3c969;
            border-radius: 0.6rem;
            padding: 0.25rem 0.75rem;
        }}
        .st-key-first_free_portfolio_notice [data-testid="stMarkdownContainer"] p {{
            color: #ffeb3b;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
    with st.container(key="first_free_portfolio_notice"):
        message_column, close_column = st.columns([12, 1], vertical_alignment="center")
        with message_column:
            st.markdown("🎉 **Congratulations on your readiness for your first free project!**")
        with close_column:
            if st.button("×", key="dismiss_first_free_portfolio_notice", help="Dismiss"):
                st.session_state.pop("first_free_portfolio_notice_until", None)
                st.session_state.pop("first_free_portfolio_notice_pending", None)
                st.rerun()


def _https_netlify_url(url: str) -> str:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return ""
    if parsed.scheme == "https" and parsed.netloc:
        return url
    if (
        parsed.scheme == "http"
        and parsed.hostname
        and parsed.hostname.lower().endswith(".netlify.app")
    ):
        return urlunsplit(parsed._replace(scheme="https"))
    return ""


def _render_voice_call() -> None:
    """Render the voice-only workspace and process one new recording per rerun."""
    st.markdown(
        """
        <style>
        .voice-stage { text-align: center; padding: 4rem 1rem 2rem; }
        .voice-orb { width: 190px; height: 190px; margin: 0 auto 2rem;
            border-radius: 50%; background: radial-gradient(circle at 35% 30%, #f8fbff, #6aa9d8 38%, #245174 72%, #102f47);
            box-shadow: 0 0 0 18px rgba(106, 169, 216, .12), 0 0 70px rgba(106, 169, 216, .65);
            animation: voice-pulse 2.4s ease-in-out infinite; }
        @keyframes voice-pulse { 0%, 100% { transform: scale(.96); } 50% { transform: scale(1); } }
        </style>
        <div class="voice-stage"><div class="voice-orb"></div></div>
        """,
        unsafe_allow_html=True,
    )

    recording = st.audio_input("Speak", key="voice_recorder", label_visibility="collapsed")
    if not recording:
        return

    recording_bytes = recording.getvalue()
    recording_id = f"{recording.name}:{len(recording_bytes)}:{hash(recording_bytes)}"
    if recording_id == st.session_state.get("voice_last_recording_id"):
        if st.session_state.get("voice_last_audio"):
            st.audio(st.session_state.voice_last_audio, format="audio/mpeg", autoplay=True)
        return

    st.session_state.voice_last_recording_id = recording_id
    try:
        spoken_text = voice.transcribe_audio(recording)
        if not spoken_text.strip():
            return
        handle_user_input(spoken_text)
        if not st.session_state.get("voice_call_mode"):
            st.rerun()
            return
        reply = _latest_assistant_message()
        if reply:
            st.session_state.voice_last_audio = voice.synthesize_speech(reply)
            st.audio(st.session_state.voice_last_audio, format="audio/mpeg", autoplay=True)
    except Exception as exc:
        st.session_state.voice_error = f"Voice unavailable: {exc}"
        st.session_state.voice_call_mode = False


def _render_chat_sidebar(proj: dict) -> None:
    sidebar = st.sidebar
    sidebar.header("Project")
    sidebar.write(f"**{proj['project_name']}**")

    ptype = _s("project_type", proj.get("project_type", "business"))
    ptype_label = "Portfolio" if ptype == "student_portfolio" else "Business"
    sidebar.caption(
        f"{ptype_label}  |  v{proj.get('version', 1)}  |  "
        + ("Published" if proj.get("deployment", {}).get("is_published") else "Draft")
    )

    tid = _s("selected_template_id")
    if tid:
        t = get_template(tid)
        sidebar.caption(f"Template: #{tid} {t['name'] if t else ''}")

    if not _is_authenticated():
        sidebar.info("Guest mode: log in to save this project.")

    has_paid_site_access = _has_paid_portfolio_access(proj)
    live_url = proj.get("deployment", {}).get("live_url", "")
    if live_url and not live_url.startswith("Local") and has_paid_site_access:
        sidebar.markdown(f"[View live site]({live_url})")

    if _s("publish_url"):
        if has_paid_site_access:
            sidebar.success("Site deployed!")
            sidebar.write(_s("publish_url"))
        else:
            sidebar.info("Site is verified. Complete payment in chat to reveal its live link.")

    if _s("last_error"):
        sidebar.error(_s("last_error"))
    if _s("voice_error"):
        sidebar.error(_s("voice_error"))

    sidebar.divider()
    voice_label = "End voice call" if _s("voice_call_mode") else "Voice call"
    if sidebar.button(voice_label, key="btn_voice_call", width="stretch"):
        st.session_state.voice_call_mode = not st.session_state.get("voice_call_mode", False)
        st.session_state.voice_error = ""
        st.session_state.voice_last_audio = None
        st.session_state.voice_last_recording_id = ""
        st.rerun()

    if _is_authenticated() and sidebar.button("Dashboard", key="btn_dash", width="stretch"):
        _reset_chat()
        _set("auth_phase", "dashboard")
        st.rerun()

    if sidebar.button("Restart chat", key="btn_restart", width="stretch"):
        _reset_chat()
        _start_chat_for_project(proj, restore_history=False)
        st.rerun()

    if sidebar.button("Publish now", key="btn_publish_sidebar", width="stretch"):
        handle_user_input("publish")
        st.rerun()

    sidebar.divider()
    if _is_authenticated() and sidebar.button("Logout", key="btn_logout", width="stretch"):
        _logout()


def _get_pending_portfolio_payment(project: dict) -> dict | None:
    if not _is_saved_project(project):
        return None
    if (
        mdb.is_first_project(project["user_id"], project["project_id"])
        and not mdb.get_paid_publish_payment(project["user_id"], project["project_id"])
    ):
        return None

    payment = mdb.get_project_publish_payment(
        project["user_id"], project["project_id"]
    )
    if not payment or payment.get("status") != "pending":
        return None

    expires_at = payment.get("expires_at")
    if expires_at and expires_at <= datetime.datetime.utcnow():
        return None
    return payment


def _portfolio_live_url(project: dict) -> str:
    deployment = project.get("deployment") or {}
    live_url = _https_netlify_url(str(deployment.get("live_url") or ""))
    active_project = _s("active_project") or {}
    session_url = _https_netlify_url(str(_s("publish_url", "") or ""))
    if (
        not live_url
        and deployment.get("is_published")
        and deployment.get("netlify_site_id")
        and project.get("project_id")
        and active_project.get("project_id") == project.get("project_id")
        and session_url
    ):
        live_url = session_url
    return live_url


def _completed_portfolio_payment_message(project: dict) -> str:
    live_url = _portfolio_live_url(project)
    if live_url:
        return (
            "This publishing payment is complete. Here is your site: "
            f"[View your site]({live_url})"
        )
    return "This publishing payment is complete, but its verified live link is unavailable."


def _first_project_free_message(project: dict) -> str:
    live_url = _portfolio_live_url(project)
    if live_url:
        return (
            "Your first project is free to publish. Here is your site: "
            f"[View your site]({live_url})"
        )
    return "Your first project is free to publish; no payment is required."


def _append_paid_portfolio_link(project: dict, payment: dict, user_id: str) -> None:
    if not _is_saved_project(project):
        raise ValueError("This payment does not belong to a saved project.")

    deployment = project.get("deployment") or {}
    live_url = _portfolio_live_url(project)
    if (
        not deployment.get("is_published")
        or not live_url
    ):
        raise ValueError("The verified project deployment is unavailable.")

    mdb.complete_publish_payment(payment["reference_id"], user_id)
    message = (
        f"Thanks for your purchase! Here is your site: "
        f"[View your site]({live_url})"
    )
    existing_messages = _s("chat_history", [])
    if ("assistant", message) not in [
        tuple(item[:2]) for item in existing_messages
        if isinstance(item, (list, tuple)) and len(item) >= 2
    ]:
        st.session_state.chat_history.append(("assistant", message))
        st.session_state.conversation.append({"role": "assistant", "content": message})
    _set("portfolio_payment_url", "")
    _set("portfolio_payment_terms_agreed", False)
    _set("show_portfolio_payment_dialog", False)
    _persist_active_project()
    st.success("Payment confirmed. Your portfolio link is now in the project chat.")


@st.dialog("Agree to continue to payment")
def _show_portfolio_payment_dialog() -> None:
    payment_url = _s("portfolio_payment_url", "")
    if not payment_url:
        st.error("The payment link is unavailable. Return to the project chat and try again.")
        return

    st.markdown(
        "Your site has already been created and verified. Review the policies "
        "before continuing to Razorpay."
    )
    st.page_link(
        "pages/1_Terms_and_Conditions.py",
        label="Read Terms and Conditions",
    )
    st.page_link(
        "pages/3_Refund_and_Cancellation_Policy.py",
        label="Read Refund and Cancellation Policy",
    )
    agreed = st.checkbox(
        "I have read and agree to the Terms and Conditions and Refund and Cancellation Policy.",
        key="portfolio_payment_terms_agreed",
    )
    st.link_button(
        "Agree and continue to payment",
        payment_url,
        type="primary",
        disabled=not agreed,
    )
    if st.button("Cancel", key="cancel_portfolio_payment"):
        _set("portfolio_payment_url", "")
        _set("portfolio_payment_terms_agreed", False)
        _set("show_portfolio_payment_dialog", False)
        st.rerun()


def screen_chat():
    """Main website-building chat screen."""
    proj = _s("active_project")

    if not proj:
        _ensure_guest_project()
        proj = _s("active_project")
    if not proj:
        _set("auth_phase", "login")
        st.rerun()
        return

    _init_project_state()

    _render_auth_controls()
    _render_chat_sidebar(proj)
    _render_first_free_portfolio_notice()

    if _s("voice_call_mode"):
        _render_voice_call()
        return

    # Main area
    ptype = _s("project_type", "business")
    ptype_label = "Portfolio" if ptype == "student_portfolio" else "Business"
    st.markdown(f"## {proj['project_name']} ({ptype_label})")

    if _s("status"):
        st.info(_s("status"))

    st.divider()
    pending_payment = _get_pending_portfolio_payment(proj)
    # Resume uploads are available only to signed-in users.
    if _is_authenticated() and not _s("resume_processed"):
        with st.expander("Upload files", expanded=not _s("resume_processed")):
            st.markdown("**Resume (PDF)** - for student portfolio")
            resume_file = st.file_uploader(
                "Upload PDF resume",
                type=["pdf"],
                key="resume_uploader",
                label_visibility="collapsed",
                help="Upload your PDF resume to auto-fill your portfolio details.",
            )
            if resume_file:
                if _s("resume_processed"):
                    st.success("Resume already processed.")
                elif st.button("Process Resume", key="btn_process_resume"):
                    _handle_resume_upload(resume_file)
                    st.rerun()
    elif _s("resume_processed"):
        st.info("A resume has already been uploaded for this project.")

    with st.form(key="chat_form", clear_on_submit=True):
        user_input = st.text_input("Your message", value="", key="user_input_field")
        submit = st.form_submit_button("Send")
        if submit and user_input:
            handle_user_input(user_input)
            st.rerun()

    with st.container(height=420, border=True):
        for index in reversed(range(len(st.session_state.chat_history))):
            role, text = st.session_state.chat_history[index]
            has_payment_prompt = (
                role == "assistant"
                and (
                    "one-time ₹9 resume-upload portfolio feature purchase" in text
                    or "one-time ₹9 publishing payment" in text
                    or "[Complete payment](" in text
                )
            )
            display_text = re.sub(
                r"\[Complete payment\]\([^)]+\)", "Complete payment", text
            )
            if has_payment_prompt and not pending_payment:
                is_free_project = (
                    _is_saved_project(proj)
                    and mdb.is_first_project(proj["user_id"], proj["project_id"])
                )
                if (
                    is_free_project
                    and not mdb.get_paid_publish_payment(
                        proj["user_id"], proj["project_id"]
                    )
                ):
                    display_text = _first_project_free_message(proj)
                elif _has_paid_portfolio_access(proj):
                    display_text = _completed_portfolio_payment_message(proj)
                else:
                    display_text = (
                        "This project's existing payment link is no longer available. "
                        "Please contact support; a replacement link will not be created."
                    )
            format_message(role, display_text, key=f"chat_message_{index}")
            if has_payment_prompt and pending_payment:
                if st.button(
                    "Complete payment of ₹9 to reveal your site",
                    key=f"complete_portfolio_payment_{proj['project_id']}_{index}",
                ):
                    _set("portfolio_payment_url", pending_payment["short_url"])
                    _set("portfolio_payment_terms_agreed", False)
                    _set("show_portfolio_payment_dialog", True)
                    st.rerun()
                if st.button(
                    "I've paid — verify and show my site",
                    key=f"verify_portfolio_payment_{proj['project_id']}_{index}",
                ):
                    user_id = _s("auth_user")["user_id"]
                    try:
                        with st.spinner("Checking your payment with Razorpay..."):
                            payment = payments.verify_existing_publish_payment(
                                user_id, proj["project_id"]
                            )
                        if payment.get("status") not in {"paid", "completed"}:
                            st.info(
                                "Razorpay hasn't confirmed this payment yet. Wait a moment "
                                "and check again; don't pay a second time."
                            )
                        else:
                            _append_paid_portfolio_link(proj, payment, user_id)
                            st.rerun()
                    except Exception as exc:
                        st.error(f"Could not verify the payment: {exc}")

    # Template cards (shown when pending)
    if _s("template_selection_pending"):
        st.divider()
        _render_template_cards(_s("project_type", "business"))

    if _s("show_portfolio_payment_dialog"):
        _show_portfolio_payment_dialog()


def _handle_razorpay_callback() -> None:
    """Validate a Razorpay redirect and reveal the paid portfolio link."""
    callback_keys = (
        "razorpay_payment_id",
        "razorpay_payment_link_id",
        "razorpay_payment_link_reference_id",
        "razorpay_payment_link_status",
        "razorpay_signature",
    )
    if not any(key in st.query_params for key in callback_keys):
        return

    if not _is_authenticated():
        st.warning("Log in to the account that started this payment to continue publishing.")
        return

    callback = {key: st.query_params.get(key, "") for key in callback_keys}
    try:
        payment = payments.verify_publish_callback(
            callback, _s("auth_user")["user_id"]
        )
    except Exception as exc:
        st.query_params.clear()
        st.error(f"Could not verify the Razorpay payment: {exc}")
        return

    st.query_params.clear()
    user_id = _s("auth_user")["user_id"]
    project = mdb.get_project(payment["project_id"], user_id)
    if not project:
        st.error("Payment was verified, but its project could not be found.")
        return
    if not (project.get("deployment") or {}).get("is_published"):
        st.error("Payment was verified, but this project has no verified deployment.")
        return
    _start_chat_for_project(project)
    try:
        _append_paid_portfolio_link(project, payment, user_id)
    except Exception as exc:
        st.error(f"Payment was verified, but the portfolio link could not be shown: {exc}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    _init_auth_state()
    _sync_google_auth()

    _handle_razorpay_callback()
    phase = _s("auth_phase", "landing")

    if phase == "dashboard":
        screen_dashboard()

    elif phase == "chat":
        screen_chat()

    elif phase == "landing":
        screen_landing()

    elif phase in {"login", "otp"}:
        return_phase = _s("login_return_phase", "landing")
        if return_phase == "chat":
            screen_chat()
        else:
            screen_landing()

    else:
        _set("auth_phase", "landing")
        st.rerun()


if __name__ == "__main__":
    main()
