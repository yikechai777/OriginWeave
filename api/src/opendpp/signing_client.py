import json
from pathlib import Path
from urllib.request import Request, urlopen

from opendpp.config import get_settings


def signer_request(path: str, payload: dict) -> dict:
    settings = get_settings()
    token = Path(settings.signer_token_file).read_text().strip()
    request = Request(
        settings.signer_url.rstrip("/") + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
        method="POST",
    )
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def remote_issue(
    *, did: str, subject_id: str, attestation_type: str, claim: dict
) -> tuple[str, dict]:
    result = signer_request(
        "/sign",
        {
            "did": did,
            "subject_id": subject_id,
            "attestation_type": attestation_type,
            "claim": claim,
        },
    )
    return result["jwt"], result["body"]


def import_key(did: str, private_key: bytes):
    return signer_request("/keys/import", {"did": did, "private_key_hex": private_key.hex()})
