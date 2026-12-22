import json
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError

from opendpp.config import get_settings

SUPPORTED_SCHEMAS: dict[str, Path] = {
    "textile-dpp.v1": get_settings().schema_path,
}


@lru_cache
def get_validator(schema_version: str) -> Draft202012Validator:
    if schema_version not in SUPPORTED_SCHEMAS:
        raise ValueError(f"Unsupported schema_version: {schema_version!r}")
    schema = json.loads(SUPPORTED_SCHEMAS[schema_version].read_text())
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def validate_dpp_data(schema_version: str, data: dict) -> list[ValidationError]:
    """Return a list of validation errors. Empty list means the data is valid."""
    if schema_version not in SUPPORTED_SCHEMAS:
        return [ValidationError("Unsupported schema_version", path=["schemaVersion"])]
    errors = list(get_validator(schema_version).iter_errors(data))
    if errors:
        return errors
    shares = [Decimal(str(material["percentage"])) for material in data["composition"]["materials"]]
    if any(not share.is_finite() for share in shares):
        return [
            ValidationError(
                "Material percentages must be finite", path=["composition", "materials"]
            )
        ]
    total = sum(shares)
    if abs(total - 100) > Decimal("0.000001"):
        errors.append(
            ValidationError(
                "Material percentages must sum to 100", path=["composition", "materials"]
            )
        )
    certificate_ids = set()
    for certificate in data["compliance"]["certifications"]:
        if not certificate["scheme"].strip() or not certificate["identifier"].strip():
            errors.append(ValidationError("Certificate scheme and identifier must not be blank", path=["compliance", "certifications"]))
        key = (certificate["scheme"], certificate["identifier"])
        if key in certificate_ids:
            errors.append(ValidationError("Each certificate scheme and identifier pair must be unique", path=["compliance", "certifications"]))
        certificate_ids.add(key)
        if (
            certificate.get("issuedOn")
            and certificate.get("validUntil")
            and certificate["issuedOn"] > certificate["validUntil"]
        ):
            errors.append(
                ValidationError(
                    "issuedOn must be on or before validUntil",
                    path=["compliance", "certifications"],
                )
            )
    for step in data["origin"].get("supplyChain", []):
        if not step["step"].strip():
            errors.append(ValidationError("Supply-chain step must not be blank", path=["origin", "supplyChain"]))
    return errors
