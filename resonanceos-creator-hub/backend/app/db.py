from __future__ import annotations
import time
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings

_engine: Engine | None = None
_SessionLocal: sessionmaker | None = None

def make_db_url(s: Settings) -> str:
    return (
        f"postgresql+psycopg://{s.postgres_user}:{s.postgres_password}"
        f"@{s.postgres_host}:{s.postgres_port}/{s.postgres_db}"
    )

def init_engine(s: Settings) -> None:
    global _engine, _SessionLocal
    db_url = make_db_url(s)
    _engine = create_engine(db_url, pool_pre_ping=True, future=True)
    _SessionLocal = sessionmaker(bind=_engine, autocommit=False, autoflush=False, future=True)

def session_local():
    if _SessionLocal is None:
        raise RuntimeError("DB not initialized")
    return _SessionLocal()

def engine() -> Engine:
    if _engine is None:
        raise RuntimeError("DB not initialized")
    return _engine

def wait_for_db_ready(timeout_seconds: int = 60) -> None:
    start = time.time()
    while True:
        try:
            with engine().connect() as c:
                c.execute(text("SELECT 1"))
            return
        except Exception:
            if time.time() - start > timeout_seconds:
                raise
            time.sleep(1)
