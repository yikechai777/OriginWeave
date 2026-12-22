"""Bounded HTTP metrics and safe request correlation; no request payloads or URLs logged."""

import asyncio
import hmac
import json
import logging
import os
import time
import uuid
from collections import defaultdict
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from opendpp.db import get_session
from opendpp.operations_health import backup_metric_lines, infrastructure_metric_lines

logger = logging.getLogger("opendpp.requests")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())


def install_observability(app: FastAPI):
    totals = defaultdict(int)
    durations = defaultdict(float)

    class RequestMetrics:
        def __init__(self, app):
            self.app = app

        async def __call__(self, scope, receive, send):
            if scope["type"] != "http":
                return await self.app(scope, receive, send)
            request_id = uuid.uuid4().hex
            started = time.monotonic()
            status = 500
            sent = False
            finished = False
            failure = None

            async def observed_send(message):
                nonlocal status, sent, finished
                if message["type"] == "http.response.start":
                    sent = True
                    status = message["status"]
                    message["headers"] = [
                        *message.get("headers", []),
                        (b"x-request-id", request_id.encode()),
                    ]
                if message["type"] == "http.response.body" and not message.get("more_body", False):
                    finished = True
                await send(message)

            try:
                await self.app(scope, receive, observed_send)
            except Exception as exc:
                failure = type(exc).__name__
                if not sent:
                    await observed_send(
                        {
                            "type": "http.response.start",
                            "status": 500,
                            "headers": [(b"content-type", b"application/json")],
                        }
                    )
                    await observed_send(
                        {
                            "type": "http.response.body",
                            "body": json.dumps(
                                {"detail": "Internal server error", "request_id": request_id}
                            ).encode(),
                        }
                    )
                elif not finished:
                    await observed_send(
                        {"type": "http.response.body", "body": b"", "more_body": False}
                    )
            finally:
                elapsed = time.monotonic() - started
                route = getattr(scope.get("route"), "path", "unmatched")
                method = (
                    scope["method"]
                    if scope["method"]
                    in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
                    else "OTHER"
                )
                totals[(method, route, str(status))] += 1
                durations[(method, route)] += elapsed
                event = {
                    "event": "http_request",
                    "request_id": request_id,
                    "method": method,
                    "route": route,
                    "status": status,
                    "duration_ms": round(elapsed * 1000, 2),
                }
                if failure:
                    event["error_type"] = failure
                logger.log(logging.ERROR if status >= 500 else logging.INFO, json.dumps(event))

    app.add_middleware(RequestMetrics)

    @app.get("/readyz", include_in_schema=False)
    async def readiness(session: AsyncSession = Depends(get_session)):
        try:
            async with asyncio.timeout(4):
                await session.execute(text("SELECT 1"))
        except Exception:
            raise HTTPException(503, "Database unavailable") from None
        return {"status": "ready"}

    @app.get("/internal/metrics", include_in_schema=False)
    async def metrics(request: Request, session: AsyncSession = Depends(get_session)):
        token_file = os.environ.get("METRICS_TOKEN_FILE")
        if not token_file:
            raise HTTPException(404)
        try:
            expected = Path(token_file).read_text().strip()
        except OSError:
            raise HTTPException(503, "Metrics unavailable") from None
        if not expected or not hmac.compare_digest(
            request.headers.get("authorization", ""), "Bearer " + expected
        ):
            raise HTTPException(401)
        ready = 0
        try:
            async with asyncio.timeout(4):
                await session.execute(text("SELECT 1"))
            ready = 1
        except Exception:
            pass
        lines = [
            f"originweave_database_ready {ready}",
            "# TYPE originweave_http_requests_total counter",
            "# TYPE originweave_http_request_duration_seconds_sum counter",
        ]
        for (method, route, status), count in sorted(totals.items()):
            labels = f'method={json.dumps(method)},route={json.dumps(route)},status="{status}"'
            lines.append(f"originweave_http_requests_total{{{labels}}} {count}")
        for (method, route), seconds in sorted(durations.items()):
            labels = f"method={json.dumps(method)},route={json.dumps(route)}"
            lines.append(f"originweave_http_request_duration_seconds_sum{{{labels}}} {seconds}")
        lines.extend(backup_metric_lines())
        lines.extend(infrastructure_metric_lines())
        anchor_metrics = {"metrics_available": 0, "wallet_available": 0, "balance_low": 0, "daily_limit_reached": 0}
        if ready:
            try:
                from opendpp.anchor.budget import budget_status

                budget = await budget_status(session)
                anchor_metrics.update({"metrics_available": 1, "limits_configured": int(budget["limits_configured"]),
                    "wallet_available": int(budget["wallet_available"]), "balance_low": int(budget["balance_low"]),
                    "daily_limit_reached": int(budget["daily_limit_reached"]), "signed_transactions": budget["signed_transactions"],
                    "reserved_fee_wei": budget["reserved_fee_wei"]})
            except Exception:
                # Keep database/API metrics available while chain configuration or tables are unavailable.
                pass
        lines.extend(f"originweave_anchor_{key} {value}" for key, value in anchor_metrics.items())
        return Response("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")
