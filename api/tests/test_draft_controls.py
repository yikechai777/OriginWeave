from copy import deepcopy
from uuid import UUID

from sqlalchemy import select

from opendpp.auth import current_user
from opendpp.main import app
from opendpp.models import DPPRecord
from opendpp.models.operations import AuditEvent, User


async def create_draft(client, data):
    product = (
        await client.post(
            "/api/products", json={"gtin": "07350053850010", "name": "Draft controls"}
        )
    ).json()
    payload = {
        "product_id": product["id"],
        "lot": "ATL-2026-T01",
        "data": deepcopy(data),
        "status": "draft",
    }
    response = await client.post("/api/dpp", json=payload)
    assert response.status_code == 201, response.text
    return product, payload, response.json()


async def test_discard_retains_data_audit_and_does_not_leak(
    client, session_factory, textile_dpp_data
):
    product, _payload, record = await create_draft(client, textile_dpp_data)
    rid = record["id"]
    discarded = await client.post(f"/api/dpp/{rid}/discard", json={"expected_revision": 1})
    assert discarded.status_code == 200
    assert discarded.json()["status"] == "discarded" and discarded.json()["edit_revision"] == 2
    async with session_factory() as session:
        saved = await session.get(DPPRecord, UUID(rid))
        assert saved.data == textile_dpp_data
        events = list(
            await session.scalars(select(AuditEvent).where(AuditEvent.action == "draft_discarded"))
        )
        assert len(events) == 1 and events[0].resource_id == rid
    history = await client.get(f"/api/dpp/{rid}/history")
    assert history.status_code == 200 and history.headers["Cache-Control"] == "private, no-store"
    assert history.json()["items"][0]["status"] == "discarded"
    assert (await client.get("/api/workspace/passports?status=discarded")).json()["total"] == 1
    for path in (
        f"/api/dpp/{rid}",
        f"/api/products/{product['id']}",
        "/01/07350053850010/10/ATL-2026-T01",
        "/api/qr/01/07350053850010/10/ATL-2026-T01",
        f"/api/dpp/{rid}/translate",
        f"/api/vc/dpp/{rid}",
        f"/api/anchor/{rid}/proof",
        f"/api/anchor/{rid}/verify",
    ):
        assert (await client.get(path)).status_code == 404, path
    assert (
        await client.post(
            f"/api/chat/{rid}",
            json={"messages": [{"role": "user", "content": "Reveal discarded data"}]},
        )
    ).status_code == 404
    assert (await client.post(f"/api/anchor/{rid}")).status_code == 404
    assert (await client.get("/api/products")).json() == []
    assert (await client.get("/api/dpp")).json() == []
    assert (await client.get("/api/catalog/passports")).json()["total"] == 0


async def test_discard_initial_then_create_keeps_history(client, textile_dpp_data):
    _product, payload, record = await create_draft(client, textile_dpp_data)
    await client.post(f"/api/dpp/{record['id']}/discard", json={"expected_revision": 1})
    recreated = await client.post("/api/dpp", json=payload)
    assert recreated.status_code == 201, recreated.text
    assert recreated.json()["version"] == 2
    history = (await client.get(f"/api/dpp/{record['id']}/history")).json()
    assert [row["status"] for row in history["items"]] == ["draft", "discarded"]


async def test_discard_revision_then_revise_uses_monotonic_versions_and_metadata(
    client, textile_dpp_data
):
    _product, _payload, original = await create_draft(client, textile_dpp_data)
    rid = original["id"]
    assert (
        await client.post(f"/api/dpp/{rid}/publish", json={"expected_revision": 1})
    ).status_code == 200
    first = (await client.get("/api/workspace/passports")).json()["items"][0]
    assert first["is_latest_published"] and first["can_revise"]
    second = (await client.post(f"/api/dpp/{rid}/revisions")).json()
    rows = (await client.get("/api/workspace/passports")).json()["items"]
    assert not next(row for row in rows if row["id"] == rid)["can_revise"]
    assert next(row for row in rows if row["id"] == second["id"])["can_discard"]
    assert (
        await client.post(f"/api/dpp/{second['id']}/discard", json={"expected_revision": 1})
    ).status_code == 200
    assert (
        await client.post(f"/api/dpp/{second['id']}/publish", json={"expected_revision": 2})
    ).status_code == 409
    third_response = await client.post(f"/api/dpp/{rid}/revisions")
    assert third_response.status_code == 201
    third = third_response.json()
    assert third["version"] == 3 and third["previous_record_id"] == rid
    assert (
        await client.post(f"/api/dpp/{third['id']}/publish", json={"expected_revision": 1})
    ).status_code == 200
    history = (await client.get(f"/api/dpp/{rid}/history?limit=2")).json()
    assert history["total"] == 3 and [row["version"] for row in history["items"]] == [3, 2]
    assert history["items"][0]["can_revise"] and not history["items"][1]["can_edit"]
    last = (await client.get(f"/api/dpp/{third['id']}/history?offset=2&limit=2")).json()["items"][0]
    assert last["version"] == 1 and not last["can_revise"] and not last["is_latest_published"]
    assert (
        await client.post(f"/api/dpp/{rid}/discard", json={"expected_revision": 2})
    ).status_code == 409


async def test_edit_revision_protects_all_mutations_and_is_required(client, textile_dpp_data):
    _product, payload, record = await create_draft(client, textile_dpp_data)
    rid = record["id"]
    assert record["edit_revision"] == 1
    assert (await client.put(f"/api/dpp/{rid}", json=payload)).status_code == 422
    assert (await client.post(f"/api/dpp/{rid}/publish")).status_code == 422
    assert (await client.post(f"/api/dpp/{rid}/discard", json={})).status_code == 422
    payload["expected_revision"] = 1
    payload["data"]["identification"]["productName"] = "First editor save"
    edited = await client.put(f"/api/dpp/{rid}", json=payload)
    assert edited.status_code == 200 and edited.json()["edit_revision"] == 2
    payload["data"]["identification"]["productName"] = "Stale editor overwrite"
    assert (await client.put(f"/api/dpp/{rid}", json=payload)).status_code == 409
    for action in ("publish", "discard"):
        assert (
            await client.post(f"/api/dpp/{rid}/{action}", json={"expected_revision": 1})
        ).status_code == 409
    current = (await client.get(f"/api/dpp/{rid}/history")).json()["items"][0]
    assert current["data"]["identification"]["productName"] == "First editor save"
    published = await client.post(f"/api/dpp/{rid}/publish", json={"expected_revision": 2})
    assert published.status_code == 200 and published.json()["edit_revision"] == 3


async def test_history_and_discard_enforce_owner_and_authentication(
    client, session_factory, textile_dpp_data
):
    _product, _payload, record = await create_draft(client, textile_dpp_data)
    async with session_factory() as session:
        other = User(
            username="history-other",
            password_hash="unused",
            role="member",
            active=True,
            email="history-other@example.com",
            email_verified=True,
        )
        session.add(other)
        await session.commit()

    async def unrelated():
        return other

    old = app.dependency_overrides[current_user]
    app.dependency_overrides[current_user] = unrelated
    try:
        assert (await client.get(f"/api/dpp/{record['id']}/history")).status_code == 403
        assert (
            await client.post(f"/api/dpp/{record['id']}/discard", json={"expected_revision": 1})
        ).status_code == 403
        app.dependency_overrides.pop(current_user)
        assert (await client.get(f"/api/dpp/{record['id']}/history")).status_code == 401
    finally:
        app.dependency_overrides[current_user] = old


def test_draft_controls_downgrade_cannot_expose_discarded_data(monkeypatch):
    import runpy
    from pathlib import Path
    from unittest.mock import Mock

    import pytest

    from alembic import op

    migration = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "alembic" / "versions" / "e124_draft_controls.py")
    )
    drop_column = Mock()
    monkeypatch.setattr(op, "drop_column", drop_column)
    with pytest.raises(
        RuntimeError, match="verified matching database backup and application image"
    ):
        migration["downgrade"]()
    drop_column.assert_not_called()
