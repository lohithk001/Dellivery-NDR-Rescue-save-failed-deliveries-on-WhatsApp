"""SQLAlchemy engine and session management."""

from __future__ import annotations

from collections.abc import Generator
from threading import Lock

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings, is_serverless_env
from app.db.models import Base


def _build_engine(database_url: str) -> Engine:
    connect_args = {}
    extra_kwargs: dict = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        if ":memory:" in database_url:
            extra_kwargs["poolclass"] = StaticPool
    eng = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
        future=True,
        **extra_kwargs,
    )
    if database_url.startswith("sqlite"):
        use_wal = (":memory:" not in database_url) and (not is_serverless_env())

        @event.listens_for(eng, "connect")
        def _enable_sqlite_fks(dbapi_conn, _conn_rec):  # type: ignore[no-untyped-def]
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            if use_wal:
                cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()
    return eng


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None
_init_lock = Lock()
_db_initialized: bool = False
_last_init_error: str | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = _build_engine(get_settings().database_url)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine(), autoflush=False, autocommit=False, expire_on_commit=False)
    return _SessionLocal


def get_last_init_error() -> str | None:
    return _last_init_error


def init_db(engine: Engine | None = None) -> None:
    global _db_initialized, _last_init_error
    target = engine or get_engine()
    try:
        Base.metadata.create_all(bind=target)
        # Safe additive column migration for existing DBs
        try:
            from sqlalchemy import inspect, text

            insp = inspect(target)
            if insp.has_table("conversations"):
                cols = {c["name"] for c in insp.get_columns("conversations")}
                if "eval_key_enc" not in cols:
                    with target.begin() as conn:
                        conn.execute(text("ALTER TABLE conversations ADD COLUMN eval_key_enc TEXT"))
        except Exception:
            pass
        if engine is None:
            _db_initialized = True
            _last_init_error = None
    except Exception as exc:
        if engine is None:
            _db_initialized = False
            _last_init_error = type(exc).__name__
        raise


def ensure_db_initialized() -> None:
    if _db_initialized:
        return
    with _init_lock:
        if _db_initialized:
            return
        init_db()


def get_db() -> Generator[Session, None, None]:
    ensure_db_initialized()
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()


def override_engine_for_tests(database_url: str) -> tuple[Engine, sessionmaker[Session]]:
    global _engine, _SessionLocal, _db_initialized, _last_init_error
    _engine = _build_engine(database_url)
    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    init_db(_engine)
    _db_initialized = True
    _last_init_error = None
    return _engine, _SessionLocal
