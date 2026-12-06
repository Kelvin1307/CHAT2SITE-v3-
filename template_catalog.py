"""
template_catalog.py - Central catalog of all 30 templates.
"""
import os
import re
from typing import Optional

TEMPLATES_DIR = "templates"
PREVIEWS_DIR = os.path.join("static", "previews")

CATALOG: list = [
    # Business templates 1-20
    {"id": 1,  "category": "business", "name": "Tech Blue",          "description": "Modern SaaS/Tech brochure with blue gradient hero."},
    {"id": 2,  "category": "business", "name": "Bold Agency",        "description": "High-contrast red agency site with editorial layout."},
    {"id": 3,  "category": "business", "name": "Eco Green",          "description": "Fresh green palette for health and wellness brands."},
    {"id": 4,  "category": "business", "name": "Beauty Pink",        "description": "Elegant pink salon and beauty brochure."},
    {"id": 5,  "category": "business", "name": "Food Orange",        "description": "Warm orange layout for restaurants and cafes."},
    {"id": 6,  "category": "business", "name": "Luxury Violet",      "description": "Premium dark-violet for luxury hotels and brands."},
    {"id": 7,  "category": "business", "name": "Clinic Teal",        "description": "Clean teal clinic, dental, or spa site."},
    {"id": 8,  "category": "business", "name": "Consult Indigo",     "description": "Professional indigo consulting and coaching site."},
    {"id": 9,  "category": "business", "name": "Digital Cyan",       "description": "Vibrant cyan for digital agencies and web studios."},
    {"id": 10, "category": "business", "name": "Gym Lime",           "description": "Energetic lime-green for fitness and sports brands."},
    {"id": 11, "category": "business", "name": "Bakery Amber",       "description": "Cozy amber/brown for bakeries and coffee shops."},
    {"id": 12, "category": "business", "name": "Events Magenta",     "description": "Vibrant magenta for events and entertainment."},
    {"id": 13, "category": "business", "name": "Finance Emerald",    "description": "Trustworthy emerald for law firms and finance."},
    {"id": 14, "category": "business", "name": "Architecture Slate", "description": "Minimalist slate for architecture and interiors."},
    {"id": 15, "category": "business", "name": "Travel Coral",       "description": "Warm coral for travel agencies and resorts."},
    {"id": 16, "category": "business", "name": "Corporate Navy",     "description": "Classic navy for enterprises and recruiters."},
    {"id": 17, "category": "business", "name": "Creative Purple",    "description": "Artistic purple for music, photography, and content."},
    {"id": 18, "category": "business", "name": "Jewellery Gold",     "description": "Opulent gold for jewellery and retail."},
    {"id": 19, "category": "business", "name": "Floral Rose",        "description": "Romantic rose for florists and wedding planners."},
    {"id": 20, "category": "business", "name": "Minimal Black",      "description": "Clean black fallback for any business type."},
    # Student portfolio templates 21-30
    {"id": 21, "category": "student_portfolio", "name": "AI/Data Science",   "description": "Dark particle-canvas hero for AI, ML, and data science students."},
    {"id": 22, "category": "student_portfolio", "name": "Software Engineer", "description": "Code-focused terminal portfolio with project and experience sections.", "path": os.path.join(TEMPLATES_DIR, "template26", "index.html")},
    {"id": 23, "category": "student_portfolio", "name": "Monochrome Edit",   "description": "Minimal editorial black-and-white with bold typography."},
    {"id": 24, "category": "student_portfolio", "name": "Warm Creative",     "description": "Earthy warm tones for artists and creative students."},
    {"id": 25, "category": "student_portfolio", "name": "Academic",          "description": "Academic profile centered on education and selected work."},
    {"id": 26, "category": "student_portfolio", "name": "Modern Developer",  "description": "Bright developer layout with code-inspired typography and modular cards.", "path": os.path.join(TEMPLATES_DIR, "template22", "index.html")},
    {"id": 27, "category": "student_portfolio", "name": "Data/AI Visual",    "description": "Data science portfolio with chart-inspired project cards."},
    {"id": 28, "category": "student_portfolio", "name": "UX Designer",       "description": "Case-study layout for UX and product designers."},
    {"id": 29, "category": "student_portfolio", "name": "Early Career",      "description": "Clean, friendly graduate portfolio for entry-level students."},
    {"id": 30, "category": "student_portfolio", "name": "Photographer",      "description": "Full-bleed visual layout for photographers and media students."},
]

_BY_ID: dict = {t["id"]: t for t in CATALOG}


def get_template(template_id: int) -> Optional[dict]:
    return _BY_ID.get(template_id)


def get_templates_by_category(category: str) -> list:
    return [t for t in CATALOG if t["category"] == category]


def get_template_path(template_id: int) -> str:
    template = get_template(template_id)
    if template and template.get("path"):
        return template["path"]
    return os.path.join(TEMPLATES_DIR, f"template{template_id}", "index.html")


def get_preview_path(template_id: int) -> str:
    return os.path.join(PREVIEWS_DIR, f"template{template_id}.png")


def recommend_portfolio_template(data: dict) -> int:
    """Choose a portfolio layout from the person's stated role and skills."""
    profile = " ".join(
        [
            str(data.get("title", "")),
            str(data.get("bio", "")),
            " ".join(str(skill) for skill in data.get("skills", []) if skill),
        ]
    ).lower()

    if any(word in profile for word in ("photograph", "visual art", "media production")):
        return 30
    if re.search(r"\b(?:ux|ui)\b", profile) or any(
        word in profile for word in ("product design", "user experience")
    ):
        return 28
    if any(word in profile for word in ("research", "academic", "phd", "professor")):
        return 25
    if any(word in profile for word in ("data", "machine learning", "artificial intelligence", " ai")):
        return 27
    if any(word in profile for word in ("software", "developer", "programmer", "engineering")):
        return 22
    if any(word in profile for word in ("artist", "creative", "illustrat", "design")):
        return 24
    return 29


def validate_template_id(template_id: int, expected_category: Optional[str] = None) -> tuple:
    """Returns (is_valid, error_message)."""
    tmpl = get_template(template_id)
    if tmpl is None:
        return False, f"Template {template_id} does not exist. Please choose a number between 1 and 30."
    if expected_category and tmpl["category"] != expected_category:
        cat_label = "business (1-20)" if expected_category == "business" else "portfolio (21-30)"
        return False, f"Template {template_id} is not a {cat_label} template."
    path = get_template_path(template_id)
    if not os.path.exists(path):
        return False, f"Template {template_id} files are missing. Please contact support."
    return True, ""


BUSINESS_IDS = [t["id"] for t in CATALOG if t["category"] == "business"]
PORTFOLIO_IDS = [t["id"] for t in CATALOG if t["category"] == "student_portfolio"]
