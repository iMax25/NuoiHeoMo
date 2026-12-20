from datetime import date
from decimal import Decimal
from io import BytesIO
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.buyer.import_export_service import TEMPLATE_COLUMNS
from app.modules.buyer.models import ExportLog
from app.modules.buyer.ports import (
    BuyerOrderHistoryDTO,
    EmptyOrderHistoryReadPort,
    OrderSummaryDTO,
    set_order_history_read_port,
)
from app.modules.export_order.public_service import LiveOrderHistoryReadPort
from app.shared.models import Department
from tests.conftest import login_headers


class _FakeOrderHistoryPort(EmptyOrderHistoryReadPort):
    def __init__(self, order_count: int) -> None:
        self.order_count = order_count

    def get_buyer_order_history(self, buyer_id: UUID, ctx) -> BuyerOrderHistoryDTO:
        orders = [
            OrderSummaryDTO(
                order_id=uuid4(),
                order_code=f"VD-ORD-00{i + 1}",
                confirmation_date=date(2026, 12, i + 1),
                product_group="Frozen Food",
                market_region="Europe",
                order_profit=Decimal("9225.1250"),
                currency_code="USD",
                salesperson_id=ctx.user_id,
                department_id=ctx.department_id or uuid4(),
                opportunity_id=None,
            )
            for i in range(self.order_count)
        ]
        total_profit = sum((o.order_profit for o in orders), Decimal("0.0000"))
        return BuyerOrderHistoryDTO(
            connected=True,
            orders=orders,
            total_orders=len(orders),
            repeat_orders=max(0, len(orders) - 1),
            cumulative_profit=total_profit,
            currency_code="USD",
            last_order_date=orders[-1].confirmation_date if orders else None,
        )


def test_buyer_360_profile_ports_and_lifecycle_calculation(client: TestClient) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    buyer = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Bremen Frozen GmbH",
            "country_code": "DE",
            "buyer_source": "alibaba",
            "initial_contact": {"contact_name": "Uwe Becker", "email": "uwe@bremen.de"},
        },
        headers=sales_a1,
    ).json()
    buyer_id = buyer["id"]

    # 1. Live connected M2/M5 read ports with 0 orders -> new_buyer, profit serialized as exact string "0.0000"
    p360 = client.get(f"/api/v1/buyers/{buyer_id}/profile-360", headers=sales_a1)
    assert p360.status_code == 200, p360.text
    data = p360.json()
    assert data["overview"]["lifecycle_stage"] == "new_buyer"
    assert data["overview"]["cumulative_order_profit"] == "0.0000"
    assert data["opportunities"]["connected"] is True
    assert data["order_history"]["connected"] is True
    assert len(data["contacts"]["items"]) == 1

    # 2. Simulate Module 5 connected with 1 order -> transacted_buyer; 2 orders -> repeat_buyer
    try:
        set_order_history_read_port(_FakeOrderHistoryPort(order_count=1))
        p_one = client.get(f"/api/v1/buyers/{buyer_id}/profile-360", headers=sales_a1).json()
        assert p_one["overview"]["lifecycle_stage"] == "transacted_buyer"
        assert p_one["overview"]["cumulative_order_profit"] == "9225.1250"

        set_order_history_read_port(_FakeOrderHistoryPort(order_count=2))
        p_two = client.get(f"/api/v1/buyers/{buyer_id}/profile-360", headers=sales_a1).json()
        assert p_two["overview"]["lifecycle_stage"] == "repeat_buyer"
        assert p_two["overview"]["cumulative_order_profit"] == "18450.2500"
        assert p_two["order_history"]["repeat_orders"] == 1
    finally:
        set_order_history_read_port(LiveOrderHistoryReadPort())


def test_excel_buyer_import_preview_no_auto_overwrite_and_dept_mgr_confirmation(
    client: TestClient, db_session: Session
) -> None:
    it_headers = login_headers(client, "it.admin@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    mgr_a3 = login_headers(client, "manager.a3@vietdelta.com.vn")
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")

    dept_a1 = db_session.scalar(select(Department).where(Department.code == "A1"))
    assert dept_a1 is not None

    # Download standard template works
    tpl = client.get("/api/v1/buyer-imports/template", headers=mgr_a1)
    assert tpl.status_code == 200
    assert "spreadsheetml" in tpl.headers["content-type"]

    # Create an existing Buyer in A1 so Row 4 triggers an intra-department duplicate warning
    existing = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Existing Alpha Foods GmbH",
            "country_code": "DE",
            "website": "https://alphafoods.de",
            "buyer_source": "alibaba",
        },
        headers=sales_a1,
    ).json()

    # Build Excel workbook with 3 data rows: 1 valid, 1 invalid, 1 duplicate warning
    wb = Workbook()
    ws = wb.active
    ws.append(TEMPLATE_COLUMNS)
    # Row 2: Valid new buyer
    ws.append(
        [
            "Imported Sea Moss LLC",
            "Imported Sea Moss",
            "ISM",
            "US",
            "Miami",
            "100 Bay Rd",
            "https://importedseamoss.com",
            "tradesparq",
            "",
            "distributor",
            "",
            "sea_moss,coconut_products",
            "sales1@vietdelta.com.vn",
            "John Doe",
            "Buyer",
            "john@importedseamoss.com",
            "+13055550101",
            "+13055550101",
        ]
    )
    # Row 3: Invalid (missing company name + wrong department owner sales3)
    ws.append(
        [
            "",
            "",
            "",
            "DE",
            "",
            "",
            "",
            "alibaba",
            "",
            "",
            "",
            "",
            "sales3@vietdelta.com.vn",
            "",
            "",
            "",
            "",
            "",
        ]
    )
    # Row 4: Duplicate of Existing Alpha Foods GmbH (same domain alphafoods.de)
    ws.append(
        [
            "Alpha Foods GmbH",
            "",
            "",
            "DE",
            "Berlin",
            "",
            "www.alphafoods.de",
            "google_search",
            "",
            "",
            "",
            "",
            "sales1@vietdelta.com.vn",
            "",
            "",
            "",
            "",
            "",
        ]
    )
    buf = BytesIO()
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    # Sales rep & IT Admin are strictly blocked from Excel Buyer Import (SA-04)
    assert (
        client.get("/api/v1/buyer-imports/template", headers=it_headers).status_code == 403
    )
    assert (
        client.post(
            "/api/v1/buyer-imports",
            files={"file": ("a1.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            headers=sales_a1,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/buyer-imports",
            data={"department_id": str(dept_a1.id)},
            files={"file": ("a1_buyers.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            headers=it_headers,
        ).status_code
        == 403
    )

    # Dept A1 Manager uploads Excel file -> preview generated cleanly
    upload = client.post(
        "/api/v1/buyer-imports",
        files={"file": ("a1_buyers.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=mgr_a1,
    )
    assert upload.status_code == 201, upload.text
    job = upload.json()
    job_id = job["id"]
    assert job["total_rows"] == 3
    assert job["valid_rows"] == 2
    assert job["error_rows"] == 1
    assert job["duplicate_warning_rows"] == 1

    # Error-rows export (.xlsx) works for Dept A1 Manager and is blocked for IT Admin
    err_export = client.get(f"/api/v1/buyer-imports/{job_id}/errors-export", headers=mgr_a1)
    assert err_export.status_code == 200
    assert err_export.content[:2] == b"PK"
    assert (
        client.get(f"/api/v1/buyer-imports/{job_id}/errors-export", headers=it_headers).status_code
        == 403
    )

    rows_by_num = {r["row_number"]: r for r in job["rows"]}
    assert rows_by_num[2]["resolution_action"] == "create_new"
    assert rows_by_num[3]["resolution_action"] == "skip"
    assert len(rows_by_num[3]["validation_errors"]) >= 2
    assert rows_by_num[4]["resolution_action"] == "pending"  # No auto-overwrite!
    assert rows_by_num[4]["duplicate_candidates"][0]["buyer_id"] == existing["id"]

    # IT Admin CANNOT confirm official import (Rule XX)
    assert (
        client.post(f"/api/v1/buyer-imports/{job_id}/confirm", headers=it_headers).status_code
        == 403
    )
    # Dept A3 Manager CANNOT confirm A1's import
    assert (
        client.post(f"/api/v1/buyer-imports/{job_id}/confirm", headers=mgr_a3).status_code
        == 403
    )
    # Dept A1 Manager CANNOT confirm while Row 4 is unresolved ('pending')
    unresolved = client.post(f"/api/v1/buyer-imports/{job_id}/confirm", headers=mgr_a1)
    assert unresolved.status_code == 422
    assert unresolved.json()["error"]["code"] == "UNRESOLVED_DUPLICATE_ROWS"

    # Dept A1 Manager marks Row 4 as 'skip', then confirms officially
    assert (
        client.patch(
            f"/api/v1/buyer-imports/{job_id}/rows/{rows_by_num[4]['id']}",
            json={"resolution_action": "skip"},
            headers=mgr_a1,
        ).status_code
        == 200
    )
    confirmed = client.post(
        f"/api/v1/buyer-imports/{job_id}/confirm",
        json={"confirmation_note": "Trưởng phòng A1 đã xác minh danh sách phòng"},
        headers=mgr_a1,
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "completed"
    assert confirmed.json()["imported_rows"] == 1
    assert confirmed.json()["skipped_rows"] == 2

    # Verify imported Buyer exists in A1 with Contact & 2 Product Interests
    found = client.get("/api/v1/buyers?q=Imported+Sea+Moss", headers=sales_a1).json()
    assert found["pagination"]["total_items"] == 1
    imp_buyer = found["items"][0]
    assert imp_buyer["primary_contact"]["contact_name"] == "John Doe"
    assert len(imp_buyer["product_interests"]) == 2


def test_buyer_excel_export_policy_scope_and_audit_log(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    dept_a3 = db_session.scalar(select(Department).where(Department.code == "A3"))
    assert dept_a3 is not None

    client.post(
        "/api/v1/buyers",
        json={"legal_name": "A1 Export Buyer", "country_code": "DE", "buyer_source": "alibaba"},
        headers=sales_a1,
    )
    client.post(
        "/api/v1/buyers",
        json={"legal_name": "A3 Secret Buyer", "country_code": "US", "buyer_source": "alibaba"},
        headers=sales_a3,
    )

    # 1. Sales rep blocked by default role_export_policy
    assert client.post("/api/v1/buyers/export", json={}, headers=sales_a1).status_code == 403

    # 2. Dept A1 manager cannot export Dept A3
    assert (
        client.post(
            "/api/v1/buyers/export",
            json={"department_id": str(dept_a3.id)},
            headers=mgr_a1,
        ).status_code
        == 403
    )

    # 3. Dept A1 manager exports Excel -> contains ONLY A1 Buyer, logged in export_logs
    exp_resp = client.post("/api/v1/buyers/export", json={}, headers=mgr_a1)
    assert exp_resp.status_code == 200
    assert exp_resp.headers["X-Export-Row-Count"] == "1"
    wb = load_workbook(filename=BytesIO(exp_resp.content))
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    assert len(rows) == 2  # Header + 1 A1 buyer
    assert rows[1][1] == "A1 Export Buyer"

    logs = db_session.scalars(select(ExportLog)).all()
    assert len(logs) == 1
    assert logs[0].row_count == 1

    # 4. Director updates role_export_policy to allow sales_rep -> sales_a1 can export own Buyers
    assert (
        client.put(
            "/api/v1/admin/export-policies/sales_rep",
            json={
                "can_export_buyer_excel": True,
                "can_export_reports": False,
                "reason": "Cho phép nhân viên xuất danh sách Buyer của chính mình",
            },
            headers=director,
        ).status_code
        == 200
    )
    sales_exp = client.post("/api/v1/buyers/export", json={}, headers=sales_a1)
    assert sales_exp.status_code == 200
    assert sales_exp.headers["X-Export-Row-Count"] == "1"
