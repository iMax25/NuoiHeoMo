from collections.abc import Generator
from contextvars import ContextVar

from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

# Per-request mutable session holder (safe across FastAPI anyio worker thread context copies)
_db_holder_var: ContextVar[list[Session | None] | None] = ContextVar(
    "_db_holder_var", default=None
)


def init_request_db_holder():
    """Called once per HTTP request in RequestContextMiddleware."""
    return _db_holder_var.set([None])


def reset_request_db_holder(token) -> None:
    _db_holder_var.reset(token)


def set_active_db_session(db: Session | None) -> None:
    holder = _db_holder_var.get()
    if holder is not None:
        holder[0] = db
    else:
        _db_holder_var.set([db])


def clear_active_db_session() -> None:
    holder = _db_holder_var.get()
    if holder is not None:
        holder[0] = None


def get_active_db_session() -> Session | None:
    holder = _db_holder_var.get()
    return holder[0] if holder is not None else None


# Deterministic naming conventions per docs/shared/db-conventions.md
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    set_active_db_session(db)
    try:
        yield db
    finally:
        clear_active_db_session()
        db.close()
