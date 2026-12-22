import json
import tempfile
import unittest
from pathlib import Path

from scripts.record_backup_failure import record_failure


class ServiceTerminationTest(unittest.TestCase):
    def test_success_does_not_override_original_result(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "status.json"
            record_failure({"status_file": str(path)}, "success")
            self.assertFalse(path.exists())

    def test_oom_marks_failure_but_retains_previous_success(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "status.json"
            path.write_text(json.dumps({"last_attempt_at": 200, "last_success_at": 100, "last_remote_success_at": 100, "in_progress": True}))
            record_failure({"status_file": str(path)}, "oom-kill")
            value = json.loads(path.read_text())
            self.assertTrue(value["failed"])
            self.assertFalse(value["in_progress"])
            self.assertEqual(value["last_success_at"], 100)
            self.assertEqual(value["failure_stage"], "service_termination")

    def test_handled_failure_retains_precise_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "status.json"
            path.write_text(json.dumps({"failed": True, "in_progress": False, "failure_stage": "remote_verify"}))
            record_failure({"status_file": str(path)}, "exit-code")
            self.assertEqual(json.loads(path.read_text())["failure_stage"], "remote_verify")
