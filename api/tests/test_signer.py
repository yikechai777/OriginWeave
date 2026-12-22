from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient

from opendpp.signing_service import app, key_path
from opendpp.vc import keypair_from_seed, verify_credential


async def test_signer_auth_encryption_and_signature(tmp_path, monkeypatch):
    token = tmp_path / "token"
    token.write_text("test-service-token")
    master = tmp_path / "master"
    master.write_bytes(Fernet.generate_key())
    monkeypatch.setenv("SIGNER_TOKEN_FILE", str(token))
    monkeypatch.setenv("SIGNER_MASTER_KEY_FILE", str(master))
    monkeypatch.setenv("SIGNER_KEY_DIR", str(tmp_path / "keys"))
    keys = keypair_from_seed("signer-isolated")
    data = {"did": keys.did, "private_key_hex": keys.private_key_bytes.hex()}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://signer") as client:
        assert (await client.post("/keys/import", json=data)).status_code == 401
        client.headers["Authorization"] = "Bearer test-service-token"
        created = await client.post("/keys/create")
        assert created.status_code == 200
        assert set(created.json()) == {"did", "public_key_hex"}
        assert len(bytes.fromhex(created.json()["public_key_hex"])) == 32
        assert (await client.post("/keys/import", json=data)).status_code == 200
        assert (await client.post("/keys/import", json=data)).status_code == 200
        assert keys.private_key_bytes not in key_path(keys.did).read_bytes()
        response = await client.post(
            "/sign",
            json={
                "did": keys.did,
                "subject_id": "urn:test",
                "attestation_type": "Test",
                "claim": {"material": "Cotton"},
            },
        )
        assert response.status_code == 200
        assert verify_credential(response.json()["jwt"]).valid
        wrong = {**data, "did": keypair_from_seed("wrong-did").did}
        assert (await client.post("/keys/import", json=wrong)).status_code == 422
