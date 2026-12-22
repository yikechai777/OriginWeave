"""Verifiable Credential issue / verify / list endpoints."""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.auth import allowed_supplier, audit, current_user, require_verified
from opendpp.claims_service import require_supplier_verified
from opendpp.db import get_session
from opendpp.models import DPPRecord, Supplier, VerifiableCredential
from opendpp.models.operations import User
from opendpp.passport_visibility import public_record_available
from opendpp.signing_client import remote_issue
from opendpp.vc import (
    verify_credential,
)

router = APIRouter(prefix="/api/vc", tags=["vc"])


class IssueRequest(BaseModel):
    supplier_id: uuid.UUID
    dpp_record_id: uuid.UUID
    attestation_type: str = Field(default="RecycledContentAttestation", max_length=128)
    subject_id: str | None = Field(default=None, max_length=512)
    claim: dict[str, Any]

    @field_validator("claim")
    @classmethod
    def validate_claim(cls, claim: dict[str, Any]) -> dict[str, Any]:
        if not claim:
            raise ValueError("Enter at least one claim")
        if "id" in claim:
            raise ValueError("claim.id is reserved for the credential subject")
        return claim


class IssueResponse(BaseModel):
    id: uuid.UUID
    jwt: str
    body: dict[str, Any]
    supplier_did: str


class VerifyRequest(BaseModel):
    jwt: str


class VerifyResponse(BaseModel):
    valid: bool
    issuer: str | None
    subject: str | None
    claims: dict[str, Any]
    error: str | None = None
    signature_valid: bool
    platform_status: str
    temporal_status: str
    credential_id: uuid.UUID | None
    passport_status: str
    issuer_verified: bool


class CredentialOut(BaseModel):
    id: uuid.UUID
    attestation_type: str
    subject_id: str
    jwt: str
    body: dict[str, Any]
    supplier: dict[str, str]
    status: str
    temporal_status: str
    revoked_at: datetime | None
    revocation_reason: str | None
    revoked_by: uuid.UUID | None


class SupplierOut(BaseModel):
    id: uuid.UUID
    name: str
    did: str


@router.get("/suppliers", response_model=list[SupplierOut])
async def list_suppliers(
    session: AsyncSession = Depends(get_session), user: User = Depends(current_user)
) -> list[SupplierOut]:
    rows = await session.scalars(
        select(Supplier).where(Supplier.verification_status == "approved").order_by(Supplier.name)
    )
    result = []
    for row in rows:
        try:
            await allowed_supplier(session, user, row.id)
        except HTTPException:
            continue
        result.append(SupplierOut(id=row.id, name=row.name, did=row.did))
    return result


@router.post("/issue", response_model=IssueResponse, status_code=status.HTTP_201_CREATED)
async def issue(
    payload: IssueRequest,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
) -> IssueResponse:
    await allowed_supplier(session, user, payload.supplier_id)
    await require_supplier_verified(session, payload.supplier_id)
    supplier = await session.get(Supplier, payload.supplier_id)
    if supplier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "supplier not found")
    record = await session.get(DPPRecord, payload.dpp_record_id, with_for_update=True)
    if not await public_record_available(session, record):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "DPP record not found")

    subject_id = _default_subject_id(record)
    if payload.subject_id is not None and payload.subject_id != subject_id:
        raise HTTPException(422, "subject_id must match this passport")

    existing = await session.scalars(
        select(VerifiableCredential).where(
            VerifiableCredential.dpp_record_id == record.id,
            VerifiableCredential.supplier_id == supplier.id,
            VerifiableCredential.attestation_type == payload.attestation_type,
            VerifiableCredential.subject_id == subject_id,
        )
    )
    for credential in existing:
        if (
            credential.revoked_at is None
            and temporal_status(credential.body) == "valid"
            and credential.body.get("credentialSubject") == {"id": subject_id, **payload.claim}
        ):
            return IssueResponse(
                id=credential.id,
                jwt=credential.jwt,
                body=credential.body,
                supplier_did=supplier.did,
            )

    try:
        jwt, body = await run_in_threadpool(
            remote_issue,
            did=supplier.did,
            subject_id=subject_id,
            attestation_type=payload.attestation_type,
            claim=payload.claim,
        )
    except Exception as exc:
        raise HTTPException(503, "Signing service unavailable. Retry later") from exc
    verified = verify_credential(jwt)
    if (
        not verified.valid
        or verified.claims != body
        or verified.subject != subject_id
        or body.get("issuer") != supplier.did
        or body.get("credentialSubject") != {"id": subject_id, **payload.claim}
    ):
        raise HTTPException(502, "Signing service returned an invalid credential")

    vc = VerifiableCredential(
        dpp_record_id=record.id,
        supplier_id=supplier.id,
        attestation_type=payload.attestation_type,
        subject_id=subject_id,
        jwt=jwt,
        body=body,
    )
    session.add(vc)
    await session.flush()
    audit(
        session,
        user,
        "credential_issued",
        str(vc.id),
        {"supplier_id": str(supplier.id), "record_id": str(record.id)},
    )
    await session.commit()
    await session.refresh(vc)
    return IssueResponse(
        id=vc.id,
        jwt=vc.jwt,
        body=vc.body,
        supplier_did=supplier.did,
    )


def temporal_status(body):
    now = datetime.now(UTC)
    subject = body.get("credentialSubject", {})
    if not isinstance(subject, dict):
        return "invalid"
    certificate = subject.get("certification", {})
    if not isinstance(certificate, dict):
        return "invalid"
    windows = [
        (body.get("validFrom"), False),
        (body.get("validUntil"), True),
        (certificate.get("issuedOn"), False),
        (certificate.get("validUntil"), True),
    ]
    for value, until in windows:
        if value is None:
            continue
        try:
            if len(value) == 10:
                stamp_date = date.fromisoformat(value)
                if until and stamp_date < now.date():
                    return "expired"
                if not until and stamp_date > now.date():
                    return "not_yet_valid"
                continue
            stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=UTC)
        except (ValueError, TypeError, AttributeError):
            return "invalid"
        if until and stamp < now:
            return "expired"
        if not until and stamp > now:
            return "not_yet_valid"
    return "valid"


def credential_status(credential):
    if credential is None:
        return {
            "id": None,
            "status": "unknown",
            "revoked_at": None,
            "revocation_reason": None,
            "revoked_by": None,
            "temporal_status": "unknown",
        }
    return {
        "id": str(credential.id),
        "status": "revoked" if credential.revoked_at else "active",
        "revoked_at": credential.revoked_at.replace(tzinfo=UTC)
        if credential.revoked_at and credential.revoked_at.tzinfo is None
        else credential.revoked_at,
        "revocation_reason": credential.revocation_reason,
        "revoked_by": str(credential.revoked_by) if credential.revoked_by else None,
        "temporal_status": temporal_status(credential.body),
    }


class RevokeRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


@router.post("/{credential_id}/revoke")
async def revoke(
    credential_id: uuid.UUID,
    payload: RevokeRequest,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    credential = await session.get(VerifiableCredential, credential_id, with_for_update=True)
    if credential is None:
        raise HTTPException(404, "Credential not found")
    await allowed_supplier(session, user, credential.supplier_id)
    reason = payload.reason.strip()
    if not reason:
        raise HTTPException(422, "Enter a revocation reason")
    if credential.revoked_at is None:
        credential.revoked_at = datetime.now(UTC)
        credential.revocation_reason = reason
        credential.revoked_by = user.id
        audit(session, user, "credential_revoked", str(credential.id), {"reason": reason})
        await session.commit()
    return credential_status(credential)


@router.get("/status/{credential_id}")
async def stored_status(
    credential_id: uuid.UUID, response: Response, session: AsyncSession = Depends(get_session)
):
    response.headers["Cache-Control"] = "no-store"
    return credential_status(await session.get(VerifiableCredential, credential_id))


@router.get("/status")
async def jwt_id_status(
    credential_id: str, response: Response, session: AsyncSession = Depends(get_session)
):
    response.headers["Cache-Control"] = "no-store"
    credential = await session.scalar(
        select(VerifiableCredential)
        .where(VerifiableCredential.body["id"].as_string() == credential_id)
        .limit(1)
    )
    return credential_status(credential)


@router.post("/verify", response_model=VerifyResponse)
async def verify(
    payload: VerifyRequest, session: AsyncSession = Depends(get_session)
) -> VerifyResponse:
    result = verify_credential(payload.jwt)
    credential = await session.scalar(
        select(VerifiableCredential).where(VerifiableCredential.jwt == payload.jwt).limit(1)
    )
    platform = credential_status(credential)
    temporal = temporal_status(result.claims) if result.signature_valid else "invalid"
    record = await session.get(DPPRecord, credential.dpp_record_id) if credential else None
    passport_state = (
        "unknown"
        if record is None
        else "active"
        if await public_record_available(session, record)
        else "withdrawn"
    )
    supplier = await session.get(Supplier, credential.supplier_id) if credential else None
    issuer_verified = supplier is not None and supplier.verification_status == "approved"
    valid = (
        result.valid
        and platform["status"] == "active"
        and temporal == "valid"
        and passport_state == "active"
        and issuer_verified
    )
    error = result.error
    if result.valid and not valid:
        error = (
            "Credential is not registered with this platform"
            if credential is None
            else "Credential has been revoked"
            if credential.revoked_at
            else f"Credential is {temporal}"
        )
    if (
        result.valid
        and platform["status"] == "active"
        and temporal == "valid"
        and passport_state != "active"
    ):
        error = "The associated passport is withdrawn or unavailable"
    if result.valid and credential is not None and not issuer_verified:
        error = "The issuer organization is not approved by this platform"
    return VerifyResponse(
        valid=valid,
        issuer_verified=issuer_verified,
        passport_status=passport_state,
        signature_valid=result.signature_valid,
        platform_status=platform["status"],
        temporal_status=temporal,
        credential_id=credential.id if credential else None,
        issuer=result.issuer,
        subject=result.subject,
        claims=result.claims,
        error=error,
    )


class TemplateBase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supplier_id: uuid.UUID
    dpp_record_id: uuid.UUID


class RecycledTemplate(TemplateBase):
    template: Literal["recycled-content"]
    material_index: int = Field(ge=0)
    recycledContentPercentage: float = Field(ge=0, le=100, allow_inf_nan=False)


class CertificationTemplate(TemplateBase):
    template: Literal["certification"]
    scheme: str = Field(min_length=1, max_length=255)
    identifier: str = Field(min_length=1, max_length=255)
    issuedOn: date | None = None
    validUntil: date | None = None

    @model_validator(mode="after")
    def dates(self):
        if self.issuedOn and self.validUntil and self.issuedOn > self.validUntil:
            raise ValueError("issuedOn must be on or before validUntil")
        if not self.scheme.strip() or not self.identifier.strip():
            raise ValueError("Enter a certificate scheme and identifier")
        return self


@router.get("/templates")
async def templates():
    return {
        "items": [
            {
                "id": "recycled-content",
                "label": "Recycled content",
                "fields": [
                    {
                        "name": "material_index",
                        "label": "Material from passport",
                        "type": "material",
                        "required": True,
                    },
                    {
                        "name": "recycledContentPercentage",
                        "label": "Recycled share of this material (%)",
                        "type": "number",
                        "required": True,
                        "minimum": 0,
                        "maximum": 100,
                    },
                ],
            },
            {
                "id": "certification",
                "label": "Certification",
                "fields": [
                    {
                        "name": "scheme",
                        "label": "Certification scheme",
                        "type": "text",
                        "required": True,
                    },
                    {
                        "name": "identifier",
                        "label": "Certificate identifier",
                        "type": "text",
                        "required": True,
                    },
                    {"name": "issuedOn", "label": "Issued on", "type": "date", "required": False},
                    {
                        "name": "validUntil",
                        "label": "Valid until",
                        "type": "date",
                        "required": False,
                    },
                ],
            },
        ]
    }


@router.post("/issue/template", response_model=IssueResponse, status_code=201)
async def issue_template(
    payload: Annotated[RecycledTemplate | CertificationTemplate, Field(discriminator="template")],
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    await allowed_supplier(session, user, payload.supplier_id)
    record = await session.get(DPPRecord, payload.dpp_record_id)
    if not await public_record_available(session, record):
        raise HTTPException(404, "DPP record not found")
    if isinstance(payload, RecycledTemplate):
        materials = record.data["composition"]["materials"]
        if payload.material_index >= len(materials):
            raise HTTPException(422, "Select a material from this passport")
        material = materials[payload.material_index]
        declared = material.get("recycledContentPercentage")
        if declared is not None and declared != payload.recycledContentPercentage:
            raise HTTPException(422, "Recycled percentage must match this published passport")
        claim = {
            "material": {
                "name": material["name"],
                "percentage": material["percentage"],
                "recycledContentPercentage": payload.recycledContentPercentage,
            }
        }
        attestation_type = "RecycledContentAttestation"
    else:
        certificate = payload.model_dump(
            mode="json", exclude={"supplier_id", "dpp_record_id", "template"}, exclude_none=True
        )
        claim = {"certification": certificate}
        attestation_type = "CertificationAttestation"
    return await issue(
        IssueRequest(
            supplier_id=payload.supplier_id,
            dpp_record_id=payload.dpp_record_id,
            attestation_type=attestation_type,
            claim=claim,
        ),
        session,
        user,
    )


@router.get("/dpp/{record_id}", response_model=list[CredentialOut])
async def list_for_dpp(
    record_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> list[CredentialOut]:
    record = await session.get(DPPRecord, record_id)
    if not await public_record_available(session, record):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "DPP record not found")
    rows = (
        await session.execute(
            select(VerifiableCredential, Supplier)
            .join(Supplier, VerifiableCredential.supplier_id == Supplier.id)
            .where(VerifiableCredential.dpp_record_id == record_id)
            .order_by(VerifiableCredential.created_at.desc())
        )
    ).all()
    return [
        CredentialOut(
            id=vc.id,
            attestation_type=vc.attestation_type,
            subject_id=vc.subject_id,
            jwt=vc.jwt,
            body=vc.body,
            supplier={"name": supplier.name, "did": supplier.did},
            status="revoked" if vc.revoked_at else "active",
            temporal_status=temporal_status(vc.body),
            revoked_at=vc.revoked_at,
            revocation_reason=vc.revocation_reason,
            revoked_by=vc.revoked_by,
        )
        for (vc, supplier) in rows
    ]


def _default_subject_id(record: DPPRecord) -> str:
    """Build a stable subject identifier from the DPP record's GS1 path."""
    parts = [f"01/{record.data['identification']['gtin']}"]
    if record.lot:
        parts.append(f"10/{record.lot}")
    if record.serial:
        parts.append(f"21/{record.serial}")
    return (
        "urn:gs1-dl:/"
        + "/".join(parts)
        + (f":version:{record.version}" if record.version > 1 else "")
    )


@router.get("/manage/{record_id}", response_model=list[CredentialOut])
async def managed_credentials(record_id: uuid.UUID, response: Response, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    response.headers["Cache-Control"] = "private, no-store"
    require_verified(user)
    if user.role not in ("admin", "issuer"):
        raise HTTPException(403, "Supplier signing access required")
    rows = (await session.execute(select(VerifiableCredential, Supplier).join(Supplier, VerifiableCredential.supplier_id == Supplier.id).where(VerifiableCredential.dpp_record_id == record_id).order_by(VerifiableCredential.created_at.desc()))).all()
    result = []
    for credential, supplier in rows:
        try:
            await allowed_supplier(session, user, supplier.id)
        except HTTPException:
            continue
        result.append(CredentialOut(id=credential.id, attestation_type=credential.attestation_type, subject_id=credential.subject_id, jwt=credential.jwt, body=credential.body, supplier={"name": supplier.name, "did": supplier.did}, status="revoked" if credential.revoked_at else "active", temporal_status=temporal_status(credential.body), revoked_at=credential.revoked_at, revocation_reason=credential.revocation_reason, revoked_by=credential.revoked_by))
    if not result and user.role != "admin":
        raise HTTPException(404, "No authorized credentials found for this record")
    return result
