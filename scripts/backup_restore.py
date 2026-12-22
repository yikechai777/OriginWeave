"""Encrypted, consistent PostgreSQL + signer backups. Requires Python cryptography.

No shell invocation or extraction of untrusted tar paths. All Docker output stays binary.
"""
import argparse
import hashlib
import io
import json
import secrets
import subprocess
import tarfile
from contextlib import contextmanager, nullcontext
from pathlib import Path

from cryptography.fernet import Fernet
from backup_attachments import (ATTACHMENT_EXPORT, ATTACHMENT_RESTORE, attachment_index as attachment_manifest, empty_attachments as empty_attachment_archive)

TABLES_SQL = "SELECT schemaname, tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename"
SECRET_NAMES = ("signer_token", "signer_master_key", "anchor_key", "metrics_token", "auth_code_secret", "smtp_password", "anthropic_api_key", "deepseek_api_key", "alert_webhook_url", "alertmanager_config")
OPTIONAL_SECRETS = {"anthropic_api_key", "deepseek_api_key", "alert_webhook_url", "alertmanager_config"}
KEY_EXPORT = "import io,sys,tarfile; t=tarfile.open(fileobj=sys.stdout.buffer,mode='w|'); t.add('/keys',arcname='keys'); t.close()"
KEY_RESTORE = """import sys,tarfile,pathlib
root=pathlib.Path('/keys')
root.mkdir(exist_ok=True)
for existing in root.iterdir():
 if existing.is_file() and existing.suffix == '.key': existing.unlink()
with tarfile.open(fileobj=sys.stdin.buffer,mode='r|') as t:
 for m in t:
  p=pathlib.PurePosixPath(m.name)
  if p.parts[:1] != ('keys',) or '..' in p.parts or m.issym() or m.islnk(): raise ValueError('Invalid key archive')
  dest=root.joinpath(*p.parts[1:])
  if m.isdir(): dest.mkdir(parents=True,exist_ok=True)
  elif m.isfile():
   dest.parent.mkdir(parents=True,exist_ok=True)
   with dest.open('wb') as f: f.write(t.extractfile(m).read())
   dest.chmod(0o600)
  else: raise ValueError('Unsupported key archive entry')
"""



def run(args, payload=None):
    result = subprocess.run(args, input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        # Tool stderr may include sensitive connection configuration; retain only operation label.
        raise RuntimeError(f"Command failed: {args[0]} (exit {result.returncode})")
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("backup", "verify", "restore"))
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--key-file", required=True, type=Path)
    parser.add_argument("--compose", default="compose.production.yml")
    parser.add_argument("--env-file", default=".env.production", type=Path)
    parser.add_argument("--project", default="originweave")
    parser.add_argument("--secret-dir", type=Path, default=Path(".runtime/production"))
    parser.add_argument("--confirm-restore", default="")
    args = parser.parse_args()
    cipher = Fernet(args.key_file.read_bytes().strip())
    compose = ["docker", "compose", "--project-name", args.project, "--env-file", str(args.env_file), "-f", args.compose]

    def db(sql, name="opendpp"):
        return run([*compose, "exec", "-T", "postgres", "psql", "-X", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-U", "opendpp", "-d", name, "-c", sql]).decode().strip()

    def manifest(name="opendpp"):
        result = {}
        for line in db(TABLES_SQL, name).splitlines():
            schema, table = line.split("|")
            quoted = '"' + schema.replace('"', '""') + '"."' + table.replace('"', '""') + '"'
            value = db(f"SELECT count(*), md5(coalesce(string_agg(row_data, E'\\n' ORDER BY row_data), '')) FROM (SELECT to_jsonb(t)::text AS row_data FROM {quoted} t) x", name)
            result[schema + "." + table] = value
        return result

    def verify_attachment_refs(name, files):
        if db("SELECT to_regclass('public.record_attachments') IS NOT NULL", name) != "t":
            if files:
                raise ValueError("Attachment files have no matching metadata table")
            return
        rows = db("SELECT storage_name, byte_size, sha256 FROM record_attachments WHERE deleted_at IS NULL ORDER BY storage_name", name)
        for line in rows.splitlines():
            storage_name, size, digest = line.split("|")
            if files.get(storage_name) != {"byte_size": int(size), "sha256": digest}:
                raise ValueError("Attachment file differs from database reference")

    @contextmanager
    def quiesced(resume_on_error=True):
        # Only restart services that were running when backup began.
        running = run([*compose, "ps", "--services", "--status", "running"]).decode().splitlines()
        writers = [name for name in ("web", "api", "anchor-worker", "signer") if name in running]
        succeeded = False
        try:
            if writers:
                run([*compose, "stop", *writers])
            yield
            succeeded = True
        finally:
            if writers and (succeeded or resume_on_error):
                run([*compose, "start", *writers])

    def build_backup(destination, paused=False):
        if destination.exists():
            raise ValueError("Refusing to overwrite an existing backup")
        with nullcontext() if paused else quiesced():
            items = {
                "postgres.dump": run([*compose, "exec", "-T", "postgres", "pg_dump", "-U", "opendpp", "-d", "opendpp", "--format=custom", "--no-owner", "--no-acl"]),
                "signing_keys.tar": run([*compose, "run", "--rm", "--no-deps", "-T", "signer", "python", "-c", KEY_EXPORT]),
                "environment": args.env_file.read_bytes(),
                "attachments.tar": run([*compose, "run", "--rm", "--no-deps", "-T", "api", "python", "-c", ATTACHMENT_EXPORT]),
            }
            for name in SECRET_NAMES:
                secret_path = args.secret_dir / name
                items["secrets/" + name] = b"" if name in OPTIONAL_SECRETS and not secret_path.exists() else secret_path.read_bytes()
            files = attachment_manifest(items["attachments.tar"])
            verify_attachment_refs("opendpp", files)
            metadata = {"format": 2, "tables": manifest(), "attachments": files, "sha256": {name: hashlib.sha256(raw).hexdigest() for name, raw in items.items()}}
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as archive:
            for name, raw in {**items, "manifest.json": json.dumps(metadata).encode()}.items():
                entry = tarfile.TarInfo(name)
                entry.size = len(raw)
                entry.mode = 0o600
                archive.addfile(entry, io.BytesIO(raw))
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as output:
            output.write(cipher.encrypt(stream.getvalue()))
        destination.chmod(0o600)
        return metadata

    if args.action == "backup":
        build_backup(args.archive)
        print("Encrypted database, attachment files, signer keys and runtime configuration backup created.")
        return
    decrypted = cipher.decrypt(args.archive.read_bytes())
    with tarfile.open(fileobj=io.BytesIO(decrypted), mode="r:") as archive:
        items = {}
        for member in archive:
            if not member.isfile() or member.name in items:
                raise ValueError("Invalid backup archive")
            items[member.name] = archive.extractfile(member).read()
    metadata = json.loads(items.pop("manifest.json"))
    if metadata["format"] not in (1, 2) or set(items) != set(metadata["sha256"]):
        raise ValueError("Invalid backup manifest")
    for name, expected in metadata["sha256"].items():
        if hashlib.sha256(items[name]).hexdigest() != expected:
            raise ValueError("Backup component digest mismatch")
    files = attachment_manifest(items.get("attachments.tar", empty_attachment_archive()))
    if metadata["format"] == 2 and files != metadata.get("attachments"):
        raise ValueError("Attachment manifest differs from archive contents")
    # Verify each encrypted key decrypts under the bundled signer master key.
    master = Fernet(items["secrets/signer_master_key"].strip())
    with tarfile.open(fileobj=io.BytesIO(items["signing_keys.tar"])) as key_archive:
        for member in key_archive:
            if member.isfile():
                master.decrypt(key_archive.extractfile(member).read())
    if args.action == "verify":
        temporary = "originweave_restore_check_" + secrets.token_hex(6)
        db('CREATE DATABASE "' + temporary + '"', "postgres")
        try:
            run([*compose, "exec", "-T", "postgres", "pg_restore", "--exit-on-error", "--no-owner", "--no-acl", "-U", "opendpp", "-d", temporary], items["postgres.dump"])
            if manifest(temporary) != metadata["tables"]:
                raise ValueError("Restored database contents differ from backup")
            verify_attachment_refs(temporary, files)
            print("Restore drill passed: isolated database contents, attachment files and encrypted signer keys verified.")
        finally:
            db('DROP DATABASE "' + temporary + '"', "postgres")
        return
    if args.confirm_restore != args.project:
        raise ValueError("Restore requires --confirm-restore equal to the exact compose project name")
    # Always retain a complete rollback backup before replacing persistent data.
    rollback = args.archive.with_name(args.archive.name + ".before-restore-" + secrets.token_hex(4))
    with quiesced(resume_on_error=False):
        build_backup(rollback, paused=True)
        # Require the target deployment to be stopped and exclusively owned during restore.
        restored = "originweave_restore_ready_" + secrets.token_hex(6)
        previous = "originweave_before_restore_" + secrets.token_hex(6)
        db('CREATE DATABASE "' + restored + '"', "postgres")
        try:
            run([*compose, "exec", "-T", "postgres", "pg_restore", "--exit-on-error", "--no-owner", "--no-acl", "-U", "opendpp", "-d", restored], items["postgres.dump"])
            if manifest(restored) != metadata["tables"]:
                raise ValueError("Restored database contents differ from backup")
            verify_attachment_refs(restored, files)
        except Exception:
            db('DROP DATABASE "' + restored + '"', "postgres")
            raise
        # Swap only a completely restored and verified database. Recreating the whole
        # database avoids retaining tables introduced by migrations newer than the backup.
        db("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='opendpp' AND pid <> pg_backend_pid()", "postgres")
        db('ALTER DATABASE "opendpp" RENAME TO "' + previous + '"', "postgres")
        try:
            db('ALTER DATABASE "' + restored + '" RENAME TO "opendpp"', "postgres")
        except Exception:
            db('ALTER DATABASE "' + previous + '" RENAME TO "opendpp"', "postgres")
            db('DROP DATABASE "' + restored + '"', "postgres")
            raise
        run([*compose, "run", "--rm", "--no-deps", "-T", "signer", "python", "-c", KEY_RESTORE], items["signing_keys.tar"])
        run([*compose, "run", "--rm", "--no-deps", "-T", "api", "python", "-c", ATTACHMENT_RESTORE], items.get("attachments.tar", empty_attachment_archive()))
        args.secret_dir.mkdir(parents=True, exist_ok=True)
        for name in SECRET_NAMES:
            destination = args.secret_dir / name
            destination.write_bytes(items.get("secrets/" + name, b"") if name in OPTIONAL_SECRETS else items["secrets/" + name])
            destination.chmod(0o600)
        db('DROP DATABASE "' + previous + '"', "postgres")
        # Connection/domain config is archived for recovery, but not overwritten on a running host.
    print("Database, attachment files and signer state restored; rollback archive retained. Review archived environment before restarting on a different host.")


if __name__ == "__main__":
    main()
