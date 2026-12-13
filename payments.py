"""Razorpay Payment Links for the portfolio resume-upload feature."""

import hashlib
import hmac
import os
import time
import uuid

import requests
import streamlit as st

import mdb

PUBLISH_AMOUNT_PAISE = 900
RAZORPAY_API_URL = "https://api.razorpay.com/v1"


def _setting(name: str) -> str:
    value = None
    try:
        value = st.secrets.get(name)
    except (AttributeError, KeyError, TypeError):
        pass
    return str(value or os.getenv(name) or "").strip()


def _credentials() -> tuple[str, str]:
    key_id = _setting("RAZORPAY_KEY_ID")
    key_secret = _setting("RAZORPAY_KEY_SECRET")
    if not key_id or not key_secret:
        raise RuntimeError(
            "Razorpay is not configured. Set RAZORPAY_KEY_ID and "
            "RAZORPAY_KEY_SECRET in Streamlit secrets or environment."
        )
    return key_id, key_secret


def create_publish_payment_link(user_id: str, project_id: str) -> dict:
    """Create and persist the one-time portfolio resume-feature Payment Link."""
    callback_url = _setting("RAZORPAY_CALLBACK_URL")
    if not callback_url.startswith("https://"):
        raise RuntimeError(
            "Set RAZORPAY_CALLBACK_URL to this app's public HTTPS URL."
        )

    key_id, key_secret = _credentials()
    reference_id = f"publish_{uuid.uuid4().hex}"
    payload = {
        "amount": PUBLISH_AMOUNT_PAISE,
        "currency": "INR",
        "accept_partial": False,
        "reference_id": reference_id,
        "description": "Chat2Site portfolio resume upload feature",
        "expire_by": int(time.time()) + 1800,
        "notify": {"sms": False, "email": False},
        "reminder_enable": False,
        "notes": {"project_id": project_id},
        "callback_url": callback_url,
        "callback_method": "get",
    }

    response = requests.post(
        f"{RAZORPAY_API_URL}/payment_links",
        auth=(key_id, key_secret),
        json=payload,
        timeout=20,
    )
    response.raise_for_status()
    result = response.json()
    link_id = result.get("id")
    short_url = result.get("short_url")
    if not link_id or not short_url:
        raise RuntimeError("Razorpay did not return a usable Payment Link.")

    mdb.create_publish_payment(
        reference_id=reference_id,
        user_id=user_id,
        project_id=project_id,
        payment_link_id=link_id,
        short_url=short_url,
        amount_paise=PUBLISH_AMOUNT_PAISE,
    )
    return {
        "reference_id": reference_id,
        "payment_link_id": link_id,
        "short_url": short_url,
        "status": "pending",
    }


def verify_publish_callback(callback: dict, user_id: str) -> dict:
    """Verify Razorpay's signed callback and confirm the payment server-side."""
    fields = {
        "payment_link_id": callback.get("razorpay_payment_link_id", ""),
        "payment_link_reference_id": callback.get(
            "razorpay_payment_link_reference_id", ""
        ),
        "payment_link_status": callback.get("razorpay_payment_link_status", ""),
        "razorpay_payment_id": callback.get("razorpay_payment_id", ""),
        "razorpay_signature": callback.get("razorpay_signature", ""),
    }
    if not all(fields.values()):
        raise ValueError("The Razorpay callback is missing required fields.")

    payment = mdb.get_publish_payment(fields["payment_link_reference_id"])
    if (
        payment is None
        or payment.get("user_id") != user_id
        or payment.get("payment_link_id") != fields["payment_link_id"]
        or payment.get("amount_paise") != PUBLISH_AMOUNT_PAISE
    ):
        raise ValueError("This payment does not match your account or project.")
    if fields["payment_link_status"] != "paid":
        raise ValueError("Razorpay has not marked this payment as paid.")

    _, key_secret = _credentials()
    signature_payload = "|".join(
        (
            fields["payment_link_id"],
            fields["payment_link_reference_id"],
            fields["payment_link_status"],
            fields["razorpay_payment_id"],
        )
    )
    expected_signature = hmac.new(
        key_secret.encode("utf-8"),
        signature_payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_signature, fields["razorpay_signature"]):
        raise ValueError("Razorpay payment signature verification failed.")

    if payment.get("status") != "pending":
        return payment

    response = requests.get(
        f"{RAZORPAY_API_URL}/payment_links/{fields['payment_link_id']}",
        auth=_credentials(),
        timeout=20,
    )
    response.raise_for_status()
    link = response.json()
    if (
        link.get("id") != fields["payment_link_id"]
        or link.get("reference_id") != fields["payment_link_reference_id"]
        or link.get("status") != "paid"
        or link.get("amount") != PUBLISH_AMOUNT_PAISE
        or link.get("currency") != "INR"
    ):
        raise ValueError("Razorpay payment details do not match the publish charge.")

    marked = mdb.mark_publish_payment_paid(
        reference_id=fields["payment_link_reference_id"],
        user_id=user_id,
        payment_id=fields["razorpay_payment_id"],
    )
    if not marked:
        return mdb.get_publish_payment(fields["razorpay_payment_link_reference_id"])
    payment["status"] = "paid"
    payment["callback_just_verified"] = True
    return payment


def verify_existing_publish_payment(user_id: str, project_id: str) -> dict:
    """Check a project's existing Razorpay link directly when its redirect was missed."""
    payment = mdb.get_project_publish_payment(user_id, project_id)
    if payment is None:
        raise ValueError("There is no payment link for this project.")
    if payment.get("status") in {"paid", "completed"}:
        return payment
    if payment.get("status") != "pending":
        raise ValueError("This project's payment link is no longer pending.")

    response = requests.get(
        f"{RAZORPAY_API_URL}/payment_links/{payment['payment_link_id']}",
        auth=_credentials(),
        timeout=20,
    )
    response.raise_for_status()
    link = response.json()
    if (
        link.get("id") != payment["payment_link_id"]
        or link.get("reference_id") != payment["reference_id"]
        or link.get("amount") != PUBLISH_AMOUNT_PAISE
        or link.get("currency") != "INR"
    ):
        raise ValueError("Razorpay payment details do not match this project's charge.")

    if link.get("status") != "paid":
        payment["gateway_status"] = link.get("status", "unknown")
        return payment

    amount_paid = link.get("amount_paid")
    if amount_paid is not None and amount_paid != PUBLISH_AMOUNT_PAISE:
        raise ValueError("Razorpay has not confirmed the full portfolio payment.")

    payment_details = link.get("payments") or []
    payment_id = next(
        (
            detail.get("payment_id") or detail.get("id")
            for detail in payment_details
            if isinstance(detail, dict)
            and (detail.get("payment_id") or detail.get("id"))
        ),
        None,
    )
    marked = mdb.mark_publish_payment_paid(
        reference_id=payment["reference_id"],
        user_id=user_id,
        payment_id=payment_id,
    )
    if not marked:
        latest_payment = mdb.get_publish_payment(payment["reference_id"])
        if latest_payment and latest_payment.get("status") in {"paid", "completed"}:
            return latest_payment
        raise RuntimeError("The verified payment could not be saved to this project.")

    payment["status"] = "paid"
    payment["payment_id"] = payment_id
    return payment
