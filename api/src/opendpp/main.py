from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from opendpp import __version__
from opendpp.ai_guard import ai_usage_router, install_ai_limits
from opendpp.auth import router as auth_router
from opendpp.config import get_settings
from opendpp.observability import install_observability
from opendpp.routers import (
    anchor,
    attachments,
    chat,
    claims,
    digital_link,
    dpp,
    qr,
    translate,
    validate_semantic,
    vc,
)
from opendpp.routers.audit import router as audit_router
from opendpp.routers.email_operations import router as email_operations_router
from opendpp.routers.validate_basic import router as validate_basic_router
from opendpp.routers.workspace_story import router as workspace_story_router


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="OriginWeave — open-source reference Digital Product Passport API.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS"],
        allow_headers=["*"],
        allow_credentials=True,
        expose_headers=["X-Total-Count"],
    )

    @app.get("/healthz", tags=["meta"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    app.include_router(auth_router)
    app.include_router(claims.router)
    app.include_router(attachments.router)
    app.include_router(ai_usage_router)
    app.include_router(email_operations_router)
    app.include_router(validate_basic_router)
    app.include_router(workspace_story_router)
    app.include_router(audit_router)
    app.include_router(dpp.router)
    app.include_router(qr.router)
    app.include_router(chat.router)
    app.include_router(translate.router)
    app.include_router(validate_semantic.router)
    app.include_router(vc.router)
    app.include_router(anchor.router)
    app.include_router(digital_link.router)

    install_ai_limits(app)
    install_observability(app)
    return app


app = create_app()
