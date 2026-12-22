"""Create local runtime secrets without printing their values."""
import base64
import json
import os
import secrets
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1] / ".runtime"
root.mkdir(mode=0o700, exist_ok=True)
for name, value in {
    "signer_token": secrets.token_urlsafe(48),
    "auth_code_secret": secrets.token_urlsafe(48),
    "signer_master_key": base64.urlsafe_b64encode(os.urandom(32)).decode(),
}.items():
    path = root / name
    if not path.exists():
        path.write_text(value, encoding="utf-8")
        path.chmod(0o600)
verification_key = root / "auth_code_secret"
if not verification_key.is_file() or len(verification_key.read_bytes()) < 32:
    raise SystemExit(".runtime/auth_code_secret must be a file containing at least 32 bytes; existing credentials were preserved.")
anchor = root / "anchor_key"
if not anchor.exists():
    value = os.environ.get("ANCHOR_PRIVATE_KEY")
    if not value:
        result = subprocess.run(["docker", "inspect", "opendpp-api"], capture_output=True, check=True)
        entries = json.loads(result.stdout)[0]["Config"]["Env"]
        value = next((entry.split("=", 1)[1] for entry in entries if entry.startswith("ANCHOR_PRIVATE_KEY=")), None)
    if not value:
        raise SystemExit("Set ANCHOR_PRIVATE_KEY to provision the worker signing key.")
    anchor.write_text(value, encoding="utf-8")
    anchor.chmod(0o600)
account = root / "initial-admin.json"
if not account.exists():
    account.write_text(json.dumps({"username": "admin", "password": secrets.token_urlsafe(24)}), encoding="utf-8")
    account.chmod(0o600)
print("Runtime files prepared in .runtime")
