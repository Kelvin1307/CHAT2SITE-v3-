"""
template_chooser.py
Loads dataset.json, picks an appropriate template for each record,
renders it with Jinja2, and saves output to rendered_templates/.

Usage
-----
# Render all records (smart strategy):
    python template_chooser.py

# Render a single record by index:
    python template_chooser.py --index 5

# Render first N records:
    python template_chooser.py --count 10

# Use random template selection:
    python template_chooser.py --strategy random

# Use index-based (sequential) template selection:
    python template_chooser.py --strategy index

# Specify custom dataset or output directory:
    python template_chooser.py --dataset my_data.json --output my_output/
"""

import argparse
import html
import json
import os
import random
import re
import sys
from typing import Optional, Union
from urllib.parse import urlparse
from html.parser import HTMLParser

from jinja2 import Environment, FileSystemLoader, select_autoescape

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

TEMPLATES_DIR = "templates"
DATASET_PATH = "dataset.json"
OUTPUT_DIR = "rendered_templates"
TOTAL_TEMPLATES = 20

# ── Style / colour → template group overrides ──────────────────────────────
# If the user expresses a colour theme or design style, these mappings can
# override (or fine-tune) the business-type group so the chosen template
# better matches the user's visual preference.
STYLE_OVERRIDES: dict[str, tuple[int, int]] = {
    "blue":     (1, 1),
    "navy":     (1, 1),
    "sky":      (1, 1),
    "azure":    (1, 1),

    "red":      (2, 2),
    "maroon":   (2, 2),
    "crimson":  (2, 2),
    "scarlet":  (2, 2),

    "green":    (3, 3),
    "olive":    (3, 3),
    "mint":     (3, 3),
    "forest":   (3, 3),

    "pink":     (4, 4),
    "rose":     (4, 4),
    "fuchsia":  (4, 4),
    "salmon":   (4, 4),

    "orange":   (5, 5),
    "amber":    (5, 5),
    "tangerine":(5, 5),
    "rust":     (5, 5),

    "violet":   (6, 6),
    "purple":   (6, 6),
    "lavender": (6, 6),
    "plum":     (6, 6),

    "teal":     (7, 7),
    "cyan":     (7, 7),
    "turquoise":(7, 7),
    "aqua":     (7, 7),

    "indigo":   (8, 8),
    "midnight": (8, 8),

    "cyan":     (9, 9),
    "light blue": (9, 9),
    "aqua blue": (9, 9),

    "lime":     (10, 10),
    "chartreuse":(10, 10),
    "neon green":(10, 10),
    "yellow-green":(10, 10),

    "brown":    (11, 11),
    "tan":      (11, 11),
    "beige":    (11, 11),
    "chocolate":(11, 11),
    "coffee":   (11, 11),

    "magenta":  (12, 12),
    "hot pink": (12, 12),
    "purple-pink":(12, 12),

    "emerald":  (13, 13),
    "jade":     (13, 13),

    "slate":    (14, 14),
    "gray":     (14, 14),
    "charcoal": (14, 14),
    "stone":    (14, 14),

    "coral":    (15, 15),
    "peach":    (15, 15),
    "pink-orange":(15, 15),

    "navy":     (16, 16),
    "dark blue":(16, 16),
    "midnight blue":(16, 16),

    # 17
    "purple":   (17, 17),
    "violet":   (17, 17),
    "lavender": (17, 17),
    "plum":     (17, 17),

    "gold":     (18, 18),
    "yellow":   (18, 18),
    "mustard":  (18, 18),

    "rose":     (19, 19),
    "blush":    (19, 19),
    "peach pink": (19, 19),

    "black":    (20, 20),
    "ebony":    (20, 20),
    "jet":      (20, 20),

}


# Business-type keyword → template group (1-indexed ranges)
KEYWORD_GROUPS: dict[str, tuple[int, int]] = {
    # Group 1: Blue - SaaS/Tech
    "tech":         (1, 1),
    "software":     (1, 1),
    "startup":      (1, 1),
    "ai ":          (1, 1),
    "it ":          (1, 1),
    # Group 2: Red - Bold Agency
    "agency":       (2, 2),
    "media":        (2, 2),
    "creative":     (2, 2),
    "design":       (2, 2),
    "studio":       (2, 2),
    # Group 3: Green - Eco/Health
    "health":       (3, 3),
    "nutritionist": (3, 3),
    "organic":      (3, 3),
    "eco":          (3, 3),
    # Group 4: Pink - Beauty/Salon
    "salon":        (4, 4),
    "beauty":       (4, 4),
    "fashion":      (4, 4),
    "boutique":     (4, 4),
    "clothing":     (4, 4),
    # Group 5: Orange - Restaurant
    "restaurant":   (5, 5),
    "food":         (5, 5),
    "cafe":         (5, 5),
    "takeaway":     (5, 5),
    # Group 6: Violet - Luxury Brand
    "luxury":       (6, 6),
    "hotel":        (6, 6),
    # Group 7: Teal - Clinic/Spa
    "spa":          (7, 7),
    "wellness":     (7, 7),
    "clinic":       (7, 7),
    "dentist":      (7, 7),
    "dental":       (7, 7),
    "pharmacy":     (7, 7),
    # Group 8: Indigo - Consulting
    "consulting":   (8, 8),
    "coaching":     (8, 8),
    "advisor":      (8, 8),
    # Group 9: Cyan - Digital/Web
    "web":          (9, 9),
    "digital":      (9, 9),
    "developer":    (9, 9),
    # Group 10: Lime - Gym/Fitness
    "gym":          (10, 10),
    "fitness":      (10, 10),
    "sports":       (10, 10),
    "martial":      (10, 10),
    "dance":        (10, 10),
    # Group 11: Amber - Bakery/Coffee
    "bakery":       (11, 11),
    "coffee":       (11, 11),
    "tea":          (11, 11),
    "sweet":        (11, 11),
    # Group 12: Magenta - Events
    "event":        (12, 12),
    "entertainment":(12, 12),
    "music store":  (12, 12),
    # Group 13: Emerald - Finance/Law
    "law":          (13, 13),
    "attorney":     (13, 13),
    "legal":        (13, 13),
    "accountan":    (13, 13),
    "finance":      (13, 13),
    # Group 14: Slate - Architecture
    "architect":    (14, 14),
    "interior":     (14, 14),
    # Group 15: Coral - Travel
    "travel":       (15, 15),
    "resort":       (15, 15),
    # Group 16: Navy - Corporate
    "corporate":    (16, 16),
    "enterprise":   (16, 16),
    "recruitment":  (16, 16),
    "security":     (16, 16),
    # Group 17: Purple - Creative/Music
    "music class":  (17, 17),
    "photography":  (17, 17),
    "youtuber":     (17, 17),
    "content":      (17, 17),
    # Group 18: Gold - Jewelry/Retail
    "jewellery":    (18, 18),
    "jewelry":      (18, 18),
    "antique":      (18, 18),
    "watch":        (18, 18),
    # Group 19: Rose - Floral/Gifting
    "flower":       (19, 19),
    "gift":         (19, 19),
    "wedding":      (19, 19),
    "nursery":      (19, 19),
    # Group 20: Black - Fallback/Minimal
    "life coach":   (20, 20),
    "tattoo":       (20, 20),
    "laundry":      (20, 20),
}

DEFAULT_GROUP = (20, 20)  # fallback for unrecognized business types


# ---------------------------------------------------------------------------
# Core functions
# ---------------------------------------------------------------------------

def load_dataset(path: str = DATASET_PATH) -> list[dict]:
    """Load and return all records from the dataset JSON file."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"Dataset not found: {path!r}")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError("dataset.json must be a JSON array of records.")
    return data


def _get_ground_truth(record: dict) -> dict:
    """Extract ground_truth fields from a record, with safe defaults."""
    gt = record.get("ground_truth", record)  # fallback to root if no ground_truth key
    return {
        "business_name": gt.get("business_name", "Business Name"),
        "business_type": gt.get("business_type", "Business"),
        "services":      gt.get("services", []),
        "city":          gt.get("city", ""),
        "email":         gt.get("email", ""),
        "phone":         gt.get("phone", ""),
        "color_theme":   gt.get("color_theme", ""),
        "design_style":  gt.get("design_style", ""),
        "conversation":  record.get("conversation", ""),
    }


def choose_template(
    record: dict,
    index: int = 0,
    strategy: str = "smart",
) -> str:
    """
    Choose a template filename for the given record.

    Parameters
    ----------
    record   : one entry from dataset.json
    index    : positional index of the record in the dataset
    strategy : "smart" | "random" | "index"

    Returns
    -------
    Relative path to the chosen template, e.g. "templates/template42/index.html"
    """
    if not os.path.isdir(TEMPLATES_DIR):
        raise FileNotFoundError(
            f"Templates directory '{TEMPLATES_DIR}' not found. "
            "Run generate_templates.py first."
        )

    if strategy == "random":
        n = random.randint(1, TOTAL_TEMPLATES)

    elif strategy == "index":
        n = (index % TOTAL_TEMPLATES) + 1

    else:  # smart (default)
        gt = _get_ground_truth(record)
        btype = gt["business_type"].lower()

        # Step 1: resolve group from business type
        lo, hi = DEFAULT_GROUP
        for keyword, (klo, khi) in KEYWORD_GROUPS.items():
            if keyword in btype:
                lo, hi = klo, khi
                break

        # Step 2: optionally override with captured style/colour preference
        color_theme  = str(record.get("color_theme",  "") or "").lower()
        design_style = str(record.get("design_style", "") or "").lower()
        style_hint   = f"{color_theme} {design_style}".strip()

        if style_hint:
            for style_kw, (slo, shi) in STYLE_OVERRIDES.items():
                if style_kw in style_hint:
                    lo, hi = slo, shi
                    break  # first matching style keyword wins

        # Pick consistently within the group using the record index
        group_size = hi - lo + 1
        n = lo + (index % group_size)

    template_path = os.path.join(TEMPLATES_DIR, f"template{n}", "index.html")

    if not os.path.exists(template_path):
        raise FileNotFoundError(
            f"Template not found: {template_path!r}. "
            "Please run generate_templates.py or check folder content."
        )

    return template_path


def render_record(record: dict, template_path: str) -> str:
    """
    Render a single dataset record using the given template.

    Parameters
    ----------
    record        : one entry from dataset.json
    template_path : relative path returned by choose_template()

    Returns
    -------
    Rendered HTML string
    """
    gt = _get_ground_truth(record)

    # Jinja2 environment — load from templates/ folder
    template_dir = os.path.dirname(template_path)
    template_file = os.path.basename(template_path)

    env = Environment(
        loader=FileSystemLoader(template_dir),
        autoescape=select_autoescape(["html"]),
    )
    tmpl = env.get_template(template_file)

    # Merge ground truth values with all keys in the record to pass detailed JSON properties
    context = {}
    context.update(gt)
    context.update(record)

    # Inject safe defaults for nested dict structures to avoid Jinja UndefinedError
    defaults = {
        "brand": {"name": context.get("business_name", "Business Name"), "tagline": ""},
        "hero": {
            "title": context.get("business_name", "Business Name"),
            "subtitle": f"Serving {context.get('city', 'your area')} with pride.",
            "subtitle_short": "Excellence Defined",
            "cta": {"text": "Get Started", "link": "#contact"}
        },
        "about": {
            "title": "About Us",
            "description": "",
            "features": []
        },
        "footer": {
            "about": "",
            "social": []
        }
    }
    for key, val in defaults.items():
        if key not in context or not isinstance(context[key], dict):
            context[key] = val
        else:
            merged = val.copy()
            merged.update(context[key])
            context[key] = merged

    context = _sanitize_context_links(context)
    rendered = tmpl.render(**context)
    return _sanitize_business_html(rendered, context)


def _safe_business_href(value: str) -> bool:
    value = (value or "").strip()
    if re.fullmatch(r"#[A-Za-z][A-Za-z0-9_:-]*", value):
        return True

    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"}:
        return bool(parsed.netloc)
    if parsed.scheme == "mailto":
        return bool(parsed.path and "@" in parsed.path)
    if parsed.scheme == "tel":
        return bool(re.fullmatch(r"tel:[+0-9(). -]+", value, re.IGNORECASE))
    return False


def _safe_external_url(value: str) -> bool:
    parsed = urlparse((value or "").strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _sanitize_context_links(value):
    if isinstance(value, dict):
        sanitized = {}
        for key, item in value.items():
            normalized_key = str(key).lower()
            if (
                normalized_key in {"url", "linkedin", "github", "leetcode", "website"}
                or normalized_key.endswith("_url")
            ):
                sanitized[key] = item if isinstance(item, str) and _safe_external_url(item) else ""
            elif normalized_key in {"link", "href"}:
                sanitized[key] = item if isinstance(item, str) and _safe_business_href(item) else ""
            else:
                sanitized[key] = _sanitize_context_links(item)
        return sanitized
    if isinstance(value, list):
        return [_sanitize_context_links(item) for item in value]
    return value


class _HtmlLinkSanitizer(HTMLParser):
    def __init__(self, valid_ids=None):
        super().__init__(convert_charrefs=False)
        self.output = []
        self.valid_ids = valid_ids

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "a":
            href = values.get("href", "")
            is_missing_fragment = (
                self.valid_ids is not None
                and href.startswith("#")
                and href[1:] not in self.valid_ids
            )
            if not _safe_business_href(href) or is_missing_fragment:
                safe_attrs = [
                    (name, value) for name, value in attrs if name.lower() != "href"
                ]
                rendered_attrs = "".join(
                    f" {name}" if value is None
                    else f' {name}="{html.escape(str(value), quote=True)}"'
                    for name, value in safe_attrs
                )
                self.output.append(f"<{tag}{rendered_attrs}>")
                return
        if (
            tag == "link"
            and (values.get("rel") or "").lower() == "canonical"
            and not _safe_business_href(values.get("href", ""))
        ):
            return
        self.output.append(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        self.output.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        self.output.append(f"</{tag}>")

    def handle_data(self, data):
        self.output.append(data)

    def handle_entityref(self, name):
        self.output.append(f"&{name};")

    def handle_charref(self, name):
        self.output.append(f"&#{name};")

    def handle_comment(self, data):
        self.output.append(f"<!--{data}-->")

    def handle_decl(self, decl):
        self.output.append(f"<!{decl}>")


def _sanitize_business_html(rendered: str, context: dict) -> str:
    """Preserve template content while removing unsafe or dead link targets."""
    is_portfolio = context.get("project_type") == "student_portfolio"
    project_data = context.get("projects") or []
    if not is_portfolio and not isinstance(project_data, list):
        raise ValueError("Business project data must be a list.")

    sanitizer = _HtmlLinkSanitizer()
    sanitizer.feed(rendered)
    sanitizer.close()
    cleaned = "".join(sanitizer.output)
    if project_data and not is_portfolio:
        cleaned = _append_business_projects(cleaned, project_data)
    id_collector = _HtmlIdCollector()
    id_collector.feed(cleaned)
    id_collector.close()
    link_sanitizer = _HtmlLinkSanitizer(valid_ids=id_collector.ids)
    link_sanitizer.feed(cleaned)
    link_sanitizer.close()
    return "".join(link_sanitizer.output)


class _HtmlIdCollector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        element_id = dict(attrs).get("id")
        if element_id:
            self.ids.add(element_id)


def _append_business_projects(rendered: str, projects: list) -> str:
    cards = []
    for project in projects:
        if not isinstance(project, dict):
            raise ValueError("Every business project must be an object.")
        name = str(project.get("name") or "").strip()
        description = str(project.get("description") or "").strip()
        url = str(project.get("url") or "").strip()
        if not name:
            continue
        title = html.escape(name)
        if url and _safe_business_href(url) and not url.startswith("#"):
            title = f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{title} ↗</a>'
        detail = f"<p>{html.escape(description)}</p>" if description else ""
        cards.append(f"<article><h3>{title}</h3>{detail}</article>")
    if not cards:
        return rendered
    section = (
        '<section id="highlights" class="user-projects" '
        'style="max-width:1100px;margin:0 auto;padding:4rem 1.5rem;">'
        '<h2>Selected work</h2><div class="user-project-grid" '
        'style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:1rem;">'
        + "".join(cards)
        + "</div></section>"
    )
    if "</main>" in rendered:
        return rendered.replace("</main>", section + "</main>", 1)
    if "</body>" in rendered:
        return rendered.replace("</body>", section + "</body>", 1)
    return rendered + section


def run(
    dataset_path: str = DATASET_PATH,
    output_dir: str = OUTPUT_DIR,
    index: Optional[int] = None,
    count: Optional[int] = None,
    strategy: str = "smart",
) -> list[str]:
    """
    Main entry point — renders records and saves HTML files.

    Parameters
    ----------
    dataset_path : path to dataset.json
    output_dir   : folder to write rendered HTML files
    index        : if given, render only this record index
    count        : if given, render only the first N records
    strategy     : template selection strategy ("smart" | "random" | "index")

    Returns
    -------
    List of output file paths written
    """
    dataset = load_dataset(dataset_path)
    os.makedirs(output_dir, exist_ok=True)

    if index is not None:
        if index < 0 or index >= len(dataset):
            raise IndexError(
                f"Index {index} out of range (dataset has {len(dataset)} records)."
            )
        records_to_process = [(index, dataset[index])]
    else:
        records_to_process = list(enumerate(dataset))
        if count is not None:
            records_to_process = records_to_process[:count]

    output_files = []
    for i, record in records_to_process:
        template_path = choose_template(record, index=i, strategy=strategy)
        html = render_record(record, template_path)

        gt = _get_ground_truth(record)
        bname = gt["business_name"].lower().replace(" ", "_")
        # Sanitize filename
        safe_bname = "".join(c if c.isalnum() or c == "_" else "" for c in bname)
        out_name = f"record_{i:04d}_{safe_bname}.html"
        out_path = os.path.join(output_dir, out_name)

        with open(out_path, "w", encoding="utf-8") as f:
            f.write(html)

        # Copy styles.css and script.js from the chosen template directory
        import shutil
        template_dir = os.path.dirname(template_path)
        for asset in ["styles.css", "script.js"]:
            src = os.path.join(template_dir, asset)
            dst = os.path.join(output_dir, asset)
            if os.path.exists(src):
                shutil.copy2(src, dst)

        tmpl_used = os.path.basename(os.path.dirname(template_path))
        print(f"  [{i:04d}] {gt['business_name']!r:30s} -> {tmpl_used:<20s} -> {out_path}")
        output_files.append(out_path)

    print(f"\n[OK] Rendered {len(output_files)} file(s) -> '{output_dir}/'")
    return output_files



# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Choose a template and render a dataset record to HTML.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--dataset",  default=DATASET_PATH,
                        help=f"Path to dataset JSON file (default: {DATASET_PATH})")
    parser.add_argument("--output",   default=OUTPUT_DIR,
                        help=f"Output directory (default: {OUTPUT_DIR})")
    parser.add_argument("--index",    type=int, default=None,
                        help="Render a single record by its 0-based index")
    parser.add_argument("--count",    type=int, default=None,
                        help="Render only the first N records")
    parser.add_argument("--strategy", choices=["smart", "random", "index"],
                        default="smart",
                        help="Template selection strategy (default: smart)")

    args = parser.parse_args()

    print(f"[dataset]  {args.dataset}")
    print(f"[output]   {args.output}")
    print(f"[strategy] {args.strategy}")
    if args.index is not None:
        print(f"[index]    {args.index}")
    elif args.count is not None:
        print(f"[count]    {args.count}")
    else:
        print("[records]  ALL")
    print()

    run(
        dataset_path=args.dataset,
        output_dir=args.output,
        index=args.index,
        count=args.count,
        strategy=args.strategy,
    )


if __name__ == "__main__":
    main()
