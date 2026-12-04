"""
anomaly/middleware.py
FastAPI middleware that silently inspects every incoming request,
scores it with the ML detector, and writes alerts to the DB.
Zero impact on normal API behaviour.
"""

import time
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from anomaly.detector import (
    detector,
    extract_features,
    log_request,
    log_alert,
)

# Paths we never want to flag — health checks, docs, and all anomaly
# dashboard endpoints (they auto-refresh every 10s and would self-flag)
SKIP_PATHS = {
    "/",
    "/health",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/favicon.ico",
    "/anomaly/stats",
    "/anomaly/alerts",
    "/anomaly/logs",
    "/anomaly/chart-data",
}

# Also skip any path that STARTS with these prefixes
SKIP_PREFIXES = (
    "/anomaly/",
    "/docs/",
    "/redoc/",
    "/openapi",
)


class AnomalyDetectionMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path

        # Skip internal/dashboard paths — never flag these
        if path in SKIP_PATHS:
            return await call_next(request)
        if any(path.startswith(p) for p in SKIP_PREFIXES):
            return await call_next(request)

        start = time.time()

        # measure request body size
        body = b""
        try:
            body = await request.body()
        except Exception:
            pass
        request_size = len(body)

        # call the actual route handler
        response: Response = await call_next(request)

        elapsed_ms    = (time.time() - start) * 1000
        response_size = int(response.headers.get("content-length", 0))
        client_ip     = request.client.host if request.client else "unknown"

        # feature extraction & scoring
        try:
            features = extract_features(
                method           = request.method,
                path             = path,
                status_code      = response.status_code,
                response_time_ms = elapsed_ms,
                request_size     = request_size,
                response_size    = response_size,
                client_ip        = client_ip,
            )

            is_anomaly, score = detector.predict_with_context(
                features,
                path,
                response.status_code,
                elapsed_ms,
                request_size,
                response_size,
            )

            # persist to request_logs
            log_request(
                method        = request.method,
                path          = path,
                status_code   = response.status_code,
                response_time = round(elapsed_ms, 2),
                request_size  = request_size,
                response_size = response_size,
                client_ip     = client_ip,
                is_anomaly    = is_anomaly,
                anomaly_score = score,
            )

            if is_anomaly:
                # get attack type from full classification
                full = detector.score_full(
                    request.method,
                    path,
                    response.status_code,
                    round(elapsed_ms, 2),
                    request_size,
                    response_size,
                    client_ip,
                )
                attack_type = full.get("attack_type", "unknown")

                log_alert(
                    method        = request.method,
                    path          = path,
                    status_code   = response.status_code,
                    response_time = round(elapsed_ms, 2),
                    client_ip     = client_ip,
                    anomaly_score = score,
                    attack_type   = attack_type,
                )
                print(
                    f"[Anomaly] ALERT  {request.method} {path}"
                    f"  score={score}  attack={attack_type}  ip={client_ip}"
                )

        except Exception as e:
            print(f"[Anomaly] Middleware error (non-fatal): {e}")

        return response
