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

    def find_one(self, query, sort=None):
        matching = [item for item in self.inserted if item.get("user_id") == query.get("user_id")]
        if sort:
            matching.sort(key=lambda item: item.get(sort[0][0]))
        return matching[0] if matching else None


class FakeUsersCollection:
    def __init__(self):
        self.users = [{"user_id": "user-123", "first_project_id": None}]
        self.indexes = []

    def create_index(self, field, **options):
        self.indexes.append((field, options))

    def update_one(self, query, update, upsert=False):
        user = next(
            (
                item for item in self.users
                if item.get("user_id") == query.get("user_id")
                or item.get("google_sub") == query.get("google_sub")
            ),
            None,
        )
        if user is not None and "$or" in query:
            can_update = any(
                (
                    isinstance(condition.get("first_project_id"), dict)
                    and condition["first_project_id"].get("$exists") is False
                    and "first_project_id" not in user
                )
                or (
                    "first_project_id" in condition
                    and condition["first_project_id"] is None
                    and user.get("first_project_id") is None
                )
                for condition in query["$or"]
            )
            if not can_update:
                return type("UpdateResult", (), {"modified_count": 0})()
        modified = 0
        if user is None and upsert:
            user = dict(update.get("$setOnInsert", {}))
            self.users.append(user)
        if user is not None:
            user.update(update.get("$set", {}))
            modified = 1
        return type("UpdateResult", (), {"modified_count": modified})()

    def find_one(self, query, projection=None):
        return next(
            (
                item for item in self.users
                if item.get("user_id") == query.get("user_id")
                or item.get("google_sub") == query.get("google_sub")
            ),
            None,
        )


class FakePaymentsCollection:
    def __init__(self, payment=None):
        self.payment = payment

    def find_one(self, query, sort=None):
        if self.payment and self.payment.get("user_id") == query.get("user_id"):
            return self.payment
        return None


class GroundTruthDatabaseTests(unittest.TestCase):
    def test_create_project_persists_project_type(self):
        fake = FakeCollection()
        users = FakeUsersCollection()
        with (
            patch.object(mdb, "_projects", return_value=fake),
            patch.object(mdb, "_users", return_value=users),
        ):
            project = mdb.create_project(
                "user-123",
                "My Portfolio",
                project_type="student_portfolio",
            )

        self.assertEqual(project["project_type"], "student_portfolio")
        self.assertEqual(fake.inserted[0]["project_type"], "student_portfolio")

    def test_first_project_entitlement_is_account_scoped_and_survives_deletion(self):
        projects = FakeCollection()
        users = FakeUsersCollection()
        with (
            patch.object(mdb, "_projects", return_value=projects),
            patch.object(mdb, "_users", return_value=users),
        ):
            first = mdb.create_project("user-123", "First")
            second = mdb.create_project("user-123", "Second")
            projects.inserted.remove(first)

            self.assertTrue(mdb.is_first_project("user-123", first["project_id"]))
            self.assertFalse(mdb.is_first_project("user-123", second["project_id"]))
            self.assertEqual(users.users[0]["first_project_id"], first["project_id"])

    def test_legacy_payment_history_preserves_eligibility_after_project_deletion(self):
        projects = FakeCollection()
        users = FakeUsersCollection()
        users.users = [{"user_id": "user-123"}]
        old_project_id = "deleted-old-project"
        payments = FakePaymentsCollection({
            "user_id": "user-123",
            "project_id": old_project_id,
        })
        with (
            patch.object(mdb, "_projects", return_value=projects),
            patch.object(mdb, "_users", return_value=users),
            patch.object(mdb, "_publish_payments", return_value=payments),
        ):
            new_project = mdb.create_project("user-123", "After deletion")

            self.assertFalse(
                mdb.is_first_project("user-123", new_project["project_id"])
            )
            self.assertEqual(users.users[0]["first_project_id"], old_project_id)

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
