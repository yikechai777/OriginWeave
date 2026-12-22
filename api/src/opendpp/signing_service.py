import hashlib
import hmac
import os
import sys
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from opendpp.vc import (
    SupplierKeyMaterial,
    generate_keypair,
    issue_credential,
    public_key_to_did_key,
)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def authorize(authorization: str = Header(default="")):
    token = Path(os.environ["SIGNER_TOKEN_FILE"]).read_text().strip()
    if not hmac.compare_digest(authorization, "Bearer " + token):
        raise HTTPException(401, "Unauthorized")


def cipher():
    return Fernet(Path(os.environ["SIGNER_MASTER_KEY_FILE"]).read_bytes().strip())


def key_path(did: str) -> Path:
    root = Path(os.environ.get("SIGNER_KEY_DIR", "/keys"))
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root / (hashlib.sha256(did.encode()).hexdigest() + ".key")


class KeyImport(BaseModel):
    did: str
    private_key_hex: str


class SignRequest(BaseModel):
    did: str
    subject_id: str
    attestation_type: str
    claim: dict


@app.post("/keys/create", dependencies=[Depends(authorize)])
def create_key():
    keys = generate_keypair()
    import_supplier_key(KeyImport(did=keys.did, private_key_hex=keys.private_key_bytes.hex()))
    return {"did": keys.did, "public_key_hex": keys.public_key_bytes.hex()}


@app.post("/keys/import", dependencies=[Depends(authorize)])
def import_supplier_key(payload: KeyImport):
    try:
        raw = bytes.fromhex(payload.private_key_hex)
        public = (
            Ed25519PrivateKey.from_private_bytes(raw)
            .public_key()
            .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        )
        if public_key_to_did_key(public) != payload.did:
            raise ValueError("DID does not match the key")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    path = key_path(payload.did)
    if path.exists():
        if not hmac.compare_digest(cipher().decrypt(path.read_bytes()), raw):
            raise HTTPException(409, "Existing key differs")
    else:
        # Publish only a complete encrypted file, without replacing an existing key.
        fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".import-")
        try:
            with os.fdopen(fd, "wb") as output:
                output.write(cipher().encrypt(raw))
                output.flush()
                os.fsync(output.fileno())
            try:
                os.link(temporary, path)
                # Directory fsync is useful on POSIX after the atomic link, but
                # Windows does not permit opening a directory as a file.
                if sys.platform != "win32":
                    directory = os.open(path.parent, os.O_RDONLY)
                    try:
                        os.fsync(directory)
                    finally:
                        os.close(directory)
            except FileExistsError:
                if not hmac.compare_digest(cipher().decrypt(path.read_bytes()), raw):
                    raise HTTPException(409, "Existing key differs") from None
        finally:
            os.unlink(temporary)
    return {"did": payload.did, "imported": True}


@app.post("/sign", dependencies=[Depends(authorize)])
def sign(payload: SignRequest):
    path = key_path(payload.did)
    if not path.exists():
        raise HTTPException(404, "Supplier key is not provisioned")
    if not payload.claim or "id" in payload.claim:
        raise HTTPException(422, "Invalid credential claim")
    raw = cipher().decrypt(path.read_bytes())
    public = (
        Ed25519PrivateKey.from_private_bytes(raw)
        .public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    )
    if public_key_to_did_key(public) != payload.did:
        raise HTTPException(409, "Stored key does not match DID")
    jwt, body = issue_credential(
        supplier=SupplierKeyMaterial(payload.did, raw, public),
        subject_id=payload.subject_id,
        attestation_type=payload.attestation_type,
        claim=payload.claim,
    )
    return {"jwt": jwt, "body": body}
