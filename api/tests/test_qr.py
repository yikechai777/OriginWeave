import pytest_asyncio
from fastapi.responses import PlainTextResponse

from opendpp.models import DPPRecord, Product
from opendpp.routers import qr


@pytest_asyncio.fixture(autouse=True)
async def qr_published_records(session_factory, textile_dpp_data):
    async with session_factory() as session:
        for gtin, lot, serial in (
            ("07350053850010", None, None),
            ("07350053850034", "SOR-2026-J03", "SOR-J03-000142"),
            ("07350053850034", "LOT A", "SERIAL-1"),
        ):
            from sqlalchemy import select

            product = await session.scalar(select(Product).where(Product.gtin == gtin))
            if product is None:
                product = Product(gtin=gtin, name="QR published fixture")
                session.add(product)
                await session.flush()
            session.add(
                DPPRecord(
                    product_id=product.id,
                    lot=lot,
                    serial=serial,
                    schema_version="textile-dpp.v1",
                    data=textile_dpp_data,
                )
            )
        await session.commit()





async def test_qr_svg_default(client):
    r = await client.get("/api/qr/01/07350053850010")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/svg+xml"
    assert b"<svg" in r.content


async def test_qr_png_format(client):
    r = await client.get("/api/qr/01/07350053850010?format=png")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    # PNG magic bytes
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"


async def test_qr_with_lot_and_serial(client):
    r = await client.get("/api/qr/01/07350053850034/10/SOR-2026-J03/21/SOR-J03-000142")
    assert r.status_code == 200
    assert b"<svg" in r.content


async def test_qr_rejects_invalid_size(client):
    r = await client.get("/api/qr/01/07350053850010?size=999")
    assert r.status_code == 422


async def test_qr_encodes_public_viewer_url(client, monkeypatch):
    monkeypatch.setattr(qr.get_settings(), "qr_public_base_url", "https://viewer.example.test/")
    monkeypatch.setattr(qr, "_render", lambda uri, fmt, box_size: PlainTextResponse(uri))

    r = await client.get("/api/qr/01/07350053850034/10/LOT%20A/21/SERIAL-1")

    assert r.status_code == 200
    assert r.text == "https://viewer.example.test/01/07350053850034/10/LOT%20A/21/SERIAL-1"
