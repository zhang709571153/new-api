import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_dc9_field_completeness as audit_module


class TestDC9FieldCompleteness(unittest.TestCase):
    """Read-only integration check for the frozen DC9 replay.

    CI environments without the frozen snapshot skip this test. The release
    workspace contains the snapshot and preview database, so the test gives a
    repeatable guard against silently dropping an envelope row or changing a
    payer/actor mapping.
    """

    def test_authoritative_preview_is_field_complete(self) -> None:
        snapshot = audit_module.DEFAULT_SNAPSHOT
        # The current field-closure proof runs on the isolated authoritative
        # replay copy. Keep the historical preview as a fallback for older
        # workspaces, but never make a stale preview look like the final replay.
        replay_target = Path(__file__).resolve().parent / "artifacts" / "dc9-history-compat-rehearsal.db"
        target = replay_target if replay_target.exists() else audit_module.DEFAULT_TARGET
        history = audit_module.DEFAULT_HISTORY
        if not (snapshot.exists() and target.exists() and history.exists()):
            self.skipTest("DC9 frozen snapshot is not present in this environment")
        report = audit_module.audit(snapshot, target, history)
        self.assertTrue(report["passed"], json.dumps(report, ensure_ascii=False, indent=2))
        self.assertEqual(report["counts"]["team_members"]["removed_archived"], 15)
        self.assertEqual(report["counts"]["team_invites"]["closed_or_expired_archived"], 1)
        self.assertEqual(report["counts"]["key_scopes"]["semantic_mismatches"], 0)
        self.assertEqual(report["counts"]["orders"]["provider_payload_leaks"], 0)


if __name__ == "__main__":
    unittest.main()
