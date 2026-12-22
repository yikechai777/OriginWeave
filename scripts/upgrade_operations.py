"""Back up, migrate and provision the first local operator account."""
import json
import subprocess
from datetime import datetime
from pathlib import Path

root = Path(__file__).resolve().parents[1]
runtime = root / ".runtime"


def run(args, **kwargs):
    return subprocess.run(args, cwd=root, check=True, **kwargs)


def main():
    run(["docker", "compose", "up", "-d", "signer"])
    backup = runtime / ("pre-operations-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".dump.enc")
    dump = run(["docker", "exec", "opendpp-postgres", "pg_dump", "-U", "opendpp", "-Fc", "opendpp"], capture_output=True).stdout
    code = "import sys,os; from pathlib import Path; from cryptography.fernet import Fernet; sys.stdout.buffer.write(Fernet(Path(os.environ['SIGNER_MASTER_KEY_FILE']).read_bytes().strip()).encrypt(sys.stdin.buffer.read()))"
    encrypted = run(["docker", "exec", "-i", "opendpp-signer", "python", "-c", code], input=dump, capture_output=True).stdout
    backup.write_bytes(encrypted)
    run(["docker", "compose", "run", "--rm", "--no-deps", "api", "alembic", "upgrade", "head"])
    run(["docker", "compose", "up", "-d", "--no-deps", "api"])
    account = json.loads((runtime / "initial-admin.json").read_text())
    run(["docker", "compose", "exec", "-T", "api", "python", "-m", "opendpp.admin", "user", account["username"], "--role", "admin", "--stdin"],
        input=(account["password"] + "\n").encode())
    run(["docker", "compose", "up", "-d", "anchor-worker"])
    run(["docker", "compose", "restart", "web"])
    print("Encrypted database backup saved to", backup)
    print("Local administrator credentials are in .runtime/initial-admin.json")


if __name__ == "__main__":
    main()
