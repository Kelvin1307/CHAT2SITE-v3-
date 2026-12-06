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
4. Test with Razorpay's test payment methods. The app verifies Razorpay's signed redirect and fetches the Payment Link from Razorpay before deploying.
5. After testing, activate the account and replace both test credentials with **Live Mode** API keys in Streamlit secrets. Do not mix test and live keys.
6. Confirm your settlement bank account, KYC/business and website/app details, customer support contact, and required policies are complete. Check fees, settlement timing, and applicable tax/compliance requirements with Razorpay or your accountant.

Each publish or update by a signed-in user for a saved project costs ₹9. Guests keep the existing unpaid publish behavior. A verified payment can be retried for that project if deployment fails; successful deployments consume it.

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
