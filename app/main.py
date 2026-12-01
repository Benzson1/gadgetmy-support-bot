import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import sessionmaker

from app import admin_api, admin_auth, chat_api
from app.bot import make_responder
from app.config import Settings, get_settings
from app.db import Base, make_engine
from app.ratelimit import RateLimiter
from app.seed import seed

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

STATIC = Path(__file__).resolve().parent.parent / "static"

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        Base.metadata.create_all(engine)
        with app.state.SessionLocal() as db:
            seed(db, settings)
        yield

    app = FastAPI(title="GadgetMY Support Bot", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.settings = settings
    engine = make_engine(settings.database_url)
    app.state.SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    app.state.responder = make_responder(settings)
    app.state.chat_limiter = RateLimiter(settings.chat_rate_limit)
    app.state.login_limiter = RateLimiter(settings.login_rate_limit)
    app.include_router(chat_api.router)
    app.include_router(admin_auth.router)
    app.include_router(admin_api.router)

    if settings.allowed_origins:  # let other sites embed the widget and call the public chat API
        app.add_middleware(CORSMiddleware, allow_origins=list(settings.allowed_origins),
                           allow_methods=["POST"], allow_headers=["Content-Type"], allow_credentials=False)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", include_in_schema=False)
    def store():
        return FileResponse(STATIC / "index.html")

    @app.get("/admin", include_in_schema=False)
    def admin_page():
        return FileResponse(STATIC / "admin.html")

    @app.get("/widget.js", include_in_schema=False)
    def widget():
        return FileResponse(STATIC / "widget.js", media_type="application/javascript")

    @app.get("/health")
    def health():
        return {"status": "ok", "llm_mode": settings.llm_mode}

    return app


app = create_app()
