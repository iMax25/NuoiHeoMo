"""Regression tests for:
1. Intra-department definite duplicate hard-block (create, update, contact, Excel import) + anti-leakage for sales_rep.
2. Exact 1-to-1 parity between Unified Dashboard bell badge counts (`buyer_open_alerts`, `opportunity_open_alerts`,
   `total_open_alerts`) and actual open records from `/api/v1/alerts` + `/api/v1/opportunity-alerts` across all roles.
"""

from datetime import timedelta
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import business_today
from app.modules.buyer.import_export_service import TEMPLATE_COLUMNS
from app.shared.models import ProductGroup
from tests.conftest import backdate_buyer_next_action, login_headers

OPEN_STATUSES = {"new", "accepted", "in_progress"}


def test_intra_dept_definite_duplicate_hard_block_and_sales_anti_leakage(
    client: TestClient,
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")

    # Dept A1 Manager creates a Buyer owned by Manager A1 (NOT owned by sales1!)
    mgr_buyer = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Secret Berlin Foods GmbH",
            "country_code": "DE",
            "website": "https://secret-berlin.de",
            "buyer_source": "alibaba",
            "initial_contact": {
                "contact_name": "Klaus",
                "email": "klaus@secret-berlin.de",
            },
        },
        headers=mgr_a1,
    )
    assert mgr_buyer.status_code == 201, mgr_buyer.text
    mgr_b = mgr_buyer.json()

    # 1. sales1 in SAME dept A1 tries to create exact same company -> 409 AND MUST NOT leak mgr_b's buyer_code/id/name!
    r_same_name = client.post(
        "/api/v1/buyers",
        json={
            "trading_name": "Secret Berlin Foods",
            "country_code": "DE",
            "buyer_source": "google_search",
        },
        headers=sales_a1,
    )
    assert r_same_name.status_code == 409
    err_body = r_same_name.json()["error"]
    assert err_body["code"] == "DUPLICATE_BUYER_INTRA_DEPARTMENT"
    assert mgr_b["buyer_code"] not in err_body["message"]
    assert "existing_buyer_code" not in err_body["details"]
    assert "existing_buyer_id" not in err_body["details"]

    # 2. sales1 tries different name/country but same website domain -> 409 (no leakage)
    r_same_domain = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Different Name Corp",
            "country_code": "US",
            "website": "www.secret-berlin.de/products",
            "buyer_source": "google_search",
        },
        headers=sales_a1,
    )
    assert r_same_domain.status_code == 409
    assert "same_domain" in r_same_domain.json()["error"]["details"]["match_signals"]

    # 3. sales1 tries different name/domain but same initial_contact email -> 409 (no leakage)
    r_same_email = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Another Firm SA",
            "country_code": "FR",
            "buyer_source": "google_search",
            "initial_contact": {"contact_name": "K", "email": "KLAUS@secret-berlin.de"},
        },
        headers=sales_a1,
    )
    assert r_same_email.status_code == 409
    assert "same_contact_email" in r_same_email.json()["error"]["details"]["match_signals"]

    # 4. Manager A1 sees existing_buyer_code in details when Manager collides in own dept
    r_mgr_dup = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Secret Berlin Foods Ltd",
            "country_code": "DE",
            "buyer_source": "tradesparq",
        },
        headers=mgr_a1,
    )
    assert r_mgr_dup.status_code == 409
    assert r_mgr_dup.json()["error"]["details"]["existing_buyer_code"] == mgr_b["buyer_code"]

    # 5. Updating another Buyer in A1 to collide with mgr_b's website -> 409
    other_b_resp = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Clean Distinct Buyer US",
            "country_code": "US",
            "buyer_source": "alibaba",
        },
        headers=mgr_a1,
    )
    assert other_b_resp.status_code == 201, other_b_resp.text
    other_b = other_b_resp.json()
    r_patch = client.patch(
        f"/api/v1/buyers/{other_b['id']}",
        json={"website": "https://secret-berlin.de"},
        headers=mgr_a1,
    )
    assert r_patch.status_code == 409
    assert r_patch.json()["error"]["code"] == "DUPLICATE_BUYER_INTRA_DEPARTMENT"

    # 6. Cross-department (Dept A3) creates independent Buyer for same company -> SUCCEEDS (201) with private Contact
    r_cross = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": mgr_b["legal_name"],
            "country_code": mgr_b["country_code"],
            "website": mgr_b["website"],
            "buyer_source": "tradesparq",
            "initial_contact": {"contact_name": "Klaus", "email": "klaus@secret-berlin.de"},
        },
        headers=sales_a3,
    )
    assert r_cross.status_code == 201, r_cross.text


def test_excel_import_blocks_create_new_for_definite_intra_dept_duplicate(
    client: TestClient,
) -> None:
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")

    client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Excel Guard Foods GmbH",
            "country_code": "DE",
            "website": "https://excel-guard.de",
            "buyer_source": "alibaba",
        },
        headers=sales_a1,
    )

    wb = Workbook()
    ws = wb.active
    ws.append(TEMPLATE_COLUMNS)
    ws.append(
        [
            "Excel Guard Foods GmbH",
            "",
            "",
            "DE",
            "Hamburg",
            "",
            "https://excel-guard.de",
            "alibaba",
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

    upload = client.post(
        "/api/v1/buyer-imports",
        files={
            "file": (
                "dup_test.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers=mgr_a1,
    )
    assert upload.status_code == 201, upload.text
    job = upload.json()
    dup_row = job["rows"][0]
    assert dup_row["resolution_action"] == "pending"

    # Attempting to force create_new on a definite intra-department duplicate MUST fail (409)
    res_block = client.patch(
        f"/api/v1/buyer-imports/{job['id']}/rows/{dup_row['id']}",
        json={"resolution_action": "create_new"},
        headers=mgr_a1,
    )
    assert res_block.status_code == 409
    assert res_block.json()["error"]["code"] == "DUPLICATE_BUYER_INTRA_DEPARTMENT"

    # Choosing skip succeeds cleanly
    res_skip = client.patch(
        f"/api/v1/buyer-imports/{job['id']}/rows/{dup_row['id']}",
        json={"resolution_action": "skip"},
        headers=mgr_a1,
    )
    assert res_skip.status_code == 200


def test_unified_dashboard_alert_counts_match_alerts_center_1_to_1_across_all_roles(
    client: TestClient, db_session: Session
) -> None:
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    pg = db_session.scalar(select(ProductGroup).where(ProductGroup.is_active.is_(True)))
    assert pg is not None

    # Create a Buyer with an overdue Next Action so Buyer alert sweep generates a Sales Rep alert
    buyer = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Alert Parity Buyer GmbH",
            "country_code": "DE",
            "buyer_source": "alibaba",
        },
        headers=sales_a1,
    ).json()

    past_due_date = business_today() - timedelta(days=5)
    past_due = past_due_date.isoformat()
    b_na_resp = client.post(
        f"/api/v1/buyers/{buyer['id']}/next-actions",
        json={"action_description": "Follow up catalogue", "due_date": business_today().isoformat()},
        headers=sales_a1,
    )
    assert b_na_resp.status_code == 201
    backdate_buyer_next_action(db_session, b_na_resp.json()["id"], past_due_date)

    # Create an Opportunity with an overdue Next Action so Opportunity alert sweep generates an Opp alert
    opp = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "opportunity_name": "Alert Parity Coconut Deal",
            "line_items": [{"product_group_id": str(pg.id), "product_name": "Desiccated Coconut"}],
        },
        headers=sales_a1,
    ).json()
    assert (
        client.post(
            f"/api/v1/opportunities/{opp['id']}/next-actions",
            json={"action_description": "Send quotation", "due_date": past_due, "priority": "A"},
            headers=sales_a1,
        ).status_code
        == 201
    )

    # Sweep BOTH Buyer & Opportunity alerts via API endpoints
    assert client.post("/api/v1/alerts/sweep", headers=mgr_a1).status_code == 200
    assert client.post("/api/v1/opportunity-alerts/run-sweep", headers=mgr_a1).status_code == 200

    # Verify exact 1-to-1 parity between /dashboard/unified bell counts and `assigned_to_me=true` open alerts across ALL 4 roles,
    # AND verify strict assignee-only update enforcement (including Director!) while preserving read-only supervisory visibility.
    for role_name, hdrs in [
        ("sales_rep", sales_a1),
        ("dept_manager", mgr_a1),
        ("group_manager", group_a),
        ("director", director),
    ]:
        dash = client.get("/api/v1/dashboard/unified", headers=hdrs)
        assert dash.status_code == 200, f"{role_name}: {dash.text}"
        cross = dash.json()["cross_module"]

        my_buyer_alerts = client.get(
            "/api/v1/alerts", params={"assigned_to_me": "true"}, headers=hdrs
        ).json()
        my_opp_alerts = client.get(
            "/api/v1/opportunity-alerts", params={"assigned_to_me": "true"}, headers=hdrs
        ).json()

        actual_my_buyer_open = sum(1 for a in my_buyer_alerts if a["status"] in OPEN_STATUSES)
        actual_my_opp_open = sum(1 for a in my_opp_alerts if a["status"] in OPEN_STATUSES)

        assert cross["buyer_open_alerts"] == actual_my_buyer_open, (
            f"{role_name} buyer_open_alerts mismatch"
        )
        assert cross["opportunity_open_alerts"] == actual_my_opp_open, (
            f"{role_name} opp_open_alerts mismatch"
        )
        assert cross["total_open_alerts"] == actual_my_buyer_open + actual_my_opp_open, (
            f"{role_name} total_open_alerts mismatch"
        )

        if role_name == "sales_rep":
            assert actual_my_buyer_open >= 1
            assert actual_my_opp_open >= 1
            assert all(a["can_update_status"] is True for a in my_buyer_alerts)
            assert all(a["can_update_status"] is True for a in my_opp_alerts)
        else:
            # Un-escalated sales_rep alerts MUST NOT inflate superior bell badges!
            assert cross["total_open_alerts"] == 0
            # Superiors STILL see subordinate alerts in supervisory mode (assigned_to_me=false), strictly read-only
            all_buyer = client.get("/api/v1/alerts", headers=hdrs).json()
            all_opp = client.get("/api/v1/opportunity-alerts", headers=hdrs).json()
            assert len(all_buyer) >= 1 and all(a["can_update_status"] is False for a in all_buyer)
            assert len(all_opp) >= 1 and all(a["can_update_status"] is False for a in all_opp)
            # Even Director is blocked (403) from modifying a sales_rep-level alert!
            patch_b = client.patch(
                f"/api/v1/alerts/{all_buyer[0]['id']}/status",
                json={"status": "accepted"},
                headers=hdrs,
            )
            assert patch_b.status_code == 403, f"{role_name}: {patch_b.text}"
            assert patch_b.json()["error"]["code"] == "FORBIDDEN_ALERT_NOT_ASSIGNED_TO_YOU"
            patch_o = client.patch(
                f"/api/v1/opportunity-alerts/{all_opp[0]['id']}/status",
                json={"status": "accepted"},
                headers=hdrs,
            )
            assert patch_o.status_code == 403, f"{role_name}: {patch_o.text}"
            assert patch_o.json()["error"]["code"] == "FORBIDDEN_ALERT_NOT_ASSIGNED_TO_YOU"


def test_duplicate_and_dispute_alerts_realtime_sync_and_rbac_parity(
    client: TestClient,
) -> None:
    """
    Verifies that intra-dept possible duplicates, cross-dept duplicates, and open disputes
    immediately sync into `/api/v1/alerts` & `/api/v1/dashboard/unified` without waiting for sweep,
    auto-close on dismissal/merge/resolution, and strictly respect role RBAC boundaries.
    """
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")
    sales_a3 = login_headers(client, "sales3@vietdelta.com.vn")
    group_a = login_headers(client, "group.a@vietdelta.com.vn")
    director = login_headers(client, "director@vietdelta.com.vn")

    def _open_alerts(hdrs: dict[str, str], *, assigned_to_me: bool = True) -> list[dict]:
        params = {"assigned_to_me": "true"} if assigned_to_me else {}
        return [
            a
            for a in client.get("/api/v1/alerts", params=params, headers=hdrs).json()
            if a["status"] in OPEN_STATUSES
        ]

    def _unified_total(hdrs: dict[str, str]) -> int:
        return client.get("/api/v1/dashboard/unified", headers=hdrs).json()["cross_module"][
            "total_open_alerts"
        ]

    # 1. Intra-dept POSSIBLE duplicate -> immediate `duplicate_intra_dept` alert for Dept Mgr ONLY (hidden from sales_rep)
    b1 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Nordic Tropical Foods GmbH",
            "country_code": "DE",
            "buyer_source": "alibaba",
        },
        headers=sales_a1,
    )
    assert b1.status_code == 201, b1.text
    b1_id = b1.json()["id"]

    b2 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Nordic Tropical Foodss GmbH",
            "country_code": "DE",
            "buyer_source": "google_search",
        },
        headers=sales_a1,
    )
    assert b2.status_code == 201, b2.text
    b2_id = b2.json()["id"]

    # Immediate check WITHOUT calling /alerts/sweep
    mgr_open = _open_alerts(mgr_a1)
    assert any(a["alert_type"] == "duplicate_intra_dept" for a in mgr_open)
    assert _unified_total(mgr_a1) == len(mgr_open)

    # sales_rep MUST NOT see duplicate alerts
    sales_open = _open_alerts(sales_a1)
    assert not any(
        a["alert_type"] in {"duplicate_intra_dept", "duplicate_cross_dept", "buyer_dispute_open"}
        for a in sales_open
    )

    # Dismissing the intra-dept duplicate flag immediately auto-closes the alert
    intra_flags = client.get(
        "/api/v1/buyer-duplicates", params={"scope": "intra_department"}, headers=mgr_a1
    ).json()
    target_flag = next(
        f for f in intra_flags if {f["buyer_a"]["id"], f["buyer_b"]["id"]} == {b1_id, b2_id}
    )
    dismiss_resp = client.post(
        f"/api/v1/buyer-duplicates/{target_flag['id']}/dismiss",
        json={"note": "Hai công ty độc lập đã xác minh."},
        headers=mgr_a1,
    )
    assert dismiss_resp.status_code == 200, dismiss_resp.text
    mgr_open_after_dismiss = _open_alerts(mgr_a1)
    assert not any(
        a["alert_type"] == "duplicate_intra_dept" and a["buyer_id"] in {b1_id, b2_id}
        for a in mgr_open_after_dismiss
    )
    assert _unified_total(mgr_a1) == len(mgr_open_after_dismiss)

    # 2. Cross-dept multi-department account (Dept A1 vs Dept A3 on same company) -> silently links to same Master
    #    Observed via /buyer-masters/multi-department (Plan A); fuzzy-similar distinct Masters emit `duplicate_master_level` alert to Director!
    b_a3 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": b1.json()["legal_name"],
            "country_code": b1.json()["country_code"],
            "website": b1.json()["website"],
            "buyer_source": "tradesparq",
        },
        headers=sales_a3,
    )
    assert b_a3.status_code == 201, b_a3.text
    b_a3_id = b_a3.json()["id"]

    # Group A observes multi-department account via /buyer-masters/multi-department; NO noisy cross-dept alert emitted
    ga_multi = client.get("/api/v1/buyer-masters/multi-department", headers=group_a).json()
    assert ga_multi["pagination"]["total_items"] >= 1
    assert not any(a["alert_type"] == "duplicate_cross_dept" for a in _open_alerts(mgr_a1))
    assert _unified_total(group_a) == len(_open_alerts(group_a))

    # Fuzzy-similar Master in Dept A3 emits immediate `duplicate_master_level` alert to Director (never to Dept Mgr or Sales Rep)
    b_fuzzy_a3 = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": f"{b1.json()['legal_name']} Europe",
            "country_code": b1.json()["country_code"],
            "website": "https://realtime-dup-europe.de",
            "buyer_source": "google_search",
        },
        headers=sales_a3,
    )
    assert b_fuzzy_a3.status_code == 201, b_fuzzy_a3.text
    dir_open_master = _open_alerts(director, assigned_to_me=True)
    assert any(a["alert_type"] == "duplicate_master_level" for a in dir_open_master)
    assert _unified_total(director) == len(dir_open_master)
    assert not any(a["alert_type"] == "duplicate_master_level" for a in _open_alerts(mgr_a1))
    assert not any(a["alert_type"] == "duplicate_master_level" for a in _open_alerts(sales_a1))

    # 3. SA-14 / SA-24: No CRM dispute workflow — /api/v1/buyer-disputes is removed (404)
    dsp_resp = client.post(
        "/api/v1/buyer-disputes",
        json={"buyer_ids": [b1_id, b_a3_id], "opening_note": "Mở tranh chấp kiểm tra bằng chứng"},
        headers=group_a,
    )
    assert dsp_resp.status_code == 404
    assert _unified_total(group_a) == len(_open_alerts(group_a))


def test_next_action_realtime_alert_sync_reschedule_complete_and_agenda_filtering(
    client: TestClient, db_session: Session
) -> None:
    """
    Verifies real-time synchronization between Buyer/Opportunity Next Actions,
    `/api/v1/dashboard/unified` `due_agenda` (with `next_action_id` & `assigned_user_name`),
    and open alerts across `/api/v1/alerts`, `/api/v1/opportunity-alerts`, and bell counts:
    - Creating overdue/due-today Next Action creates alert immediately without calling sweep.
    - Rescheduling to future immediately removes from `due_agenda` AND auto-closes overdue alert.
    - Completing immediately removes from `due_agenda` AND auto-closes overdue alert.
    - Paused/stopped Buyers & On Hold Opportunities are excluded from `due_agenda`.
    """
    sales_a1 = login_headers(client, "sales1@vietdelta.com.vn")
    mgr_a1 = login_headers(client, "manager.a1@vietdelta.com.vn")

    pg = db_session.scalar(select(ProductGroup).where(ProductGroup.is_active.is_(True)))
    assert pg is not None

    buyer = client.post(
        "/api/v1/buyers",
        json={
            "legal_name": "Todo Sync Foods GmbH",
            "country_code": "DE",
            "buyer_source": "alibaba",
        },
        headers=sales_a1,
    ).json()
    opp = client.post(
        "/api/v1/opportunities",
        json={
            "buyer_id": buyer["id"],
            "opportunity_name": "Todo Sync Coconut Deal",
            "line_items": [{"product_group_id": str(pg.id), "product_name": "Coconut Water"}],
        },
        headers=sales_a1,
    ).json()

    yesterday_date = business_today() - timedelta(days=2)
    yesterday = yesterday_date.isoformat()
    future_date = (business_today() + timedelta(days=7)).isoformat()

    # 1. Create overdue Buyer NA (via backdate) & overdue Opp NA -> immediate alerts + due_agenda items WITHOUT sweep!
    b_na = client.post(
        f"/api/v1/buyers/{buyer['id']}/next-actions",
        json={"action_description": "Gọi lại chốt mẫu hàng", "due_date": business_today().isoformat()},
        headers=sales_a1,
    )
    assert b_na.status_code == 201, b_na.text
    b_na_id = b_na.json()["id"]
    backdate_buyer_next_action(db_session, b_na_id, yesterday_date)

    o_na = client.post(
        f"/api/v1/opportunities/{opp['id']}/next-actions",
        json={"action_description": "Gửi lại báo giá CIF", "due_date": yesterday, "priority": "A"},
        headers=sales_a1,
    )
    assert o_na.status_code == 201, o_na.text
    o_na_id = o_na.json()["id"]

    dash1 = client.get("/api/v1/dashboard/unified", headers=sales_a1).json()
    agenda1 = dash1["due_agenda"]["items"]
    assert any(i["kind"] == "buyer" and i["next_action_id"] == b_na_id for i in agenda1)
    assert any(
        i["kind"] == "opportunity"
        and i["next_action_id"] == o_na_id
        and i["priority"] == "A"
        for i in agenda1
    )
    # Dept Manager also sees assignee name in due_agenda
    mgr_dash = client.get("/api/v1/dashboard/unified", headers=mgr_a1).json()
    mgr_b_item = next(i for i in mgr_dash["due_agenda"]["items"] if i["next_action_id"] == b_na_id)
    assert mgr_b_item["assigned_user_name"]

    # Bell badge counts ALREADY include both overdue alerts without calling sweep
    assert dash1["cross_module"]["buyer_open_alerts"] >= 1
    assert dash1["cross_module"]["opportunity_open_alerts"] >= 1
    assert (
        dash1["cross_module"]["total_open_alerts"]
        == dash1["cross_module"]["buyer_open_alerts"]
        + dash1["cross_module"]["opportunity_open_alerts"]
    )

    # 2. Reschedule Buyer NA to future (+7 days) -> disappears from due_agenda AND auto-closes alert immediately!
    resched = client.post(
        f"/api/v1/next-actions/{b_na_id}/reschedule",
        json={"new_due_date": future_date, "reason": "Khách hẹn tuần sau mới họp lại."},
        headers=sales_a1,
    )
    assert resched.status_code == 200, resched.text

    dash2 = client.get("/api/v1/dashboard/unified", headers=sales_a1).json()
    assert not any(i["next_action_id"] == b_na_id for i in dash2["due_agenda"]["items"])
    assert dash2["cross_module"]["buyer_open_alerts"] == dash1["cross_module"]["buyer_open_alerts"] - 1

    # 3. Complete Opportunity NA -> disappears from due_agenda AND auto-closes Opp alert immediately!
    comp = client.post(
        f"/api/v1/opportunity-next-actions/{o_na_id}/complete",
        json={"result": "Đã gửi báo giá CIF và khách đã xác nhận nhận được."},
        headers=sales_a1,
    )
    assert comp.status_code == 200, comp.text

    dash3 = client.get("/api/v1/dashboard/unified", headers=sales_a1).json()
    assert not any(i["next_action_id"] == o_na_id for i in dash3["due_agenda"]["items"])
    assert (
        dash3["cross_module"]["opportunity_open_alerts"]
        == dash1["cross_module"]["opportunity_open_alerts"] - 1
    )

    # 4. Paused Buyer's pending Next Action MUST NOT appear in due_agenda
    b_na2 = client.post(
        f"/api/v1/buyers/{buyer['id']}/next-actions",
        json={"action_description": "Kiểm tra lại nhu cầu", "due_date": yesterday},
        headers=sales_a1,
    ).json()
    req_pause = client.post(
        f"/api/v1/buyers/{buyer['id']}/status-requests",
        json={
            "request_kind": "status_change",
            "target_status": "paused",
            "proposal_reason": "Khách tạm dừng nhập mùa này.",
        },
        headers=sales_a1,
    ).json()
    assert (
        client.post(
            f"/api/v1/buyer-status-requests/{req_pause['id']}/decide",
            json={"decision": "approved", "decision_note": "Đồng ý tạm ngưng"},
            headers=mgr_a1,
        ).status_code
        == 200
    )
    dash4 = client.get("/api/v1/dashboard/unified", headers=sales_a1).json()
    assert not any(i["next_action_id"] == b_na2["id"] for i in dash4["due_agenda"]["items"])


