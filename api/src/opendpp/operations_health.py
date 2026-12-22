"""Read-only operational health inputs; never return file contents or credentials."""
import json
import os
import shutil
import time
from pathlib import Path


def backup_health():
    configured = bool(os.environ.get("BACKUP_STATUS_FILE"))
    result = {"configured": int(configured), "status_valid": 0, "failed": 0,
              "last_success_timestamp_seconds": 0, "last_remote_success_timestamp_seconds": 0,
              "in_progress": 0, "last_attempt_timestamp_seconds": 0, "remote_verified": 0}
    if not configured:
        return result
    try:
        path = Path(os.environ["BACKUP_STATUS_FILE"])
        if path.stat().st_size > 8192:
            return result
        data = json.loads(path.read_bytes())
        if data.get("schema_version") != 1:
            return result
        for field in ("failed", "in_progress", "remote_verified"):
            if type(data[field]) is not bool:
                return result
        times = {}
        for source, target in (("last_attempt_at", "last_attempt_timestamp_seconds"), ("last_success_at", "last_success_timestamp_seconds"), ("last_remote_success_at", "last_remote_success_timestamp_seconds")):
            value = data.get(source)
            if value is not None and (type(value) not in (int, float) or not 0 < value <= time.time() + 300):
                return result
            times[target] = value or 0
        result.update(times)
        result.update({field: int(data[field]) for field in ("failed", "in_progress", "remote_verified")})
        result["status_valid"] = 1
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return result


def backup_metric_lines():
    return [f"originweave_backup_{key} {value}" for key, value in backup_health().items()]


def linux_memory(path=Path("/proc/meminfo")):
    result = {"available_bytes": 0, "total_bytes": 0, "valid": 0}
    try:
        entries = {}
        for line in path.read_text().splitlines():
            parts = line.split()
            if parts and parts[0] in {"MemTotal:", "MemAvailable:"}:
                if len(parts) != 3 or parts[2] != "kB":
                    return result
                entries[parts[0]] = int(parts[1]) * 1024
        total, available = entries["MemTotal:"], entries["MemAvailable:"]
        if total > 0 and 0 <= available <= total:
            result.update(total_bytes=total, available_bytes=available, valid=1)
    except (OSError, ValueError, KeyError):
        pass
    return result


def infrastructure_metric_lines():
    lines = [f"originweave_host_memory_{key} {value}" for key, value in linux_memory().items()]
    targets = {"attachments": os.environ.get("ATTACHMENT_DIR", "/data/attachments")}
    if os.environ.get("BACKUP_ARCHIVE_PATH"):
        targets["backup_archives"] = os.environ["BACKUP_ARCHIVE_PATH"]
    for store, path in targets.items():
        valid, total, available = 0, 0, 0
        try:
            usage = shutil.disk_usage(path)
            total, available, valid = usage.total, usage.free, 1
        except OSError:
            pass
        for field, value in (("valid", valid), ("total_bytes", total), ("available_bytes", available)):
            lines.append(f'originweave_storage_{field}{{store="{store}"}} {value}')
    return lines
