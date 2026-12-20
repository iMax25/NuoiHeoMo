from datetime import UTC, datetime, timedelta
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import business_today
from app.modules.buyer.alerts_service import AlertEscalationService
from app.modules.buyer.models import Alert
from app.shared.models import AuditLog, Department, ProductGroup
from tests.conftest import backdate_buyer_next_action, login_headers


def _make_xlsx_bytes(headers: list[str], rows: list[list[object]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(headers)
    for r in rows:
        ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_bug04_pdf_export_embeds_unicode_vietnamese_font(client: TestClient) -> None:
    director = login_headers(client, "director@vietdelta.com.vn")
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")

    client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Công ty Thực phẩm Đức Việt",
            "country_code": "DE",
            "buyer_source": "alibaba",
        },
        headers=sales_a1,
    )

    resp = client.post(
        "/api/v1/reports/buyer_database/export",
        json={"file_format": "pdf", "period": "this_month"},
        headers=director,
    )
    assert resp.status_code == 200
    assert resp.content.startswith(b"%PDF-")
    # Embedded TrueType Unicode font subset (ReportLab emits /Subtype /TrueType & /F2+0)
    assert b"/Subtype /TrueType" in resp.content or b"/CIDFontType2" in resp.content
    assert b"/F2+0" in resp.content


def test_h05_excel_formula_injection_neutralized_in_buyer_and_report_exports(
    client: TestClient,
) -> None:
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "=CMD|' /C calc'!A0",
            "trading_name": "+1+1",
            "abbreviated_name": "-2+3",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "initial_contact": {
                "contact_name": "@SUM(A1:A5)",
                "email": "safe@formula-test.de",
            },
        },
        headers=mgr_a1,
    )

    # 1. Buyer Data Excel export neutralizes all formula trigger cells
    exp = client.post("/api/v1/buyers/export", json={}, headers=mgr_a1)
    assert exp.status_code == 200
    wb = load_workbook(filename=BytesIO(exp.content))
    ws = wb.active
    assert ws is not None
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    assert len(rows) == 1
    row = rows[0]
    assert str(row[1]).startswith("'")  # display_name (+1+1)
    assert str(row[2]).startswith("'")  # legal_name (=CMD...)
    assert str(row[3]).startswith("'")  # trading_name (+1+1)
    assert str(row[4]).startswith("'")  # abbreviated_name (-2+3)
    assert str(row[16]).startswith("'")  # primary contact (@SUM...)

    # 2. Report Excel export also neutralizes dangerous labels
    rep = client.post(
        "/api/v1/reports/buyer_performance/export",
        json={"file_format": "xlsx", "period": "this_month"},
        headers=director,
    )
    assert rep.status_code == 200
    rwb = load_workbook(filename=BytesIO(rep.content))
    rws = rwb.active
    assert rws is not None
    all_cells = [str(c) for r in rws.iter_rows(values_only=True) for c in r if c is not None]
    assert not any(c.startswith(("=", "+", "@")) for c in all_cells)


def test_h06_excel_upload_rejects_bad_extension_xxe_dtd_and_zip_bomb(
    client: TestClient,
) -> None:
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")

    # 1. Wrong file extension
    bad_ext = client.post(
        "/api/v1/buyer-imports",
        files={"file": ("buyers.csv", b"legal_name,country_code\nFoo,DE", "text/csv")},
        headers=mgr_a1,
    )
    assert bad_ext.status_code == 422
    assert bad_ext.json()["error"]["code"] == "INVALID_EXCEL_EXTENSION"

    # 2. Non-ZIP bytes disguised as .xlsx
    bad_magic = client.post(
        "/api/v1/buyer-imports",
        files={"file": ("fake.xlsx", b"NOT_A_ZIP_FILE", "application/octet-stream")},
        headers=mgr_a1,
    )
    assert bad_magic.status_code == 422
    assert bad_magic.json()["error"]["code"] == "INVALID_EXCEL_FILE"

    # 3. XXE / DTD XML payload inside .xlsx archive
    xxe_buf = BytesIO()
    with ZipFile(xxe_buf, "w", ZIP_DEFLATED) as zf:
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><workbook/>',
        )
    xxe_resp = client.post(
        "/api/v1/buyer-imports",
        files={"file": ("xxe.xlsx", xxe_buf.getvalue(), "application/octet-stream")},
        headers=mgr_a1,
    )
    assert xxe_resp.status_code == 422
    assert xxe_resp.json()["error"]["code"] == "UNSAFE_XML_CONTENT"

    # 4. Zip Bomb (high compression ratio / > 50 MB uncompressed)
    bomb_buf = BytesIO()
    with ZipFile(bomb_buf, "w", ZIP_DEFLATED) as zf:
        zf.writestr("xl/huge.xml", b"0" * (52 * 1024 * 1024))
    bomb_resp = client.post(
        "/api/v1/buyer-imports",
        files={"file": ("bomb.xlsx", bomb_buf.getvalue(), "application/octet-stream")},
        headers=mgr_a1,
    )
    assert bomb_resp.status_code == 422
    assert bomb_resp.json()["error"]["code"] == "EXCEL_ZIP_BOMB_DETECTED"


def test_bug08_bug18_m03_dynamic_other_detail_verified_update_and_owner_toctou(
    client: TestClient, db_session: Session
) -> None:
    it_admin = login_headers(client, "it.admin@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    assert dept_a1 is not None

    # Create custom source & type with requires_other_detail=True (code != "other")
    assert (
        client.post(
            "/api/v1/admin/buyer-sources",
            json={
                "code": "partner_ref",
                "name": "Giới thiệu từ đối tác",
                "requires_other_detail": True,
                "display_order": 20,
            },
            headers=it_admin,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/admin/buyer-types",
            json={
                "code": "custom_vip",
                "name": "Khách VIP đặc biệt",
                "requires_other_detail": True,
                "display_order": 20,
            },
            headers=it_admin,
        ).status_code
        == 201
    )

    # Create a temporary rep to test TOCTOU offboarding between preview and confirm
    temp_rep = client.post(
        "/api/v1/users",
        json={
            "email": "temp.import.rep@vietdelta.com.vn",
            "full_name": "Temp Rep",
            "role": "sales_rep",
            "department_id": str(dept_a1.id),
            "password": "Password@2026",
        },
        headers=it_admin,
    ).json()

    headers_cols = [
        "legal_name",
        "country_code",
        "website",
        "buyer_source",
        "buyer_source_other_detail",
        "buyer_type",
        "buyer_type_other_detail",
        "product_interests",
        "owner_email",
        "contact_name",
        "contact_email",
    ]
    xlsx = _make_xlsx_bytes(
        headers_cols,
        [
            [
                "Osaka Dynamic Partner KK",
                "JP",
                "https://osaka-partner.jp",
                "partner_ref",
                "Đối tác thương mại Osaka",
                "custom_vip",
                "Chuỗi phân phối VIP Kansai",
                "frozen_food",
                "temp.import.rep@vietdelta.com.vn",
                "Kenji Sato",
                "kenji@osaka-partner.jp",
            ]
        ],
    )

    up = client.post(
        "/api/v1/buyer-imports",
        files={"file": ("dynamic.xlsx", xlsx, "application/octet-stream")},
        headers=mgr_a1,
    )
    assert up.status_code == 201, up.text
    job_id = up.json()["id"]

    # Offboard temp_rep BEFORE confirm to trigger M-03 TOCTOU guard
    assert (
        client.post(
            f"/api/v1/users/{temp_rep['id']}/offboard",
            json={"reason": "Nghỉ việc trước khi confirm import"},
            headers=it_admin,
        ).status_code
        == 200
    )

    conf = client.post(
        f"/api/v1/buyer-imports/{job_id}/confirm",
        json={"confirmation_note": "Xác nhận nhập BUG-08"},
        headers=mgr_a1,
    )
    assert conf.status_code == 200, conf.text
    created_buyer_id = conf.json()["rows"][0]["created_buyer_id"]
    b_out = client.get(f"/api/v1/buyers/{created_buyer_id}", headers=mgr_a1).json()
    # BUG-08: Dynamic other_detail preserved!
    assert b_out["buyer_source_other_detail"] == "Đối tác thương mại Osaka"
    assert b_out["buyer_type_other_detail"] == "Chuỗi phân phối VIP Kansai"
    # M-03 TOCTOU: Locked owner fell back safely to unassigned
    assert b_out["owner_user_id"] is None
    assert b_out["assignment_status"] == "unassigned"

    # Second upload matching Osaka Dynamic Partner KK with new Product Interest + new Contact -> verified_update
    pg_coco = db_session.scalar(select(ProductGroup).where(ProductGroup.code == "coconut_products"))
    assert pg_coco is not None
    xlsx2 = _make_xlsx_bytes(
        headers_cols,
        [
            [
                "Osaka Dynamic Partner KK",
                "JP",
                "https://osaka-partner.jp",
                "partner_ref",
                "Đối tác thương mại Osaka",
                "custom_vip",
                "Chuỗi phân phối VIP Kansai",
                "coconut_products",
                "",
                "Yuki Tanaka",
                "yuki@osaka-partner.jp",
            ]
        ],
    )
    up2 = client.post(
        "/api/v1/buyer-imports",
        files={"file": ("update.xlsx", xlsx2, "application/octet-stream")},
        headers=mgr_a1,
    ).json()
    row2_id = up2["rows"][0]["id"]
    assert (
        client.patch(
            f"/api/v1/buyer-imports/{up2['id']}/rows/{row2_id}",
            json={"resolution_action": "verified_update", "target_buyer_id": created_buyer_id},
            headers=mgr_a1,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/buyer-imports/{up2['id']}/confirm",
            json={"confirmation_note": "Bổ sung liên hệ & sản phẩm"},
            headers=mgr_a1,
        ).status_code
        == 200
    )

    # BUG-18.6 & M-03 (3): New product interest, new contact, and per-buyer audit log recorded
    b_after = client.get(f"/api/v1/buyers/{created_buyer_id}", headers=mgr_a1).json()
    assert len(b_after["product_interests"]) == 2
    contacts = client.get(f"/api/v1/buyers/{created_buyer_id}/contacts", headers=mgr_a1).json()
    assert len(contacts) == 2
    audit = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "buyer.import_verified_update")
    )
    assert audit is not None


def test_bug09_contact_add_and_update_email_triggers_duplicate_scan(
    client: TestClient,
) -> None:
    """
    Updated for intra-department definite duplicate hard-block:
    - Same contact email on another Buyer in the SAME department is hard-blocked (409).
    - Same contact email on a Buyer in a DIFFERENT department is allowed (201/200) and
      triggers a cross-department monitoring flag visible to Group Manager.
    """
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")

    b1 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Alpha Trading Ltd", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    b2 = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Zeta Imports Corp", "country_code": "US", "buyer_source": "google_search"},
        headers=mgr_a1,
    ).json()

    assert client.get("/api/v1/buyer-duplicates", headers=mgr_a1).json() == []

    # Add contact email to b1 (Dept A1) -> succeeds
    assert (
        client.post(
            f"/api/v1/buyers/{b1['id']}/contacts",
            json={"contact_name": "Shared Buyer 1", "email": "shared.buyer@samecorp.com"},
            headers=sales_a1,
        ).status_code
        == 201
    )
    # Adding the exact same email to another Buyer in the SAME dept A1 is hard-blocked (409)
    dup_add = client.post(
        f"/api/v1/buyers/{b2['id']}/contacts",
        json={"contact_name": "Shared Buyer 2", "email": "SHARED.BUYER@samecorp.com"},
        headers=mgr_a1,
    )
    assert dup_add.status_code == 409
    assert dup_add.json()["error"]["code"] == "DUPLICATE_BUYER_INTRA_DEPARTMENT"

    # PATCHing an existing contact's email to collide with another Buyer in same dept A1 is also blocked (409)
    b3 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Omega Foods SA",
            "country_code": "FR",
            "buyer_source": "referral_relationship",
            "initial_contact": {"contact_name": "Jean", "email": "jean@omega.fr"},
        },
        headers=mgr_a1,
    ).json()
    c3_id = b3["primary_contact"]["id"]
    dup_patch = client.patch(
        f"/api/v1/buyers/{b3['id']}/contacts/{c3_id}",
        json={"email": "shared.buyer@samecorp.com"},
        headers=mgr_a1,
    )
    assert dup_patch.status_code == 409
    assert dup_patch.json()["error"]["code"] == "DUPLICATE_BUYER_INTRA_DEPARTMENT"

    # Across DIFFERENT departments (A3 vs A1), adding & updating contact email succeeds independently without blocking or leaking A1
    b_a3 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Delta Foods A3",
            "country_code": "FR",
            "buyer_source": "tradesparq",
            "initial_contact": {"contact_name": "Claire", "email": "claire@delta-a3.fr"},
        },
        headers=sales_a3,
    ).json()
    c_a3_id = b_a3["primary_contact"]["id"]
    assert (
        client.patch(
            f"/api/v1/buyers/{b_a3['id']}/contacts/{c_a3_id}",
            json={"email": "SHARED.BUYER@samecorp.com"},
            headers=sales_a3,
        ).status_code
        == 200
    )
    # Plan A (BUG-MD-02): Contacts are strictly private per department; no noisy cross_* duplicate flags emitted.
    ga_flags = client.get("/api/v1/buyer-duplicates", headers=group_a).json()
    assert not any(f["scope"] == "cross_department_same_group" for f in ga_flags)


def test_bug14_async_export_jobs_202_contract_and_owner_isolation(
    client: TestClient,
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    client.post(
        "/api/v1/buyers",
        json={"legal_name": "Async Export GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    )

    # Sales Rep blocked by default policy even on async endpoint
    assert client.post("/api/v1/buyers/export-jobs", json={}, headers=sales_a1).status_code == 403

    # Dept Manager A1 enqueues Buyer Data Excel export job -> 202 Accepted
    enq = client.post("/api/v1/buyers/export-jobs", json={}, headers=mgr_a1)
    assert enq.status_code == 202
    job = enq.json()
    job_id = job["job_id"]
    assert job["job_type"] == "buyer_data_export_excel"

    # Owner checks status & downloads valid .xlsx
    st = client.get(f"/api/v1/jobs/{job_id}", headers=mgr_a1)
    assert st.status_code == 200
    assert st.json()["status"] == "completed"
    dl = client.get(f"/api/v1/jobs/{job_id}/download", headers=mgr_a1)
    assert dl.status_code == 200
    wb = load_workbook(filename=BytesIO(dl.content))
    assert wb.active is not None

    # Unrelated user (sales_a3) CANNOT view or download another user's job (404)
    assert client.get(f"/api/v1/jobs/{job_id}", headers=sales_a3).status_code == 404
    assert client.get(f"/api/v1/jobs/{job_id}/download", headers=sales_a3).status_code == 404

    # Director can enqueue async PDF report job -> 202 & download Unicode PDF
    rep_enq = client.post(
        "/api/v1/reports/buyer_database/export-jobs",
        json={"file_format": "pdf", "period": "this_month"},
        headers=director,
    )
    assert rep_enq.status_code == 202
    rep_job_id = rep_enq.json()["job_id"]
    rep_dl = client.get(f"/api/v1/jobs/{rep_job_id}/download", headers=director)
    assert rep_dl.status_code == 200
    assert rep_dl.content.startswith(b"%PDF-")


def test_bug15_alert_sweep_auto_completes_resolved_next_action_without_escalating(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")

    b = client.post(
        "/api/v1/buyers",
        json={"legal_name": "Auto Close Alert GmbH", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    ).json()
    na = client.post(
        f"/api/v1/buyers/{b['id']}/next-actions",
        json={"action_description": "Send price quote", "due_date": business_today().isoformat()},
        headers=sales_a1,
    ).json()
    backdate_buyer_next_action(db_session, na["id"], business_today() - timedelta(days=1))

    now = datetime.now(UTC)
    # Alert is created immediately on overdue Next Action; sweep is idempotent
    AlertEscalationService.run_sweep(db_session, now_utc=now)
    initial_alerts = db_session.scalars(
        select(Alert).where(Alert.alert_type == "next_action_overdue")
    ).all()
    assert len(initial_alerts) == 1
    assert initial_alerts[0].status == "new"

    # Sales Rep completes the overdue Next Action -> auto-completes alert immediately!
    assert (
        client.post(
            f"/api/v1/next-actions/{na['id']}/complete",
            json={"completion_result": "Đã gửi bảng giá đầy đủ"},
            headers=sales_a1,
        ).status_code
        == 200
    )

    # Next sweep (+3 days) MUST auto-complete the alert rather than escalating to Dept Manager!
    s2 = AlertEscalationService.run_sweep(db_session, now_utc=now + timedelta(days=3))
    assert s2["escalated_alerts"] == 0

    all_alerts = db_session.scalars(
        select(Alert).where(Alert.alert_type == "next_action_overdue")
    ).all()
    assert len(all_alerts) == 1
    assert all_alerts[0].status == "completed"
    assert all_alerts[0].current_level == "sales_rep"
    assert all_alerts[0].escalation_count == 0
