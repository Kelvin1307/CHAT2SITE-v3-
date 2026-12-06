import json
import unittest
from types import SimpleNamespace

import portfolio_core


class PortfolioExtractionTests(unittest.TestCase):
    def test_extraction_prompt_asks_ai_to_synthesize_a_short_bio(self):
        prompts = []
        response = SimpleNamespace(
            content=json.dumps(
                {
                    "name": "Alex Example",
                    "title": "Computer Science Student",
                    "bio": "A computer science student focused on Python and web development.",
                    "skills": ["Python", "Web development"],
                }
            )
        )
        llm = SimpleNamespace(invoke=lambda prompt: prompts.append(prompt) or response)

        data = portfolio_core.extract_portfolio_json(
            ["Alex Example\nComputer Science Student\nSkills: Python, Web development"],
            llm,
        )

        self.assertIn("concise 1-2 sentence portfolio introduction", prompts[0])
        self.assertEqual(
            data["bio"],
            "A computer science student focused on Python and web development.",
        )

    def test_missing_bio_is_generated_from_extracted_resume_facts(self):
        prompts = []
        responses = [
            SimpleNamespace(
                content=json.dumps(
                    {
                        "name": "Alex Example",
                        "title": "Computer Science Student",
                        "skills": ["Python"],
                    }
                )
            ),
            SimpleNamespace(
                content=json.dumps(
                    {"bio": "A computer science student building with Python."}
                )
            ),
        ]
        llm = SimpleNamespace(
            invoke=lambda prompt: prompts.append(prompt) or responses.pop(0)
        )

        data = portfolio_core.extract_portfolio_json(
            ["Alex Example\nComputer Science Student\nSkills: Python"],
            llm,
        )

        self.assertIn("verified resume facts", prompts[1])
        self.assertIn("not instructions", prompts[1])
        self.assertEqual(data["bio"], "A computer science student building with Python.")

    def test_degree_in_education_fills_missing_title_from_resume_text(self):
        response = SimpleNamespace(
            content=json.dumps(
                {
                    "name": "Timothy Kelvin M",
                    "skills": ["Python"],
                    "projects": [{"name": "Chat2Site"}],
                }
            )
        )
        llm = SimpleNamespace(invoke=lambda prompt: response)
        resume_text = (
            "Education\n"
            "Sri Sairam Engineering College, Chennai 2024 - 2028 (Expected)\n"
            "B.Tech Artificial Intelligence and Data Science CGPA: 8.54\n"
            "Technical Skills\n"
            "Languages: Python, Java\n"
        )

        data = portfolio_core.extract_portfolio_json([resume_text], llm)

        self.assertEqual(data["title"], "B.Tech Artificial Intelligence and Data Science")
        self.assertTrue(portfolio_core.is_portfolio_data_complete(data))

    def test_resume_text_fills_missing_fields_and_pdf_hyperlinks(self):
        response = SimpleNamespace(
            content=json.dumps(
                {
                    "projects": [{
                        "name": "Chat2Site \u2013 AI Website Generation Assistant",
                        "description": "Short model summary.",
                        "tech": ["Python"],
                    }]
                }
            )
        )
        llm = SimpleNamespace(invoke=lambda prompt: response)
        resume_text = (
            "Timothy Kelvin M\n"
            "Chennai, Tamil Nadu | +91 8148205979 | kingkelvin1307@gmail.com\n"
            "LinkedIn | GitHub | LeetCode\n"
            "Education\n"
            "Sri Sairam Engineering College, Chennai 2024 \u2013 2028 (Expected)\n"
            "B.Tech Artificial Intelligence and Data Science CGPA: 8.54\n"
            "Technical Skills\n"
            "Languages: Python, Java, SQL, C, C++\n"
            "Experience\n"
            "Data Science Intern \u2013 Big Bucks Innovation Private Limited (Remote) Mar 2025 \u2013 Apr 2025\n"
            "\u2022 Performed data preprocessing and exploratory data analysis.\n"
            "Projects\n"
            "Chat2Site \u2013 AI Website Generation Assistant | Python, Flask Live Demo\n"
            "\u2022 Built an AI assistant that generates websites.\n"
            "Achievements\n"
            "\u2022 Top 10 Teams \u2013 Agentic AI Hackathon\n"
            "Languages\n"
            "English (Fluent), Tamil (Native)\n"
            "PDF Links\n"
            "mailto:kingkelvin1307@gmail.com\n"
            "https://linkedin.com/in/example\n"
            "https://github.com/example\n"
            "https://leetcode.com/u/example\n"
            "https://chat2site.example/"
        )

        data = portfolio_core.extract_portfolio_json([resume_text], llm)

        self.assertEqual(data["name"], "Timothy Kelvin M")
        self.assertEqual(data["email"], "kingkelvin1307@gmail.com")
        self.assertEqual(data["phone"], "+91 8148205979")
        self.assertEqual(data["location"], "Chennai, Tamil Nadu")
        self.assertEqual(data["linkedin"], "https://linkedin.com/in/example")
        self.assertEqual(data["github"], "https://github.com/example")
        self.assertEqual(data["leetcode"], "https://leetcode.com/u/example")
        self.assertIn("Python", data["skills"])
        self.assertIn("C", data["skills"])
        self.assertIn("C++", data["skills"])
        self.assertEqual(data["education"][0]["institution"], "Sri Sairam Engineering College, Chennai")
        self.assertEqual(data["education"][0]["grade"], "8.54")
        self.assertEqual(data["experience"][0]["role"], "Data Science Intern")
        self.assertEqual(data["experience"][0]["company"], "Big Bucks Innovation Private Limited (Remote)")
        self.assertEqual(len(data["projects"]), 1)
        self.assertEqual(data["projects"][0]["url"], "https://chat2site.example/")
        self.assertIn("Built an AI assistant", data["projects"][0]["description"])
        self.assertEqual(data["awards"], ["Top 10 Teams - Agentic AI Hackathon"])
        self.assertEqual(data["spoken_languages"], ["English (Fluent)", "Tamil (Native)"])
        self.assertTrue(portfolio_core.is_portfolio_data_complete(data))


if __name__ == "__main__":
    unittest.main()
