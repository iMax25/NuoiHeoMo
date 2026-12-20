"""Regression tests for HIGH-severity pre-acceptance bugs (BUG-02 through BUG-06)."""

from datetime import UTC, datetime, timedelta
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.shared.models import Product, ProductGroup, User
from tests.conftest import login_headers


def _create_buyer_and_pg(
    client: TestClient, db_session: Session, headers: dict[str, str], name: str = "Nordic Frozen DE"
) -> tuple[dict, ProductGroup, ProductGroup, Product]:
    resp = client.post(
        "/api/v1/buyers",
        json={"legal_name": name, "country_code": "DE", "buyer_source": "alibaba"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    pg_frozen = db_session.scalar(select(ProductGroup).where(ProductGroup.code == "frozen_food"))
    pg_coconut = db_session.scalar(select(ProductGroup).where(ProductGroup.code == "coconut_products"))
    p_mango = db_session.scalar(select(Product).where(Product.code == "frozen_mango"))
    assert pg_frozen is not None and pg_coconut is not None and p_mango is not None
    return resp.json(), pg_frozen, pg_coconut, p_mango


def test_bug02_opportunity_create_idempotency_guard_prevents_duplicates(
    client: TestClient, db_session: Session
) -> None:
    """BUG-02: Re-submitting POST /opportunities with same Idempotency-Key creates only 1 Opportunity."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    buyer, pg_frozen, _, p_mango = _create_buyer_and_pg(client, db_session, sales_a1)

    payload = {
        "buyer_id": buyer["id"],
        "line_items": [
            {
                "product_group_id": str(pg_frozen.id),
                "product_id": str(p_mango.id),
                "product_name": p_mango.name,
                "pricing_mode": "unit_based",
                "currency_code": "USD",
            }
        ],
    }
    idemp_headers = {**sales_a1, "Idempotency-Key": "test-double-click-key-001"}

    first = client.post("/api/v1/opportunities", json=payload, headers=idemp_headers)
    assert first.status_code == 201, first.text
    second = client.post("/api/v1/opportunities", json=payload, headers=idemp_headers)
    assert second.status_code == 201, second.text

    assert first.json()["id"] == second.json()["id"]
    assert first.json()["opportunity_code"] == second.json()["opportunity_code"]

    listing = client.get("/api/v1/opportunities", headers=sales_a1)
    assert listing.status_code == 200
    assert listing.json()["pagination"]["total_items"] == 1


def test_bug03_bug04_bug05_line_item_edit_basic_complete_and_8_negotiation_topics(
    client: TestClient, db_session: Session
) -> None:
    """BUG-03, BUG-04, BUG-05: Edit line item (incl. spec & group change), reach basic_complete, and log all 8 negotiation topics."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    buyer, pg_frozen, pg_coconut, p_mango = _create_buyer_and_pg(client, db_session, sales_a1)

    # Quick create with ONLY Buyer + Product -> data_completeness == incomplete
    created = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "line_items": [
                {
                    "product_group_id": str(pg_frozen.id),
                    "product_id": str(p_mango.id),
                    "product_name": p_mango.name,
                    "pricing_mode": "unit_based",
                    "currency_code": "USD",
                }
            ],
        },
        headers=sales_a1,
    )
    assert created.status_code == 201, created.text
    opp = created.json()
    assert opp["data_completeness"] == "incomplete"
    line_id = opp["line_items"][0]["id"]

    # BUG-03: Edit existing Line Item #1 to add qty, unit, selling/purchasing prices & product_specification
    patched_line = client.patch(
        f"/api/v1/opportunities/{opp['id']}/line-items/{line_id}",
        json={
            "product_specification": "IQF, 10kg/carton, Brix >= 14",
            "quantity": "20",
            "unit": "MT",
            "unit_selling_price": "2500",
            "unit_purchasing_price": "1900",
            "reason": "Bổ sung số lượng, giá và quy cách sau khi khách xác nhận",
        },
        headers=sales_a1,
    )
    assert patched_line.status_code == 200, patched_line.text
    opp_after_line = patched_line.json()
    assert opp_after_line["line_items"][0]["product_specification"] == "IQF, 10kg/carton, Brix >= 14"
    assert opp_after_line["is_profit_calculable"] is True
    assert opp_after_line["estimated_profit_usd"] == "12000.0000"
    assert opp_after_line["data_completeness"] == "updating"

    # BUG-03 edge case: Switching product_group_id while setting product_id=None with custom product_name succeeds
    switched = client.patch(
        f"/api/v1/opportunities/{opp['id']}/line-items/{line_id}",
        json={
            "product_group_id": str(pg_coconut.id),
            "product_id": None,
            "product_name": "Desiccated Coconut Fine Grade",
            "reason": "Khách chuyển nhu cầu sang cơm dừa",
        },
        headers=sales_a1,
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["line_items"][0]["product_group_id"] == str(pg_coconut.id)
    assert switched.json()["line_items"][0]["product_id"] is None

    # BUG-04: Update commercial terms including destination_country_code -> transitions to basic_complete
    patched_opp = client.patch(
        f"/api/v1/opportunities/{opp['id']}",
        json={
            "destination_country_code": "DE",
            "destination_port": "Hamburg",
            "incoterms": "CIF",
            "payment_terms": "TT",
            "currency_code": "USD",
            "expected_purchase_time": "Q2/2027",
            "buying_requirement": "Giao định kỳ 2 container/tháng",
        },
        headers=sales_a1,
    )
    assert patched_opp.status_code == 200, patched_opp.text
    assert patched_opp.json()["destination_country_code"] == "DE"
    assert patched_opp.json()["data_completeness"] == "basic_complete"

    # BUG-05: All 8 canonical NegotiationTopic enums succeed with 201 Created
    all_topics = [
        "selling_price",
        "spec_quality",
        "quantity",
        "packaging_label",
        "delivery_time",
        "incoterms",
        "payment_terms",
        "special_agreements",
    ]
    for topic in all_topics:
        note_resp = client.post(
            f"/api/v1/opportunities/{opp['id']}/negotiation-notes",
            json={
                "topic": topic,
                "summary": f"Trao đổi thương mại về chủ đề {topic}",
                "previous_terms": "Điều khoản cũ",
                "agreed_or_proposed_terms": "Điều khoản đề xuất mới",
            },
            headers=sales_a1,
        )
        assert note_resp.status_code == 201, f"Topic {topic} failed: {note_resp.text}"


def test_bug06_opportunity_async_celery_export_jobs_202_and_rbac(
    client: TestClient, db_session: Session
) -> None:
    """BUG-06: Opportunity Excel and Opportunity Report (XLSX/PDF) export via 202 Accepted + /jobs/{job_id} with strict RBAC."""
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")
    assistant = login_headers(client, "assistant@vietdelta.com.vn")

    buyer, pg_frozen, _, p_mango = _create_buyer_and_pg(client, db_session, sales_a1)
    assert (
        client.post(
            "/api/v1/opportunities",
            json={
                "buyer_id": buyer["id"],
                "line_items": [
                    {
                        "product_group_id": str(pg_frozen.id),
                        "product_id": str(p_mango.id),
                        "product_name": p_mango.name,
                        "pricing_mode": "unit_based",
                        "currency_code": "USD",
                        "quantity": "10",
                        "unit": "MT",
                        "unit_selling_price": "2200",
                        "unit_purchasing_price": "1700",
                    }
                ],
            },
            headers=sales_a1,
        ).status_code
        == 201
    )

    # 1. Sales Rep and IT Admin are blocked (403) on async Opportunity export endpoints
    assert client.post("/api/v1/opportunities/export-jobs", headers=sales_a1).status_code == 403
    assert client.post("/api/v1/opportunities/export-jobs", headers=it_admin).status_code == 403
    assert (
        client.post(
            "/api/v1/opportunity-reports/profit_comparison/export-jobs?file_format=xlsx&period=this_month",
            headers=sales_a1,
        ).status_code
        == 403
    )

    # 2. Dept Manager A1 enqueues Opportunity list Excel export -> 202 Accepted -> poll -> download .xlsx
    enq_opp = client.post("/api/v1/opportunities/export-jobs", headers=mgr_a1)
    assert enq_opp.status_code == 202, enq_opp.text
    job_opp = enq_opp.json()
    assert job_opp["job_type"] == "opportunity_data_export_excel"
    job_opp_id = job_opp["job_id"]

    st_opp = client.get(f"/api/v1/jobs/{job_opp_id}", headers=mgr_a1)
    assert st_opp.status_code == 200
    assert st_opp.json()["status"] == "completed"
    assert st_opp.json()["file_name"] == "vietdelta-opportunities.xlsx"

    dl_opp = client.get(f"/api/v1/jobs/{job_opp_id}/download", headers=mgr_a1)
    assert dl_opp.status_code == 200
    wb = load_workbook(filename=BytesIO(dl_opp.content))
    assert wb.active is not None
    assert wb.active.max_row >= 2

    # Unrelated user & IT Admin cannot access or download job
    assert client.get(f"/api/v1/jobs/{job_opp_id}", headers=sales_a3).status_code == 404
    assert client.get(f"/api/v1/jobs/{job_opp_id}/download", headers=sales_a3).status_code == 404
    assert client.get(f"/api/v1/jobs/{job_opp_id}", headers=it_admin).status_code == 404
    assert client.get(f"/api/v1/jobs/{job_opp_id}/download", headers=it_admin).status_code == 404

    # 3. Director enqueues Opportunity Report (XLSX & PDF) -> 202 Accepted -> poll -> download
    for fmt, expected_prefix in [("xlsx", b"PK"), ("pdf", b"%PDF-")]:
        rep_enq = client.post(
            f"/api/v1/opportunity-reports/profit_comparison/export-jobs?file_format={fmt}&period=this_month",
            headers=director,
        )
        assert rep_enq.status_code == 202, rep_enq.text
        rep_job_id = rep_enq.json()["job_id"]
        rep_st = client.get(f"/api/v1/jobs/{rep_job_id}", headers=director)
        assert rep_st.status_code == 200
        assert rep_st.json()["status"] == "completed"
        rep_dl = client.get(f"/api/v1/jobs/{rep_job_id}/download", headers=director)
        assert rep_dl.status_code == 200
        assert rep_dl.content.startswith(expected_prefix)

    # 4. Revoked Director Assistant delegation blocks download of previously created opportunity export job
    assistant_user = db_session.scalar(
        select(User).where(User.email == "assistant@vietdelta.com.vn")
    )
    assert assistant_user is not None
    grant = client.post(
        "/api/v1/delegation-grants",
        json={
            "grantee_user_id": str(assistant_user.id),
            "access_level": "read_and_export",
            "scope_type": "company",
            "scope_ids": [],
            "allowed_report_types": ["ALL"],
            "purpose": "Xuất báo cáo cơ hội định kỳ",
            "starts_at": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
            "expires_at": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        },
        headers=director,
    )
    assert grant.status_code == 201
    grant_id = grant.json()["id"]

    asst_enq = client.post(
        "/api/v1/opportunity-reports/profit_comparison/export-jobs?file_format=pdf&period=this_month",
        headers=assistant,
    )
    assert asst_enq.status_code == 202
    asst_job_id = asst_enq.json()["job_id"]
    assert client.get(f"/api/v1/jobs/{asst_job_id}/download", headers=assistant).status_code == 200

    assert (
        client.post(
            f"/api/v1/delegation-grants/{grant_id}/revoke",
            json={"reason": "Kết thúc ủy quyền"},
            headers=director,
        ).status_code
        == 200
    )
    assert client.get(f"/api/v1/jobs/{asst_job_id}/download", headers=assistant).status_code == 403
