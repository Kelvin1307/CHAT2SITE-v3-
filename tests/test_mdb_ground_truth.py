import unittest
from unittest.mock import patch

import mdb


class FakeCollection:
    def __init__(self):
        self.inserted = []
        self.updated = []

    def insert_one(self, doc):
        self.inserted.append(doc)

    def update_one(self, query, update, upsert=False):
        self.updated.append({"query": query, "update": update, "upsert": upsert})


class FakeUsersCollection:
    def __init__(self):
        self.users = []
        self.indexes = []

    def create_index(self, field, **options):
        self.indexes.append((field, options))

    def update_one(self, query, update, upsert=False):
        user = next((item for item in self.users if item.get("google_sub") == query["google_sub"]), None)
        if user is None and upsert:
            user = dict(update.get("$setOnInsert", {}))
            self.users.append(user)
        if user is not None:
            user.update(update.get("$set", {}))

    def find_one(self, query):
        return next((item for item in self.users if item.get("google_sub") == query["google_sub"]), None)


class GroundTruthDatabaseTests(unittest.TestCase):
    def test_create_project_persists_project_type(self):
        fake = FakeCollection()
        with patch.object(mdb, "_projects", return_value=fake):
            project = mdb.create_project(
                "user-123",
                "My Portfolio",
                project_type="student_portfolio",
            )

        self.assertEqual(project["project_type"], "student_portfolio")
        self.assertEqual(fake.inserted[0]["project_type"], "student_portfolio")

    def test_create_project_rejects_unknown_project_type(self):
        with self.assertRaises(ValueError):
            mdb.create_project("user-123", "Invalid", project_type="shop")

    def test_create_session_includes_ground_truth(self):
        fake = FakeCollection()
        with patch.object(mdb, "get_collection", return_value=fake):
            mdb.create_session("session-123", {"status": "started"})

        self.assertEqual(len(fake.inserted), 1)
        self.assertIn("ground_truth", fake.inserted[0])
        self.assertEqual(fake.inserted[0]["ground_truth"], {})

    def test_save_ground_truth_merges_session_fields(self):
        fake = FakeCollection()
        data = {
            "business_name": "Acme Agency",
            "business_type": "agency",
            "city": "Paris",
            "services": ["branding"],
        }

        with patch.object(mdb, "get_collection", return_value=fake):
            mdb.save_ground_truth("session-123", data)

        self.assertEqual(len(fake.updated), 1)
        self.assertEqual(fake.updated[0]["query"], {"session_id": "session-123"})
        self.assertIn("ground_truth", fake.updated[0]["update"]["$set"])
        self.assertEqual(fake.updated[0]["update"]["$set"]["ground_truth"], data)

    def test_google_user_is_reused_by_google_subject(self):
        fake = FakeUsersCollection()
        with patch.object(mdb, "_users", return_value=fake), patch.object(
            mdb, "_google_sub_index_ready", False
        ):
            first = mdb.get_or_create_google_user("google-sub-123", "user@example.com", "Example User")
            second = mdb.get_or_create_google_user("google-sub-123", "new@example.com", "Updated Name")

        self.assertEqual(first["user_id"], second["user_id"])
        self.assertEqual(second["email"], "new@example.com")
        self.assertEqual(second["display_name"], "Updated Name")
        self.assertEqual(fake.indexes, [("google_sub", {"unique": True, "sparse": True})])


if __name__ == "__main__":
    unittest.main()
