# Streamlit Cloud Deployment Guide

## Step 1: Prepare Your Code ✅
Code is now updated to support Streamlit Cloud secrets. It works both locally and on the cloud.

## Step 2: Local Testing
1. Add your Groq API key to `.streamlit/secrets.toml`:
   ```toml
   GROQ_API_KEY = "gsk_your_actual_key_here"
   ```

2. Run locally to test:
   ```bash
   streamlit run streamlit_app.py
   ```

## Step 3: Prepare for Cloud Deployment
Make sure these files are in your GitHub repo:
- `streamlit_app.py` ✓
- `chat2site_core.py` ✓
- `requirements.txt` ✓
- All other Python modules ✓
- `.gitignore` (should exclude `.streamlit/secrets.toml` and `.env`)

Add to `.gitignore` if not already there:
```
.env
.streamlit/secrets.toml
env/
__pycache__/
*.pyc
```

## Step 4: Deploy to Streamlit Cloud
1. Go to [share.streamlit.io](https://share.streamlit.io)
2. Sign in with GitHub account
3. Click **New app**
4. Select your GitHub repo, branch, and `streamlit_app.py` as main file
5. Click **Deploy**

## Step 5: Add Secrets in Streamlit Cloud
After deployment:
1. Go to your app's dashboard at share.streamlit.io
2. Click on your app → **Settings** (gear icon) → **Secrets**
3. Add your secrets in TOML format:
   ```toml
   GROQ_API_KEY = "gsk_your_actual_key_here"
   ```
4. Save - the app will automatically restart

## Step 6: Enable Razorpay publish payments
1. In Razorpay, finish account activation and enable **Payment Links** for your account.
2. Start in **Test Mode** and generate a Key ID and Key Secret under **Account & Settings → API Keys**.
3. Add these entries to Streamlit Cloud **Settings → Secrets** (or `.streamlit/secrets.toml` locally):
   ```toml
   RAZORPAY_KEY_ID = "rzp_test_your_key_id"
   RAZORPAY_KEY_SECRET = "your_test_key_secret"
   RAZORPAY_CALLBACK_URL = "https://your-app-name.streamlit.app/"
   ```
   Set the callback to the app's public HTTPS URL. Keep the Key Secret server-side; never put it in frontend code or commit it to Git.
4. Test with Razorpay's test payment methods. The app verifies Razorpay's signed redirect and fetches the Payment Link from Razorpay before confirming the portfolio purchase.
5. After testing, activate the account and replace both test credentials with **Live Mode** API keys in Streamlit secrets. Do not mix test and live keys.
6. Confirm your settlement bank account, KYC/business and website/app details, customer support contact, and required policies are complete. Check fees, settlement timing, and applicable tax/compliance requirements with Razorpay or your accountant.

Business websites are free to publish and update. The one-time ₹9 charge applies only
to a portfolio project that used resume upload. The app first creates and verifies
the named Netlify site, then sends one payment link in that project's chat. After
payment, the live portfolio link appears in chat. Later edits update the same Netlify
site at no additional charge. A project cannot create a replacement payment link.

## Public policies and merchant details

The app's multipage navigation exposes Terms and Conditions, Privacy Policy,
Refund and Cancellation Policy, and Contact and Service Details to visitors.
Before requesting Razorpay Live Mode, add the following real merchant details to
Streamlit Cloud **Settings → Secrets** (or the local `.streamlit/secrets.toml`):

```toml
BUSINESS_LEGAL_NAME = "Your legal name or registered business name"
BUSINESS_ADDRESS = "Your business address"
SUPPORT_EMAIL = "support@example.com"
SUPPORT_PHONE = "+<country code><support number>"
```

These values appear on the public policy pages. Do not leave sample values in
production; the legal name, address, support email, and phone should match your
merchant and Razorpay account details. Razorpay may also require your website URL,
business category, KYC, bank, tax, and other information. Live activation is
reviewed by Razorpay and is not guaranteed by adding policy pages.

The refund policy states that completed payments are non-refundable, while
preserving remedies required by applicable law and correction of duplicate or
incorrect charges. Have the terms and privacy disclosures reviewed for the
jurisdictions where you operate and serve customers before launch.

## Done! 🚀
Your app is now deployed and using secrets securely.

## Troubleshooting

**Error: "GROQ_API_KEY is missing"**
- Check that you added the secret in Streamlit Cloud's Secrets panel
- Make sure the key starts with `gsk_`

**Works locally but not on cloud:**
- Verify your `.env` file is in `.gitignore`
- Check that you set the secret in Streamlit Cloud dashboard (not just locally)

**Different secrets for different environments:**
- Local: Use `.streamlit/secrets.toml`
- Cloud: Use Streamlit Cloud dashboard Secrets panel
