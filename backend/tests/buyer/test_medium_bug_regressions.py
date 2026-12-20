"""Regression tests for Medium-severity bugs (BUG-07, BUG-08, BUG-09)."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.buyer.integrations.outlook.provider import get_mock_outlook_provider
from app.modules.buyer.integrations.outlook.sync_service import OutlookSyncService
from app.shared.models import User
from tests.conftest import login_headers


def test_bug07_inactive_contact_rejected_on_new_activity(
    client: TestClient,
) -> None:
    """BUG-07: Deactivated contact (is_active=False) cannot be attached to new Buyer activities."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")

    buyer = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Nordic Inactive Contact GmbH",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "initial_contact": {
                "contact_name": "Lukas Weber",
                "email": "l.weber@nordic.de",
            },
        },
        headers=sales_a1,
    ).json()

    temp_c = client.post(
        f"/api/v1/buyers/{buyer['id']}/contacts",
        json={"contact_name": "Temp Contact", "email": "temp@nordic.de", "is_primary": False},
        headers=sales_a1,
    ).json()

    # Soft-deactivate Temp Contact
    deact = client.patch(
        f"/api/v1/buyers/{buyer['id']}/contacts/{temp_c['id']}",
        json={"is_active": False},
        headers=sales_a1,
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    # Creating a new activity linked to inactive contact is rejected (422)
    act_fail = client.post(
        f"/api/v1/buyers/{buyer['id']}/activities",
        json={
            "contact_id": temp_c["id"],
            "interaction_type": "whatsapp",
            "interaction_quality": "ordinary",
            "summary": "Thử gắn liên hệ đã ngừng hoạt động",
        },
        headers=sales_a1,
    )
    assert act_fail.status_code == 422
    assert act_fail.json()["error"]["code"] == "INACTIVE_CONTACT"


def test_bug08_primary_contact_history_includes_names_and_vietnamese_reason(
    client: TestClient,
) -> None:
    """BUG-08: Primary contact history returns previous/new contact names, actor full name, and Vietnamese reasons."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")

    buyer = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Nordic Frozen DE",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "initial_contact": {
                "contact_name": "Lukas Weber",
                "email": "l.weber@nordicfrozen.de",
            },
        },
        headers=sales_a1,
    ).json()

    anna = client.post(
        f"/api/v1/buyers/{buyer['id']}/contacts",
        json={"contact_name": "Anna Muller", "email": "a.muller@nordicfrozen.de", "is_primary": False},
        headers=sales_a1,
    ).json()

    switched = client.post(
        f"/api/v1/buyers/{buyer['id']}/contacts/{anna['id']}/set-primary",
        json={"reason": "Cập nhật người phụ trách mua hàng mới"},
        headers=sales_a1,
    )
    assert switched.status_code == 200

    hist = client.get(
        f"/api/v1/buyers/{buyer['id']}/primary-contact-history",
        headers=sales_a1,
    )
    assert hist.status_code == 200
    rows = hist.json()
    assert len(rows) == 2

    latest = rows[0]
    assert latest["previous_contact_name"] == "Lukas Weber"
    assert latest["new_contact_name"] == "Anna Muller"
    assert latest["changed_by_user_name"]
    assert latest["reason"] == "Cập nhật người phụ trách mua hàng mới"

    initial = rows[1]
    assert initial["previous_contact_name"] is None
    assert initial["new_contact_name"] == "Lukas Weber"
    assert initial["changed_by_user_name"]
    assert "Primary Contact" not in (initial["reason"] or "")
    assert "người liên hệ chính" in (initial["reason"] or "")

    # Profile 360 also returns enriched contact & actor names
    p360 = client.get(f"/api/v1/buyers/{buyer['id']}/profile-360", headers=sales_a1)
    assert p360.status_code == 200
    p360_hist = p360.json()["contacts"]["primary_contact_history"]
    assert p360_hist[0]["previous_contact_name"] == "Lukas Weber"
    assert p360_hist[0]["new_contact_name"] == "Anna Muller"


def test_bug09_dev_sandbox_outlook_samples_sync_and_deduplicate(
    client: TestClient, db_session: Session
) -> None:
    """BUG-09: Dev mock_sandbox generates realistic matched/unmatched/internal emails and deduplicates on repeat sync."""
    provider = get_mock_outlook_provider()
    provider.clear()

    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    sales_user = db_session.scalar(
        select(User).where(User.email == "sales1@vietdelta.com.vn", User.is_active.is_(True))
    )
    assert sales_user is not None

    buyer = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Nordic Frozen Sandbox DE",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "initial_contact": {
                "contact_name": "Lukas Weber",
                "email": "l.weber@nordicfrozen.de",
            },
        },
        headers=sales_a1,
    ).json()

    # First sandbox sync: 2 auto-linked (outbound ordinary + inbound substantive), 2 unmatched (biz + personal), 1 internal skipped
    s1 = OutlookSyncService.sync_mailbox_for_user(
        db_session, sales_user, force_dev_sandbox_samples=True
    )
    assert s1.provider_name == "mock_sandbox"
    assert s1.synced_activities == 2
    assert s1.queued_unmatched == 2
    assert s1.skipped_internal == 1
    assert s1.skipped_duplicates == 0

    acts = client.get(f"/api/v1/buyers/{buyer['id']}/activities", headers=sales_a1).json()
    assert len(acts) == 2

    # SA-17: Outlook HTTP router is deferred (404); verify unmatched emails via DB
    assert client.get("/api/v1/outlook/unmatched-emails", headers=sales_a1).status_code == 404
    from app.modules.buyer.models import OutlookUnmatchedEmail

    queue = list(
        db_session.scalars(
            select(OutlookUnmatchedEmail).where(
                OutlookUnmatchedEmail.user_id == sales_user.id,
                OutlookUnmatchedEmail.queue_status == "pending",
            )
        ).all()
    )
    assert len(queue) == 2

    # Second sandbox sync immediately after: 0 new, 4 duplicates skipped, 1 internal skipped
    s2 = OutlookSyncService.sync_mailbox_for_user(
        db_session, sales_user, force_dev_sandbox_samples=True
    )
    assert s2.synced_activities == 0
    assert s2.queued_unmatched == 0
    assert s2.skipped_duplicates == 4
    assert s2.skipped_internal == 1
