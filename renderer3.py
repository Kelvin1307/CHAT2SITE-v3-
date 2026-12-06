import os
import re
import shutil
from html import escape

from jinja2 import Environment, FileSystemLoader

from template_chooser import choose_template, render_record


def _add_portfolio_navigation_actions(html, data, has_resume):
    nav_end = html.find("</nav>")
    if nav_end < 0:
        return html

    actions = []
    phone = str(data.get("phone") or "").strip()
    tel_value = re.sub(r"[^0-9+]", "", phone)
    if phone and re.fullmatch(r"\+?\d{5,15}", tel_value):
        actions.append(
            f'<a class="nav-phone" href="tel:{escape(tel_value, quote=True)}" '
            f'aria-label="Call {escape(phone, quote=True)}">{escape(phone)}</a>'
        )
    if has_resume:
        actions.append(
            '<a class="nav-resume" href="resume.pdf" download="resume.pdf">Download Resume</a>'
        )
    return html[:nav_end] + "".join(actions) + html[nav_end:]


def render_page(
    data,
    template_path="template.html",
    output_dir="site_output",
    strategy="smart",
    template_id=None,
    project_type="business",
    resume_pdf=None,
):
    """
    Render a Jinja2 HTML template with the given data dict.

    Parameters
    ----------
    data                 : website or portfolio data dict
    template_path        : fallback template path (legacy)
    output_dir           : directory where the generated site files are written
    strategy             : smart | random | index (used only when template_id is None)
    template_id          : explicit template ID chosen by the user; overrides smart selection
    project_type         : "business" or "student_portfolio"
    """
    from template_catalog import get_template_path, validate_template_id

    build_dir = output_dir
    os.makedirs(build_dir, exist_ok=True)

    render_data = dict(data or {})
    render_data["project_type"] = project_type
    if resume_pdf is not None and not isinstance(resume_pdf, bytes):
        raise TypeError("resume_pdf must be the original PDF bytes or None.")
    if resume_pdf is not None and not resume_pdf.startswith(b"%PDF"):
        raise ValueError("resume_pdf must be a valid uploaded PDF.")

    # Resolve chosen template
    chosen_path = None
    if template_id is not None:
        ok, err = validate_template_id(template_id, expected_category=project_type)
        if not ok:
            raise ValueError(err)
        chosen_path = get_template_path(template_id)
        if not os.path.exists(chosen_path):
            raise FileNotFoundError(f"Template file not found: {chosen_path}")
    elif project_type == "student_portfolio":
        from template_catalog import recommend_portfolio_template

        template_id = recommend_portfolio_template(render_data)
        ok, err = validate_template_id(template_id, expected_category=project_type)
        if not ok:
            raise ValueError(err)
        chosen_path = get_template_path(template_id)
    else:
        try:
            chosen_path = choose_template(render_data, index=0, strategy=strategy)
        except FileNotFoundError:
            chosen_path = None

    if chosen_path:
        html = render_record(render_data, chosen_path)

        # Copy template assets
        template_dir = os.path.dirname(chosen_path)
        for asset in ["styles.css", "script.js"]:
            src = os.path.join(template_dir, asset)
            dst = os.path.join(build_dir, asset)
            if os.path.exists(src):
                shutil.copy2(src, dst)
                print(f"[OK] Copied asset {asset} -> {dst}")

        if project_type == "student_portfolio":
            html = _add_portfolio_navigation_actions(
                html, render_data, has_resume=resume_pdf is not None
            )
            for stale_resume in ("resume.txt", "resume.pdf"):
                stale_path = os.path.join(build_dir, stale_resume)
                if os.path.isfile(stale_path):
                    os.remove(stale_path)
            if resume_pdf is not None:
                resume_path = os.path.join(build_dir, "resume.pdf")
                with open(resume_path, "wb") as resume_file:
                    resume_file.write(resume_pdf)

            shared_assets = os.path.join(os.path.dirname(__file__), "templates")
            effects_css = os.path.join(shared_assets, "portfolio-effects.css")
            effects_js = os.path.join(shared_assets, "portfolio-effects.js")
            if not os.path.isfile(effects_css) or not os.path.isfile(effects_js):
                raise FileNotFoundError("Shared portfolio interaction assets are missing.")
            if "</head>" not in html or "</body>" not in html:
                raise ValueError("Portfolio templates must include closing head and body tags.")

            shutil.copy2(effects_css, os.path.join(build_dir, "portfolio-effects.css"))
            shutil.copy2(effects_js, os.path.join(build_dir, "portfolio-effects.js"))
            template_script = os.path.join(template_dir, "script.js")
            if os.path.isfile(template_script):
                with open(template_script, encoding="utf-8") as file:
                    is_effects_loader = file.read().strip().startswith(
                        'import "./portfolio-effects.js";'
                    )
                effects_script_name = "script.js" if is_effects_loader else "portfolio-effects.js"
            else:
                shutil.copy2(effects_js, os.path.join(build_dir, "script.js"))
                effects_script_name = "script.js"

            if "</head>" in html and "portfolio-effects.css" not in html:
                html = html.replace(
                    "</head>",
                    '  <link rel="stylesheet" href="portfolio-effects.css">\n</head>',
                    1,
                )
            if "</body>" in html and f'src="{effects_script_name}"' not in html:
                script_type = ' type="module"' if effects_script_name == "script.js" and os.path.isfile(template_script) else ""
                html = html.replace(
                    "</body>",
                    f'  <script{script_type} src="{effects_script_name}" defer></script>\n</body>',
                    1,
                )

        out_path = os.path.join(build_dir, "index.html")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(html)

        print(f"[OK] HTML generated -> {out_path}  (template: {chosen_path})")
        return build_dir

    # Fallback: load template directly (legacy)
    tmpl_dir = os.path.dirname(template_path) or "."
    tmpl_file = os.path.basename(template_path)

    env = Environment(loader=FileSystemLoader(tmpl_dir))
    template = env.get_template(tmpl_file)

    output = template.render(data=render_data)

    out_path = os.path.join(build_dir, "index.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(output)

    print(f"[OK] HTML generated -> {out_path}  (template: {template_path})")
    return build_dir
