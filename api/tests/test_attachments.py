import io

from PIL import Image

from opendpp.auth import current_user
from opendpp.main import app


def png():
    stream = io.BytesIO()
    Image.new("RGB", (24, 24), "green").save(stream, format="PNG")
    return stream.getvalue()


async def draft_record(client, data):
    from opendpp.config import get_settings

    login = await client.post("/api/auth/login", json={"username": "test-admin", "password": "test-password-123"}, headers={"Origin": get_settings().cors_origins[0]})
    assert login.status_code == 200
    product = (await client.post("/api/products", json={"gtin": "07350053850010", "name": "Evidence textile"})).json()
    payload = {"product_id": product["id"], "lot": "ATL-2026-T01", "data": data, "status": "draft"}
    response = await client.post("/api/dpp", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def upload(client, record, visibility="private", raw=None, kind="product_image"):
    return await client.post(f"/api/dpp/{record['id']}/attachments", params={"expected_revision": record["edit_revision"], "kind": kind, "visibility": visibility}, headers={"X-Filename": "textile.png", "Content-Type": "image/png"}, content=png() if raw is None else raw)


async def test_private_files_and_published_images_are_version_bound(client, textile_dpp_data, monkeypatch, tmp_path):
    monkeypatch.setenv("ATTACHMENT_DIR", str(tmp_path))
    record = await draft_record(client, textile_dpp_data)
    private = await upload(client, record)
    assert private.status_code == 201, private.text
    private_file = private.json()["attachment"]
    record["edit_revision"] = private.json()["edit_revision"]
    public = await upload(client, record, "public")
    assert public.status_code == 201, public.text
    public_file = public.json()["attachment"]
    assert public_file["content_type"] == "image/webp" and public_file["name"] == "textile.webp"
    record["edit_revision"] = public.json()["edit_revision"]
    # Public images remain private while the passport is a draft.
    saved = app.dependency_overrides.pop(current_user)
    assert (await client.get(f"/api/attachments/{public_file['id']}/file", headers={"Cookie": ""})).status_code == 404
    app.dependency_overrides[current_user] = saved
    published = await client.post(f"/api/dpp/{record['id']}/publish", json={"expected_revision": record["edit_revision"]})
    assert published.status_code == 200, published.text
    for headers, writable in (({}, True), ({"Cookie": ""}, False)):
        catalog = await client.get("/api/catalog/passports", headers=headers)
        assert catalog.headers["Cache-Control"] == "private, no-store"
        row = catalog.json()["items"][0]
        assert row["cover_attachment_id"] == public_file["id"]
        assert row["can_add_batch"] is writable
    assert (await upload(client, record)).status_code == 409
    app.dependency_overrides.pop(current_user)
    assert (await client.get(f"/api/attachments/{private_file['id']}/file", headers={"Cookie": ""})).status_code == 404
    image = await client.get(f"/api/attachments/{public_file['id']}/file", headers={"Cookie": ""})
    assert image.status_code == 200 and image.headers["x-content-type-options"] == "nosniff"
    assert (await client.get(f"/api/dpp/{record['id']}/attachments", headers={"Cookie": ""})).json()["items"] == [public_file]
    app.dependency_overrides[current_user] = saved
    revised = (await client.post(f"/api/dpp/{record['id']}/revisions")).json()
    copied = (await client.get(f"/api/dpp/{revised['id']}/attachments")).json()["items"]
    assert len(copied) == 2 and {row["source_attachment_id"] for row in copied} == {private_file["id"], public_file["id"]}
    # Removing a draft clone cannot destroy the published version's blob.
    deleted = await client.request("DELETE", f"/api/attachments/{copied[0]['id']}", json={"expected_revision": revised["edit_revision"]})
    assert deleted.status_code == 200, deleted.text
    assert (await client.get(f"/api/attachments/{private_file['id']}/file")).status_code == 200
    response = await client.post(f"/api/dpp/{record['id']}/withdraw", json={"expected_revision": published.json()["edit_revision"], "reason": "Certificate was supplied in error"})
    assert response.status_code == 200, response.text
    app.dependency_overrides.pop(current_user)
    assert (await client.get(f"/api/attachments/{public_file['id']}/file", headers={"Cookie": ""})).status_code == 404


async def test_invalid_upload_size_and_revision_are_rejected(client, textile_dpp_data, monkeypatch, tmp_path):
    monkeypatch.setenv("ATTACHMENT_DIR", str(tmp_path))
    record = await draft_record(client, textile_dpp_data)
    assert (await upload(client, record, raw=b"<svg><script>alert(1)</script></svg>")).status_code == 422
    assert (await upload(client, record, raw=b"%PDF-1.4\ncontent\n%%EOF")).status_code == 422
    monkeypatch.setenv("ATTACHMENT_MAX_FILE_BYTES", "32")
    assert (await upload(client, record, raw=b"x" * 33)).status_code == 413
    monkeypatch.setenv("ATTACHMENT_MAX_FILE_BYTES", str(5 * 1024 * 1024))
    uploaded = await upload(client, record)
    assert uploaded.status_code == 201
    assert (await upload(client, record)).status_code == 409
    row = uploaded.json()["attachment"]
    blob = next(tmp_path.iterdir())
    blob.write_bytes(b"changed")
    assert (await client.get(f"/api/attachments/{row['id']}/file")).status_code == 503
