"""
generate_previews.py -- Developer script to capture homepage screenshots for all 30 templates.

Usage:
    python generate_previews.py

Requirements (dev-only, not in production requirements.txt):
    pip install playwright jinja2
    playwright install chromium
Or install Chrome/Edge; the script uses its headless mode when Playwright is unavailable.

This script renders each template with clearly synthetic preview data,
captures a 1280x800 screenshot, and saves to static/previews/template{N}.png
"""

import os
import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

TEMPLATES_DIR = "templates"
PREVIEWS_DIR = os.path.join("static", "previews")
VIEWPORT = {"width": 1280, "height": 800}

BUSINESS_PREVIEW_DATA = {
    "business_name": "Demo Business Co.",
    "business_type": "Professional Services",
    "services": ["Consulting", "Strategy", "Support", "Training"],
    "city": "Demo City",
    "email": "hello@democompany.example",
    "phone": "+1 555 000 0000",
    "color_theme": "",
    "design_style": "",
    "brand": {"name": "Demo Business Co.", "tagline": "Excellence in Every Detail"},
    "hero": {
        "title": "Demo Business Co.",
        "subtitle": "Proudly serving Demo City with world-class services.",
        "subtitle_short": "Built for Growth",
        "cta": {"text": "Get Started", "link": "#contact"},
    },
    "about": {
        "title": "Who We Are",
        "description": "A demo company used for template preview purposes only.",
        "features": ["Quality Service", "Expert Team", "Proven Results"],
        "story": "Our story begins with a passion for excellence.",
    },
    "services_section": {
        "title": "Our Services",
        "description": "Professional services tailored to your needs.",
        "features": ["Consulting", "Strategy", "Support", "Training"],
    },
    "footer": {
        "about": "Demo Business Co. -- template preview only.",
        "links": [],
        "social": [],
        "copyright": "Copyright 2026 Demo Business Co.",
    },
}

PORTFOLIO_PREVIEW_DATA = {
    "name": "Alex Preview",
    "title": "Software Engineering Student",
    "bio": "A passionate student exploring technology and design. This is a template preview.",
    "location": "Demo City",
    "email": "alex.preview@example.com",
    "phone": "",
    "linkedin": "",
    "github": "",
    "website": "",
    "skills": ["Python", "JavaScript", "React", "SQL", "Machine Learning"],
    "education": [
        {
            "institution": "Demo University",
            "degree": "B.Tech",
            "field": "Computer Science",
            "year_start": "2022",
            "year_end": "2026",
            "grade": "",
        }
    ],
    "experience": [
        {
            "company": "Demo Corp",
            "role": "Intern",
            "duration": "Jun 2025 - Aug 2025",
            "description": "Worked on data pipelines and dashboards.",
        }
    ],
    "projects": [
        {
            "name": "Demo Project Alpha",
            "description": "An example project for template preview. No real data here.",
            "url": "",
            "tech": ["Python", "FastAPI"],
        },
        {
            "name": "Demo Project Beta",
            "description": "Another example project for preview purposes only.",
            "url": "",
            "tech": ["React", "Node.js"],
        },
    ],
    "certifications": ["Demo Certification (Preview Only)"],
    "awards": [],
    "project_type": "student_portfolio",
}


def _render_template(template_id: int, preview_data: dict):
    """Render a template with preview data to a temp HTML file. Returns temp file path."""
    from template_catalog import get_template_path
    from template_chooser import render_record

    tmpl_path = get_template_path(template_id)
    if not os.path.exists(tmpl_path):
        return None

    tmpl_dir = os.path.dirname(tmpl_path)
    html = render_record(preview_data, tmpl_path)

    tmp = tempfile.NamedTemporaryFile(
        delete=False, suffix=".html", mode="w", encoding="utf-8"
    )
    asset_base = os.path.abspath(tmpl_dir).replace("\\", "/")
    html = html.replace('href="styles.css"', f'href="file:///{asset_base}/styles.css"')
    html = html.replace('src="script.js"', f'src="file:///{asset_base}/script.js"')
    tmp.write(html)
    tmp.close()
    return tmp.name


def _find_system_browser():
    candidates = [
        shutil.which("msedge"),
        shutil.which("chrome"),
    ]
    for env_name, browser_name in (
        ("PROGRAMFILES(X86)", "Microsoft/Edge/Application/msedge.exe"),
        ("PROGRAMFILES", "Microsoft/Edge/Application/msedge.exe"),
        ("PROGRAMFILES", "Google/Chrome/Application/chrome.exe"),
        ("PROGRAMFILES(X86)", "Google/Chrome/Application/chrome.exe"),
    ):
        base = os.environ.get(env_name)
        if base:
            candidates.append(os.path.join(base, browser_name))
    return next((path for path in candidates if path and os.path.isfile(path)), None)


def _capture_with_system_browser(html_path: str, output_path: str) -> bool:
    browser = _find_system_browser()
    if browser is None:
        print("  [SKIP] Install Playwright with Chromium or Chrome/Edge to generate previews.")
        return False

    with tempfile.TemporaryDirectory(prefix="chat2site-preview-") as profile_dir:
        command = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--disable-extensions",
            "--no-first-run",
            "--hide-scrollbars",
            f"--window-size={VIEWPORT['width']},{VIEWPORT['height']}",
            "--virtual-time-budget=2000",
            f"--user-data-dir={profile_dir}",
            f"--screenshot={os.path.abspath(output_path)}",
            Path(html_path).resolve().as_uri(),
        ]
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
    if result.returncode != 0:
        raise RuntimeError(
            f"Headless browser exited with {result.returncode}: {result.stderr[-1000:]}"
        )
    if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
        raise RuntimeError(f"Headless browser did not create preview: {output_path}")
    return True


def capture_screenshot(template_id: int, preview_data: dict, output_path: str) -> bool:
    """Capture a screenshot of the template rendered with preview data."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sync_playwright = None

    html_path = _render_template(template_id, preview_data)
    if html_path is None:
        print(f"  [SKIP] Template {template_id} has no index.html yet")
        return False

    try:
        if sync_playwright is None:
            return _capture_with_system_browser(html_path, output_path)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport=VIEWPORT)
            abs_path = os.path.abspath(html_path).replace("\\", "/")
            page.goto(f"file:///{abs_path}", wait_until="domcontentloaded")
            page.wait_for_timeout(1500)
            page.screenshot(path=output_path, clip={"x": 0, "y": 0, **VIEWPORT})
            browser.close()
        print(f"  [OK] template{template_id} -> {output_path}")
        return True
    except Exception as exc:
        print(f"  [ERR] template{template_id}: {exc}")
        return False
    finally:
        try:
            os.unlink(html_path)
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description="Generate homepage screenshot previews for all templates.")
    parser.add_argument("--force", action="store_true", help="Regenerate screenshots that already exist.")
    args = parser.parse_args()

    from template_catalog import CATALOG, PORTFOLIO_IDS
    os.makedirs(PREVIEWS_DIR, exist_ok=True)

    failures = []
    generated = 0
    for tmpl in CATALOG:
        tid = tmpl["id"]
        out = os.path.join(PREVIEWS_DIR, f"template{tid}.png")
        if os.path.exists(out) and not args.force:
            print(f"  [EXISTS] template{tid} -- skipping (delete to regenerate)")
            continue
        data = PORTFOLIO_PREVIEW_DATA if tid in PORTFOLIO_IDS else BUSINESS_PREVIEW_DATA
        if capture_screenshot(tid, data, out):
            generated += 1
        else:
            failures.append(tid)

    if failures:
        raise SystemExit(f"Preview generation failed for template IDs: {', '.join(map(str, failures))}")
    print(f"\nGenerated {generated} screenshot(s). Previews are in: {PREVIEWS_DIR}")


if __name__ == "__main__":
    main()
