import os
import re
import secrets
import time
import hashlib
from dotenv import load_dotenv
import requests
from pathlib import Path
import webbrowser

try:
    import streamlit as st
except ImportError:
    st = None

load_dotenv()

SITE_ID = os.getenv("SITE_ID")  # optional fallback

def get_netlify_auth_token() -> str:
    token = None
    if st is not None:
        try:
            token = st.secrets.get("NETLIFY_AUTH_TOKEN")
        except (FileNotFoundError, AttributeError):
            token = None

    token = token or os.getenv("NETLIFY_AUTH_TOKEN")
    if not token:
        raise RuntimeError("NETLIFY_AUTH_TOKEN is missing.")
    return token

NETLIFY_API = "https://api.netlify.com/api/v1"
NETLIFY_SITE_NAME_MAX_LENGTH = 63
DEPLOY_READY_TIMEOUT = 120
DEPLOY_POLL_INTERVAL = 2


def _headers():
    return {
        "Authorization": f"Bearer {get_netlify_auth_token()}",
        "Content-Type": "application/json"
    }


def _sha1(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def _collect_site_files(folder: str | Path) -> tuple[Path, dict[str, str]]:
    base = Path(folder)
    if not base.is_dir():
        raise RuntimeError(f"Site output directory does not exist: {base}")
    if not (base / "index.html").is_file():
        raise RuntimeError(f"Site output is missing index.html: {base}")

    files = {
        f"/{path.name}": _sha1(path)
        for path in base.iterdir()
        if path.is_file()
    }
    return base, files


def _wait_for_deploy(deploy_id: str) -> None:
    deadline = time.monotonic() + DEPLOY_READY_TIMEOUT
    while True:
        response = requests.get(
            f"{NETLIFY_API}/deploys/{deploy_id}",
            headers=_headers(),
            timeout=20,
        )
        response.raise_for_status()
        state = response.json().get("state")
        if state == "ready":
            return
        if state in {"error", "rejected", "canceled"}:
            raise RuntimeError(f"Netlify deployment failed with state {state!r}.")
        if time.monotonic() >= deadline:
            raise RuntimeError("Timed out waiting for Netlify to finish the deployment.")
        time.sleep(DEPLOY_POLL_INTERVAL)


def _verify_live_site(site_url: str) -> None:
    response = requests.get(site_url, timeout=20)
    response.raise_for_status()
    if not response.content:
        raise RuntimeError("Netlify returned an empty website.")


def _normalize_site_name(name: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", name.lower())
    normalized = re.sub(r"-+", "-", normalized).strip("-")
    return normalized or "chat2site"


def _create_site(business_name: str | None = None) -> dict:
    normalized_name = _normalize_site_name(business_name or "chat2site")
    last_error = None
    max_attempts = 10
    backoff_base = 1.5

    for attempt in range(max_attempts):
        suffix = secrets.token_hex(4)
        prefix_length = NETLIFY_SITE_NAME_MAX_LENGTH - len(suffix) - 1
        site_name = f"{normalized_name[:prefix_length].rstrip('-')}-{suffix}"

        r = requests.post(
            f"{NETLIFY_API}/sites",
            headers=_headers(),
            json={"name": site_name}
        )

        try:
            r.raise_for_status()
            return r.json()
        except requests.HTTPError as exc:
            last_error = f"{exc}: {r.text[:500]}"
            status = r.status_code
            if status == 429:
                delay = backoff_base ** attempt
                time.sleep(min(delay, 10))
                continue
            if status == 409:
                continue
            if status == 422:
                if "unique" in r.text.lower():
                    continue
                raise RuntimeError(
                    f"Netlify rejected site creation: {r.text[:500]}"
                ) from exc
            raise

    raise RuntimeError(
        f"Failed to create Netlify site after {max_attempts} attempts."
        f" Last error: {last_error}"
    )


def deploy_site(folder: str, business_name: str | None = None) -> tuple[str, str]:
    """
    Deploys a folder to Netlify.

    Returns:
      (live_url, netlify_site_id) on success.
      (local_preview_message, "") as fallback if Netlify cannot be reached.
    """

    base = Path(folder)
    try:
        base, files = _collect_site_files(folder)

        # 1️⃣ Create site automatically
        site = _create_site(business_name=business_name)
        site_id = site["id"]
        site_url = site["url"]

        # 2️⃣ Create deploy
        r = requests.post(
            f"{NETLIFY_API}/sites/{site_id}/deploys",
            headers=_headers(),
            json={"files": files}
        )
        r.raise_for_status()
        deploy = r.json()

        deploy_id = deploy["id"]
        required = deploy.get("required", [])

        # reverse map: hash → filepath
        hash_to_path = {v: k for k, v in files.items()}

        for file_hash in required:
            rel_path = hash_to_path.get(file_hash)
            if not rel_path:
                continue

            full_path = base / rel_path.lstrip("/")
            if not full_path.exists():
                continue

            with open(full_path, "rb") as f:
                upload = requests.put(
                    f"{NETLIFY_API}/deploys/{deploy_id}/files/{file_hash}",
                    headers={"Authorization": f"Bearer {get_netlify_auth_token()}"},
                    data=f.read(),
                    timeout=20,
                )
                upload.raise_for_status()

        _wait_for_deploy(deploy_id)
        _verify_live_site(site_url)
        return site_url, site_id
    except (requests.RequestException, RuntimeError, KeyError, ValueError) as exc:
        index_file = base / "index.html"
        if index_file.exists():
            preview_path = index_file.resolve().as_uri()
            try:
                webbrowser.open(preview_path)
            except Exception:
                pass
            return f"Local preview available at {preview_path} (Netlify publish skipped: {exc})", ""

        return f"Local preview unavailable. Netlify publish failed: {exc}", ""


def deploy_to_existing_site(netlify_site_id: str, folder: str) -> str:
    """
    Re-deploy a folder to an *existing* Netlify site (same site_id → same URL).
    This is used when the user edits a project: the live URL stays unchanged.

    Returns the site's live URL on success, or raises on failure.
    """
    base, files = _collect_site_files(folder)

    # Create a new deploy on the existing site
    r = requests.post(
        f"{NETLIFY_API}/sites/{netlify_site_id}/deploys",
        headers=_headers(),
        json={"files": files},
    )
    r.raise_for_status()
    deploy = r.json()

    deploy_id = deploy["id"]
    required = deploy.get("required", [])
    hash_to_path = {v: k for k, v in files.items()}

    # Upload only the files Netlify doesn't already have cached
    for file_hash in required:
        rel_path = hash_to_path.get(file_hash)
        if not rel_path:
            continue
        full_path = base / rel_path.lstrip("/")
        if not full_path.exists():
            continue
        with open(full_path, "rb") as f:
            upload = requests.put(
                f"{NETLIFY_API}/deploys/{deploy_id}/files/{file_hash}",
                headers={"Authorization": f"Bearer {get_netlify_auth_token()}"},
                data=f.read(),
                timeout=20,
            )
            upload.raise_for_status()

    _wait_for_deploy(deploy_id)
    # Return the site URL (unchanged from the original deploy)
    site_resp = requests.get(
        f"{NETLIFY_API}/sites/{netlify_site_id}",
        headers=_headers(),
        timeout=20,
    )
    site_resp.raise_for_status()
    site_url = site_resp.json().get("url", f"https://{netlify_site_id}.netlify.app")
    _verify_live_site(site_url)
    return site_url

