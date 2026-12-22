"""systemd ExecStopPost hook for termination paths that bypass Python cleanup."""
import argparse
import json
import os
import time
from pathlib import Path

if __package__:
    from .automated_backup import atomic_json, exclusive_lock
else:
    from automated_backup import atomic_json, exclusive_lock


def record_failure(config, service_result):
    if service_result in (None, "", "success"):
        return
    path = Path(config["status_file"])
    if not path.is_absolute():
        raise ValueError("Status path must be absolute")
    with exclusive_lock(path.with_name("backup.lock")):
        previous = {}
        try:
            previous = json.loads(path.read_text())
        except (OSError, ValueError):
            pass
        if previous.get("failed") is True and previous.get("in_progress") is False:
            # A handled failure already contains the precise backup/verify/remote stage.
            return
        status = {"schema_version": 1, "failed": True, "in_progress": False,
                  "remote_verified": False, "failure_stage": "service_termination",
                  "last_attempt_at": previous.get("last_attempt_at") or time.time(),
                  "last_success_at": previous.get("last_success_at"),
                  "last_remote_success_at": previous.get("last_remote_success_at")}
        atomic_json(path, status)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    try:
        record_failure(json.loads(args.config.read_text()), os.environ.get("SERVICE_RESULT"))
    except Exception:
        print("Backup termination status could not be recorded; check service state and backup freshness.")


if __name__ == "__main__":
    main()
