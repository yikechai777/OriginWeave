"""Validate explicit production settings without printing secrets. Run from project root."""
import argparse
import json
import re
import time
from decimal import Decimal, InvalidOperation
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import urlparse

from cryptography.fernet import Fernet

parser = argparse.ArgumentParser()
parser.add_argument("--env-file", type=Path, default=Path(".env.production"))
parser.add_argument("--launch", action="store_true", help="Require notification configuration and a recent verified off-host backup")
args = parser.parse_args()
values = {}
for line in args.env_file.read_text(encoding="utf-8-sig").splitlines():
    line = line.strip()
    if not line or line.startswith("#"):
        continue
    key, value = line.split("=", 1)
    values[key.strip()] = value.strip().strip("\"'")
required = ("PUBLIC_HOST", "TLS_EMAIL", "POSTGRES_PASSWORD", "ANCHOR_RPC_URL", "ANCHOR_CHAIN_LABEL", "ANCHOR_CONTRACT_ADDRESS", "SMTP_HOST", "SMTP_FROM")
for key in required:
    if not values.get(key):
        raise SystemExit(f"Missing production setting: {key}")
host = values["PUBLIC_HOST"]
if not re.fullmatch(r"[A-Za-z0-9.-]+", host) or "." not in host or host in {"localhost", "example.com"} or host.endswith(".example.com"):
    raise SystemExit("PUBLIC_HOST must be your real DNS hostname, without a scheme, port or path")
if not re.fullmatch(r"[0-9a-fA-F]{64,}", values["POSTGRES_PASSWORD"]):
    raise SystemExit("POSTGRES_PASSWORD must contain at least 64 random hexadecimal characters")
if urlparse(values["ANCHOR_RPC_URL"]).scheme != "https":
    raise SystemExit("Production ANCHOR_RPC_URL must use HTTPS")
if not re.fullmatch(r"0x[0-9a-fA-F]{40}", values["ANCHOR_CONTRACT_ADDRESS"]):
    raise SystemExit("Set the exact deployed ANCHOR_CONTRACT_ADDRESS")
for name in ("TLS_EMAIL", "SMTP_FROM"):
    if "@" not in parseaddr(values[name])[1]:
        raise SystemExit(f"Invalid mail address setting: {name}")
if values.get("SMTP_STARTTLS", "true") != "true" and values.get("SMTP_SSL", "false") != "true":
    raise SystemExit("Production SMTP must enable STARTTLS or SSL")
root = Path(values.get("RUNTIME_DIR", ".runtime/production"))
for secret_name in ("anthropic_api_key", "deepseek_api_key"):
    if not (root / secret_name).is_file():
        raise SystemExit(f"Missing runtime secret file: {secret_name} (may be empty when unused)")
provider = values.get("LLM_PROVIDER", "mock")
if provider not in ("mock", "anthropic", "deepseek"):
    raise SystemExit("LLM_PROVIDER must be mock, anthropic or deepseek")
if provider == "deepseek" and not (root / "deepseek_api_key").is_file():
    raise SystemExit("Missing runtime secret file: deepseek_api_key")
if provider in ("anthropic", "deepseek"):
    secret_name = "deepseek_api_key" if provider == "deepseek" else "anthropic_api_key"
    if not (root / secret_name).read_bytes().strip():
        raise SystemExit("Real AI requires a nonempty provider key secret")
    for name in ("AI_INPUT_USD_PER_MILLION_TOKENS", "AI_OUTPUT_USD_PER_MILLION_TOKENS", "AI_DAILY_BUDGET_MICROUSD"):
        try:
            number = Decimal(values.get(name, "0"))
            if not number.is_finite() or number <= 0 or (name == "AI_DAILY_BUDGET_MICROUSD" and number != number.to_integral_value()):
                raise ValueError
        except (InvalidOperation, ValueError):
            raise SystemExit(f"Real AI requires a positive explicit value: {name}") from None
for name in ("signer_token", "signer_master_key", "anchor_key", "metrics_token", "auth_code_secret", "smtp_password"):
    if not (root / name).is_file():
        raise SystemExit(f"Missing runtime secret file: {name}")
if values.get("SMTP_USERNAME") and not (root / "smtp_password").read_bytes().strip():
    raise SystemExit("SMTP_USERNAME requires a nonempty smtp_password runtime secret")
for name in ("signer_token", "metrics_token", "auth_code_secret"):
    if len((root / name).read_bytes().strip()) < 32:
        raise SystemExit(f"Secret must contain at least 32 bytes: {name}")
Fernet((root / "signer_master_key").read_bytes().strip())
key = (root / "anchor_key").read_text().strip()
if not re.fullmatch(r"(?:0x)?[0-9a-fA-F]{64}", key):
    raise SystemExit("anchor_key must contain the worker wallet private key")
for name in ("ANCHOR_MAX_GAS_PRICE_WEI", "ANCHOR_MAX_TRANSACTION_FEE_WEI", "ANCHOR_DAILY_TRANSACTION_LIMIT", "ANCHOR_DAILY_FEE_BUDGET_WEI", "ANCHOR_MIN_BALANCE_WEI"):
    if not re.fullmatch(r"[0-9]+", values.get(name, "0")):
        raise SystemExit(f"Chain policy must be a nonnegative integer: {name}")
if values.get("ANCHOR_LOCAL_FEE_EXEMPTION", "false") != "false":
    raise SystemExit("Production must not enable local chain fee exemption")
if args.launch:
    from configure_alerts import configuration

    try:
        webhook = (root / "alert_webhook_url").read_text().strip()
        expected = configuration(values, webhook)
        if json.loads((root / "alertmanager_config").read_text()) != expected:
            raise ValueError
    except (OSError, ValueError, KeyError):
        raise SystemExit("Render a configured notification receiver with scripts/configure_alerts.py before launch") from None
    try:
        status_path = Path(values.get("BACKUP_STATUS_DIR", ".runtime/production/backup-status")) / "status.json"
        status = json.loads(status_path.read_text())
        if status.get("schema_version") != 1 or status.get("failed") is not False or status.get("in_progress") is not False or status.get("remote_verified") is not True:
            raise ValueError
        for field in ("last_success_at", "last_remote_success_at"):
            stamp = status[field]
            if type(stamp) not in (int, float) or not 0 <= time.time() - stamp <= 93600:
                raise ValueError
    except (OSError, ValueError, TypeError, KeyError):
        raise SystemExit("Launch requires a successful verified off-host backup in the configured status directory within 26 hours") from None
print("Production configuration format and secret files verified. DNS, SMTP delivery and chain access still require live checks.")
