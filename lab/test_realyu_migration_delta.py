import unittest

import realyu_migration_delta as delta


class TestMigrationDelta(unittest.TestCase):
    def test_high_water_and_diff_are_keyed_without_row_payloads(self) -> None:
        base = {
            "meta": [{"server_unix": 100}],
            "users": [{"id": 1, "username": "alice", "password_hash": "secret"}],
            "user_allowed_groups": [{"user_id": 1, "group_id": 2, "group_name": "default"}],
        }
        after = {
            "meta": [{"server_unix": 200}],
            "users": [
                {"id": 1, "username": "alice-updated", "password_hash": "secret"},
                {"id": 2, "username": "bob", "password_hash": "secret-2"},
            ],
            "user_allowed_groups": [],
        }
        high_water = delta.build_high_water(base)
        self.assertEqual(high_water["captured_at"], 100)
        self.assertEqual(high_water["tables"]["users"]["max_id"], 1)
        manifest = delta.diff_snapshots(base, after)
        self.assertEqual(manifest["after_captured_at"], 200)
        self.assertIn("users", manifest["tables"])
        self.assertEqual(manifest["tables"]["users"]["inserted_keys"], ["[2]"])
        self.assertEqual(manifest["tables"]["users"]["updated_keys"], ["[1]"])
        self.assertEqual(manifest["tables"]["user_allowed_groups"]["deleted_keys"], ["[1,2]"])
        self.assertNotIn("password_hash", str(manifest))
        delta.validate_delta_manifest(manifest, base)

    def test_delta_base_hash_and_time_fail_closed(self) -> None:
        base = {"meta": [{"server_unix": 100}], "users": [{"id": 1}]}
        after = {"meta": [{"server_unix": 99}], "users": [{"id": 1}]}
        with self.assertRaises(ValueError):
            delta.diff_snapshots(base, after)
        manifest = {
            "schema_version": delta.SCHEMA_VERSION,
            "base_snapshot_hash": "wrong",
            "after_captured_at": 200,
        }
        with self.assertRaises(ValueError):
            delta.validate_delta_manifest(manifest, base)


if __name__ == "__main__":
    unittest.main()
