"""Render Alertmanager JSON (valid YAML) without exposing notification credentials."""
import argparse
import json
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import urlsplit


def read_environment(path):
    values = {}
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("\"'")
    return values


def configuration(values, webhook, *, allow_unconfigured=False):
    receiver = {"name": "operator"}
    address = values.get("ALERT_EMAIL_TO", "")
    if address:
        for item in (address, values.get("SMTP_FROM", "")):
            if "@" not in parseaddr(item)[1] or "\r" in item or "\n" in item:
                raise ValueError("Enter valid alert recipient and sender addresses")
        # Alertmanager's email notifier uses STARTTLS; implicit TLS SMTP must use a relay.
        if values.get("SMTP_STARTTLS", "true") != "true" or values.get("SMTP_SSL", "false") == "true":
            raise ValueError("Email alerts require a STARTTLS SMTP relay; implicit TLS is unsupported here")
        host = values.get("SMTP_HOST", "")
        port = int(values.get("SMTP_PORT", "587"))
        if not host or any(char in host for char in "\r\n/ ") or not 1 <= port <= 65535:
            raise ValueError("Configure the exact SMTP relay host and port")
        email = {"to": address, "from": values["SMTP_FROM"], "smarthost": f"{host}:{port}",
                 "require_tls": True, "send_resolved": True}
        if values.get("SMTP_USERNAME"):
            email.update(auth_username=values["SMTP_USERNAME"], auth_password_file="/run/secrets/smtp_password")
        receiver["email_configs"] = [email]
    if webhook:
        url = urlsplit(webhook)
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.fragment or any(c.isspace() for c in webhook):
            raise ValueError("The generic alert webhook must be an HTTPS URL without embedded credentials or fragment")
        receiver["webhook_configs"] = [{"url_file": "/run/secrets/alert_webhook_url", "send_resolved": True, "timeout": "10s", "http_config": {"follow_redirects": False}}]
    if len(receiver) == 1 and not allow_unconfigured:
        raise ValueError("Set ALERT_EMAIL_TO or the alert_webhook_url secret before enabling notifications")
    return {"global": {"resolve_timeout": "5m"},
            "route": {"receiver": "operator", "group_by": ["alertname"], "group_wait": "15s", "group_interval": "5m", "repeat_interval": "4h"},
            "receivers": [receiver]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=Path(".env.production"))
    parser.add_argument("--allow-unconfigured", action="store_true", help="Only for offline preparation; public-launch preflight rejects an empty receiver")
    args = parser.parse_args()
    values = read_environment(args.env_file)
    root = Path(values.get("RUNTIME_DIR", ".runtime/production"))
    webhook = (root / "alert_webhook_url").read_text().strip()
    document = configuration(values, webhook, allow_unconfigured=args.allow_unconfigured)
    root.mkdir(parents=True, exist_ok=True)
    target = root / "alertmanager_config"
    with target.open("w", encoding="utf-8") as output:
        json.dump(document, output, ensure_ascii=False)
    target.chmod(0o600)
    print("Alert configuration rendered. External delivery must still be tested explicitly.")


if __name__ == "__main__":
    main()
