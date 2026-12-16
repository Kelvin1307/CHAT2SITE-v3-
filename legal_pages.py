"""Public policy pages and merchant contact details for Chat2Site."""

import os

import streamlit as st


REQUIRED_MERCHANT_SETTINGS = (
    "BUSINESS_LEGAL_NAME",
    "BUSINESS_ADDRESS",
    "SUPPORT_EMAIL",
    "SUPPORT_PHONE",
)
SETTING_FIELDS = {
    "BUSINESS_LEGAL_NAME": "legal_name",
    "BUSINESS_ADDRESS": "address",
    "SUPPORT_EMAIL": "email",
    "SUPPORT_PHONE": "phone",
}


def _setting(name: str) -> str:
    try:
        value = st.secrets.get(name)
    except (AttributeError, KeyError, TypeError):
        value = None
    return str(value or os.getenv(name) or "").strip()


def _merchant_details() -> dict[str, str]:
    return {
        "legal_name": _setting("BUSINESS_LEGAL_NAME"),
        "address": _setting("BUSINESS_ADDRESS"),
        "email": _setting("SUPPORT_EMAIL"),
        "phone": _setting("SUPPORT_PHONE"),
    }


def _render_merchant_notice(details: dict[str, str]) -> None:
    missing = [
        setting
        for setting in REQUIRED_MERCHANT_SETTINGS
        if not details[SETTING_FIELDS[setting]]
    ]
    if missing:
        st.warning(
            "Merchant details are not fully configured. Before requesting Razorpay "
            "Live Mode activation, set these Streamlit secrets or environment "
            f"variables and publish the real details: {', '.join(missing)}."
        )


def _operator_block(details: dict[str, str]) -> str:
    return (
        f"**Service operator:** {details['legal_name'] or 'Not configured'}  \n"
        f"**Business address:** {details['address'] or 'Not configured'}  \n"
        f"**Support email:** {details['email'] or 'Not configured'}  \n"
        f"**Support phone:** {details['phone'] or 'Not configured'}"
    )


POLICIES = {
    "terms": {
        "title": "Terms and Conditions",
        "body": """
These terms apply when you access Chat2Site, create an account, generate a website,
or pay to publish or update one. By using the service, you agree to these terms.
If you do not agree, do not use the service.

### What Chat2Site provides

Chat2Site helps you create website content and pages from information you provide.
It can generate a website preview and, where available, deploy a published website
through a third-party hosting provider. Generated content may be incomplete or
inaccurate; review it before publishing. We do not promise uninterrupted service,
specific search rankings, business results, or continued availability of third-party
hosting or AI services.

### Price and payment

The first saved project on an account can be published and its live link revealed
without charge. Each subsequent project has a one-time **₹9 publishing fee**.
The app creates and verifies the named Netlify site before it sends that project's
payment link. The amount shown by Razorpay at checkout is the amount you authorize.
Payment is processed by Razorpay; Chat2Site does not receive or store your full
card or bank credentials. After payment verification, the live site link appears
in the project chat. Later edits to that project do not incur another fee.

### Your content and responsibilities

You must have the rights and permissions to use the text, images, files, names,
and other material you submit. You are responsible for checking generated pages,
removing inaccurate or unlawful material, and ensuring your published website
complies with laws that apply to you. Do not use Chat2Site to infringe rights,
mislead visitors, distribute unlawful content, or interfere with the service.

### Accounts and third-party services

Keep your login details and one-time codes secure. Chat2Site relies on third-party
providers for authentication, AI processing, payment, database storage, SMS, and
website hosting. Their services are subject to their own terms and availability.

### Suspension and termination

We may restrict access where reasonably necessary to protect users, comply with
law, prevent abuse, or maintain the service. You may stop using Chat2Site at any
time. Contact support to request account or project-data deletion.

### Liability and changes

To the extent permitted by applicable law, Chat2Site is provided without a
guarantee that generated output will be error-free or suitable for a particular
purpose. Nothing in these terms limits rights or remedies that cannot legally be
excluded. We may update the service or these terms; the current version will be
published here. Continued use after an update means the updated terms apply, to
the extent permitted by law.

### Governing law

Applicable law and dispute procedures depend on the operator's location and the
customer's legal rights. Nothing here removes mandatory consumer protections.
""",
    },
    "privacy": {
        "title": "Privacy Policy",
        "body": """
This policy describes personal information Chat2Site processes when you use the
service.

### Information we process

- Account details: phone number used for OTP sign-in and, if you choose Google
  sign-in, your Google account identifier, email address, and display name.
- Sign-in records: OTP verification/session information needed to authenticate
  phone sign-ins.
- Project information: project names, website and portfolio details, and published
  website URLs saved to your account.
- Uploaded material: resume text is extracted to help build a portfolio. The
  uploaded PDF is held in the active app session for processing; extracted details
  can be saved with your project.
- Payment records: payment-link reference, amount, status, and payment identifiers
  needed to verify and complete publishing. Card and bank credentials are handled
  by Razorpay and are not stored by Chat2Site.
- Service and support information you send to us.

### How information is used and shared

We use this information to authenticate you, operate and secure projects, generate
requested content, verify payments, publish sites, and respond to support requests.
The app and its hosting/authentication providers may also process technical and
session information needed to operate the service and keep you signed in.
Information is sent to service providers when needed for those purposes, including
Google (sign-in), Twilio (OTP delivery when configured), Groq (AI processing),
MongoDB (data storage), Netlify (website deployment), and Razorpay (payments).
Those providers process information under their own terms and privacy practices.

### Storage, retention, and your choices

Account and project records are retained while needed to provide the service and
maintain payment or security records. You may delete saved projects from your
dashboard and may contact support to request deletion of account information.
Some records may be retained when required for legal, accounting, fraud-prevention,
or dispute-resolution purposes. Information already sent to third-party providers
may also be subject to their retention practices.

### Security and children

We use reasonable safeguards, but no online service can guarantee absolute
security. Chat2Site is not intended for children under 13; do not submit a child's
personal information without the permissions required by law.

### Policy changes

We may update this policy as the service changes. The current policy will be
available on this page. For privacy questions or requests, contact the operator
using the details below.
""",
    },
    "refunds": {
        "title": "Refund and Cancellation Policy",
        "body": """
### Cancellation

Publishing the first saved project on an account is free. The one-time ₹9
publishing fee for each later project is due only if you choose to pay through
Razorpay after the named Netlify site has been created and verified. You can
cancel before completing payment by closing the Razorpay checkout; no fee is then due.

### No-refund policy

**Payments are non-refundable once completed.** This includes a change of mind,
unused service, or dissatisfaction with generated content after you have chosen
to proceed. Please review your project before paying.

If a payment is confirmed but the portfolio link does not appear in chat, contact
support with your project name and payment reference. We will investigate and
help you access the portfolio without charging you again. This policy does not
exclude refunds or other remedies that applicable law requires, or correction of
a duplicate or incorrectly collected payment.

### Contact

Include the payment reference and the email or phone number associated with your
account when contacting support. Do not send full card numbers, passwords, or
one-time codes.
""",
    },
    "contact": {
        "title": "Contact and Service Details",
        "body": """
### Service

Chat2Site provides AI-assisted website and portfolio creation, website previews,
and website publishing or updates. It is a digital service; no physical goods are
sold or shipped through this app. The first saved project on an account is free
to publish and update. Each subsequent project has a
one-time ₹9 publishing charge, displayed in Razorpay checkout after the site is
created and verified. Later updates to that project do not incur another fee.

### Customer support and operator
""",
    },
}


def render_policy_page(page_key: str) -> None:
    """Render a public policy page as a Streamlit multipage entry point."""
    if page_key not in POLICIES:
        raise ValueError(f"Unknown policy page: {page_key}")

    policy = POLICIES[page_key]
    details = _merchant_details()
    st.set_page_config(page_title=f"{policy['title']} | Chat2Site", page_icon="🌐")
    st.title(policy["title"])
    _render_merchant_notice(details)
    st.markdown(policy["body"])
    st.markdown(_operator_block(details))
    if page_key == "contact":
        st.markdown(
            "\nFor account, payment, or privacy requests, contact the support "
            "email or phone listed above."
        )
    st.page_link("streamlit_app.py", label="Back to Chat2Site", icon="🌐")
