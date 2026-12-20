# Báo cáo Kết quả Kiểm thử & Biên bản Nghiệm thu — Module 1 (`01-buyer`)

- **Dự án:** NuoiHeoMo — CRM Quản lý Khách hàng Xuất khẩu (Viet Delta)
- **Tài liệu căn cứ:** `MODULE 1 QUẢN LÝ BUYER (BUYER MANAGEMENT).docx` (Phiên bản 1.1 ngày 10/12/2026) & `docs/modules/01-buyer/spec.md`
- **Ngày lập báo cáo:** 15/12/2026
- **Trạng thái kỹ thuật:** Hoàn tất Phase 0–7, toàn bộ kiểm thử tự động & build đạt **100% PASS** — Chờ nghiệm thu nghiệp vụ (Mục XXIV) trước khi mở Module 2 (`02-opportunity`).

---

## 1. Tổng hợp kết quả kiểm thử tự động & build

| Hạng mục kiểm tra | Công cụ / Lệnh | Kết quả | Chi tiết |
|---|---|---|---|
| Kiểm tra chuẩn mã nguồn Backend | `ruff check app tests` | **PASS** | `All checks passed!` (0 lỗi) |
| Kiểm thử đơn vị & tích hợp + Nghiệm thu Mục XXIV | `pytest -v` | **PASS (28/28)** | 28/28 test đạt trong `18.55s` (gồm 21 test Phase 0–6 + 7 test nghiệm thu Mục XXIV & benchmark tìm kiếm) |
| Hiệu năng tìm kiếm gần đúng (`< 500ms`) | `test_fuzzy_search_performance_under_500ms` | **PASS** | 60 hồ sơ sinh mẫu, truy vấn lọc & tìm gần đúng p95 `< 500ms` |
| Kiểm tra kiểu TypeScript Frontend | `npm.cmd run typecheck` | **PASS** | `tsc --noEmit` — 0 lỗi |
| Đóng gói Production Frontend | `npm.cmd run build` | **PASS** | Vite production bundle build sạch trong `6.39s` (`1646 modules`, `dist/assets/index-VyiGEh9Z.js` `365.44 kB` / gzip `97.65 kB`) |
| Triển khai thực tế Docker Compose (6 dịch vụ) | `docker compose up -d --build` | **PASS** | Toàn bộ 6 container (`postgres:16-alpine`, `redis:7-alpine`, `backend`, `celery_worker`, `celery_beat`, `frontend`) chạy ổn định; Frontend `http://localhost:5173/` HTTP `200`, API `http://localhost:8000/api/v1/health` `{"status":"ok"}` |
| Migrations PostgreSQL 16 & Seed | `alembic upgrade head` & `python -m app.shared.seed` | **PASS** | Áp dụng sạch 7 migrations (`0001` → `0007`), tạo thành công Buyer `VD-B000001` bằng `seq_buyer_code`, khóa xóa cứng ở tầng DB, `Celery core.health_ping` trả về `{'status': 'pong'}` |
| Diễn tập Sao lưu & Phục hồi PostgreSQL | `backup_postgres.ps1` & `restore_postgres.ps1` | **PASS** | Xuất bản sao lưu nén `pg_dump -Fc` (`125,566 bytes`) kèm SHA-256, phục hồi `pg_restore --clean --if-exists` xác thực checksum & bảo toàn 100% số lượng bản ghi (`buyers`, `audit_logs`) |

> **Xác nhận môi trường Docker/PostgreSQL:** Đã kiểm chứng thực tế toàn bộ stack Docker Desktop (Docker `29.10.1`, Compose `v5.8.1`), PostgreSQL 16, Redis 7, Celery Worker/Beat, FastAPI và Vite Frontend. Trong quá trình kiểm chứng thực tế đã phát hiện và khắc phục dứt điểm 4 lỗi triển khai thật (`alembic.ini` thiếu `qualname`, `redis>=6.1.0` cho `kombu`/Celery, rút gọn tên khóa ngoại vượt 63 ký tự PostgreSQL ở migration `0002`, và ký tự em-dash trong `restore_postgres.ps1` trên PowerShell 5.1).

---

## 2. Ánh xạ chi tiết 6 nhóm tình huống kiểm thử bắt buộc (Mục XXIV)

| Nhóm Mục XXIV | Bộ kiểm thử tự động | Phạm vi đã kiểm chứng tự động | Kết quả |
|---|---|---|---|
| **1. Kiểm tra quyền truy cập** | `test_section_xxiv_acceptance.py::test_group1_access_control_matrix`<br>`test_phase1_rbac_and_core.py` | Sales chỉ xem Buyer của mình; Dept Mgr chỉ xem toàn bộ Buyer của phòng; Group Mgr xem các phòng trong nhóm; Director xem toàn công ty; truy cập API phòng khác bị chặn `403/404` ở tầng dữ liệu; `director_assistant` tuân thủ phạm vi & mức quyền (bao gồm `full_director_authority`) và tự thu hồi khi hết hạn; `it_admin` bị chặn thao tác quyết định nghiệp vụ. | **PASS** |
| **2. Kiểm tra Buyer trùng** | `test_section_xxiv_acceptance.py::test_group2_duplicates_and_disputes_acceptance`<br>`test_phase4_duplicates_and_disputes.py` | 2 phòng tạo cùng 1 Buyer thành công với 2 `Buyer Code` độc lập; không tự chặn/gộp/chuyển phòng; trùng trong phòng cảnh báo để Dept Mgr hợp nhất bảo toàn `Buyer Code` cũ & lịch sử; trùng liên phòng chỉ Group Mgr (trong nhóm) và Director (toàn công ty) thấy; chốt tranh chấp lưu biên bản + bằng chứng và chuyển hồ sơ bên thua sang `stopped` giữ nguyên lịch sử độc lập. | **PASS** |
| **3. Kiểm tra quyền điều chuyển** | `test_section_xxiv_acceptance.py::test_group3_assignment_and_transfer_acceptance`<br>`test_phase1_assignment_and_hr.py` | Dept Mgr phân công/điều chuyển/thu hồi ưu tiên trong phòng; Group Mgr bị chặn (`403`) khi điều chuyển trái thẩm quyền; nhân sự nghỉ việc hoặc chuyển phòng bị khóa/thu hồi phiên ngay, Buyer giữ nguyên tại phòng cũ ở trạng thái `pending_reassignment`, nhân viên mới tiếp quản đọc đầy đủ lịch sử cũ; mọi thao tác lưu `audit_logs`. | **PASS** |
| **4. Kiểm tra quản lý hoạt động** | `test_section_xxiv_acceptance.py::test_group4_activities_next_actions_outlook_acceptance`<br>`test_phase2_engagement.py`<br>`test_phase3_outlook.py` | Ghi nhận `Buyer-level` / `Opportunity-level` 1 lần; phân biệt `ordinary` và `substantive` (email gửi đi chưa phản hồi không tự tính `substantive`, Dept Mgr điều chỉnh được); bắt buộc Next Action (miễn cho `paused`/`stopped`); dời lịch & `no_action_required` bắt buộc lý do; đồng bộ Outlook chống trùng `internet_message_id` và lọc email cá nhân. | **PASS** |
| **5. Kiểm tra báo cáo & Xuất dữ liệu** | `test_section_xxiv_acceptance.py::test_group5_reports_dashboards_exports_acceptance`<br>`test_phase6_dashboards_reports_alerts.py` | 4 Dashboard theo vai trò và 6 nhóm báo cáo đúng phạm vi quyền, lọc kỳ & so sánh giữa các phòng/nhóm/kỳ trước; xuất được Excel (`.xlsx`) và PDF (`.pdf`); kiểm soát chính sách xuất Buyer Data theo vai trò (`role_export_policies`); mọi lượt xuất ghi đủ `export_logs` & `audit_logs`. | **PASS** |
| **6. Kiểm tra dữ liệu & Bảo toàn** | `test_section_xxiv_acceptance.py::test_group6_data_integrity_and_import_acceptance`<br>`test_phase5_360_import_export.py` | Không mất Contact, Activity, Next Action khi phân công lại, đổi `Primary Contact` hoặc hợp nhất; cấm xóa vĩnh viễn Buyer ở mọi cấp quyền; Import Excel kiểm tra trường bắt buộc, cảnh báo trùng trong phòng, Preview, không tự ghi đè, chỉ commit sau xác nhận của Dept Mgr và lưu nhật ký nhập. | **PASS** |

---

## 3. Kiểm kê 13 sản phẩm bàn giao của IT (Mục XXV)

| STT | Hạng mục Mục XXV | Hiện trạng & Đường dẫn trong kho mã nguồn | Trạng thái |
|---|---|---|---|
| 1 | Module Buyer Management hoàn chỉnh | Backend `backend/app/modules/buyer/` + Frontend `frontend/src/modules/buyer/` | Hoàn thành |
| 2 | Cấu trúc dữ liệu Buyer và Contact | Migrations `0001`–`0007` (`backend/alembic/versions/`) + `backend/app/modules/buyer/models.py` | Hoàn thành |
| 3 | Cơ chế phân vùng dữ liệu theo phòng | Thực thi SQL tầng Service/API (`department_id`) tại `backend/app/modules/buyer/service.py` & toàn bộ router | Hoàn thành |
| 4 | Hệ thống phân quyền theo vai trò | `backend/app/shared/auth/` (6 vai trò + `delegation_grants` Trợ lý Giám đốc) | Hoàn thành |
| 5 | Chức năng quản lý Buyer và lịch sử tương tác | `service.py`, `engagement_service.py`, `profile360_service.py` + UI `BuyerListPage`, `BuyerDetailPage` | Hoàn thành |
| 6 | Chức năng Next Action và cảnh báo | `engagement_service.py`, `alerts_service.py` + UI `BuyerActivityTab`, `AlertsPage` (Escalation 4 cấp, 5 trạng thái) | Hoàn thành |
| 7 | Tích hợp Microsoft 365 Outlook | `backend/app/modules/buyer/integrations/outlook/` + `outlook_router.py` + UI `OutlookSyncPage` | Hoàn thành |
| 8 | Dashboard và báo cáo | `analytics_service.py` + `GET /api/v1/dashboard/unified` (tổng hợp qua Public Service) + UI `UnifiedDashboardPage` & `ReportsPage` (6 nhóm báo cáo) | Hoàn thành |
| 9 | Chức năng nhập/xuất Excel và PDF | `import_export_service.py`, `analytics_service.py` + UI `BuyerImportPage`, `ReportsPage` | Hoàn thành |
| 10 | Nhật ký hoạt động và kiểm soát dữ liệu | `backend/app/shared/audit.py`, bảng `audit_logs` & `export_logs`, chống xóa cứng Buyer + UI `AdminCatalogsPage` | Hoàn thành |
| 11 | Tài liệu hướng dẫn sử dụng | `docs/modules/01-buyer/handover/user-guide.md` | Hoàn thành |
| 12 | Tài liệu kỹ thuật và hướng dẫn quản trị hệ thống | `docs/modules/01-buyer/handover/technical-admin-guide.md` + `infra/scripts/{backup,restore}_postgres.ps1` | Hoàn thành |
| 13 | Kết quả kiểm thử và biên bản nghiệm thu | `docs/modules/01-buyer/handover/acceptance-test-report.md` + `backend/tests/buyer/test_section_xxiv_acceptance.py` | Hoàn thành |

---

## 4. Biên bản Xác nhận Nghiệm thu Nghiệp vụ (Cổng chuyển sang Module 2)

Theo Mục XXIV của tài liệu v1.1 (10/12/2026), **IT không phải đơn vị duy nhất quyết định nghiệm thu**. Sau khi hoàn tất kiểm tra trực tiếp trên môi trường triển khai có PostgreSQL + Microsoft 365 thật và có đủ chữ ký xác nhận dưới đây, dự án mới chính thức mở triển khai **Module 2 (`02-opportunity`)**.

| Vai trò tham gia nghiệm thu | Họ và tên | Kết luận (`Đạt` / `Yêu cầu bổ sung`) | Ngày ký | Ký tên |
|---|---|---|---|---|
| **Giám đốc** | | | | |
| **Đại diện Trưởng nhóm (Nhóm A / Nhóm B)** | | | | |
| **Đại diện Trưởng phòng Kinh doanh** | | | | |
| **Đại diện Bộ phận IT (Xác nhận tính khả thi & bàn giao)** | | | | |

**Ghi chú / Yêu cầu điều chỉnh (nếu có):**
- ....................................................................................................................................
- ....................................................................................................................................
