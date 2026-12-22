"""Deploy the current source as an HTTP demo without a domain or external credentials."""
import argparse
import base64
import ipaddress
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip", required=True, type=ipaddress.IPv4Address)
    parser.add_argument("--port", type=int, default=80)
    parser.add_argument("--bind", type=ipaddress.IPv4Address, default=ipaddress.IPv4Address("0.0.0.0"))
    parser.add_argument("--mail-port", type=int, default=8025)
    parser.add_argument("--project", default="originweave-ip")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or not 1 <= args.mail_port <= 65535:
        parser.error("Ports must be between 1 and 65535")
    root = Path(__file__).resolve().parents[1]
    runtime = root / ".runtime" / "ip-demo"
    runtime.mkdir(parents=True, exist_ok=True, mode=0o700)
    runtime.chmod(0o700)
    for name, value in {
        "signer_token": secrets.token_urlsafe(48),
        "auth_code_secret": secrets.token_urlsafe(48),
        "signer_master_key": base64.urlsafe_b64encode(os.urandom(32)).decode(),
    }.items():
        path = runtime / name
        if not path.exists():
            with path.open("x", encoding="utf-8") as stream:
                stream.write(value)
        path.chmod(0o600)
        if len(path.read_bytes().strip()) < 32:
            raise SystemExit(f"Existing secret is invalid; preserved: {name}")
    env_file = root / ".env.ip-demo"
    previous = {}
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line and not line.startswith("#"):
                key, value = line.split("=", 1)
                previous[key] = value
        if not previous.get("POSTGRES_PASSWORD"):
            raise SystemExit("Existing .env.ip-demo has no database password; preserved")
    origin = f"http://{args.ip}" + (f":{args.port}" if args.port != 80 else "")
    values = {
        "POSTGRES_PASSWORD": previous.get("POSTGRES_PASSWORD", secrets.token_hex(32)),
        "DEMO_PUBLIC_ORIGIN": origin,
        "DEMO_HTTP_PORT": str(args.port),
        "DEMO_BIND_ADDRESS": str(args.bind),
        "DEMO_MAIL_PORT": str(args.mail_port),
    }
    # Validate the existing DSN password before using it. Generated values are hexadecimal.
    if len(values["POSTGRES_PASSWORD"]) != 64 or any(c not in "0123456789abcdef" for c in values["POSTGRES_PASSWORD"]):
        raise SystemExit("Existing database password has an unexpected format; preserved")
    env_file.touch(mode=0o600, exist_ok=True)
    env_file.chmod(0o600)
    env_file.write_text("".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8")
    compose = ["docker", "compose", "--project-name", args.project,
               "--env-file", str(env_file), "-f", str(root / "compose.ip-demo.yml")]
    # Clear inherited deployment variables so the explicit file remains authoritative.
    process_env = {key: value for key, value in os.environ.items() if key not in values}

    def run(*command):
        subprocess.run([*compose, *command], cwd=root, env=process_env, check=True)

    run("config", "--quiet")
    running = subprocess.check_output(
        [*compose, "ps", "--status", "running", "--quiet", "api", "web"],
        cwd=root, env=process_env,
    )
    if running.strip():
        raise SystemExit("This demo already has a running API or viewer. Stop here and follow the backup/migration upgrade procedure before changing it.")
    print("Building API, then viewer (sequentially to limit build memory).", flush=True)
    run("build", "api")
    run("build", "web")
    run("up", "-d", "--wait", "--wait-timeout", "120", "postgres", "signer", "mailpit")
    run("run", "--rm", "--no-deps", "migrate")
    run("run", "--rm", "--no-deps", "api", "python", "/seed/load_seed.py")
    run("up", "-d", "--wait", "--wait-timeout", "120", "api", "web", "caddy")
    local = f"http://127.0.0.1:{args.port}"
    opener = build_opener(ProxyHandler({}))
    for attempt in range(30):
        try:
            with opener.open(local + "/api/catalog/passports", timeout=5) as response:
                catalog = json.load(response)
            if catalog["total"] < 3:
                raise SystemExit("Seeded catalog is incomplete")
            with opener.open(local, timeout=5) as response:
                if "OriginWeave" not in response.read().decode():
                    raise SystemExit("Viewer did not return OriginWeave")
            break
        except (URLError, TimeoutError):
            if attempt == 29:
                raise
            time.sleep(2)
    run("ps")
    print(f"Server-local HTTP checks passed: {origin}")
    print("Permit inbound TCP port " + str(args.port) + " in the cloud firewall, then verify the public URL.")
    print("Demo only: AI uses explicit mock mode; email is captured privately by Mailpit; public-chain anchoring is unconfigured.")


if __name__ == "__main__":
    main()
