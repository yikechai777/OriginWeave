import json
import secrets
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from cryptography.fernet import Fernet

from scripts.configure_alerts import configuration


class ProductionGateTest(unittest.TestCase):
    def test_launch_requires_receiver_and_recent_verified_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("signer_token", "metrics_token", "auth_code_secret"):
                (root / name).write_text(secrets.token_urlsafe(48))
            (root / "signer_master_key").write_bytes(Fernet.generate_key())
            (root / "anchor_key").write_text(secrets.token_hex(32))
            for name in ("smtp_password", "anthropic_api_key", "deepseek_api_key", "alert_webhook_url"):
                (root / name).write_text("")
            status_dir = root / "status"
            status_dir.mkdir()
            values = {"PUBLIC_HOST": "opscheck.invalid", "TLS_EMAIL": "operator@example.com",
                      "POSTGRES_PASSWORD": secrets.token_hex(32), "ANCHOR_RPC_URL": "https://rpc.invalid",
                      "ANCHOR_CHAIN_LABEL": "offline-check", "ANCHOR_CONTRACT_ADDRESS": "0x" + "1" * 40,
                      "SMTP_HOST": "smtp.invalid", "SMTP_FROM": "accounts@example.com",
                      "RUNTIME_DIR": root.as_posix(), "BACKUP_STATUS_DIR": status_dir.as_posix()}
            env = root / "test.env"

            def run(launch=True):
                env.write_text("\n".join(key + "=" + value for key, value in values.items()))
                return subprocess.run([sys.executable, "scripts/check_production.py", "--env-file", str(env), *(["--launch"] if launch else [])], capture_output=True, text=True)

            self.assertEqual(run(False).returncode, 0)
            values["SMTP_USERNAME"] = "smtp-user"
            self.assertIn("nonempty smtp_password runtime secret", run(False).stderr)
            (root / "smtp_password").write_text(secrets.token_urlsafe(32))
            self.assertEqual(run(False).returncode, 0)
            self.assertIn("notification receiver", run().stderr)
            values["ALERT_EMAIL_TO"] = "operator@example.com"
            (root / "alertmanager_config").write_text(json.dumps(configuration(values, "")))
            self.assertIn("verified off-host backup", run().stderr)
            state = {"schema_version": 1, "failed": False, "in_progress": False, "remote_verified": True,
                     "last_success_at": time.time(), "last_remote_success_at": time.time()}
            (status_dir / "status.json").write_text(json.dumps(state))
            self.assertEqual(run().returncode, 0)
            state["last_remote_success_at"] = time.time() - 100000
            (status_dir / "status.json").write_text(json.dumps(state))
            self.assertNotEqual(run().returncode, 0)
            values["ANCHOR_LOCAL_FEE_EXEMPTION"] = "true"
            self.assertIn("local chain fee exemption", run(False).stderr)
