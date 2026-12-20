import os
from collections.abc import Generator
from datetime import date
from uuid import UUID

# QA NEW-04: Always force APP_ENV=testing before importing settings/app so running pytest inside
# Docker (where container APP_ENV=development) never pollutes live Redis with rate-limit counters.
os.environ["APP_ENV"] = "testing"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.database import (
    Base,
    clear_active_db_session,
    get_db,
    set_active_db_session,
)
from app.core.rate_limit import reset_auth_security_stores
from app.main import create_app
from app.modules.buyer import models as _buyer_models  # noqa: F401
from app.modules.export_order import models as _export_order_models  # noqa: F401
from app.modules.opportunity import models as _opportunity_models  # noqa: F401
from app.shared import models as _models  # noqa: F401
from app.shared.seed import seed_all


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    os.environ["APP_ENV"] = "testing"
    get_settings.cache_clear()
    reset_auth_security_stores()
    test_db_url = os.getenv("TEST_DATABASE_URL", "sqlite+pysqlite:///:memory:")
    is_sqlite = test_db_url.startswith("sqlite")
    if is_sqlite:
        engine = create_engine(
            test_db_url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
    else:
        engine = create_engine(test_db_url, future=True)

    Base.metadata.create_all(bind=engine)
    if not is_sqlite:
        # BUG-19.5: Ensure PostgreSQL sequences exist and reset cleanly per test
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
            conn.execute(
                text(
                    """
                    CREATE OR REPLACE FUNCTION fn_normalize_search_text(input_text text)
                    RETURNS text
                    LANGUAGE sql
                    IMMUTABLE
                    PARALLEL SAFE
                    AS $$
                        SELECT replace(public.unaccent(lower(coalesce(input_text, ''))), 'đ', 'd')
                    $$
                    """
                )
            )
            conn.execute(text("CREATE SEQUENCE IF NOT EXISTS seq_buyer_master_code START 1"))
            conn.execute(text("ALTER SEQUENCE seq_buyer_master_code RESTART WITH 1"))
            conn.execute(text("CREATE SEQUENCE IF NOT EXISTS seq_buyer_code START 1"))
            conn.execute(text("ALTER SEQUENCE seq_buyer_code RESTART WITH 1"))
            conn.execute(text("CREATE SEQUENCE IF NOT EXISTS seq_opportunity_code START 1"))
            conn.execute(text("ALTER SEQUENCE seq_opportunity_code RESTART WITH 1"))
            conn.execute(text("CREATE SEQUENCE IF NOT EXISTS seq_export_order_code START 1"))
            conn.execute(text("ALTER SEQUENCE seq_export_order_code RESTART WITH 1"))

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )
    db = TestingSessionLocal()
    set_active_db_session(db)
    try:
        seed_all(db, include_dev_users=True)
        yield db
    finally:
        clear_active_db_session()
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
        reset_auth_security_stores()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        set_active_db_session(db_session)
        try:
            yield db_session
        finally:
            clear_active_db_session()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def login_headers(client: TestClient, email: str, password: str = "VietDelta@2026") -> dict[str, str]:
    resp = client.post("/api/v1/auth/local/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def backdate_buyer_next_action(
    db_session: Session, next_action_id: str | UUID, new_due_date: date
) -> None:
    """Backdate a BuyerNextAction in DB (API forbids creating past due_date per v1.2) and sync Buyer/Alert."""
    from app.modules.buyer.alerts_service import AlertEscalationService
    from app.modules.buyer.engagement_service import _sync_buyer_next_action_due_date
    from app.modules.buyer.models import Buyer, BuyerNextAction

    na = db_session.get(BuyerNextAction, UUID(str(next_action_id)))
    assert na is not None
    na.due_date = new_due_date
    buyer = db_session.get(Buyer, na.buyer_id)
    assert buyer is not None
    db_session.flush()
    _sync_buyer_next_action_due_date(db_session, buyer)
    AlertEscalationService.sync_alert_for_next_action(db_session, na)
    db_session.commit()
