import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ProductCreate(BaseModel):
    gtin: str = Field(pattern=r"^[0-9]{8}$|^[0-9]{12}$|^[0-9]{13}$|^[0-9]{14}$")
    name: str = Field(min_length=1, max_length=255)
    category: str = Field(default="textile", max_length=64)
    manufacturer: str | None = Field(default=None, max_length=255)


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    gtin: str
    name: str
    category: str
    manufacturer: str | None
    ownership_verified: bool = False
    created_at: datetime


class DPPRecordCreate(BaseModel):
    """Create payload for a DPP record.

    `data` is the schema-bound payload (e.g., textile-dpp.v1). It is validated
    against the JSON Schema named by `schema_version` before persistence.
    """

    product_id: uuid.UUID
    lot: str | None = Field(default=None, max_length=20)
    serial: str | None = Field(default=None, max_length=20)
    schema_version: str = Field(default="textile-dpp.v1")
    data: dict[str, Any]
    status: Literal["draft", "published"] = "published"
    change_summary: str | None = Field(default=None, max_length=1000)


class DraftUpdate(DPPRecordCreate):
    status: Literal["draft"] = "draft"
    expected_revision: int = Field(ge=1)


class DraftControl(BaseModel):
    expected_revision: int = Field(ge=1)


class WithdrawRequest(DraftControl):
    reason: str = Field(min_length=1, max_length=1000)


class DPPRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    product_id: uuid.UUID
    lot: str | None
    serial: str | None
    schema_version: str
    data: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    status: str
    version: int
    edit_revision: int
    previous_record_id: uuid.UUID | None
    published_at: datetime | None
    change_summary: str | None
    withdrawal_reason: str | None
    withdrawn_at: datetime | None
    withdrawn_by: uuid.UUID | None
