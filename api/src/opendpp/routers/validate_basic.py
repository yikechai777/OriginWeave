from fastapi import APIRouter, Depends

from opendpp.auth import current_user, require_verified
from opendpp.models.operations import User
from opendpp.routers.validate_semantic import SemanticValidateRequest
from opendpp.validation import validate_dpp_data

router = APIRouter(prefix="/api/validate", tags=["validate"])


@router.post("/basic")
async def validate_basic(payload: SemanticValidateRequest, user: User = Depends(current_user)):
    require_verified(user)
    errors = validate_dpp_data(payload.schema_version, payload.data)
    return {"schema_errors": [{"path": list(issue.absolute_path), "error": issue.message} for issue in errors], "ok": not errors}
