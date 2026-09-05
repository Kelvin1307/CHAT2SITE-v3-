"""
streamlit_app.py  –  Chat2Site  (v3 with Phone Login + Project Dashboard)

User journey:
  1. Login screen → phone number → Send OTP
  2. OTP verification screen → enter code
  3. Project dashboard → see saved projects / create new
  4. Project chat → build / edit website data
  5. Publish → deploy (new site) or update in-place (existing site)
  6. Logout
"""

import os
import uuid
from dotenv import load_dotenv
import streamlit as st

import chat2site_core as core
from combiner import combine_json
from renderer3 import render_page
from deployer import deploy_site, deploy_to_existing_site
import mdb
import auth
import voice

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
        "auth_phase": "chat",           # login | otp | dashboard | chat
        "auth_phone": "",
        "auth_session_token": "",
        "auth_user": None,              # full user doc from mdb
        "auth_otp_delivery": "",
        "auth_error": "",
        "pending_guest_project": None,
    }.items():
        if key not in st.session_state:
            st.session_state[key] = default


def _init_project_state():
    """Initialise project / chat session keys."""
    for key, default in {
        "active_project": None,         # full project doc from mdb
        "conversation": [],
        "chat_history": [],
        "style_asked": False,
        "status": "",
        "publish_url": "",
        "last_error": "",
        "publish_confirmation_pending": False,
        "voice_call_mode": False,
        "voice_last_audio": None,
        "voice_last_recording_id": "",
        "voice_error": "",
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
        "last_error", "publish_confirmation_pending", "voice_last_audio",
        "voice_last_recording_id", "voice_error",
    ]:
        if key in st.session_state:
            del st.session_state[key]


def _is_authenticated() -> bool:
    return bool(_s("auth_user"))


def _is_saved_project(project: dict | None) -> bool:
    return bool(project and project.get("user_id") and _is_authenticated())


def _create_guest_project() -> dict:
    return {
        "project_id": f"guest-{uuid.uuid4()}",
        "user_id": None,
        "project_name": "Guest Project",
        "status": "draft",
        "site_data": {},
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
    """Render account actions without blocking guest access to the builder."""
    if _is_authenticated():
        left, right = st.columns([5, 1])
        with right:
            if st.button("Log out", key="btn_logout_top", use_container_width=True):
                for key in list(st.session_state.keys()):
                    del st.session_state[key]
                st.rerun()
        return

    _, right = st.columns([5, 1])
    with right:
        with st.popover("Log in", use_container_width=True):
            if _s("auth_phase") != "otp":
                screen_login()


def _start_chat_for_project(project: dict):
    """Open a project and set up chat state."""
    _reset_chat()
    _set("active_project", project)
    _set("auth_phase", "chat")

    _init_project_state()

    # Seed conversation with greeting
    if not st.session_state.conversation:
        greeting = core.SYSTEM_START
        st.session_state.conversation.append({"role": "assistant", "content": greeting})
        st.session_state.chat_history.append(("assistant", greeting))

        # If editing an existing project, inject context
        site_data = project.get("site_data") or {}
        if site_data:
            existing_info = (
                f"📂 You are editing *{project['project_name']}*. "
                f"The current details are:\n{_format_site_data(site_data)}\n\n"
                "You can update any of these details or say 'publish' / 'update site' to redeploy."
            )
            st.session_state.chat_history.append(("assistant", existing_info))
            st.session_state.conversation.append({"role": "assistant", "content": existing_info})


def _format_site_data(sd: dict) -> str:
    lines = []
    for k, v in sd.items():
        if v:
            lines.append(f"• **{k.replace('_', ' ').title()}**: {v}")
    return "\n".join(lines) if lines else "_(no details yet)_"


# ---------------------------------------------------------------------------
# Chat helpers (ported from original app, now project-aware)
# ---------------------------------------------------------------------------

def format_message(role: str, content: str) -> None:
    if role == "assistant":
        st.markdown(f"**Chat2Site:** {content}")
    else:
        st.markdown(f"**You:** {content}")


def get_user_transcript() -> list[str]:
    return [msg[1] for msg in st.session_state.chat_history if msg[0] == "user"]


def run_bot_reply() -> str:
    try:
        transcript = get_user_transcript()
        website_data = core.extract_website_json(transcript)
        # Persist extracted data to project
        proj = _s("active_project")
        if _is_saved_project(proj):
            # Merge newly extracted partial data with existing stored site_data
            existing = proj.get("site_data") or {}
            merged_site_data = {**existing, **(website_data or {})}
            mdb.update_project(proj["project_id"], proj["user_id"], {"site_data": merged_site_data})
            st.session_state.active_project["site_data"] = merged_site_data
        elif proj:
            proj["site_data"] = {**(proj.get("site_data") or {}), **(website_data or {})}
    except Exception as exc:
        st.session_state.last_error = f"Extraction error: {exc}"
        website_data = {}

    extra_system = []
    if core.is_website_data_complete(website_data):
        extra_system.append({
            "role": "system",
            "content": (
                "✅ All required website details have been collected. "
                "Do NOT ask any more questions about the business. "
                "Warmly confirm everything is ready and ask the user to say 'publish' or 'update site' to launch/update their site."
            ),
        })
    else:
        style_filled = bool(website_data.get("color_theme")) or bool(website_data.get("design_style"))
        core_mostly_done = bool(website_data.get("business_name")) and bool(website_data.get("services"))

        if core_mostly_done and not style_filled and not st.session_state.style_asked:
            st.session_state.style_asked = True
            extra_system.append({
                "role": "system",
                "content": (
                    "Core business info is mostly collected. "
                    "If you haven't yet, gently ask once about preferred colour palette or design style. "
                    "If the user says they don't know or don't mind, accept that and move on — do NOT ask again."
                ),
            })

    messages = [
        {"role": "system", "content": core.CONVO_PROMPT},
        *extra_system,
        *st.session_state.conversation[-18:],
    ]
    response = st.session_state.llm.invoke(messages)
    return response.content


def run_publish() -> None:
    """Build the site and deploy (new site or in-place update)."""
    proj = _s("active_project")
    user = _s("auth_user")

    try:
        st.session_state.status = "⚙️ Step 1/4: Extracting business details…"
        transcript = get_user_transcript()
        website_json = core.extract_website_json(transcript)

        # If editing an existing project, merge new data over stored data
        if proj and proj.get("site_data"):
            merged = {**proj["site_data"], **website_json}
            website_json = merged

        st.session_state.status = "🪄 Step 2/4: Generating detailed site content…"
        website_json = combine_json(website_json)

        # Persist extracted + enriched data
        if _is_saved_project(proj):
            mdb.update_project(proj["project_id"], proj["user_id"], {"site_data": website_json})
            # refresh local copy
            proj = mdb.get_project(proj["project_id"], proj["user_id"])
            st.session_state.active_project = proj

        st.session_state.status = "🎨 Step 3/4: Rendering template…"
        output_dir = render_page(website_json, output_dir="site_output", strategy="smart")

        st.session_state.status = "🚀 Step 4/4: Deploying…"

        # Decide: new site or in-place update?
        existing_netlify_id = (proj or {}).get("deployment", {}).get("netlify_site_id", "")

        if existing_netlify_id:
            live_url = deploy_to_existing_site(existing_netlify_id, output_dir)
            action_word = "updated"
            # Refresh deployment record
            if _is_saved_project(proj):
                mdb.set_project_deployment(
                    proj["project_id"], proj["user_id"], live_url, existing_netlify_id
                )
        else:
            live_url, netlify_site_id = deploy_site(
                output_dir, business_name=website_json.get("business_name")
            )
            action_word = "published"
            if _is_saved_project(proj):
                mdb.set_project_deployment(
                    proj["project_id"], proj["user_id"], live_url, netlify_site_id
                )

        st.session_state.publish_url = live_url

        if live_url.startswith("Local preview"):
            message = f"🛠️ Your site was generated locally.\n{live_url}"
        else:
            message = f"🎉 Your website has been {action_word}!\n{live_url}"

        st.session_state.chat_history.append(("assistant", message))

    except Exception as exc:
        st.session_state.last_error = str(exc)
        message = f"❌ Sorry, something went wrong:\n{exc}"
        st.session_state.chat_history.append(("assistant", message))
    finally:
        st.session_state.status = ""


def handle_user_input(user_text: str) -> None:
    user_text = user_text.strip()
    if not user_text:
        return

    if st.session_state.get("publish_confirmation_pending"):
        positive = {"yes", "yeah", "yep", "confirm", "confirmed", "go ahead", "do it", "publish it"}
        negative = {"no", "nope", "cancel", "stop", "not now"}
        normalized = user_text.lower().strip(".!?")
        st.session_state.chat_history.append(("user", user_text))
        st.session_state.conversation.append({"role": "user", "content": user_text})
        if normalized in positive:
            st.session_state.publish_confirmation_pending = False
            st.session_state.voice_call_mode = False
            st.session_state.chat_history.append(("assistant", "🚀 Working on your site now…"))
            run_publish()
            return
        if normalized in negative:
            st.session_state.publish_confirmation_pending = False
            response = "Okay, I won't publish yet. We can keep working."
            st.session_state.chat_history.append(("assistant", response))
            st.session_state.conversation.append({"role": "assistant", "content": response})
            return

    st.session_state.chat_history.append(("user", user_text))
    st.session_state.conversation.append({"role": "user", "content": user_text})

    if any(trigger in user_text.lower() for trigger in PUBLISH_TRIGGERS):
        response = "Are you sure you want to publish?"
        st.session_state.publish_confirmation_pending = True
        st.session_state.chat_history.append(("assistant", response))
        st.session_state.conversation.append({"role": "assistant", "content": response})
        return

    try:
        bot_text = run_bot_reply()
    except Exception as exc:
        bot_text = f"❌ Chat2Site error: {exc}"
        st.session_state.last_error = str(exc)

    st.session_state.chat_history.append(("assistant", bot_text))
    st.session_state.conversation.append({"role": "assistant", "content": bot_text})


# ---------------------------------------------------------------------------
# UI Screens
# ---------------------------------------------------------------------------

def screen_login():
    """Phone number input screen."""
    st.markdown("## 📱 Login with your phone number")
    st.markdown("Enter your phone number to receive a one-time password (OTP).")

    phone = st.text_input(
        "Phone number (with country code, e.g. +2348012345678)",
        key="login_phone_input",
        value=_s("auth_phone", ""),
    )

    col1, col2 = st.columns([1, 3])
    with col1:
        send_clicked = st.button("Send OTP", key="btn_send_otp", use_container_width=True)

    if send_clicked:
        phone = phone.strip()
        if not phone or not phone.startswith("+"):
            st.error("Please enter a valid phone number starting with + and country code.")
            return

        with st.spinner("Sending OTP…"):
            result = auth.send_otp(phone)

        if result["ok"]:
            _set("auth_phone", phone)
            _set("auth_session_token", result["session_token"])
            _set("auth_otp_delivery", result.get("delivery", ""))
            _set("auth_error", "")
            _set("auth_phase", "otp")
            st.rerun()
        else:
            st.error(result.get("reason", "Failed to send OTP. Please try again."))

    if _s("auth_error"):
        st.error(_s("auth_error"))


def screen_otp():
    """OTP verification screen."""
    phone = _s("auth_phone", "")
    delivery = _s("auth_otp_delivery", "")

    st.markdown(f"## 🔐 Enter the OTP sent to `{phone}`")

    if delivery == "sms":
        st.info("✅ OTP sent via SMS. Please check your phone messages.")
    elif delivery == "console":
        st.warning(
            "⚠️ Twilio SMS is not configured. "
            "The OTP was printed to the **server console** for testing."
        )
    else:
        st.info("OTP sent. Please check your messages.")

    otp_input = st.text_input("Enter your 6-digit OTP", key="otp_code_input", max_chars=6)

    col1, col2, col3 = st.columns([1, 1, 3])
    with col1:
        verify_clicked = st.button("Verify", key="btn_verify_otp", use_container_width=True)
    with col2:
        back_clicked = st.button("← Back", key="btn_otp_back", use_container_width=True)

    if back_clicked:
        _set("auth_phase", "login")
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
            _set("auth_error", "")
            _set("auth_phase", "dashboard")
            st.rerun()
        else:
            st.error(result.get("reason", "OTP verification failed."))

    if _s("auth_error"):
        st.error(_s("auth_error"))


def screen_dashboard():
    """Project dashboard screen."""
    user = _s("auth_user")
    if not user:
        _set("auth_phase", "chat")
        st.rerun()
        return

    st.markdown(f"## 🏠 Welcome back, `{user['phone_number']}`")
    st.markdown("Your saved projects:")

    pending_guest = _s("pending_guest_project")
    if pending_guest:
        st.info("You have an unsaved guest project from before login.")
        if st.button("Save guest project", key="btn_save_guest_project"):
            saved_project = mdb.create_project(
                user_id=user["user_id"],
                project_name=pending_guest.get("project_name", "Guest Project"),
                site_data=pending_guest.get("site_data") or {},
            )
            _set("pending_guest_project", None)
            _start_chat_for_project(saved_project)
            st.rerun()

    projects = mdb.get_projects_by_user(user["user_id"])

    if projects:
        for proj in projects:
            with st.container(border=True):
                col1, col2, col3 = st.columns([4, 2, 1])
                with col1:
                    st.markdown(f"### 📁 {proj['project_name']}")
                    created = proj.get("created_at", "")
                    updated = proj.get("updated_at", "")
                    status_badge = "🟢 Published" if proj.get("deployment", {}).get("is_published") else "🔵 Draft"
                    st.caption(
                        f"{status_badge}  •  Created: {_fmt_date(created)}  •  Updated: {_fmt_date(updated)}  •  v{proj.get('version', 1)}"
                    )
                    live_url = proj.get("deployment", {}).get("live_url", "")
                    if live_url and not live_url.startswith("Local"):
                        st.markdown(f"🔗 [{live_url}]({live_url})")

                with col2:
                    if st.button("✏️ Edit / Open", key=f"open_{proj['project_id']}", use_container_width=True):
                        _start_chat_for_project(proj)
                        st.rerun()

                with col3:
                    if st.button("🗑️", key=f"del_{proj['project_id']}", help="Delete this project"):
                        mdb.delete_project(proj["project_id"], user["user_id"])
                        st.rerun()
    else:
        st.info("You don't have any projects yet. Create one below! 👇")

    st.divider()
    st.markdown("### ➕ Create a new project")

    new_name = st.text_input("Project name", key="new_project_name", placeholder="e.g. My Bakery Website")
    if st.button("🚀 Start building", key="btn_new_project", use_container_width=False):
        name = new_name.strip() or "Untitled Project"
        new_proj = mdb.create_project(user_id=user["user_id"], project_name=name)
        _start_chat_for_project(new_proj)
        st.rerun()


def _fmt_date(dt) -> str:
    if not dt:
        return "–"
    try:
        return dt.strftime("%d %b %Y, %H:%M")
    except Exception:
        return str(dt)[:16]


def _latest_assistant_message() -> str:
    for role, text in reversed(st.session_state.chat_history):
        if role == "assistant":
            return text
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
    sidebar.caption(
        f"v{proj.get('version', 1)}  •  "
        + ("🟢 Published" if proj.get("deployment", {}).get("is_published") else "🔵 Draft")
    )

    if not _is_authenticated():
        sidebar.info("Guest mode: log in to save this project.")

    live_url = proj.get("deployment", {}).get("live_url", "")
    if live_url and not live_url.startswith("Local"):
        sidebar.markdown(f"🔗 [View live site]({live_url})")

    if _s("publish_url"):
        sidebar.success("Site deployed!")
        sidebar.write(_s("publish_url"))

    if _s("last_error"):
        sidebar.error(_s("last_error"))
    if _s("voice_error"):
        sidebar.error(_s("voice_error"))

    sidebar.divider()
    voice_label = "◉ End voice call" if _s("voice_call_mode") else "◉ Voice call"
    if sidebar.button(voice_label, key="btn_voice_call", use_container_width=True):
        st.session_state.voice_call_mode = not st.session_state.get("voice_call_mode", False)
        st.session_state.voice_error = ""
        st.session_state.voice_last_audio = None
        st.session_state.voice_last_recording_id = ""
        st.rerun()

    if _is_authenticated() and sidebar.button("📋 Dashboard", key="btn_dash", use_container_width=True):
        _reset_chat()
        _set("auth_phase", "dashboard")
        st.rerun()

    if sidebar.button("🔄 Restart chat", key="btn_restart", use_container_width=True):
        _reset_chat()
        _start_chat_for_project(proj)
        st.rerun()

    if sidebar.button("🚀 Publish now", key="btn_publish_sidebar", use_container_width=True):
        handle_user_input("publish")
        st.rerun()

    sidebar.divider()
    if _is_authenticated() and sidebar.button("🚪 Logout", key="btn_logout", use_container_width=True):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()


def screen_chat():
    """Main website-building chat screen."""
    proj = _s("active_project")
    user = _s("auth_user")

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

    if _s("auth_phase") == "otp":
        with st.container(border=True):
            st.info("Your OTP was sent. Enter it below to finish logging in.")
            screen_otp()
        st.divider()

    if _s("voice_call_mode"):
        _render_voice_call()
        return

    # ── Main area ─────────────────────────────────────────────────────────────
    st.markdown(f"## ✏️ {proj['project_name']}")

    if _s("status"):
        st.info(_s("status"))

    with st.form(key="chat_form", clear_on_submit=True):
        user_input = st.text_input("Your message", value="", key="user_input_field")
        submit = st.form_submit_button("Send")
        if submit and user_input:
            handle_user_input(user_input)

    st.divider()
    for role, text in st.session_state.chat_history:
        format_message(role, text)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    st.set_page_config(
        page_title="Chat2Site",
        page_icon="🌐",
        layout="wide",
        initial_sidebar_state="auto",
    )

    _init_auth_state()

    _init_project_state()
    _ensure_guest_project()
    phase = _s("auth_phase", "chat")

    if phase == "dashboard":
        screen_dashboard()

    elif phase == "chat":
        screen_chat()

    elif phase in {"login", "otp"}:
        screen_chat()

    else:
        _set("auth_phase", "chat")
        st.rerun()


if __name__ == "__main__":
    main()
