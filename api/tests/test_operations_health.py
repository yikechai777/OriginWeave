import json
import time

from opendpp.operations_health import (
    backup_health,
    backup_metric_lines,
    infrastructure_metric_lines,
    linux_memory,
)


def test_backup_state_missing_invalid_and_healthy(tmp_path, monkeypatch):
    monkeypatch.delenv("BACKUP_STATUS_FILE", raising=False)
    assert backup_health()["configured"] == 0
    path = tmp_path / "status.json"
    monkeypatch.setenv("BACKUP_STATUS_FILE", str(path))
    assert backup_health()["status_valid"] == 0
    now = time.time()
    data = {"schema_version": 1, "failed": False, "in_progress": False, "remote_verified": True,
            "last_success_at": now, "last_remote_success_at": now, "last_attempt_at": now,
            "failure_stage": None}
    path.write_text(json.dumps(data))
    assert backup_health()["last_success_timestamp_seconds"] == now
    assert backup_health()["status_valid"] == 1
    for key, value in (("last_success_at", float("nan")), ("last_success_at", now + 3600), ("failed", "false"), ("schema_version", 99)):
        path.write_text(json.dumps({**data, key: value}))
        assert backup_health()["status_valid"] == 0
    path.write_text("private-config-value")
    assert "private-config-value" not in "\n".join(backup_metric_lines())


def test_infrastructure_health_reports_actual_filesystems_and_strict_memory(tmp_path, monkeypatch):
    memory = tmp_path / "meminfo"
    memory.write_text("MemTotal: 2000 kB\nMemAvailable: 1000 kB\nMemFree: 300 kB\n")
    assert linux_memory(memory) == {"available_bytes": 1024000, "total_bytes": 2048000, "valid": 1}
    for raw in ("MemTotal: 1 MB\nMemAvailable: 1 MB", "MemTotal: 100 kB", "MemTotal: 100 kB\nMemAvailable: 101 kB"):
        memory.write_text(raw)
        assert linux_memory(memory)["valid"] == 0
    monkeypatch.setenv("ATTACHMENT_DIR", str(tmp_path))
    monkeypatch.setenv("BACKUP_ARCHIVE_PATH", str(tmp_path / "missing"))
    metrics = "\n".join(infrastructure_metric_lines())
    assert 'originweave_storage_valid{store="attachments"} 1' in metrics
    assert 'originweave_storage_valid{store="backup_archives"} 0' in metrics
    assert str(tmp_path) not in metrics


async def test_public_canonical_uses_configured_site(client, textile_dpp_data, monkeypatch):
    from opendpp.config import get_settings

    monkeypatch.setattr(get_settings(), "qr_public_base_url", "https://passport.example.com")
    product = (await client.post("/api/products", json={"gtin": textile_dpp_data["identification"]["gtin"], "name": "Public canonical test"})).json()
    created = await client.post("/api/dpp", json={"product_id": product["id"], "lot": textile_dpp_data["identification"]["lot"], "data": textile_dpp_data})
    assert created.status_code == 201
    path = f"/01/{product['gtin']}/10/{textile_dpp_data['identification']['lot']}"
    response = await client.get(path + "?lang=en&view=consumer", headers={"Accept": "application/ld+json", "Host": "internal-api:8000"})
    assert response.json()["@id"] == "https://passport.example.com" + path
