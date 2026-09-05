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


class GroundTruthDatabaseTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
