import asyncio
import socket
from pathlib import Path

import sentry_sdk
import socketio
import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from loguru import logger
from starlette.exceptions import HTTPException
from starlette_exporter import PrometheusMiddleware, handle_metrics

from src.domain import analytics, config, version
from src.server.routes import api_routes

app_config = config.get_config()
FRONTEND_DIST_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"
RESERVED_FRONTEND_PREFIXES = {"api", "metrics", "socket.io"}


tags_metadata = [
    {
        "name": "api",
        "description": "Chaddi API Endpoints",
    },
]

v = version.get_version()

fastapi_app = FastAPI(title="chaddi-tg", version=v["git_commit_id"], openapi_tags=tags_metadata)


def get_cors_origins() -> list[str]:
    """Other origins allowed to call the API, from SERVER.CORS_ORIGINS (comma-separated).

    None by default. The API has no login, so allowing "*" would let any website open in
    a browser that can reach this server read the chats and post as the bot. The web UI
    doesn't need it: it's served from here, and Vite proxies /api in development.
    """
    raw = app_config.get("SERVER", "CORS_ORIGINS", fallback="")
    return [origin.strip().rstrip("/") for origin in str(raw).split(",") if origin.strip()]


cors_origins = get_cors_origins()

if cors_origins:
    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

fastapi_app.add_middleware(GZipMiddleware, minimum_size=1000)

fastapi_app.add_middleware(
    PrometheusMiddleware,
    app_name="chaddi-tg",
    prefix="http",
    buckets=[0.1, 0.25, 0.5, 0.75, 1],
)
fastapi_app.add_route("/metrics", handle_metrics)

sio = socketio.AsyncServer(
    async_mode="asgi",
    # None still accepts the server's own origin; setting a list replaces that default
    cors_allowed_origins=cors_origins or None,
)

fastapi_app.sio = sio

fastapi_app.include_router(api_routes.router, prefix="/api", tags=["api"])


@fastapi_app.exception_handler(Exception)
async def handle_unhandled_exception(request: Request, exc: Exception):
    # FastAPI swallows route errors before sys.excepthook sees them, so PostHog's
    # exception autocapture never fires - send them explicitly
    analytics.capture_exception(
        exc,
        properties={
            "source": "server",
            "$current_url": str(request.url),
            "method": request.method,
            "path": request.url.path,
        },
    )
    logger.error("[server] Unhandled error on {} {}: {}", request.method, request.url.path, exc)
    return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})


from src.server.routes import sio_routes  # noqa: E402


def get_frontend_response(frontend_path: str = ""):
    """Serve Vite build assets and fall back to index.html for SPA routes."""
    top_level_path = frontend_path.split("/", maxsplit=1)[0]
    if top_level_path in RESERVED_FRONTEND_PREFIXES:
        raise HTTPException(status_code=404)

    dist_dir = FRONTEND_DIST_DIR.resolve()
    index_path = dist_dir / "index.html"

    if frontend_path:
        requested_path = (dist_dir / frontend_path).resolve()
        try:
            requested_path.relative_to(dist_dir)
        except ValueError as exc:
            raise HTTPException(status_code=404) from exc

        if requested_path.is_file():
            return FileResponse(requested_path)

    if index_path.is_file():
        return FileResponse(index_path)

    raise HTTPException(
        status_code=404,
        detail="Frontend build not found. Run `cd frontend && bun run build`.",
    )


@fastapi_app.get("/", include_in_schema=False)
@fastapi_app.get("/{frontend_path:path}", include_in_schema=False)
async def serve_frontend(frontend_path: str = ""):
    return get_frontend_response(frontend_path)


app = socketio.ASGIApp(socketio_server=sio, other_asgi_app=fastapi_app, socketio_path="socket.io")


def get_bind_hosts() -> list[str]:
    """Addresses to listen on, from SERVER.HOST (comma-separated).

    The web UI has no login, so prod binds to localhost (Prometheus scrapes
    /metrics there) and the Tailscale IP only, e.g. `HOST = 127.0.0.1,100.x.y.z`.
    """
    raw = app_config.get("SERVER", "HOST", fallback="0.0.0.0")
    hosts = [host.strip() for host in str(raw).split(",") if host.strip()]
    return hosts or ["0.0.0.0"]


def build_sockets(hosts: list[str], port: int) -> list[socket.socket]:
    sockets = []
    for host in hosts:
        family = socket.AF_INET6 if ":" in host else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        sock.set_inheritable(True)
        sockets.append(sock)
    return sockets


async def run_server():
    port = int(app_config.get("SERVER", "PORT"))
    hosts = get_bind_hosts()

    config_uvicorn = uvicorn.Config(app, log_level="warning", port=port)
    server = uvicorn.Server(config_uvicorn)
    logger.info(
        "[server] Starting Server on {}",
        ", ".join(f"http://{host}:{port}" for host in hosts),
    )
    await server.serve(sockets=build_sockets(hosts, port))
