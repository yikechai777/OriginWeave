async def _create_product(client, gtin: str = "07350053850010"):
    r = await client.post(
        "/api/products",
        json={"gtin": gtin, "name": "Atelier Tee", "manufacturer": "Atelier"},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_create_product(client):
    product = await _create_product(client)
    assert product["gtin"] == "07350053850010"


async def test_create_product_duplicate_gtin_conflicts(client):
    await _create_product(client)
    r = await client.post("/api/products", json={"gtin": "07350053850010", "name": "dup"})
    assert r.status_code == 409


async def test_create_dpp_happy_path(client, textile_dpp_data):
    product = await _create_product(client)
    r = await client.post(
        "/api/dpp",
        json={
            "product_id": product["id"],
            "lot": "ATL-2026-T01",
            "schema_version": "textile-dpp.v1",
            "data": textile_dpp_data,
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["lot"] == "ATL-2026-T01"


async def test_create_dpp_rejects_invalid_data(client, textile_dpp_data):
    product = await _create_product(client)
    bad = dict(textile_dpp_data)
    bad["identification"] = dict(textile_dpp_data["identification"])
    bad["identification"]["gtin"] = "not-a-gtin"
    r = await client.post(
        "/api/dpp",
        json={"product_id": product["id"], "data": bad},
    )
    assert r.status_code == 422


async def test_create_dpp_requires_existing_product(client, textile_dpp_data):
    r = await client.post(
        "/api/dpp",
        json={
            "product_id": "00000000-0000-0000-0000-000000000000",
            "data": textile_dpp_data,
        },
    )
    assert r.status_code == 404


async def test_list_dpp_returns_created_records(client, textile_dpp_data):
    product = await _create_product(client)
    await client.post(
        "/api/dpp",
        json={"product_id": product["id"], "lot": "ATL-2026-T01", "data": textile_dpp_data},
    )
    r = await client.get("/api/dpp")
    assert r.status_code == 200
    assert len(r.json()) >= 1


async def test_public_products_omit_products_without_published_passports(client):
    product = await _create_product(client)
    response = await client.get("/api/products")
    assert response.status_code == 200
    assert response.json() == []
    assert (await client.get("/api/products/mine")).json() == [product]


async def test_add_distinct_batches_to_existing_product(client, textile_dpp_data):
    product = await _create_product(client)
    for lot in ("BATCH-1", "BATCH-2"):
        textile_dpp_data["identification"]["lot"] = lot
        request = {"product_id": product["id"], "lot": lot, "data": textile_dpp_data}
        response = await client.post("/api/dpp", json=request)
        assert response.status_code == 201
        assert response.json()["product_id"] == product["id"]
        assert (await client.post("/api/dpp", json=request)).status_code == 409
        resolved = await client.get(
            f"/01/{product['gtin']}/10/{lot}", headers={"Accept": "application/ld+json"}
        )
        assert resolved.status_code == 200
        assert resolved.json()["opendpp:recordId"] == response.json()["id"]


async def test_identifier_mismatches_rejected(client, textile_dpp_data):
    product = await _create_product(client)
    payload = {"product_id": product["id"], "lot": "ATL-2026-T01", "data": textile_dpp_data}
    textile_dpp_data["identification"]["gtin"] = "12345678"
    assert (await client.post("/api/dpp", json=payload)).status_code == 422
    textile_dpp_data["identification"]["gtin"] = product["gtin"]
    payload["lot"] = "WRONG"
    assert (await client.post("/api/dpp", json=payload)).status_code == 422
    payload["lot"] = "ATL-2026-T01"
    textile_dpp_data["manufacturing"]["batchNumber"] = "OTHER"
    assert (await client.post("/api/dpp", json=payload)).status_code == 422
    assert (await client.get("/api/dpp")).json() == []


async def test_catalog_pagination_filters_and_lightweight_payload(client, textile_dpp_data):
    product = await _create_product(client)
    for lot in ("LOT-1", "LOT-2", "LOT-3"):
        textile_dpp_data["identification"]["lot"] = lot
        response = await client.post(
            "/api/dpp", json={"product_id": product["id"], "lot": lot, "data": textile_dpp_data}
        )
        assert response.status_code == 201
    first = (await client.get("/api/catalog/passports?limit=2")).json()
    second = (await client.get("/api/catalog/passports?limit=2&offset=2")).json()
    assert first["total"] == second["total"] == 3
    assert len(first["items"]) == 2 and len(second["items"]) == 1
    assert len({row["id"] for row in first["items"] + second["items"]}) == 3
    assert "data" not in first["items"][0]
    assert "composition" not in first["items"][0]
    filtered = (await client.get("/api/catalog/passports?gtin=07350053850010&lot=LOT-2")).json()
    assert filtered["total"] == 1 and filtered["items"][0]["lot"] == "LOT-2"
    assert (await client.get("/api/catalog/passports?gtin=12345678")).json()["total"] == 0
    assert (await client.get("/api/catalog/passports?limit=101")).status_code == 422
    for keyword in ("lot-2", "LOT-2", product["gtin"], textile_dpp_data["identification"]["brand"],
                    textile_dpp_data["identification"]["productName"].swapcase()):
        result = (await client.get("/api/catalog/passports", params={"q": keyword, "lot": "LOT-2"})).json()
        assert result["total"] == 1
        item = result["items"][0]
        assert item["materials"] == textile_dpp_data["composition"]["materials"]
        assert item["cover_attachment_id"] is None and item["can_add_batch"] is False
        assert "owner_id" not in item
    for literal in ("%", "_"):
        assert (await client.get("/api/catalog/passports", params={"q": literal})).json()["total"] == 0
    legacy = await client.get("/api/dpp?limit=1")
    assert len(legacy.json()) == 1 and legacy.headers["X-Total-Count"] == "3"

async def test_catalog_batch_action_follows_product_ownership(client, session_factory, textile_dpp_data):
    from uuid import UUID

    from sqlalchemy import select

    from opendpp.config import get_settings
    from opendpp.models import Product
    from opendpp.models.operations import User

    product = await _create_product(client)
    published = await client.post("/api/dpp", json={
        "product_id": product["id"], "lot": "ATL-2026-T01", "data": textile_dpp_data,
    })
    assert published.status_code == 201
    login = await client.post("/api/auth/login", headers={"Origin": get_settings().cors_origins[0]},
                              json={"username": "test-admin", "password": "test-password-123"})
    assert login.status_code == 200

    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.username == "test-admin"))
        user.role = "member"
        await session.commit()
        async def can_add_batch():
            return (await client.get("/api/catalog/passports")).json()["items"][0]["can_add_batch"]

        assert await can_add_batch() is True
        user.email_verified = False
        await session.commit()
        assert await can_add_batch() is False
        user.email_verified = True
        other = User(username="other-product-owner", password_hash="unused", role="member", active=True)
        session.add(other)
        await session.flush()
        owned = await session.get(Product, UUID(product["id"]))
        owned.owner_id = other.id
        await session.commit()
        assert await can_add_batch() is False
        user.role = "operator"
        await session.commit()
        assert await can_add_batch() is True
