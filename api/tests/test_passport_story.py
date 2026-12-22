import io
from copy import deepcopy
from datetime import UTC, datetime, timedelta

from PIL import Image

from opendpp.auth import current_user
from opendpp.config import get_settings
from opendpp.main import app
from opendpp.models.operations import User


async def create_draft(client, data):
    login = await client.post("/api/auth/login", headers={"Origin": get_settings().cors_origins[0]}, json={"username": "test-admin", "password": "test-password-123"})
    assert login.status_code == 200
    product = await client.post("/api/products", json={"gtin": data["identification"]["gtin"], "name": "Story textile"})
    assert product.status_code == 201
    response = await client.post("/api/dpp", json={"product_id": product.json()["id"], "lot": data["identification"].get("lot"), "data": data, "status": "draft", "change_summary": "Initial product information."})
    assert response.status_code == 201, response.text
    return product.json(), response.json()


async def upload(client, record, kind="product_image", visibility="public"):
    stream = io.BytesIO()
    Image.new("RGB", (24, 24), "blue").save(stream, format="PNG")
    response = await client.post(f"/api/dpp/{record['id']}/attachments", params={"expected_revision": record["edit_revision"], "kind": kind, "visibility": visibility}, headers={"X-Filename": "story.png"}, content=stream.getvalue())
    assert response.status_code == 201, response.text
    record["edit_revision"] = response.json()["edit_revision"]
    return response.json()["attachment"]


async def metadata(client, record, attachment, **values):
    response = await client.put(f"/api/attachments/{attachment['id']}/metadata", json={"expected_revision": record["edit_revision"], **values})
    if response.status_code == 200:
        record["edit_revision"] = response.json()["edit_revision"]
    return response


async def publish(client, record):
    return await client.post(f"/api/dpp/{record['id']}/publish", json={"expected_revision": record["edit_revision"]})


async def test_basic_validation_and_publication_do_not_depend_on_ai(client, textile_dpp_data, monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_provider", "unconfigured-provider")
    response = await client.post("/api/validate/basic", json={"data": textile_dpp_data})
    assert response.status_code == 200 and response.json() == {"schema_errors": [], "ok": True}
    assert (await client.post("/api/validate/semantic", json={"data": textile_dpp_data})).status_code == 503
    _, record = await create_draft(client, textile_dpp_data)
    assert (await publish(client, record)).status_code == 200
    data = deepcopy(textile_dpp_data)
    data["composition"]["materials"][0]["percentage"] = 90
    errors = (await client.post("/api/validate/basic", json={"data": data})).json()
    assert not errors["ok"] and errors["schema_errors"]


async def test_cover_is_public_unique_version_bound_and_immutable(client, textile_dpp_data, monkeypatch, tmp_path):
    monkeypatch.setenv("ATTACHMENT_DIR", str(tmp_path))
    _, record = await create_draft(client, textile_dpp_data)
    first = await upload(client, record)
    second = await upload(client, record)
    private = await upload(client, record, visibility="private")
    assert (await metadata(client, record, private, is_cover=True)).status_code == 422
    assert (await metadata(client, record, first, is_cover=True)).status_code == 200
    assert (await metadata(client, record, second, is_cover=True)).status_code == 200
    rows = (await client.get(f"/api/dpp/{record['id']}/attachments")).json()["items"]
    assert [row["id"] for row in rows if row["is_cover"]] == [second["id"]]
    assert (await publish(client, record)).status_code == 200
    assert (await metadata(client, record, first, is_cover=True)).status_code == 409
    revision = (await client.post(f"/api/dpp/{record['id']}/revisions")).json()
    clones = (await client.get(f"/api/dpp/{revision['id']}/attachments")).json()["items"]
    assert next(row for row in clones if row["is_cover"])["source_attachment_id"] == second["id"]
    # No anonymous reader can fetch draft files, including files marked public.
    app.dependency_overrides.pop(current_user)
    client.cookies.clear()
    assert (await client.get(f"/api/dpp/{revision['id']}/attachments")).status_code == 404
    public = (await client.get(f"/api/dpp/{record['id']}/attachments")).json()["items"]
    assert {row["id"] for row in public} == {first["id"], second["id"]}


async def test_document_links_detect_changed_claim_and_require_confirmation(client, textile_dpp_data, monkeypatch, tmp_path):
    monkeypatch.setenv("ATTACHMENT_DIR", str(tmp_path))
    textile_dpp_data["compliance"]["certifications"] = [{"scheme": "GOTS", "identifier": "ORIGINAL-1", "validUntil": "2028-12-31"}]
    _, record = await create_draft(client, textile_dpp_data)
    document = await upload(client, record, kind="certificate")
    linked = await metadata(client, record, document, claim_paths=["/compliance/certifications/0"])
    assert linked.status_code == 200
    assert linked.json()["attachment"]["claim_links"][0]["status"] == "current"
    changed = deepcopy(record["data"])
    changed["compliance"]["certifications"][0]["identifier"] = "CORRECTED-2"
    response = await client.put(f"/api/dpp/{record['id']}", json={"product_id": record["product_id"], "lot": record["lot"], "data": changed, "expected_revision": record["edit_revision"], "change_summary": "Corrected certificate number."})
    assert response.status_code == 200, response.text
    record = response.json()
    assert (await publish(client, record)).status_code == 422
    links = (await client.get(f"/api/dpp/{record['id']}/attachments")).json()["items"][0]["claim_links"]
    assert links[0]["status"] == "needs_review"
    assert (await metadata(client, record, document, claim_paths=["/compliance/certifications/99"])).status_code == 422
    assert (await metadata(client, record, document, claim_paths=["/compliance/certifications/0"])).status_code == 200
    assert (await publish(client, record)).status_code == 200


async def test_public_notes_exclude_drafts_and_keep_prior_release(client, textile_dpp_data):
    _, record = await create_draft(client, textile_dpp_data)
    released = await publish(client, record)
    assert released.status_code == 200
    record = released.json()
    draft = (await client.post(f"/api/dpp/{record['id']}/revisions")).json()
    response = await client.put(f"/api/dpp/{draft['id']}", json={"product_id": draft["product_id"], "lot": draft["lot"], "data": draft["data"], "change_summary": "NEW PRIVATE NOTE", "expected_revision": draft["edit_revision"]})
    assert response.status_code == 200
    draft = response.json()
    assert "NEW PRIVATE NOTE" not in (await client.get(f"/api/dpp/{record['id']}/releases")).text
    assert (await client.get(f"/api/dpp/{draft['id']}/releases")).status_code == 404
    updated = await publish(client, draft)
    assert updated.status_code == 200
    notes = (await client.get(f"/api/dpp/{draft['id']}/releases")).json()
    assert [row["version"] for row in notes["items"]] == [2, 1]
    assert notes["items"][1]["change_summary"] == "Initial product information."
    public = await client.get("/01/07350053850010/10/ATL-2026-T01", headers={"Accept": "application/ld+json"})
    assert public.json()["opendpp:changeSummary"] == "NEW PRIVATE NOTE"
    assert public.json()["opendpp:version"] == 2
    withdrawn = await client.post(f"/api/dpp/{draft['id']}/withdraw", json={"expected_revision": updated.json()["edit_revision"], "reason": "Correction needed"})
    assert withdrawn.status_code == 200
    assert (await client.get(f"/api/dpp/{record['id']}/releases")).status_code == 404


async def test_product_batches_are_distinct_paginated_and_keep_public_qr_for_revision(client, textile_dpp_data):
    product, record = await create_draft(client, textile_dpp_data)
    assert (await publish(client, record)).status_code == 200
    revision = (await client.post(f"/api/dpp/{record['id']}/revisions")).json()
    data = deepcopy(textile_dpp_data)
    data["identification"]["lot"] = "SECOND"
    created = await client.post("/api/dpp", json={"product_id": product["id"], "lot": "SECOND", "data": data, "status": "draft"})
    assert created.status_code == 201
    pages = [(await client.get(f"/api/products/{product['id']}/batches?limit=1&offset={offset}")).json() for offset in (0, 1)]
    assert all(page["total"] == 2 for page in pages)
    items = [page["items"][0] for page in pages]
    assert {item["lot"] for item in items} == {"ATL-2026-T01", "SECOND"}
    first = next(item for item in items if item["lot"] == "ATL-2026-T01")
    assert first["id"] == revision["id"] and first["has_public_passport"]
    discarded = await client.post(f"/api/dpp/{revision['id']}/discard", json={"expected_revision": revision["edit_revision"]})
    assert discarded.status_code == 200
    items = (await client.get(f"/api/products/{product['id']}/batches")).json()["items"]
    assert next(item for item in items if item["lot"] == "ATL-2026-T01")["id"] == record["id"]


async def test_next_steps_show_missing_data_and_expiry_without_other_users_data(client, textile_dpp_data, session_factory):
    textile_dpp_data["compliance"]["certifications"] = [{"scheme": "Example Scheme", "identifier": "EXPIRING", "validUntil": (datetime.now(UTC) + timedelta(days=10)).date().isoformat()}]
    product, record = await create_draft(client, textile_dpp_data)
    assert (await publish(client, record)).status_code == 200
    partial = {"identification": {"gtin": product["gtin"], "lot": "PARTIAL", "productName": "Incomplete"}}
    assert (await client.post("/api/dpp", json={"product_id": product["id"], "lot": "PARTIAL", "data": partial, "status": "draft"})).status_code == 201
    ready_data = deepcopy(textile_dpp_data)
    ready_data["identification"]["lot"] = "READY"
    ready_data["manufacturing"]["batchNumber"] = "READY"
    assert (await client.post("/api/dpp", json={"product_id": product["id"], "lot": "READY", "data": ready_data, "status": "draft"})).status_code == 201
    tasks = (await client.get("/api/workspace/tasks")).json()
    assert tasks["drafts"]["missing_information"] == 1 and tasks["drafts"]["incomplete_items"]
    assert tasks["drafts"]["ready_to_publish"] == 1
    assert tasks["drafts"]["ready_items"][0]["lot"] == "READY"
    assert tasks["certifications"]["items"][0]["identifier"] == "EXPIRING"
    assert tasks["ownership"]["total"] == 1
    async with session_factory() as session:
        other = User(username="isolated-member", password_hash="unused", active=True, role="member", email_verified=True)
        session.add(other)
        await session.commit()
    async def isolated():
        return other
    app.dependency_overrides[current_user] = isolated
    tasks = (await client.get("/api/workspace/tasks")).json()
    assert tasks["drafts"]["total"] == tasks["ownership"]["total"] == 0
    assert not tasks["certifications"]["items"]
    assert (await client.get(f"/api/products/{product['id']}/batches")).status_code == 404


async def test_supply_chain_and_certificates_reject_blank_duplicate_and_reversed_dates(client, textile_dpp_data):
    textile_dpp_data["origin"]["supplyChain"] = [{"step": " ", "country": "PT"}]
    textile_dpp_data["compliance"]["certifications"] = [{"scheme": "GOTS", "identifier": "SAME", "issuedOn": "2027-01-01", "validUntil": "2026-01-01"}, {"scheme": "GOTS", "identifier": "SAME"}]
    response = await client.post("/api/validate/basic", json={"data": textile_dpp_data})
    errors = response.json()["schema_errors"]
    assert len(errors) == 3 and not response.json()["ok"]
