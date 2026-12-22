"""Generate new production-only secrets; never overwrite existing files."""
import argparse
import secrets
from pathlib import Path
from cryptography.fernet import Fernet

parser = argparse.ArgumentParser()
parser.add_argument("--directory", type=Path, default=Path(".runtime/production"))
args = parser.parse_args()
args.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
for name, raw in {
    "signer_token": secrets.token_urlsafe(48).encode(),
    "signer_master_key": Fernet.generate_key(),
    "auth_code_secret": secrets.token_urlsafe(48).encode(),
    "metrics_token": secrets.token_urlsafe(48).encode(),
    "backup_key": Fernet.generate_key(),
    "anthropic_api_key": b"",
    "deepseek_api_key": b"",
    "alert_webhook_url": b"",
}.items():
    path = args.directory / name
    if not path.exists():
        with path.open("xb") as output:
            output.write(raw)
        path.chmod(0o600)
print("Production secrets prepared. Supply anchor_key and smtp_password separately, protect backup_key off-host.")
