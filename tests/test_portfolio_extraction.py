import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import portfolio_core


class PortfolioExtractionTests(unittest.TestCase):
    def test_pdf_extraction_prefers_reading_order_from_pdfplumber(self):
        fallback_page = MagicMock()
        fallback_page.extract_text.return_value = "misordered fallback text"
        fallback_page.get.return_value = []
        reader = SimpleNamespace(is_encrypted=False, pages=[fallback_page])

        layout_page = MagicMock()
        layout_page.extract_text.return_value = "Corrected reading order"
        pdf_context = MagicMock()
        pdf_context.__enter__.return_value = SimpleNamespace(pages=[layout_page])

        with patch("pypdf.PdfReader", return_value=reader), patch(
            "pdfplumber.open", return_value=pdf_context
        ):
            text, error = portfolio_core.validate_and_extract_pdf(
                SimpleNamespace(getvalue=lambda: b"%PDF-1.7\nmock")
            )

        self.assertIsNone(error)
        self.assertEqual(text, "Corrected reading order")
        fallback_page.extract_text.assert_not_called()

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

        self.assertIn("resumes and chat conversations", prompts[0])
        self.assertIn("directly states skills in conversation", prompts[0])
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
                    "location": "Chennai",
                    "email": "timothy@example.test",
                    "skills": ["Python", "Java", "SQL"],
                    "projects": [{"name": "Chat2Site"}],
                }
            )
        )
        llm = SimpleNamespace(invoke=lambda prompt: response)
        resume_text = (
            "Timothy Kelvin M\n"
            "Chennai | timothy@example.test\n"
            "Education\n"
            "Sri Sairam Engineering College, Chennai 2024 - 2028 (Expected)\n"
            "B.Tech Artificial Intelligence and Data Science CGPA: 8.54\n"
            "Technical Skills\n"
            "Languages: Python, Java, SQL\n"
        )

        data = portfolio_core.extract_portfolio_json([resume_text], llm)

        self.assertEqual(data["title"], "Artificial Intelligence and Data Science Student")
        self.assertTrue(portfolio_core.is_portfolio_data_complete(data))

    def test_portfolio_readiness_requires_all_compulsory_fields(self):
        complete_data = {
            "name": "Alex Example",
            "location": "Toronto",
            "email": "alex@example.test",
            "education": [{"institution": "Example University"}],
            "projects": [{"name": "Portfolio Builder"}],
            "skills": ["Python", "Writing", "Teamwork"],
        }

        self.assertTrue(portfolio_core.is_portfolio_data_complete(complete_data))
        self.assertEqual(portfolio_core.portfolio_missing_required_fields(complete_data), [])

        two_skills = dict(complete_data)
        two_skills["skills"] = ["Python", "Writing"]
        self.assertFalse(portfolio_core.is_portfolio_data_complete(two_skills))

        for field in ("name", "location", "education", "projects", "skills"):
            incomplete_data = dict(complete_data)
            incomplete_data[field] = []
            if field in ("name", "location"):
                incomplete_data[field] = ""
            self.assertFalse(
                portfolio_core.is_portfolio_data_complete(incomplete_data),
                field,
            )

        for field in ("email", "phone", "linkedin", "github", "website"):
            contact_data = dict(complete_data)
            for contact_field in ("email", "phone", "linkedin", "github", "website"):
                contact_data.pop(contact_field, None)
            contact_data[field] = "contact"
            self.assertTrue(portfolio_core.is_portfolio_data_complete(contact_data), field)

    def test_optional_details_prompt_skips_projects_and_skills_above_thresholds(self):
        data = {
            "projects": [{"name": "One"}, {"name": "Two"}],
            "skills": ["Python", "Writing", "Teamwork", "Design"],
        }

        prompt = portfolio_core.portfolio_optional_details_prompt(data)

        self.assertIn("experience", prompt)
        self.assertIn("awards", prompt)
        self.assertNotIn("another project", prompt)
        self.assertNotIn("additional skills", prompt)

        duplicate_data = {
            "projects": [{"name": "One"}, {"name": "one"}],
            "skills": ["Python", "python", "Writing", "Teamwork"],
        }
        duplicate_prompt = portfolio_core.portfolio_optional_details_prompt(duplicate_data)
        self.assertIn("another project", duplicate_prompt)
        self.assertIn("additional skills", duplicate_prompt)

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

    def test_wrapped_award_lines_remain_one_award_each(self):
        data = portfolio_core._parse_resume_text(
            "Awards\n"
            "Won First Prize in the science event\n"
            "organized by the college.\n"
            "Secured Second Position in the poster event\n"
            "during the annual celebration.\n"
        )

        self.assertEqual(len(data["awards"]), 2)
        self.assertIn("organized by the college", data["awards"][0])
        self.assertIn("during the annual celebration", data["awards"][1])

    def test_encoded_award_bullets_split_entries_on_the_same_line(self):
        data = portfolio_core._parse_resume_text(
            "Awards\n"
            "(cid:127) Won First Prize in the science event "
            "(cid:127) Secured Second Position in the poster event\n"
        )

        self.assertEqual(len(data["awards"]), 2)

    def test_resume_sections_and_entries_are_extracted_from_resume_layout(self):
        response = SimpleNamespace(
            content=json.dumps(
                {
                    "name": "3rd-year B.Tech student in Artificial Intelligence and Data Science with basic skills in Python",
                    "title": "1) Sri Sairam Engineering College, Chennai, Tamil Nadu, B.Tech in Artificial Intelligence and Data Science",
                    "education": [{"institution": "1M1B in collaboration with IBM SkillsBuild"}],
                    "experience": [{
                        "company": "candidate@example.test • www.linkedin.com/in/candidate • +91 9000000000 • Flat no.-301, Chennai",
                        "role": "COLLEGE STUDENT AI for Sustainability Virtual Intern",
                        "duration": "Dec 2025 - Jan 2026",
                        "description": "",
                    }],
                    "projects": [{"name": "SevaBot; Artify; Online Job Portal; Movie Recommendation Website; MusicFlow"}],
                }
            )
        )
        llm = SimpleNamespace(invoke=lambda prompt: response)
        resume_text = (
            "Candidate Example\n"
            "COLLEGE STUDENT\n"
            "candidate@example.test • www.linkedin.com/in/candidate\n"
            "+91 9000000000 • Flat no.-301, Example Apartments, Chennai - 600066\n"
            "SUMMARY\n"
            "3rd-year B.Tech student in Artificial Intelligence and Data Science with basic skills in Python, Prolog, and C, and foundational experience in AI and data analysis. Seeking hands-on learning through projects, internships, and technology events.\n"
            "WORK EXPERIENCE\n"
            "AI for Sustainability Virtual Intern Dec 2025 – Jan 2026\n"
            "1M1B (One Million for One Billion) in collaboration with IBM SkillsBuild | Supported by AICTE\n"
            "• Applied Artificial Intelligence concepts to analyze real-world challenges.\n"
            "• Developed solutions using Agentic AI concepts and Retrieval-Augmented Generation systems.\n"
            "• Prepared presentations and analytical reports explaining AI solutions and their potential real-world impact.\n"
            "EDUCATION\n"
            "1) Sri Sairam Engineering College, Chennai, Tamil Nadu, B.Tech in Artificial Intelligence and Data Science\n"
            "CGPA: 8.94 ; Cumulative GPA: 9.15\n"
            "Completion Time: Expected May 2028\n"
            "2) Scholars Home International School, Greater Noida, Uttar Pradesh, Higher Secondary\n"
            "Percentage: 92.8%\n"
            "Completion Time: March 2024\n"
            "3) Ursuline Convent Senior Secondary School, Greater Noida, Uttar Pradesh, Secondary\n"
            "Percentage: 96.6%\n"
            "Completion Time: March 2022\n"
            "TECHNICAL CERTIFIACTION\n"
            "NPTEL: Design Thinking - A Primer, United Nations Sustainable Development Goals, Learning Analytics Tools, Developing Soft Skills and Personality, Introduction to Industry 4.0 and Industrial Internet of Things, Forests and their Management\n"
            "CISCO: Networking Basics, Introduction to Modern AI\n"
            "IBM SkillsBuild: AI Literacy, Make Agentic AI Work for You, 1M1B Think Beyond: Shape Future with Intelligence\n"
            "MongoDB: MongoDB Basics, AI Agents with MongoDB\n"
            "IITB Spoken Tutorial: C and Arduino\n"
            "Udemy: AI in Healthcare, Generative AI in Testing, Master in Digital, Internet and Social Media Marketing, Canva AI, Mastering MySQL, Deep Reinforcement Learning using Python\n"
            "Coursera: Business Analysis & Process Management\n"
            "PROJECTS\n"
            "Live in Lab / Main Project:- SevaBot: AI Based Chatbot for Social Assistance; currently in Prototype Stage\n"
            "AI Mini Project:- Artify: AI based Text to Image Converter\n"
            "Java Mini Project:- Online Job Portal\n"
            "Web Wonders - Workshop on Web Development:- Movie Recommendation Website\n"
            "Audionex Techsprint:- MusicFlow: Navigating the Complexities of Music Distribution\n"
            "SKILLS\n"
            "TECHNICAL: Python, Prolog, C Programming, Machine Learning Basics, Data Analysis, Networking Basics, Web Development Fundamentals, Jupyter Notebook\n"
            "NON - TECHNICAL: Public Speaking, Leadership, Well Presenter, Communicator, Punctuality, Smart Working, Digital Poster Designing\n"
            "CO-CURRICUALR ACTIVITIES\n"
            "Communicator of Sairam UHV Cell\nCurrent Class Representative\nStudent Member of Sairam UBA, YUCI, and IEEE\nVolunteered in Department Symposium, Conference, INNOVA TN Event, etc.\n"
            "ACHIEVEMENTS\n"
            "Won High Commendation Award in Sairam INTRAMUN, for UNEP committee.\n"
            "Won First Prize worth Rs. 1000 in Switchflix event as part of National Science Day Celebration 2025.\n"
            "Won Second Prize worth Rs. 750 in ViralLoLgrithms, as part of IEEE Day Celebration 2025.\n"
            "Secured Second Position in Poster Making event as part of World Student's Day Celebration 2025.\n"
            "Won First Prize overall, school-wise, and class-wise in Sairam 17 in 7 Campaign; net cash prize Rs. 7,750.\n"
            "ADDITIONAL INFORMATION\n"
            "Date of Birth: 18th August 2006\nNationality: Indian\nBlood Group: O +ve\n"
            "Languages Known\nEnglish, Hindi, Malayalam, Tamil\n"
            "Hobbies: Listening Music, Reading Comic Books, Writing Stories\n"
            "PDF Links\nmailto:candidate@example.test\nhttps://www.linkedin.com/in/candidate\n"
        )

        data = portfolio_core.extract_portfolio_json([resume_text], llm)

        self.assertEqual(data["name"], "Candidate Example")
        self.assertEqual(data["title"], "Artificial Intelligence and Data Science Student")
        self.assertIn("3rd-year B.Tech student", data["bio"])
        self.assertEqual(data["email"], "candidate@example.test")
        self.assertEqual(data["phone"], "+91 9000000000")
        self.assertEqual(data["experience"][0]["role"], "AI for Sustainability Virtual Intern")
        self.assertIn("1M1B", data["experience"][0]["company"])
        self.assertNotIn("Flat no.", json.dumps(data))
        self.assertEqual(len(data["education"]), 3)
        self.assertEqual(data["education"][0]["institution"], "Sri Sairam Engineering College, Chennai, Tamil Nadu")
        self.assertEqual(data["education"][0]["year_end"], "2028")
        self.assertEqual(data["education"][1]["degree"], "Higher Secondary")
        self.assertEqual(len(data["projects"]), 5)
        self.assertEqual(data["projects"][0]["name"], "SevaBot: AI Based Chatbot for Social Assistance")
        self.assertIn("Prototype Stage", data["projects"][0]["description"])
        self.assertIn("Movie Recommendation Website", [project["name"] for project in data["projects"]])
        self.assertEqual(len(data["awards"]), 5)
        self.assertTrue(any("High Commendation" in award for award in data["awards"]))
        self.assertEqual(
            data["spoken_languages"],
            ["English", "Hindi", "Malayalam", "Tamil"],
        )
        self.assertNotIn("Communicator of Sairam UHV Cell", data["skills"])
        self.assertNotIn("18th August 2006", json.dumps(data))


if __name__ == "__main__":
    unittest.main()
