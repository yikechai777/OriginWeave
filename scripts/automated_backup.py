"""Scheduled encrypted backups with verified S3 copies. Never enables a scheduler itself."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from urllib.parse import urlsplit

NAME = re.compile(r"originweave-auto-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}\.owbackup\Z")


@contextmanager
def exclusive_lock(path):
    """Kernel lock survives stale lock files and is released on process exit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise RuntimeError("Backup already running") from None
        else:
            import fcntl
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise RuntimeError("Backup already running") from None
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name(path.name + ".tmp-" + secrets.token_hex(6))
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(value, sort_keys=True))
            stream.flush()
            os.fsync(stream.fileno())
        temporary.chmod(0o600)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def digest_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def upload_and_verify(client, bucket, key, path, digest):
    from boto3.s3.transfer import TransferConfig
    # One transfer at a time avoids backup concurrency multiplying server memory use.
    client.upload_file(str(path), bucket, key, ExtraArgs={"Metadata": {"sha256": digest}},
                       Config=TransferConfig(max_concurrency=1, use_threads=False))
    head = client.head_object(Bucket=bucket, Key=key)
    if head["ContentLength"] != path.stat().st_size or head.get("Metadata", {}).get("sha256") != digest:
        raise ValueError("Remote backup metadata mismatch")
    response = client.get_object(Bucket=bucket, Key=key)
    remote_digest = hashlib.sha256()
    received = 0
    try:
        while block := response["Body"].read(1024 * 1024):
            received += len(block)
            if received > path.stat().st_size:
                raise ValueError("Remote backup exceeds expected size")
            remote_digest.update(block)
    finally:
        response["Body"].close()
    if received != path.stat().st_size or remote_digest.hexdigest() != digest:
        raise ValueError("Remote backup byte verification failed")


def prune_local(directory, retain, current):
    """Only our regular archive + matching verified receipt pairs may be removed."""
    verified = []
    for path in directory.iterdir():
        if path.is_symlink() or not path.is_file() or not NAME.fullmatch(path.name):
            continue
        receipt_path = path.with_name(path.name + ".verified.json")
        if receipt_path.is_symlink() or not receipt_path.is_file():
            continue
        try:
            receipt = json.loads(receipt_path.read_text())
            if (receipt.get("archive") != path.name or not receipt.get("remote_verified")
                    or receipt.get("byte_size") != path.stat().st_size
                    or receipt.get("sha256") != digest_file(path)):
                continue
            verified.append(path)
        except (OSError, ValueError):
            continue
    verified.sort(key=lambda path: path.name, reverse=True)
    # The newly verified backup is always kept, including when a previous clock was ahead.
    keep = {current.name, *(path.name for path in verified[:retain])}
    for path in verified:
        if path.name not in keep:
            path.unlink()
            path.with_name(path.name + ".verified.json").unlink()


def s3_client(remote):
    import boto3
    from botocore.config import Config
    credentials = json.loads(Path(remote["credentials_file"]).read_text())
    return boto3.client("s3", endpoint_url=remote["endpoint_url"], region_name=remote["region"],
                        aws_access_key_id=credentials["access_key_id"],
                        aws_secret_access_key=credentials["secret_access_key"],
                        aws_session_token=credentials.get("session_token"),
                        config=Config(connect_timeout=15, read_timeout=60,
                                      retries={"max_attempts": 2, "mode": "standard"},
                                      s3={"addressing_style": "path"}))


def validate_config(config):
    for field in ("project_root", "backup_dir", "status_file", "key_file", "compose", "env_file", "secret_dir"):
        if not isinstance(config.get(field), str) or not Path(config[field]).is_absolute():
            raise ValueError("Backup paths must be explicit absolute paths")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", config.get("project", "")):
        raise ValueError("An exact compose project is required")
    if type(config.get("retain_local", 7)) is not int or config.get("retain_local", 7) < 2:
        raise ValueError("Retain at least two verified local backups")
    remote = config["remote"]
    parsed = urlsplit(remote["endpoint_url"])
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("S3 endpoint must be HTTPS without credentials or query parameters")
    if not Path(remote["credentials_file"]).is_absolute():
        raise ValueError("Remote credentials path must be absolute")
    if not remote["region"] or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", remote["bucket"]):
        raise ValueError("Set the exact S3 region and bucket")
    prefix = remote["prefix"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", prefix):
        raise ValueError("Set a dedicated nonempty backup object prefix")


def run_command(command, cwd):
    result = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError("Backup subprocess failed")


def run_backup(config, command=run_command, client_factory=s3_client):
    status_path = Path(config["status_file"])
    status = {"schema_version": 1, "last_attempt_at": None, "last_success_at": None,
              "last_remote_success_at": None, "failed": False, "failure_stage": "",
              "in_progress": False, "remote_verified": False}
    with exclusive_lock(status_path.with_name("backup.lock")):
        if status_path.exists():
            previous = json.loads(status_path.read_text())
            for key in ("last_success_at", "last_remote_success_at"):
                status[key] = previous.get(key)
        status.update(last_attempt_at=time.time(), in_progress=True)
        atomic_json(status_path, status)
        stage = "configuration"
        try:
            validate_config(config)
            directory = Path(config["backup_dir"])
            directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            archive = directory / (datetime.now(timezone.utc).strftime("originweave-auto-%Y%m%dT%H%M%SZ-") + secrets.token_hex(6) + ".owbackup")
            common = ["--archive", str(archive), "--key-file", config["key_file"], "--compose", config["compose"],
                      "--env-file", config["env_file"], "--project", config["project"], "--secret-dir", config["secret_dir"]]
            script = Path(__file__).with_name("backup_restore.py")
            stage = "backup"
            command([sys.executable, str(script), "backup", *common], config["project_root"])
            stage = "verify"
            command([sys.executable, str(script), "verify", *common], config["project_root"])
            digest = digest_file(archive)
            remote = config["remote"]
            stage = "upload"
            client = client_factory(remote)
            key = remote["prefix"] + "/" + archive.name
            stage = "remote_verify"
            upload_and_verify(client, remote["bucket"], key, archive, digest)
            receipt = {"archive": archive.name, "sha256": digest, "byte_size": archive.stat().st_size,
                       "remote_verified": True, "verified_at": time.time()}
            atomic_json(archive.with_name(archive.name + ".verified.json"), receipt)
            stage = "retention"
            prune_local(directory, config.get("retain_local", 7), archive)
            status.update(last_success_at=time.time(), last_remote_success_at=time.time(),
                          remote_verified=True, local_archive=archive.name, sha256=digest,
                          byte_size=archive.stat().st_size, in_progress=False)
            atomic_json(status_path, status)
        except Exception:
            status.update(in_progress=False, failed=True, failure_stage=stage)
            atomic_json(status_path, status)
            raise RuntimeError("Automated backup failed at stage: " + stage) from None
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    try:
        run_backup(json.loads(args.config.read_text()))
    except Exception:
        print("Automated backup failed; inspect the protected status file and service state.", file=sys.stderr)
        return 1
    print("Encrypted backup, isolated restore verification and remote byte verification passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
