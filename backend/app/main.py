from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from mcp.server.transport_security import TransportSecuritySettings

from app.api.router import router
from app.config import get_settings
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.database import SessionLocal
from app.mcp_server import mcp, reset_request_bearer_token, set_request_bearer_token
from app.models import User


class _MCPAuthMiddleware:
    """Require a valid OperatorLab Bearer JWT for all Streamable HTTP /mcp requests."""

    def __init__(self, asgi_app) -> None:
        self.asgi_app = asgi_app

    async def _send_unauthorized(self, send, message: str = "Authentication required.") -> None:
        import json

        body = json.dumps(
            {"error": {"code": "unauthorized", "message": message, "details": {}}}
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.asgi_app(scope, receive, send)
            return
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        auth_value = headers.get(b"authorization", b"").decode("latin-1")
        if not auth_value.lower().startswith("bearer "):
            await self._send_unauthorized(send)
            return
        token = auth_value[7:].strip()
        if not token:
            await self._send_unauthorized(send)
            return
        try:
            user_id = decode_access_token(token)
        except AppError:
            await self._send_unauthorized(send)
            return
        db = SessionLocal()
        try:
            user = db.get(User, user_id)
            if user is None:
                await self._send_unauthorized(send)
                return
        finally:
            db.close()
        ctx_token = set_request_bearer_token(token)
        try:
            await self.asgi_app(scope, receive, send)
        finally:
            reset_request_bearer_token(ctx_token)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app.engine.sandbox import service_role, verify_sandbox_startup
    if service_role() == "worker":
        raise RuntimeError("Worker-only sandbox role cannot start the API.")
    verify_sandbox_startup()
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="AGNES OperatorLab", version="1.0.0", lifespan=lifespan)
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(router)
def _mcp_transport_security() -> TransportSecuritySettings:
    import os

    extra_hosts = [h.strip() for h in os.environ.get("MCP_ALLOWED_HOSTS", "").split(",") if h.strip()]
    allowed_hosts = [
        "127.0.0.1:*",
        "localhost:*",
        "agnes-operatorlab-api.onrender.com",
        "agnes-operatorlab-api.onrender.com:*",
        *extra_hosts,
    ]
    allowed_origins = [
        "http://127.0.0.1:*",
        "http://localhost:*",
        *settings.cors_origin_list,
    ]
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=allowed_origins,
    )


app.mount(
    "/mcp",
    _MCPAuthMiddleware(
        mcp.streamable_http_app(
            streamable_http_path="/",
            transport_security=_mcp_transport_security(),
        )
    ),
)


@app.exception_handler(AppError)
def app_error(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}})


@app.exception_handler(RequestValidationError)
def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    details = []
    for item in exc.errors():
        details.append({key: value for key, value in item.items() if key != "input"})
    return JSONResponse(status_code=422, content={"error": {"code": "validation_error", "message": "The request is invalid.", "details": {"errors": details}}})
