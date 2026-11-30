import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.db import Base, make_engine
from app.seed import seed

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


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

    @app.get("/health")
    def health():
        return {"status": "ok", "llm_mode": settings.llm_mode}

    return app


app = create_app()
