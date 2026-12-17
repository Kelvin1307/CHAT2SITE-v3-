import os
import tempfile
import unittest

from renderer3 import render_page
from template_catalog import (
    BUSINESS_IDS,
    CATALOG,
    PORTFOLIO_IDS,
    get_template_path,
    recommend_portfolio_template,
)
from template_chooser import render_record


BUSINESS_DATA = {
    "business_name": "Sample Studio",
    "business_type": "design studio",
    "services": ["Design"],
    "city": "Sample City",
    "email": "hello@example.test",
    "phone": "",
    "projects": [],
    "project_type": "business",
    "brand": {"name": "Sample Studio", "tagline": ""},
    "hero": {"title": "Sample Studio", "subtitle": "Design services", "cta": {"text": "Contact", "link": "#contact"}},
    "about": {"title": "About", "description": "", "features": []},
    "footer": {"about": "", "social": []},
}

PORTFOLIO_DATA = {
    "name": "Alex Example",
    "title": "Software Engineering Student",
    "bio": "Building useful software.",
    "location": "Sample City",
    "email": "alex@example.test",
    "phone": "",
    "linkedin": "",
    "github": "https://github.com/alex",
    "website": "",
    "skills": ["Python", "React"],
    "education": [{"institution": "Example University", "degree": "BSc", "field": "Computing"}],
    "experience": [],
    "projects": [{"name": "Portfolio app", "description": "A student project.", "url": "https://example.test/project", "tech": ["Python"]}],
    "certifications": [],
    "awards": [],
    "project_type": "student_portfolio",
}


class PortfolioTemplateTests(unittest.TestCase):
    def test_all_catalog_templates_render(self):
        self.assertEqual(len(BUSINESS_IDS), 20)
        self.assertEqual(len(PORTFOLIO_IDS), 10)
        for entry in CATALOG:
            data = PORTFOLIO_DATA if entry["id"] in PORTFOLIO_IDS else BUSINESS_DATA
            rendered = render_record(data, get_template_path(entry["id"]))
            self.assertIn("</html>", rendered.lower(), f"template {entry['id']}")

    def test_all_portfolio_templates_conditionally_render_projects_and_awards(self):
        for template_id in PORTFOLIO_IDS:
            data = {
                **PORTFOLIO_DATA,
                "projects": [{"name": "resume_project_sentinel", "description": "", "url": "", "tech": []}],
                "awards": ["resume_award_sentinel"],
            }
            rendered = render_record(data, get_template_path(template_id))
            self.assertIn("resume_project_sentinel", rendered.lower(), template_id)
            self.assertIn("resume_award_sentinel", rendered.lower(), template_id)

            data["projects"] = []
            data["awards"] = []
            rendered_without_sections = render_record(data, get_template_path(template_id))
            self.assertNotIn("resume_project_sentinel", rendered_without_sections.lower(), template_id)
            self.assertNotIn("resume_award_sentinel", rendered_without_sections.lower(), template_id)

    def test_business_pages_preserve_template_sections_and_sanitize_links(self):
        for template_id in BUSINESS_IDS:
            rendered = render_record(BUSINESS_DATA, get_template_path(template_id))
            self.assertNotIn('href="#"', rendered, f"template {template_id}")

        rendered = render_record(BUSINESS_DATA, get_template_path(10))
        self.assertIn('id="testimonials"', rendered)
        self.assertIn('id="highlights"', rendered)
        self.assertIn("500+", rendered)
        self.assertIn("Alex Johnson", rendered)
        self.assertIn("💪", rendered)
        self.assertNotIn("{{", rendered)
        self.assertNotIn("{%", rendered)

    def test_business_projects_only_link_to_valid_user_urls(self):
        data = {
            **BUSINESS_DATA,
            "projects": [
                {"name": "No link", "description": "User-provided work.", "url": ""},
                {"name": "Unsafe link", "description": "", "url": "javascript:alert(1)"},
                {"name": "External link", "description": "", "url": "https://example.test/work"},
            ],
        }
        rendered = render_record(data, get_template_path(20))
        self.assertIn("No link", rendered)
        self.assertIn("Unsafe link", rendered)
        self.assertNotIn("href=\"javascript:", rendered)
        self.assertIn('href="https://example.test/work"', rendered)
        self.assertNotIn('href="#"', rendered)

    def test_portfolio_auto_selection_stays_in_portfolio_category(self):
        self.assertEqual(recommend_portfolio_template(PORTFOLIO_DATA), 22)
        with tempfile.TemporaryDirectory() as output_dir:
            build_dir = render_page(
                PORTFOLIO_DATA,
                output_dir=output_dir,
                project_type="student_portfolio",
            )
            self.assertEqual(os.path.abspath(build_dir), os.path.abspath(output_dir))
            self.assertTrue(os.path.isfile(os.path.join(output_dir, "index.html")))
            with open(os.path.join(build_dir, "styles.css"), encoding="utf-8") as file:
                rendered_css = file.read()
            with open(os.path.join(get_template_path(22).replace("index.html", "styles.css")), encoding="utf-8") as file:
                expected_css = file.read()
            self.assertEqual(rendered_css, expected_css)

    def test_all_portfolio_builds_include_interaction_assets(self):
        with tempfile.TemporaryDirectory() as output_dir:
            for template_id in PORTFOLIO_IDS:
                build_dir = render_page(
                    PORTFOLIO_DATA,
                    output_dir=os.path.join(output_dir, str(template_id)),
                    template_id=template_id,
                    project_type="student_portfolio",
                )
                html_path = os.path.join(build_dir, "index.html")
                with open(html_path, encoding="utf-8") as file:
                    rendered = file.read()

                self.assertTrue(os.path.isfile(os.path.join(build_dir, "script.js")), template_id)
                self.assertTrue(os.path.isfile(os.path.join(build_dir, "portfolio-effects.css")), template_id)
                self.assertIn('href="portfolio-effects.css"', rendered, template_id)
                self.assertTrue(
                    'src="script.js"' in rendered or 'src="portfolio-effects.js"' in rendered,
                    template_id,
                )
                self.assertNotIn('class="nav-resume"', rendered, template_id)
                self.assertFalse(os.path.isfile(os.path.join(build_dir, "resume.txt")), template_id)
                with open(os.path.join(build_dir, "portfolio-effects.css"), encoding="utf-8") as file:
                    effects_css = file.read()
                with open(os.path.join(build_dir, "portfolio-effects.js"), encoding="utf-8") as file:
                    effects_js = file.read()
                self.assertIn("header.motion-nav-host", effects_css, template_id)
                self.assertIn(".motion-cursor-ring", effects_css, template_id)
                self.assertIn("motion-pointer-glow", effects_js, template_id)

    def test_portfolio_navigation_shows_click_to_call_phone_and_resume_download(self):
        data = {
            **PORTFOLIO_DATA,
            "phone": "+1 (555) 123-4567",
        }
        with tempfile.TemporaryDirectory() as output_dir:
            build_dir = render_page(
                data,
                output_dir=output_dir,
                template_id=24,
                project_type="student_portfolio",
                resume_pdf=b"%PDF-1.7\noriginal uploaded resume",
            )

            with open(os.path.join(build_dir, "index.html"), encoding="utf-8") as file:
                rendered = file.read()
            with open(os.path.join(build_dir, "resume.pdf"), "rb") as file:
                resume_pdf = file.read()

        self.assertIn('href="tel:+15551234567"', rendered)
        self.assertIn("+1 (555) 123-4567", rendered)
        self.assertIn('href="resume.pdf" download="resume.pdf"', rendered)
        self.assertEqual(resume_pdf, b"%PDF-1.7\noriginal uploaded resume")

    def test_resume_download_is_omitted_when_no_uploaded_pdf_exists(self):
        with tempfile.TemporaryDirectory() as output_dir:
            with open(os.path.join(output_dir, "resume.txt"), "w", encoding="utf-8") as file:
                file.write("obsolete generated resume")
            build_dir = render_page(
                PORTFOLIO_DATA,
                output_dir=output_dir,
                template_id=24,
                project_type="student_portfolio",
            )

            with open(os.path.join(build_dir, "index.html"), encoding="utf-8") as file:
                rendered = file.read()

        self.assertNotIn('class="nav-resume"', rendered)
        self.assertFalse(os.path.exists(os.path.join(build_dir, "resume.pdf")))
        self.assertFalse(os.path.exists(os.path.join(build_dir, "resume.txt")))

    def test_featured_portfolio_has_conditional_demo_links_and_award_cards(self):
        data = {
            **PORTFOLIO_DATA,
            "projects": [
                {"name": "Linked project", "description": "Has a real demo.", "url": "https://example.test/demo", "tech": []},
                {"name": "Unlinked project", "description": "No demo URL was provided.", "url": "", "tech": []},
            ],
            "certifications": [{"name": "Cloud Certificate", "issuer": "Example Academy"}],
            "awards": [{"title": "Design Prize", "issuer": "Student Showcase"}],
        }
        rendered = render_record(data, get_template_path(21))

        self.assertIn('href="https://example.test/demo" class="project-launch"', rendered)
        self.assertEqual(rendered.count('class="project-launch"'), 1)
        self.assertIn("Unlinked project", rendered)
        self.assertEqual(rendered.count('<article class="cert-item">'), 2)
        self.assertIn("Student Showcase", rendered)
        self.assertIn('class="contact-cards"', rendered)
        self.assertIn('class="footer-inner"', rendered)


if __name__ == "__main__":
    unittest.main()
