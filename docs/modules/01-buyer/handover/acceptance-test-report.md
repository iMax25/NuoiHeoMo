# Báo cáo Kết quả Kiểm thử & Biên bản Nghiệm thu — Module 1 (`01-buyer`)

- **Phiên bản báo cáo:** 2.0 (01/01/2027)
- **Dự án:** NuoiHeoMo — CRM Quản lý Khách hàng Xuất khẩu (Viet Delta)
- **Tài liệu căn cứ:** [MODULE 1 QUẢN LÝ BUYER (BUYER MANAGEMENT).docx](<../raw/MODULE 1 QUẢN LÝ BUYER (BUYER MANAGEMENT).docx>) (v1.2) & [docs/modules/01-buyer/spec.md](../spec.md) (v2.0)
- **Trạng thái hoàn thiện chức năng:** Hoàn tất 100% tính năng kỹ thuật Module 1 (`01-buyer`, kiến trúc 2 tầng Master Buyer ẩn ở tầng Quản trị + Hồ sơ khai thác độc lập theo phòng) trên **1 tệp migration hợp nhất (`20261222_0001_module1_core_and_buyer.py`)**, tích hợp sống với Module 2 (`02-opportunity`) & lõi `05-export-order` (`20261222_0002`).

---

## 1. Tổng hợp kết quả kiểm thử tự động, CSDL & Giao diện thực tế

| Hạng mục kiểm tra | Công cụ / Lệnh | Kết quả | Chi tiết xác minh |
|---|---|---|---|
| Chuẩn mã nguồn Backend & Alembic | `ruff check app tests alembic` | **PASS** | `All checks passed!` (0 lỗi) |
| Kiểm thử tự động toàn hệ thống (M1 + M2 + lõi M5 + Entra ID OIDC SSO) | `docker exec nuoiheomo-backend pytest -q` | **PASS (98/98)** | 98/98 kịch bản đạt (bao phủ đầy đủ 6 nhóm Mục XXIV, kiến trúc 2 tầng Master Buyer, xác thực thực Microsoft Entra ID OIDC PKCE/JWKS RS256, bảo mật RBAC/IDOR, Import/Export Excel & PDF, Cảnh báo Escalation và liên kết sống M2/M5) |
| Kiểm thử trực tiếp trên PostgreSQL 16 (`pg_trgm`, `unaccent`, Triggers, `< 500ms`) | `TEST_DATABASE_URL=... pytest -v test_m1_md_master_buyer.py test_section_xxiv_acceptance.py test_audit_wave4_regressions.py` | **PASS (18/18)** | 18/18 kịch bản đạt trực tiếp trên PostgreSQL 16, bao gồm hiệu năng tìm kiếm 250 Buyer `< 500ms`, tìm kiếm tiếng Việt không dấu `fn_normalize_search_text` + `pg_trgm`, và cưỡng chế trigger bất biến/cấm xóa cứng |
| Kiểm chứng Migration hợp nhất & Đối chiếu Lược đồ PG16 | `alembic upgrade head → downgrade base → upgrade head` + so sánh lược đồ live vs fresh | **PASS** | 2 tệp migration (`20261222_0001` cho M1 & `20261222_0002` cho M2/lõi M5) chạy sạch cả chiều nâng cấp lẫn hạ cấp trên DB trống; đối chiếu 100% khớp 0 sai lệch (cột, chỉ mục, trigger, sequence) với DB đang chạy |
| Kiểm tra kiểu & Đóng gói Frontend | `npm run typecheck` & `npm run build` | **PASS** | `tsc --noEmit` 0 lỗi; Vite production build sạch (`2367 modules`) |
| Kiểm thử giao diện trực tiếp trên Chrome (5 vai trò) | Chrome DevTools trên `http://localhost:5173` (`sales1`, `manager.a1`, `group.a`, `director`, `it.admin`) | **PASS (5/5 vai trò)** | **0 lỗi console JS/React**, **0 lỗi API 4xx/5xx**: cấp phòng & IT bị chặn tuyệt đối `/buyers/masters` và ẩn hoàn toàn `VD-BM`, form tạo Buyer 1 bước, Group Manager thấy đúng 1 Tab + chỉ số `Master duy nhất`, Director thấy đủ 2 Tab (Hàng đợi nghi trùng, 2 Async Merge Pickers xuyên trang, Modal sửa Golden Record) & badge `VD-BM` trên Đơn hàng |
| Diễn tập Sao lưu & Phục hồi PostgreSQL | `backup_postgres.ps1` & `restore_postgres.ps1` | **PASS** | Xuất `pg_dump -Fc` kèm SHA-256 và phục hồi `pg_restore --clean --if-exists` bảo toàn 100% bản ghi |

---

## 2. Ánh xạ chi tiết 6 nhóm tình huống nghiệm thu bắt buộc (Mục XXIV)

| Nhóm Mục XXIV | Bộ kiểm thử tự động | Phạm vi đã xác minh | Kết quả |
|---|---|---|---|
| **1. Quyền truy cập & Cô lập tầng Master** | `test_section_xxiv_acceptance.py::test_group1_access_control_matrix`<br>`test_phase1_rbac_and_core.py`<br>`test_m1_md_master_buyer.py` | `sales_rep`, `dept_manager`, `it_admin` và Trợ lý chưa ủy quyền bị chặn `403` trên toàn bộ `/api/v1/buyer-masters/*` và không nhận mã/ID Master trên bất kỳ API/Excel nào; Sales chỉ xem hồ sơ được phân công; Dept Mgr chỉ xem phòng mình; Group Mgr chỉ quan sát phạm vi nhóm (`404` ngoài nhóm, ẩn danh `edit-history`, tạo Buyer chỉ chuyển giao Trưởng phòng); Trợ lý chỉ quản trị Master toàn công ty khi có `full_director_authority` phạm vi `company`; `404` chống IDOR; `it_admin` bị chặn `403` khỏi mọi nghiệp vụ & nhật ký kinh doanh. | **PASS** |
| **2. Đối khớp ngầm Master, Độc lập phòng & Đa phòng** | `test_section_xxiv_acceptance.py::test_group2_duplicates_and_disputes_acceptance`<br>`test_phase4_duplicates_and_disputes.py`<br>`test_m1_md_master_buyer.py` | Nhiều phòng tạo/sửa Buyer tự do trong 1 bước, backend tự đối khớp ngầm cùng `buyer_master_id` với `buyer_code` và Contact riêng biệt, không sinh cờ trùng `cross_*`; chỉnh sửa Golden Record và hợp nhất Master không ghi đè dữ liệu phòng; trùng rõ ràng cùng phòng chặn `409 DUPLICATE_BUYER_INTRA_DEPARTMENT`; hợp nhất nội bộ phòng tự dọn Master mồ côi `0` phòng chưa xác minh; hợp nhất tầng Master bảo toàn alias & `buyer_master_edit_history`, giải chuỗi nhiều chặng, tự đóng cảnh báo `duplicate_master_level` và chặn `409 MASTER_MERGE_INTRA_DEPT_CONFLICT`; lãnh đạo quan sát đa phòng qua `multi-department` và `Master 360°`. | **PASS** |
| **3. Quyền điều chuyển & Biến động nhân sự** | `test_section_xxiv_acceptance.py::test_group3_assignment_and_transfer_acceptance`<br>`test_phase1_assignment_and_hr.py` | Trưởng phòng phân công/điều chuyển trong phòng; cảnh báo ưu tiên chỉ nhắc việc, không tự chuyển Buyer; Trưởng nhóm bị chặn `403` khi chuyển phòng/gán nhân viên phòng khác; nhân sự nghỉ việc/chuyển phòng bị khóa & thu hồi phiên tức thời, Buyer chuyển `pending_reassignment` tại đúng phòng cũ; quản lý nghỉ việc thực hiện bàn giao trước khi khóa tài khoản. | **PASS** |
| **4. Quản lý hoạt động & Next Action** | `test_section_xxiv_acceptance.py::test_group4_activities_next_actions_outlook_acceptance`<br>`test_phase2_engagement.py` | Ghi nhận 8 loại tương tác 1 lần, sửa có lịch sử, cấm xóa cứng; phân biệt `ordinary` vs `substantive`; bắt buộc Next Action (miễn cho `paused`, `stopped`, `not_qualified`, `inactive_business`), tính quá hạn theo `UTC+7`; dời lịch & `no_action_required` (chỉ từ Trưởng phòng trở lên) bắt buộc lý do; tự đóng cảnh báo khi hết vi phạm. | **PASS** |
| **5. Dashboard KPI 3 tầng, Báo cáo & Xuất dữ liệu** | `test_section_xxiv_acceptance.py::test_group5_reports_dashboards_exports_acceptance`<br>`test_phase6_dashboards_reports_alerts.py` | 4 Dashboard (KPI lợi nhuận 3 tầng USD + số Master duy nhất/đa phòng cho cấp quản trị) và 6 nhóm báo cáo đúng phạm vi quyền, lọc kỳ (`UTC+7`, đầu tuần Thứ Hai) & so sánh kỳ trước; xuất Excel (chống Formula Injection, ẩn cột Master với cấp phòng) & PDF theo `role_export_policies`, ghi đủ `export_logs` & `audit_logs`. | **PASS** |
| **6. Toàn vẹn dữ liệu & Nhập Excel** | `test_section_xxiv_acceptance.py::test_group6_data_integrity_and_import_acceptance`<br>`test_phase5_360_import_export.py`<br>`test_m1_md_master_buyer.py` | Bảo toàn Contact/Activity/Next Action khi điều chuyển, đổi `Primary Contact`, hợp nhất phòng hay hợp nhất Master; mã `VD-BM...` & `VD-B...` bất biến; cấm xóa vĩnh viễn mọi cấp quyền; Import Excel 18 cột quét trùng nội bộ phòng & cùng tệp (chuẩn hóa), ẩn hoàn toàn Master khi xem trước, tự đối khớp ngầm lúc commit, không tự ghi đè, chỉ commit sau xác nhận của Trưởng phòng. | **PASS** |

---

## 3. Kiểm kê 13 sản phẩm bàn giao của IT (Mục XXV)

| STT | Hạng mục Mục XXV | Đường dẫn / Thành phần bàn giao | Trạng thái |
|---|---|---|---|
| 1 | Module Buyer Management hoàn chỉnh | Backend `backend/app/modules/buyer/` + Frontend `frontend/src/modules/01-buyer/` | Hoàn thành |
| 2 | Cấu trúc dữ liệu Master Buyer, Buyer & Contact | Migration hợp nhất `backend/alembic/versions/20261222_0001_module1_core_and_buyer.py` + `models.py` | Hoàn thành |
| 3 | Cơ chế phân vùng phòng & cô lập Master | Thực thi SQL tầng Service/API tại `backend/app/modules/buyer/` | Hoàn thành |
| 4 | Hệ thống phân quyền 6 vai trò & Ủy quyền | `backend/app/shared/auth/` (`delegation_grants`, `token_version`) | Hoàn thành |
| 5 | Quản lý Buyer, Contact & Lịch sử tương tác | `service.py`, `engagement_service.py`, `profile360_service.py` + UI tương ứng | Hoàn thành |
| 6 | Next Action & Cảnh báo Escalation 4 cấp | `engagement_service.py`, `alerts_service.py` + UI `BuyerActivityTab`, `UnifiedAlertsPage` | Hoàn thành |
| 7 | Tích hợp Microsoft 365 Outlook *(giai đoạn sau)* | Đã chuẩn bị sẵn khung kỹ thuật tại `backend/app/modules/buyer/integrations/outlook/` | Giai đoạn sau |
| 8 | Dashboard 4 vai trò & 6 nhóm Báo cáo | `analytics_service.py`, `GET /api/v1/dashboard/unified` + UI `UnifiedDashboardPage`, `ReportsPage` | Hoàn thành |
| 9 | Nhập/Xuất Excel & PDF | `import_export_service.py`, `analytics_service.py` + UI `BuyerImportPage`, `ReportsPage` | Hoàn thành |
| 10 | Nhật ký hoạt động & Kiểm soát dữ liệu | `audit_logs`, `export_logs`, PostgreSQL immutability triggers + UI `AdminCatalogsPage` | Hoàn thành |
| 11 | Tài liệu hướng dẫn sử dụng | `docs/modules/01-buyer/handover/user-guide.md` | Hoàn thành |
| 12 | Tài liệu kỹ thuật & Quản trị hệ thống | `docs/modules/01-buyer/handover/technical-admin-guide.md` + `infra/scripts/{backup,restore}_postgres.ps1` | Hoàn thành |
| 13 | Kết quả kiểm thử & Biên bản nghiệm thu | `docs/modules/01-buyer/handover/acceptance-test-report.md` + `backend/tests/buyer/` | Hoàn thành |

---

## 4. Điều kiện tiên quyết để Go-Live Production

Toàn bộ phần mềm (bao gồm **Microsoft Entra ID OIDC SSO thực với PKCE S256 + JWKS RS256** và **gói triển khai Production `docker-compose.prod.yml` + Nginx + volume lưu tệp đính kèm bền vững**) đã hoàn tất về mặt kỹ thuật. Trước khi mở cho toàn bộ 14 phòng kinh doanh vận hành chính thức, chỉ còn 3 bước vận hành/quản trị:
1. **Cấp khóa Azure App Registration (Microsoft 365 Viet Delta):** Điền `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_CLIENT_SECRET`, `ENTRA_REDIRECT_URI` và `ALLOWED_COMPANY_DOMAINS=vietdelta.com.vn` vào `.env` production cùng chứng chỉ HTTPS/TLS cho domain CRM.
2. **Thiết lập máy chủ Production & Sao lưu tự động:** Chạy `docker compose -f docker-compose.prod.yml --env-file .env up -d --build` và lập lịch Task Scheduler chạy `infra/scripts/backup_postgres.ps1` hàng ngày.
3. **Dữ liệu thực tế & Nghiệm thu nghiệp vụ (Mục XXIV):** Nạp tài khoản/nhân sự thực của 14 phòng, chốt mẫu Excel chuẩn Viet Delta (nếu có điều chỉnh cột), chạy UAT trực tiếp và hoàn tất ký Biên bản nghiệm thu dưới đây.

---

## 5. Biên bản Xác nhận Nghiệm thu Nghiệp vụ (Cổng Go-Live)

Theo Mục XXIV, hệ thống chỉ đưa vào vận hành chính thức sau khi hoàn tất kiểm tra trực tiếp trên môi trường triển khai và có đủ chữ ký xác nhận:

| Vai trò tham gia nghiệm thu | Họ và tên | Kết luận (`Đạt` / `Yêu cầu bổ sung`) | Ngày ký | Ký tên |
|---|---|---|---|---|
| **Giám đốc** | | | | |
| **Đại diện Trưởng nhóm (Nhóm A / Nhóm B)** | | | | |
| **Đại diện Trưởng phòng Kinh doanh** | | | | |
| **Đại diện Bộ phận IT (Xác nhận kỹ thuật & bàn giao)** | | | | |

**Ghi chú / Yêu cầu điều chỉnh (nếu có):**
- ....................................................................................................................................
- ....................................................................................................................................
