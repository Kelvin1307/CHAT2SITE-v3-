"""
auth.py – Phone-number OTP authentication for Chat2Site.

Flow:
  1. call send_otp(phone_number)  → returns session_token
  2. call check_otp(session_token, user_entered_code)  → returns {"ok": True/False, ...}
  3. on success, call mdb.get_or_create_user(phone_number) to fetch/create the user record

OTP is delivered by SMS through Twilio when credentials are configured.
A console fallback is kept for local development/testing.
"""

import os
import random
import string
from dotenv import load_dotenv
import mdb

try:
    from twilio.rest import Client as TwilioClient
except ImportError:  # pragma: no cover
    TwilioClient = None

load_dotenv()


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _generate_otp(length: int = 6) -> str:
    """Generate a numeric OTP of the given length."""
    return "".join(random.choices(string.digits, k=length))


def _get_twilio_config() -> tuple[str, str, str] | None:
    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    from_number = os.getenv("TWILIO_FROM") or os.getenv("TWILIO_PHONE_NUMBER")

    if account_sid and auth_token and from_number:
        return account_sid, auth_token, from_number
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def send_otp(phone_number: str) -> dict:
    """
    Generate an OTP, store it in MongoDB, and deliver it to the user.

    Delivery priority:
      1. Twilio SMS (if credentials are configured)
      2. Console fallback (dev/testing only – prints to stdout)

    Returns:
      {
        "ok": True,
        "session_token": "<uuid>",
        "delivery": "sms" | "console",
      }
      or
      {
        "ok": False,
        "reason": "<error message>",
      }
    """
    otp_code = _generate_otp()
    session_token = mdb.create_otp_session(phone_number, otp_code)

    twilio_config = _get_twilio_config()
    if twilio_config and TwilioClient is not None:
        try:
            _send_sms_otp(phone_number, otp_code, twilio_config)
            return {"ok": True, "session_token": session_token, "delivery": "sms"}
        except Exception as exc:
            print(f"[auth] Twilio SMS delivery failed: {exc}")

    # Console fallback – useful during local development or if SMS credentials are not configured
    print(f"\n{'='*40}")
    print(f"[Chat2Site OTP] Phone: {phone_number}")
    print(f"[Chat2Site OTP] Code:  {otp_code}")
    print(f"{'='*40}\n")
    return {
        "ok": True,
        "session_token": session_token,
        "delivery": "console",
        "note": (
            "Twilio SMS is not configured. "
            "OTP printed to server console for testing."
        ),
    }


def check_otp(session_token: str, entered_code: str) -> dict:
    """
    Verify the OTP the user typed.

    Returns:
      {"ok": True, "phone_number": "..."} on success
      {"ok": False, "reason": "..."} on failure
    """
    return mdb.verify_otp(session_token, entered_code)


def _send_sms_otp(phone_number: str, otp_code: str, twilio_config: tuple[str, str, str]) -> None:
    """Send an OTP via Twilio SMS."""
    account_sid, auth_token, from_number = twilio_config
    client = TwilioClient(account_sid, auth_token)
    message = client.messages.create(
        body=(
            f"Your Chat2Site login code is {otp_code}. "
            "This code expires in 5 minutes."
        ),
        from_=from_number,
        to=phone_number,
    )
    if not message.sid:
        raise RuntimeError("Twilio SMS request did not return a message ID.")
