# Kế hoạch triển khai dự án — NuoiHeoMo CRM (Viet Delta)

Tài liệu quản lý lộ trình triển khai, thứ tự phụ thuộc, hạng mục công việc và kế hoạch kiểm thử cho hệ thống CRM Modular Monolith của Viet Delta.

- **Quy ước lõi:** [AGENTS.md](AGENTS.md), [db-conventions.md](docs/shared/db-conventions.md), [api-conventions.md](docs/shared/api-conventions.md), [auth-rbac.md](docs/shared/auth-rbac.md), [catalogs.md](docs/shared/catalogs.md), [ui-design-system.md](docs/shared/ui-design-system.md)
- **Đặc tả đang triển khai / đã chốt:**
  - Module 1: [docs/modules/01-buyer/spec.md](docs/modules/01-buyer/spec.md) (phiên bản 2.0 ngày 01/01/2027 — kiến trúc 2 tầng Master Buyer ẩn ở tầng Quản trị + Hồ sơ khai thác độc lập theo phòng)
  - Module 2: [docs/modules/02-opportunity/spec.md](docs/modules/02-opportunity/spec.md) (phiên bản 1.1 ngày 29/12/2026 — kết nối trực tiếp hồ sơ phòng của Module 1)

---

## 1. Tổng quan trạng thái & Cổng chuyển giao (Module Gate)

| Giai đoạn | Phạm vi | Trạng thái | Điều kiện hoàn thành |
|---|---|---|---|
| **Module 1 (`01-buyer`)** | Hạ tầng lõi + Quản lý Buyer (kiến trúc 2 tầng Master Buyer ẩn + Hồ sơ phòng độc lập) | **Hoàn tất triển khai kỹ thuật & sẵn sàng UAT/Production** *(1 migration hợp nhất `20261222_0001`, Microsoft Entra ID OIDC SSO thực PKCE/JWKS, gói Production Nginx & volume đính kèm; 98/98 `pytest`, 18/18 PG16, 5/5 vai trò Live Chrome UI QA, `ruff`/`typecheck`/`build` 0 lỗi; chờ cấp khóa Azure Tenant & ký biên bản nghiệm thu nghiệp vụ trước go-live)* | Hoàn tất toàn bộ Phase 0–8 trên 1 migration hợp nhất `20261222_0001`, pass toàn bộ kiểm thử tự động (SQLite & PostgreSQL 16) + 6 nhóm Mục XXIV + kiểm thử giao diện trực tiếp + bàn giao Mục XXV + nạp khóa Azure App Registration (Entra ID) + **ký Biên bản nghiệm thu nghiệp vụ**. |
| **Module 2 (`02-opportunity`) + Lõi `05-export-order`** | Quản lý Opportunity, Báo giá, Estimated Profit & Lõi Order / Actual Order Profit | **Hoàn tất triển khai kỹ thuật Phase M2-0–M2-7** *(migration `20261222_0002`, triển khai song song với M1; chờ ký biên bản nghiệm thu nghiệp vụ M1 & M2 trước go-live)* | Hoàn thành Phase M2-0 đến M2-7, tích hợp sống `OpportunityReadPort`, `OpportunityLifecyclePort` & `OrderHistoryReadPort`, đạt toàn bộ kiểm thử hồi quy Mục 46 (A–G). |
| **Module 3–8** | Supplier → Executive Report | Chờ tài liệu *(riêng `05-export-order` sẽ kế thừa bảng lõi tối thiểu đã đặt sẵn từ giai đoạn M2)* | Theo thứ tự nghiệp vụ và quy trình 5 bước tại `AGENTS.md`. |

---

## 2. Thứ tự triển khai và sơ đồ phụ thuộc — Module 1 (`01-buyer`)

```text
Phase 0 (Hạ tầng, Core Auth/RBAC, Shared Catalogs, Audit Log)
  ├──► Phase 1 (Buyer Core, Contacts, Phân vùng phòng, Phân công & Biến động nhân sự, Tìm kiếm)
  │      ├──► Phase 2 (Trạng thái/Duyệt, Tiềm năng A/B/C, Activity & Next Action)
  │      │      ├──► Phase 3 (Tích hợp Microsoft 365 Outlook qua Graph API + Celery)
  │      │      └──► Phase 4 (Chống trùng trong phòng, Giám sát trùng liên phòng & Tranh chấp)
  │      └──► Phase 5 (Buyer 360°, Public Service & M2/M5 Read Ports, Nhập/Xuất Excel)
  │             └──► Phase 6 (Dashboard 4 vai trò, 6 nhóm Báo cáo Excel/PDF, Cảnh báo Escalation, Admin UI)
  └──────────────────────────► Phase 7 (Kiểm thử 6 nhóm Mục XXIV, Backup/Restore, Bàn giao Mục XXV)
                                 └──► Phase 8 (Lớp Dữ liệu chủ Master Buyer 2 tầng ẩn, Hợp nhất Migration M1 & Kiểm chứng Go-Live)
```

---

## 3. Chi tiết hạng mục công việc theo từng Phase

### Phase 0 — Khởi tạo hạ tầng & Thành phần dùng chung (`core` + `shared`)
**Phụ thuộc:** Không.

- [x] **0.1. Cấu trúc Modular Monolith & Docker Compose**
  - Khởi tạo `docker-compose.yml` với 6 dịch vụ: `postgres` (bật extension `pg_trgm`), `redis`, `backend` (FastAPI + Uvicorn), `celery_worker`, `celery_beat`, `frontend` (React + Vite + TypeScript).
  - Thiết lập khung thư mục `backend/app/core/`, `backend/app/shared/`, `backend/app/modules/buyer/`, `backend/tests/`, `frontend/src/shared/`, `frontend/src/modules/01-buyer/`.
  - Cấu hình `pytest`, `alembic`, `ruff`/`mypy` (hoặc tương đương), `npm run typecheck` và `npm run build`.
- [x] **0.2. Chuẩn dữ liệu & API lõi (`backend/app/core/`)**
  - Cấu hình SQLAlchemy 2.0, session management, UTC timestamps, custom Pydantic serializers đảm bảo mọi `Decimal` truyền qua JSON dạng `string` (`NUMERIC(18,4)` / `NUMERIC(18,6)`).
  - Middleware gắn `X-Request-ID`, bộ xử lý lỗi chuẩn (`error.code`, `error.message`, `error.details`, `request_id`), helper phân trang & lọc kỳ báo cáo chuẩn (`Asia/Ho_Chi_Minh` → UTC).
  - Bảng `audit_logs` bất biến + service `AuditService.record(...)` chạy chung transaction với nghiệp vụ.
- [x] **0.3. Xác thực & Phân quyền (`backend/app/shared/auth/`)**
  - Bảng `users` (khóa chính `user_id` UUID tách biệt khỏi email chức danh; partial unique index cho `email` và `microsoft_oid` khi `is_active = TRUE`; `token_version` thu hồi phiên tức thời).
  - Đăng nhập Microsoft Entra ID OIDC SSO (có chế độ cấu hình/mock cho dev) + Local JWT (`Argon2id`) cho tài khoản cứu hộ IT và môi trường dev/test.
  - Bảng `delegation_grants` hỗ trợ Trợ lý Giám đốc với 3 mức quyền (`read_only`, `read_and_export`, `full_director_authority` — không bao gồm tạo/khóa TK đặc quyền, cấp/thu hồi ủy quyền và `Director Override`; dropdown chọn người nhận ủy quyền hiện chỉ chọn `director_assistant`, có thể mở rộng về sau), phạm vi dữ liệu, loại báo cáo, mục đích và tự động hết hạn theo `TIMESTAMPTZ`.
  - Dependency `get_current_access_context` nạp `role`, `department_id`, `allowed_department_ids`, `active_delegation_grants`, kiểm tra trạng thái tài khoản/phiên trên từng request.
- [x] **0.4. Danh mục động & Cấu hình (`backend/app/shared/catalogs/`)**
  - Migration + API CRUD quản trị động cho `sales_groups`, `departments`, `market_regions`, `countries`, `product_groups`, `system_settings`, `role_export_policies`.
  - Script seed idempotent `backend/app/shared/seed.py`: 2 nhóm (`GROUP_A`, `GROUP_B`), 14 phòng (`A1–A7`, `B1–B7`), danh sách quốc gia ISO-3166 ánh xạ 7 khu vực thị trường, 4 nhóm sản phẩm (`Frozen Food`, `Coconut Products`, `Sea Moss`, `Canned Food`), chính sách xuất Excel mặc định (từ Trưởng phòng trở lên), phân trang mặc định `ui.default_page_size = 20` và các ngưỡng cảnh báo mặc định (`USD`).
- [x] **0.5. Khung giao diện Frontend Responsive**
  - Thiết lập React Router, TanStack Query, client API typed, trang đăng nhập (Entra ID + Local dev), khung layout responsive (sidebar desktop / bottom-nav & drawer mobile ≥ `360px`), phân quyền hiển thị theo vai trò & `delegation_grant`.

**Kiểm thử đầu ra Phase 0:** `docker compose up -d --build` chạy thông suốt; `alembic upgrade head` & seed chạy sạch; unit/integration test cho Auth, `token_version` revocation, `delegation_grants` expiry và `Decimal` JSON serialization.

---

### Phase 1 — Lõi Buyer, Contact, Phân vùng phòng, Phân công & Tìm kiếm
**Phụ thuộc:** Phase 0.

- [x] **1.1. Migration bảng lõi Buyer & Contact**
  - Tạo sequence `seq_buyer_code` và các bảng: `buyers`, `buyer_code_aliases`, `buyer_product_interests`, `buyer_contacts` (kèm partial unique index tối đa 1 `Primary Contact` hoạt động), `buyer_primary_contact_history`, `buyer_assignment_history`.
  - Tạo chỉ mục composite theo `department_id` và `GIN (pg_trgm)` cho tìm kiếm gần đúng.
- [x] **1.2. Service & API Buyer + Contact**
  - Tạo Buyer: bắt buộc ≥ 1 trường tên (`legal_name`, `trading_name`, `abbreviated_name`), `country_code` (tự suy `market_region_id`), `buyer_source` (bắt buộc chi tiết khi chọn `other`), `buyer_type` (không bắt buộc; chọn `other` phải ghi chú); tự sinh `VD-B000001` bất biến; gán mặc định đúng theo vai trò người tạo (`sales_rep` / `dept_manager` / `group_manager`).
  - Cập nhật Buyer (khóa `buyer_code`, cấm endpoint `DELETE`), quản lý `Product Interest` nhiều-nhiều.
  - CRUD Contact (soft-deactivate thay xóa cứng), đổi `Primary Contact` giữ Contact cũ + lưu `buyer_primary_contact_history`.
  - Tìm kiếm gần đúng/một phần tên & lọc đa tiêu chí cưỡng chế bộ lọc `AccessContext` trực tiếp trong SQL.
- [x] **1.3. Luồng phân công, thu hồi ưu tiên & biến động nhân sự**
  - API `assign`, `reassign`, `revoke-priority` trong cùng phòng (chỉ Trưởng phòng; chặn Nhân viên tự nhận Buyer `unassigned`; chặn Trưởng nhóm tự chuyển phòng hoặc gán nhân viên phòng khác).
  - API `offboard` & `transfer-department` cho nhân sự: khóa tài khoản / đổi phòng, thu hồi phiên tức thời, chuyển toàn bộ Buyer ở phòng cũ sang `pending_reassignment`, giữ nguyên `department_id` cũ & 100% lịch sử, gửi thông báo Trưởng phòng cũ.
- [x] **1.4. Giao diện Frontend Phase 1**
  - Màn hình danh sách Buyer (table desktop / card mobile), thanh tìm kiếm & bộ lọc, màn hình tạo/sửa Buyer & Contact, màn hình phân công/điều chuyển trong phòng của Trưởng phòng.

**Kiểm thử đầu ra Phase 1:** Integration test ma trận cô lập dữ liệu liên phòng (Sales/Dept Mgr không đọc được `buyer_id` phòng khác; không lộ thông tin); test `buyer_code` bất biến; test offboarding/transfer và bàn giao lịch sử cho nhân viên mới.

---

### Phase 2 — Trạng thái, Tiềm năng A/B/C, Hoạt động chăm sóc & Next Action
**Phụ thuộc:** Phase 1.

- [x] **2.1. Migration & API Trạng thái và Tiềm năng**
  - Bảng `buyer_status_requests`, `buyer_status_history`, `buyer_potential_proposals`, `buyer_potential_history`.
  - Cập nhật trực tiếp 4 trạng thái đầu (`newly_recorded`, `approaching`, `developing_relationship`, `has_opportunity`) có lý do & lịch sử.
  - Luồng đề xuất → Trưởng phòng phê duyệt/từ chối cho `paused`, `stopped`, `not_qualified`, `inactive_business` và luồng **khôi phục** phân loại đặc biệt.
  - Luồng đề xuất → Trưởng phòng xác nhận/điều chỉnh `potential_level` (`A`/`B`/`C`) theo 4 tiêu chí đánh giá; bảo đảm không tự động xếp `A` cho Buyer từ `alibaba`/`tradesparq`.
- [x] **2.2. Migration & API Activity & Next Action**
  - Bảng `buyer_activities` (`buyer_level` vs `opportunity_level`, 5 loại tương tác gồm ghi nhận thủ công WhatsApp, `ordinary` vs `substantive`, quyền Trưởng phòng kiểm tra & điều chỉnh phân loại kèm lý do, cập nhật đồng bộ `last_interaction_at` / `last_substantive_interaction_at`).
  - Bảng `buyer_next_actions` (bắt buộc cho Buyer đang theo đuổi, miễn khi đã duyệt `paused`/`stopped`; hoàn thành kèm kết quả; dời lịch bắt buộc nhập lý do; cập nhật `buyers.next_action_due_date`).
- [x] **2.3. Giao diện Frontend Phase 2**
  - Khu vực quản lý trạng thái, đề xuất/duyệt (hàng đợi phê duyệt cho Trưởng phòng), dòng thời gian tương tác (Activity Timeline) và thao tác nhanh ghi nhận Activity / hoàn thành / dời lịch Next Action tối ưu trên điện thoại.

**Kiểm thử đầu ra Phase 2:** Test toàn bộ máy trạng thái, phê duyệt `paused`/`stopped`/`not_qualified`/`inactive_business` + khôi phục, phân loại `ordinary` vs `substantive`, miễn Next Action và bắt buộc lý do dời lịch.

---

### Phase 3 — Tích hợp Microsoft 365 Outlook (Graph API + Celery)
**Phụ thuộc:** Phase 2.

- [x] **3.1. Migration & Connector Outlook**
  - Bảng `outlook_sync_states`, `outlook_unmatched_emails`.
  - Thiết kế interface `OutlookMailProvider` với 2 implementation: `MicrosoftGraphProvider` (delta query Inbox/Sent Items) và `MockOutlookProvider` (môi trường dev/test).
- [x] **3.2. Worker đồng bộ & Chống ghi trùng**
  - Task Celery định kỳ đồng bộ theo từng `user_id` đang hoạt động (`outlook.sync_interval_minutes`) + endpoint `POST /api/v1/outlook/sync-now`.
  - Chống ghi trùng theo `(department_id, internet_message_id)` kể cả khi bàn giao hộp thư chức danh (`sales1@vietdelta.com.vn`) sang nhân viên mới (giữ nguyên tác giả cũ cho email trước bàn giao, gắn tác giả mới cho email sau bàn giao).
  - Tự nhận diện Contact theo `email_normalized` trong phạm vi phòng; email chưa rõ đưa vào `outlook_unmatched_emails` để nhân viên xác nhận gắn Buyer/Opportunity hoặc đánh dấu cá nhân/bỏ qua (không lưu nội dung email cá nhân).
- [x] **3.3. Giao diện Frontend Phase 3**
  - Màn hình trạng thái đồng bộ Outlook của cá nhân và hàng đợi xác nhận email chưa liên kết (gắn Buyer / bỏ qua email cá nhân).

**Kiểm thử đầu ra Phase 3:** Test đồng bộ bằng `MockOutlookProvider` bao gồm khớp tự động, hàng đợi chưa khớp, loại trừ email cá nhân, chống trùng `internet_message_id` và kịch bản bàn giao hộp thư `sales1@...` khi nhân viên cũ nghỉ việc.

---

### Phase 4 — Chống trùng trong phòng, Giám sát trùng liên phòng & Tranh chấp
**Phụ thuộc:** Phase 2.

- [x] **4.1. Engine chặn trùng rõ ràng, phát hiện nghi trùng & Hợp nhất trong phòng**
  - Bảng `buyer_duplicate_flags`; **chặn cứng (`409 DUPLICATE_BUYER_INTRA_DEPARTMENT`)** khi tạo/sửa Buyer, thêm/sửa Contact hoặc Import Excel (`create_new`) gây *trùng rõ ràng (`definite`)* trong cùng phòng (trùng `normalized_domain`, `email_normalized` của Contact hoặc tên chuẩn hóa + cùng quốc gia; chống lộ hồ sơ nhân viên khác cho `sales_rep`).
  - Với *có khả năng trùng (`possible`)* (`pg_trgm >= threshold` + cùng quốc gia): gắn cờ cảnh báo để Trưởng phòng (hoặc người được chỉ định trong phòng) xác minh và hợp nhất (chọn hồ sơ chính, chuyển Contact/Activity/Next Action/Product Interest/lịch sử, lưu `buyer_code_aliases`, đánh dấu `is_merged = TRUE`, ghi audit log; không tự động gộp).
- [x] **4.2. Giám sát trùng liên phòng & Giải quyết tranh chấp**
  - Job Celery quét trùng giữa các phòng (`cross_department_same_group`, `cross_group`); bảo đảm **không chặn tạo mới**, **không lộ** cho Nhân viên & Trưởng phòng; chỉ Trưởng nhóm (trong nhóm) và Giám đốc (toàn công ty) được xem.
  - Bảng `buyer_disputes`, `buyer_dispute_evidences` & API mở tranh chấp, đính kèm/tham chiếu bằng chứng thực tế, ghi nhận kết quả giải quyết (bắt buộc `winning_buyer_id`, `resolution_reason`, bằng chứng).
  - Khi chốt quyết định tranh chấp: tự động chuyển hồ sơ phòng không thắng sang `status = 'stopped'`, ghi `buyer_status_history` và giữ nguyên lịch sử độc lập hai phòng.
- [x] **4.3. Giao diện Frontend Phase 4**
  - Màn hình cảnh báo & công cụ hợp nhất Buyer trùng trong phòng (Trưởng phòng).
  - Màn hình giám sát Buyer trùng liên phòng & quản lý hồ sơ tranh chấp kèm bằng chứng (Trưởng nhóm / Giám đốc).

**Kiểm thử đầu ra Phase 4:** Test 2 phòng tạo cùng Buyer độc lập; test phân quyền ẩn trùng liên phòng với Sales/Dept Mgr; test hợp nhất trong phòng không mất dữ liệu & tra được mã cũ; test giải quyết tranh chấp tự động chuyển `stopped` cho hồ sơ thua.

---

### Phase 5 — Hồ sơ Buyer 360°, Hợp đồng liên module & Nhập/Xuất Excel
**Phụ thuộc:** Phase 1, Phase 2, Phase 4.

- [x] **5.1. Public Service & Read Ports liên module**
  - Triển khai `BuyerPublicService` (`backend/app/modules/buyer/public_service.py`) làm giao diện duy nhất cho `02-opportunity`, `05-export-order`, `08-executive-report`.
  - Triển khai `OpportunityReadPort` và `OrderHistoryReadPort` tại `backend/app/modules/buyer/ports.py` kèm hàm tính vòng đời tự động (`new_buyer`, `transacted_buyer`, `repeat_buyer`); **hiện đã kết nối sống tới `OpportunityPublicService` (`02-opportunity`) và `ExportOrderPublicService` (`05-export-order`)** (vẫn giữ `Empty*ReadPort` làm fallback test cô lập).
- [x] **5.2. API & UI Hồ sơ Buyer 360°**
  - Endpoint `GET /api/v1/buyers/{id}/profile-360` tổng hợp đủ 6 phần + thanh tổng quan theo quyền truy cập; tab Opportunities và Order History hiển thị rõ trạng thái chờ kết nối Module 2 / Module 5.
- [x] **5.3. Nhập dữ liệu Buyer từ Excel theo từng phòng**
  - Bảng `buyer_import_jobs`, `buyer_import_rows`; endpoint tải file mẫu chuẩn Viet Delta; Celery worker đọc Excel, kiểm tra trường bắt buộc, xác thực nhân sự thuộc đúng phòng, quét trùng trong phòng, sinh bản Preview.
  - Màn hình Preview cho phép xử lý từng dòng lỗi/nghi trùng (không tự ghi đè), **bắt buộc Trưởng phòng xác nhận** trước khi Celery commit tạo hồ sơ & lưu nhật ký nhập.
- [x] **5.4. Xuất Buyer Data ra Excel**
  - Celery worker xuất `.xlsx` đúng phạm vi quyền và tuân thủ `role_export_policies`, ghi `export_logs` + `audit_logs`, trả file qua endpoint có xác thực quyền.

**Kiểm thử đầu ra Phase 5:** Test contract `BuyerPublicService` và vòng đời tự tính với mock `OrderHistoryReadPort` (0 / 1 / ≥ 2 đơn); test trọn luồng Import Excel (lỗi thiếu trường, cảnh báo trùng trong phòng, chặn commit nếu chưa có Trưởng phòng xác nhận, không ghi đè ngoài ý muốn); test chính sách xuất Excel theo từng vai trò.

---

### Phase 6 — Cảnh báo Escalation, Dashboard 4 vai trò, 6 nhóm Báo cáo & Quản trị
**Phụ thuộc:** Phase 3, Phase 4, Phase 5.

- [x] **6.1. Hệ thống Cảnh báo & Escalation 4 cấp**
  - Bảng `alerts`, `alert_history`; Celery Beat quét định kỳ (Buyer chưa chăm sóc, nhắc trước/đúng hạn/quá hạn Next Action, nguy cơ mất quyền ưu tiên, nguy cơ mất giao dịch qua `OrderHistoryReadPort`, Buyer trùng, cảnh báo quá hạn chuyển cấp Nhân viên → Trưởng phòng → Trưởng nhóm → Giám đốc).
  - API & UI cập nhật 5 trạng thái (`new`, `accepted`, `in_progress`, `completed`, `no_action_required` — bắt buộc lý do), bảo đảm không bao giờ tự thay đổi chủ sở hữu Buyer.
- [x] **6.2. Dashboard 4 vai trò (Hợp nhất tại `/dashboard` & `GET /api/v1/dashboard/unified`)**
  - Dữ liệu dashboard `01-buyer` cung cấp qua `BuyerPublicService.get_dashboard_snapshot` và hợp nhất cùng `02-opportunity` qua **1 API duy nhất `GET /api/v1/dashboard/unified`** (`backend/app/shared/dashboard/`, không JOIN chéo bảng; đã gỡ bỏ 2 endpoint cũ); trên Web UI hiển thị tại màn hình **Tổng quan** duy nhất (`/dashboard`, `UnifiedDashboardPage`, mục cấp 1 đầu tiên của thanh điều hướng) với 3 tab (`Tổng hợp toàn diện`, `Phân tích Khách hàng`, `Phân tích Cơ hội & Đơn hàng`), cố định đúng góc nhìn theo vai trò tài khoản đăng nhập.
- [x] **6.3. 6 nhóm Báo cáo & Xuất Excel/PDF**
  - Triển khai đủ 6 nhóm: `Buyer Database`, `Buyer Development`, `Buyer Ownership`, `Buyer Potential`, `Customer Retention`, `Buyer Performance`.
  - Hỗ trợ đủ 6 bộ lọc thời gian (`today`, `this_week`, `this_month`, `this_quarter`, `this_year`, `custom`) + so sánh kỳ trước + xuất Excel (`.xlsx`) và PDF (`.pdf`) qua Celery có ghi `export_logs` & `audit_logs`.
- [x] **6.4. Giao diện Quản trị & Nhật ký**
  - Màn hình quản trị động Nhóm/Phòng, bảng `Country` → `Market/Region`, nhóm sản phẩm, `system_settings`, `role_export_policies`, quản lý Ủy quyền Trợ lý Giám đốc (`delegation_grants`) và tra cứu `audit_logs`.

**Kiểm thử đầu ra Phase 6:** Test logic chuyển cấp Escalation 4 cấp & bắt buộc lý do `no_action_required`; test số liệu 6 nhóm báo cáo so sánh kỳ trước đúng phạm vi quyền; test xuất Excel & PDF ghi đủ `export_logs`.

---

### Phase 7 — Kiểm thử nghiệm thu (Mục XXIV), Bảo mật & Bàn giao (Mục XXV)
**Phụ thuộc:** Phase 6.

- [x] **7.1. Bộ kiểm thử tự động ánh xạ đủ 6 nhóm Mục XXIV** (`backend/tests/buyer/test_section_xxiv_acceptance.py`, 7 test nghiệm thu + benchmark tìm kiếm; tổng 29/29 test nền PASS, migration `0001`–`0009`).
- [x] **7.4. Khắc phục hậu kiểm toán toàn diện QA / Bảo mật / UX-CRO (trước nghiệm thu Mục XXIV)**
  - **Đợt 1 (Đã hoàn tất — 40/40 `pytest`, `ruff` 0 lỗi, `typecheck` & `build` sạch):** Sửa `AuditLogOut.ip_address` (INET → `str`) + Global 500 JSON handler bên trong `CORSMiddleware` + validate `X-Request-ID` & Security Headers + `422` cho `PeriodFilterParams`/`timezone`; khóa Mock Entra ở production + Fail-Fast `Settings` + chặn IT/Trợ lý tạo/khóa `director` + gỡ mật khẩu cứng Frontend & cứng hóa Compose/Redis (`docker-compose.prod.yml`); bịt rò rỉ tranh chấp liên nhóm (`H-01`), `mailbox_assigned_at` & dọn dữ liệu chuyển phòng/offboard/thu hồi ưu tiên (`H-02`, `BUG-05`, `BUG-06`), sửa `IS NULL` & phân tách `DelegationGrant` (`H-03`, `BUG-11`, `BUG-12`), bịt oracle `403`/`404` & `GET /admin/settings` (`H-08`, `BUG-16`, `BUG-17`), validate URL chống XSS (`M-03`), áp dụng 2 quyết định nghiệp vụ đã chốt (**Trưởng nhóm không sửa Buyer**; **Nhân viên khôi phục Buyer `paused`/`stopped` cần Trưởng phòng duyệt**; **IT Admin giữ quyền xem dữ liệu `audit_logs`**); sửa rò cache TanStack Query (`queryClient.clear()`) + Role Route Guards (`BUG-02`, `L-02`).
  - **Đợt 2 (Đã hoàn tất — 47/47 `pytest`, `ruff` 0 lỗi, `typecheck` & `build` sạch, migration `0010`):** Nhúng font TTF Unicode tiếng Việt cho PDF (`BUG-04`, `pdf_utils.py`, `fonts-dejavu-core`); sửa mất `other_detail` danh mục động khi upload Excel + `verified_update` AuditLog/Contact/Product Interest + TOCTOU owner (`BUG-08`, `BUG-18.6`, `M-03`); tự động quét trùng khi thêm/sửa Contact (`BUG-09`, `BUG-19.4`); chống Excel Formula Injection (`H-05`, `excel_utils.py`); chống Zip Bomb / XXE / giới hạn 10 MB & 5.000 dòng (`H-06`) + thêm Celery Async Export Jobs `202 Accepted` + `GET /jobs/{job_id}` & `/download` (`BUG-14`, `tasks.py`); tự động đóng cảnh báo khi đối tượng gốc đã xử lý (`BUG-15`); migration `0010` đồng bộ tiếng Việt `buyer_sources`/`buyer_types` (`BUG-19.6`) + sửa 4 enum sai trong `seed_demo.py`; sửa toàn bộ lỗi UI P0 (`GroupedBarChart`/`TrendAreaChart`, `ReportsPage` `colSpan`/`isError`/ẩn nút xuất theo policy, `AlertsPage` lọc trạng thái + link khách hàng + `isError` + Mobile ConfirmModal, `ApprovalsQueuePage` hiển thị đầy đủ lý do, `OutlookSyncPage` `mock_sandbox`, `BuyerListPage` ẩn nút xuất theo policy & tablet height, `AdminCatalogsPage` chọn phạm vi/báo cáo Ủy quyền + bật/tắt `can_export_reports`, `BuyerDetailPage` sửa/ngừng Contact + `legacy_buyer_codes`, `BuyerImportPage` chọn hồ sơ trùng & nhãn Việt hóa, `BuyerFormModal` nhãn Director & footer dính, `apiDownloadBlob` tự refresh 401).
  - **Đợt 3 (Đã hoàn tất — 53/53 `pytest`, `ruff` 0 lỗi, `typecheck` & `build` sạch, migration `0011`):** Chống brute-force đăng nhập nội bộ (`429 RATE_LIMIT_EXCEEDED`, `auth.local_login_failed`) + xoay vòng Refresh Token JTI & phát hiện tái sử dụng thu hồi toàn bộ phiên (`M-01`, `rate_limit.py`); khóa SSRF Microsoft Graph (`https://graph.microsoft.com/v1.0/...`), ràng buộc tên miền công ty, giới hạn 50 trang delta, làm sạch `last_error` & cô lập lỗi từng hộp thư trong Celery (`M-02`); bổ sung kiểm tra quyền & sở hữu Contact trên `BuyerPublicService` (`M-03 (4)`); thoát ký tự wildcard `%`/`_` + `pg_trgm` `word_similarity` & lọc `overdue_only` (`L-02`, `BUG-13`); migration `0011` bổ sung PostgreSQL triggers chặn `UPDATE`/`DELETE` trên `audit_logs`/`export_logs` và chặn `DELETE` vĩnh viễn trên `buyers`/`buyer_contacts` (`M-04`); `restore_postgres.ps1` mặc định bắt buộc SHA-256 (`L-01`); `conftest.py` hỗ trợ chạy CI trực tiếp trên PostgreSQL 16 với `pg_trgm` & `seq_buyer_code` (`BUG-19.5`); hoàn thiện UX/CRO & Accessibility (Dashboard Sales lịch "Việc chăm sóc hôm nay & Quá hạn" + KPI bấm mở danh sách; `/buyers` `useSearchParams` + debounce 300ms + lọc tiềm năng/quá hạn + màu ngữ nghĩa 6 trạng thái + cột Tiềm năng/Hạn việc; `BuyerFormModal` bỏ mặc định `DE`/`alibaba` + thêm `initial_contact` + ARIA dialog; `AppShell` hiển thị Phòng/Nhóm + vùng chạm Mobile 44px & bỏ nút Đăng xuất 1 chạm trên header; `BuyerDetailPage` liên kết an toàn `http/https`, `mailto:`, `tel:`, `wa.me` + nút "Ghi nhận tương tác"; `BuyerActivityTab` nhập lý do khi Trưởng phòng đổi mức tương tác; `ConfirmModal` hỗ trợ async & ARIA dialog; `OutlookSyncPage` tìm kiếm khách hàng không giới hạn 100 + xác nhận trước khi xóa thư cá nhân).
- [x] **7.2. Kiểm tra phi chức năng & vận hành**
  - Giao diện Web responsive cho desktop và mobile (`AppShell` mobile drawer + bố cục thẻ/bảng co giãn).
  - Kiểm tra hiệu năng tìm kiếm gần đúng (`< 500ms` p95 với 60 hồ sơ sinh mẫu qua `test_fuzzy_search_performance_under_500ms`).
  - Kịch bản sao lưu (`infra/scripts/backup_postgres.ps1`, `pg_dump -Fc` + SHA-256) và phục hồi (`infra/scripts/restore_postgres.ps1`, `pg_restore` + kiểm chứng số lượng bản ghi & `audit_logs`) đã **chạy diễn tập thành công trên PostgreSQL 16 Docker**.
  - Kiểm tra `docker compose up -d --build` (6 dịch vụ khỏe mạnh, migration `0001`–`0007`, `seed`, `VD-B000001`, Celery `pong`, Frontend `5173`), `ruff check app tests` (0 lỗi), `pytest -v` (28/28 PASS), `npm run typecheck` (0 lỗi), `npm run build` (build sạch) đạt 100% pass.
- [x] **7.3. Sản phẩm bàn giao IT (Mục XXV) & Mẫu biên bản nghiệm thu nghiệp vụ**
  - Hoàn thiện bộ tài liệu bàn giao chuẩn hóa v2.0 tại `docs/modules/01-buyer/handover/`: Hướng dẫn sử dụng (`user-guide.md`), Tài liệu kỹ thuật & quản trị (`technical-admin-guide.md`), Báo cáo kiểm thử & Biên bản nghiệm thu (`acceptance-test-report.md`).

---

### Phase 8 — Kiến trúc Master Buyer 2 tầng ẩn & Hợp nhất Migration Module 1
**Phụ thuộc:** Phase 0–7 (M1) & Phase M2-0–M2-7 (M2 + lõi M5).

- [x] **8.1. Lược đồ Master Buyer 2 tầng & Hợp nhất Migration duy nhất cho Module 1 (`20261222_0001_module1_core_and_buyer.py`)**
  - Hợp nhất toàn bộ bảng lõi, Tầng 1 Master (`buyer_masters`, `buyer_master_code_aliases`, `buyer_master_edit_history`), Tầng 2 Hồ sơ phòng (`buyers` với `buyer_master_id NOT NULL` & `uq_buyers_master_department`), `buyer_activity_edit_history`, hàm `IMMUTABLE fn_normalize_search_text(text)`, chỉ mục GIN `ix_buyer_masters_trgm_names`, và toàn bộ PostgreSQL triggers bất biến/cấm xóa cứng vào 1 tệp migration duy nhất `20261222_0001_module1_core_and_buyer.py`.
  - Xác minh chạy sạch `upgrade head → downgrade base → upgrade head` trên PostgreSQL 16 trống và đối chiếu khớp 100% (0 sai lệch) với CSDL đang chạy.
- [x] **8.2. Cô lập tầng Master, Đối khớp ngầm & Độc lập 2 chiều**
  - Chặn `403` toàn bộ `/api/v1/buyer-masters/*` đối với `sales_rep`, `dept_manager`, `it_admin`, và Trợ lý chưa ủy quyền; ẩn tuyệt đối `buyer_master_id`/`master_buyer_code`/cột Excel Master/`unique_master_buyers` khỏi cấp phòng.
  - Tự động đối khớp ngầm `buyers → buyer_masters` khi tạo, sửa và xác nhận nhập Excel; bảo toàn dữ liệu riêng phòng (không ghi đè ngược khi Giám đốc sửa Golden Record hoặc hợp nhất Master); hợp nhất nội bộ phòng tự dọn Master mồ côi `0` phòng chưa xác minh; hợp nhất tầng Master bảo toàn alias & `buyer_master_edit_history` (append-only), giải chuỗi nhiều chặng, chặn `409 MASTER_MERGE_INTRA_DEPT_CONFLICT` và tự đóng cảnh báo `duplicate_master_level`.
  - Siết quyền quản trị Master chỉ cho Giám đốc và Trợ lý có `full_director_authority` phạm vi `company`; Trưởng nhóm quan sát `multi-department` & Master 360° trong phạm vi nhóm (`404` ngoài phạm vi, ẩn danh `edit-history`).
- [x] **8.3. Giao diện Quản trị Master 2 Tab & Trải nghiệm 1 bước cho cấp phòng**
  - Cấp phòng thao tác tạo/sửa Buyer 1 bước và nhập Excel 18 cột không lộ Master; cấp quản trị dùng `/buyers/masters` gồm 2 Tab (Quan sát Đa phòng & Master 360°; Danh mục, Hàng đợi nghi trùng `master_level`, 2 Async Search Merge Pickers và Modal sửa Golden Record), bổ sung chỉ số Master trên Dashboard, lối tắt `Ctrl+K`, nhãn tiếng Việt Audit Log và badge `VD-BM` trên Đơn hàng cho cấp quản trị.
- [x] **8.4. Kiểm thử toàn diện & Chuẩn hóa tài liệu**
  - Đạt **98/98 `pytest`** (toàn hệ thống, gồm bảo mật Microsoft Entra ID OIDC PKCE/JWKS RS256), **18/18 PostgreSQL 16 `pytest`**, `ruff check app tests alembic` 0 lỗi, `npm run typecheck` 0 lỗi, `npm run build` sạch, và **5/5 vai trò Live Chrome UI QA PASS** (0 lỗi console, 0 lỗi API).
  - Chuẩn hóa toàn bộ đặc tả M1 (`docs/modules/01-buyer/spec.md` v2.0) và bộ tài liệu bàn giao Mục XXV.

---

## 4. Ma trận kiểm thử nghiệm thu bắt buộc (Ánh xạ Mục XXIV)

| Nhóm Mục XXIV | Bộ test tự động (`backend/tests/buyer/`) | Tiêu chí đạt bắt buộc |
|---|---|---|
| **1. Quyền truy cập & Cô lập Master** | `test_section_xxiv_acceptance.py::test_group1_access_control_matrix`<br>`test_phase1_rbac_and_core.py`<br>`test_m1_md_master_buyer.py` | Toàn bộ `/api/v1/buyer-masters/*` trả `403` cho `sales_rep`, `dept_manager`, `it_admin` và Trợ lý chưa ủy quyền; ẩn tuyệt đối `buyer_master_id`/`master_buyer_code` khỏi mọi API & Excel cấp phòng; Contact giữ riêng theo phòng; Sales chỉ thấy hồ sơ phòng được phân công; Dept Mgr chỉ thấy phòng mình; Group Mgr chỉ thấy nhóm mình (`404` ngoài nhóm, ẩn danh tác nhân ngoài nhóm trên `edit-history`, tạo Buyer chỉ chuyển giao Trưởng phòng, không tự chăm sóc, không sửa/gộp Master); Director & Trợ lý `full_director_authority` phạm vi `company` quản trị Master (Trợ lý phạm vi phòng/nhóm bị chặn `403`); `it_admin` bị chặn hoàn toàn (`403`) khỏi toàn bộ trang, API & nhật ký nghiệp vụ. |
| **2. Đối khớp ngầm Master & Đa phòng** | `test_section_xxiv_acceptance.py::test_group2_duplicates_and_disputes_acceptance`<br>`test_phase4_duplicates_and_disputes.py`<br>`test_m1_md_master_buyer.py` | Nhiều phòng tự do tạo/sửa hồ sơ phòng trong 1 bước, backend tự động đối khớp ngầm vào cùng `buyer_master_id` (`VD-BM...`) với 2 hồ sơ phòng (`VD-B...`) và Contact độc lập; Giám đốc sửa Golden Record hoặc hợp nhất Master không ghi đè dữ liệu phòng; trong cùng phòng **chặn cứng (`409 DUPLICATE_BUYER_INTRA_DEPARTMENT`)** (chống lộ nhân viên khác cho `sales_rep`); hợp nhất nội bộ phòng tự dọn Master mồ côi `0` phòng chưa xác minh; hợp nhất tầng Master bảo toàn mã cũ & lịch sử `buyer_master_edit_history`, giải chuỗi nhiều chặng, tự đóng cảnh báo `duplicate_master_level` & chặn xung đột 2 hồ sơ cùng phòng (`409 MASTER_MERGE_INTRA_DEPT_CONFLICT`); Group Mgr & Director quan sát đa phòng qua `multi-department` và `Master 360°` (tranh chấp xử lý nội bộ offline). |
| **3. Quyền điều chuyển** | `test_section_xxiv_acceptance.py::test_group3_assignment_and_transfer_acceptance`<br>`test_phase1_assignment_and_hr.py` | Dept Mgr phân công/điều chuyển/thu hồi ưu tiên trong phòng; Group Mgr bị chặn (`403`) chuyển phòng hoặc gán nhân viên phòng khác; nhân viên nghỉ việc/chuyển phòng bị khóa & thu hồi phiên ngay, Buyer về `pending_reassignment` tại phòng cũ, nhân viên mới tiếp quản đọc được toàn bộ lịch sử cũ; 100% ghi lịch sử & audit log. |
| **4. Quản lý hoạt động** | `test_section_xxiv_acceptance.py::test_group4_activities_next_actions_outlook_acceptance`<br>`test_phase2_engagement.py`, `test_phase3_outlook.py` | Ghi nhận `Buyer-level`/`Opportunity-level` 1 lần (8 loại tương tác chuẩn, sửa có lịch sử, cấm xóa cứng); phân biệt `ordinary`/`substantive` (gửi email chưa phản hồi không tự là `substantive`; Dept Mgr điều chỉnh được); bắt buộc Next Action và miễn cho `paused`/`stopped`/`Not Qualified`/`Inactive Business`; nhắc trước/đúng/quá hạn (`UTC+7`); dời lịch & `no_action_required` (từ Trưởng phòng trở lên) bắt buộc lý do. |
| **5. Báo cáo & Xuất dữ liệu** | `test_section_xxiv_acceptance.py::test_group5_reports_dashboards_exports_acceptance`<br>`test_phase6_dashboards_reports_alerts.py` | 4 Dashboard (KPI lợi nhuận 3 tầng USD) và 6 nhóm báo cáo đúng phạm vi quyền (bổ sung Tổng số Master Buyer duy nhất chống đếm trùng ở cấp quản trị), đúng lọc kỳ & so sánh kỳ trước; xuất Excel (chống Formula Injection, ẩn cột Master với cấp phòng) và PDF thành công; chính sách xuất Buyer Data Excel theo vai trò hoạt động đúng; không xuất vượt quyền; mọi lượt xuất ghi `export_logs` & `audit_logs`. |
| **6. Dữ liệu & Bảo toàn** | `test_section_xxiv_acceptance.py::test_group6_data_integrity_and_import_acceptance`<br>`test_phase5_360_import_export.py`<br>`test_m1_md_master_buyer.py` | Không mất Contact/Activity/Next Action khi phân công lại, đổi `Primary Contact`, hợp nhất nội bộ phòng hoặc hợp nhất tầng Master; `Master Buyer Code` & `Buyer Code` bất biến; cấm xóa vĩnh viễn Buyer Master/Buyer/Contact/Activity/Next Action/Lịch sử; Import Excel mẫu 18 cột quét trùng nội bộ phòng & cùng tệp (chuẩn hóa), xem trước ẩn hoàn toàn Master, tự đối khớp ngầm lúc commit, không tự ghi đè, chỉ commit sau xác nhận của Dept Mgr và lưu nhật ký nhập. |

---

## 5. Thứ tự triển khai và sơ đồ phụ thuộc — Module 2 (`02-opportunity`) + Lõi `05-export-order`

> **Triển khai song song & Cổng nghiệm thu trước go-live (Quyết định B1):** Hạng mục kỹ thuật `M2-0` đến `M2-7` đã được phê duyệt triển khai song song với Module 1 (`01-buyer`) trên bộ migration gộp (`20261222_0001` & `20261222_0002`) và đã kết nối sống `OpportunityReadPort`/`OrderHistoryReadPort`; vẫn giữ bắt buộc hoàn tất ký biên bản nghiệm thu nghiệp vụ cả M1 (Mục XXIV) & M2 (Mục 46) trước khi vận hành chính thức.

```text
[Triển khai kỹ thuật song song M1 & M2 (Quyết định B1) — Nghiệm thu nghiệp vụ M1 & M2 trước go-live]
  └──► Phase M2-0 (Mở rộng Shared Catalogs/FX/Attachments + Mở rộng BuyerPublicService Activity/Outlook)
         ├──► Phase M2-1 (Opportunity Core, Line Items nhiều SP, Competitors, Phân công, Priority, Độ đầy đủ)
         │      ├──► Phase M2-2 (Pipeline 7 giai đoạn, Won đủ Deposit, Director Override, Lost/Restore, On Hold)
         │      ├──► Phase M2-3 (Estimated Profit, Export Cost, Phân bổ chi phí, Tỷ giá riêng & Lịch sử phiên bản)
         │      │      └──► Phase M2-4 (Quản lý phiên bản Báo giá & Phê duyệt đa cấp)
         │      └──► Phase M2-5 (Đàm phán, Activity 8 loại + Lịch sử sửa, Outlook N-Opp, WhatsApp, Timeline, Next Action)
         ├──► Phase M2-6 (Lõi 05-export-order, Liên kết N-N Opp-Order, Actual Order Profit & Kết nối Read Ports về M1)
         │      └──► Phase M2-7 (5 nhóm Cảnh báo + Ngưỡng cấp phòng, Dashboard 4 vai trò, 6 nhóm Chỉ số + 12 Bộ lọc Excel/PDF, Kiểm thử Mục 46 A–G)
```

---

## 6. Chi tiết hạng mục công việc — Module 2 (`02-opportunity`)

### Phase M2-0 — Mở rộng Hạ tầng dùng chung (`shared`) & Hợp đồng `01-buyer`
**Phụ thuộc:** Hoàn tất nền tảng kỹ thuật Module 1 (`01-buyer`, triển khai song song theo Quyết định B1).

- [x] **M2-0.1. Migration mở rộng `shared` & Seed danh mục Module 2**
  - Tạo bảng `products` (gắn `product_group_id`), `export_cost_categories` (8 danh mục chuẩn), `exchange_rates` (tỷ giá quy đổi sang USD), `company_bank_accounts` (tài khoản nhận Deposit tham chiếu), `attachments` (lưu trữ file nội bộ có kiểm soát `AccessContext` & kiểm tra MIME/kích thước/SHA-256), `department_alert_thresholds`.
  - Bổ sung cột `can_export_opportunity_excel` trên `role_export_policies` (mặc định tắt cho `sales_rep` theo Quyết định B4).
  - Cập nhật `backend/app/shared/seed.py` với các danh mục mới và tham số `system_settings` cho Module 2 (`opportunity.code_prefix`, `export_order.code_prefix`, ngưỡng duyệt báo giá, biên độ tỷ giá riêng, giới hạn `min–max` cảnh báo).
  - Xây dựng API quản trị danh mục mới (`/admin/products`, `/admin/export-cost-categories`, `/admin/exchange-rates`, `/admin/company-bank-accounts`) và `/api/v1/attachments` (upload/download có kiểm soát quyền).
- [x] **M2-0.2. Mở rộng `01-buyer` (`BuyerPublicService` & Outlook — Quyết định B5)**
  - Migration mở rộng `interaction_type` lên 8 loại, thêm cột `result`, `email_body_text`, nhóm cột `adjustment_requested*` trên `buyer_activities`, và tạo bảng `buyer_activity_edit_history` (kèm trigger cấm xóa vĩnh viễn).
  - Bổ sung method công khai trên `BuyerPublicService`: `list_activities_by_ids`, `update_activity_with_history`, `request_activity_adjustment`, `link_outlook_email_to_opportunities`.
  - Mở rộng `OutlookSyncService` lưu nội dung email sạch và tải/lưu file đính kèm email công việc vào `shared/attachments`.
  - Chuẩn bị port `OpportunityLifecyclePort` tại `01-buyer` để bắn sự kiện khi `merge`, `offboard/transfer`, `resolve_dispute` (Quyết định B6).

**Kiểm thử đầu ra Phase M2-0:** Migration `alembic upgrade head` và seed idempotent chạy sạch trên PostgreSQL 16; toàn bộ 53+ test hồi quy của Module 1 vẫn PASS 100%; unit test CRUD tỷ giá, sản phẩm, tải file đính kèm có kiểm tra phân vùng phòng, và chỉnh sửa Activity có lịch sử.

---

### Phase M2-1 — Lõi Opportunity, Line Items, Đối thủ, Phân công & Priority
**Phụ thuộc:** Phase M2-0.

- [x] **M2-1.1. Migration & Service lõi `02-opportunity`**
  - Tạo `seq_opportunity_code`, bảng `opportunities`, `opportunity_line_items`, `opportunity_line_item_history`, `opportunity_competitors`, `opportunity_assignment_history`, `opportunity_priority_proposals`, `opportunity_priority_history` (kèm PostgreSQL triggers cấm `DELETE` vĩnh viễn).
  - Khung thư mục `backend/app/modules/opportunity/` và `frontend/src/modules/02-opportunity/`.
  - API tạo Opportunity tối thiểu (`buyer_id` + ≥ 1 `Product`), tự sinh `VD-OP000001` và `Opportunity Name`, tự động gọi `BuyerPublicService.on_opportunity_created(...)`.
  - API quản lý Line Items (`unit_based` và `lump_sum`, thêm/sửa/soft-remove có lịch sử), Đối thủ cạnh tranh, tính tự động `data_completeness` (`incomplete`/`updating`/`basic_complete`), phân công/điều chuyển trong phòng (chỉ Trưởng phòng), và đề xuất/duyệt Priority A/B/C.
  - Triển khai các hook `OpportunityLifecyclePort` nhận sự kiện `merge`, `offboard/transfer`, `dispute_lost` từ `01-buyer`.
- [x] **M2-1.2. Giao diện Frontend Phase M2-1**
  - Danh sách Opportunity responsive (bảng desktop / thẻ mobile), bộ lọc nhanh, modal tạo nhanh Opportunity (2 trường bắt buộc), màn hình chi tiết Opportunity với tab Thông tin chung, Line Items, Đối thủ cạnh tranh và phân công.

**Kiểm thử đầu ra Phase M2-1:** Test tạo Opportunity trước RFQ; test đa sản phẩm & gỡ mềm có lịch sử; test phân vùng phòng & phân quyền 6 vai trò (kể cả chặn Trưởng nhóm tự chăm sóc Buyer/tạo Opportunity); test hook đồng bộ từ M1 (`merge`, `offboard/transfer`, `dispute_lost`).

---

### Phase M2-2 — Pipeline 7 giai đoạn, Won (Deposit & Director Override), Lost & On Hold
**Phụ thuộc:** Phase M2-1.

- [x] **M2-2.1. Migration & Service máy trạng thái Pipeline**
  - Tạo bảng `opportunity_stage_requests`, `opportunity_stage_history`.
  - Cập nhật linh hoạt giai đoạn 1–5 có lưu `stage_entered_at` và lịch sử.
  - Luồng `Won` đủ Deposit (`outstanding_deposit == 0`, chọn `company_bank_accounts`, ghi chú đối chiếu Kế toán, Trưởng phòng xác nhận) và luồng ngoại lệ `Director Override` (**chỉ duy nhất `director`**, chặn `director_assistant` kể cả khi có `full_director_authority`).
  - Luồng đề xuất & Trưởng phòng xác nhận `Lost` (không đóng Buyer), khôi phục `Lost` (giữ nguyên lịch sử Lost), `On Hold` (bắt buộc `review_date` hoặc Next Action đang mở) và `Resume`.
  - Khóa bất biến trạng thái `Won` (chặn chuyển ngược về `Lost`/Pipeline).
- [x] **M2-2.2. Giao diện Frontend Phase M2-2**
  - Chế độ xem Kanban Pipeline + danh sách, thanh tiến trình 7 giai đoạn, form đề xuất Won/Override/Lost/On Hold và hàng đợi phê duyệt cho Trưởng phòng & Giám đốc (tách nhãn rõ `Won đủ Deposit` vs `Won ngoại lệ`).

**Kiểm thử đầu ra Phase M2-2:** Test đầy đủ 7 giai đoạn; test chặn `Won` khi thiếu Deposit; test phân quyền `Director Override` (chặn `director_assistant`); test khôi phục `Lost` không mất lịch sử; test bất biến sau `Won`.

---

### Phase M2-3 — Estimated Profit, Chi phí xuất khẩu, Tỷ giá & Lịch sử phiên bản
**Phụ thuộc:** Phase M2-1.

- [x] **M2-3.1. Migration & Engine tính toán `Decimal`**
  - Tạo bảng `opportunity_export_cost_items`, `opportunity_export_cost_allocations`, `opportunity_export_cost_allocation_history`, `opportunity_fx_rate_requests`, `opportunity_profit_versions` (kèm trigger bất biến cho `opportunity_profit_versions`).
  - Engine tự tính `Estimated Profit` theo từng Line Item & tổng Opportunity bằng `Decimal` (cấm nhập tay; hiển thị *chưa đủ cơ sở tính toán* khi thiếu dữ liệu).
  - Quản lý từng khoản chi phí xuất khẩu (nhiều đồng tiền, quy đổi USD), phân bổ thủ công theo Line Item kèm cảnh báo phần chưa phân bổ và lưu lịch sử.
  - Luồng đề xuất & duyệt tỷ giá riêng (**chỉ áp dụng cho đồng tiền chính của Opportunity**; Trưởng phòng duyệt trong biên độ `fx.dept_mgr_max_deviation_pct`, vượt biên độ trình Giám đốc); chụp cố định (snapshot) tỷ giá trong từng `opportunity_profit_versions`.
  - API so sánh 2 phiên bản `Estimated Profit` và luồng Trưởng phòng yêu cầu điều chỉnh / xác nhận (độc lập với phê duyệt báo giá).
- [x] **M2-3.2. Giao diện Frontend Phase M2-3**
  - Bảng tính Lợi nhuận dự kiến tương tác trực tiếp (hiển thị nguyên tệ + USD), quản lý danh sách chi phí xuất khẩu & bảng phân bổ thủ công có thanh kiểm soát phần còn lại, màn hình so sánh phiên bản lợi nhuận và đề xuất tỷ giá riêng.

**Kiểm thử đầu ra Phase M2-3:** Test độ chính xác `Decimal` nhiều đồng tiền; test cập nhật tỷ giá hệ thống không ảnh hưởng phiên bản đã lưu; test phê duyệt tỷ giá riêng trong/ngoài biên độ; test cảnh báo lệch phân bổ chi phí; test xác nhận Estimated Profit độc lập phê duyệt báo giá.

---

### Phase M2-4 — Quản lý Phiên bản Báo giá & Phê duyệt Đa cấp
**Phụ thuộc:** Phase M2-2, Phase M2-3.

- [x] **M2-4.1. Migration & Service Báo giá**
  - Tạo bảng `opportunity_quotations`, `opportunity_quotation_items`, `opportunity_quotation_approvals` (kèm trigger cấm xóa/sửa đè bản đã duyệt).
  - Sinh phiên bản tuần tự (`VD-OP000001-Q01`), upload file báo giá hoặc xuất nhanh PDF báo giá chuẩn Unicode tiếng Việt từ Line Items.
  - Tự động đánh giá ngưỡng vượt thẩm quyền (lợi nhuận âm, biên lợi nhuận < `min_margin_pct`, giá trị > `max_value_usd`) hoặc Trưởng phòng chủ động trình vượt cấp: `Trưởng phòng → Trưởng nhóm (xem xét & chuyển tiếp) → Giám đốc`.
  - Chặn `mark-sent` khi chưa `approved`; tự động buộc tạo phiên bản mới & duyệt lại khi thay đổi nội dung thương mại.
- [x] **M2-4.2. Giao diện Frontend Phase M2-4**
  - Tab Báo giá trên Opportunity (lịch sử phiên bản, xem trước/tải file, tạo phiên bản mới), hàng đợi duyệt báo giá theo 3 cấp (`dept_manager`, `group_manager`, `director`) với hiển thị rõ lý do chạm ngưỡng thẩm quyền.

**Kiểm thử đầu ra Phase M2-4:** Test chặn gửi trước khi duyệt; test luồng duyệt 1 cấp & 3 cấp vượt thẩm quyền; test vô hiệu hóa duyệt và bảo toàn bản cũ khi đổi giá/số lượng/điều kiện thương mại.

---

### Phase M2-5 — Đàm phán, Activity 8 loại, Outlook N-Opp, WhatsApp, Timeline & Next Action
**Phụ thuộc:** Phase M2-0, Phase M2-1.

- [x] **M2-5.1. Migration & Service Chăm sóc Opportunity**
  - Tạo bảng `opportunity_negotiation_notes`, `opportunity_activity_links`, `opportunity_next_actions`.
  - API ghi nhận đàm phán (8 chủ đề có lịch sử sửa), tạo Activity gắn Opportunity qua `BuyerPublicService` (kèm upload ảnh/file đính kèm WhatsApp), liên kết 1 email Outlook vào nhiều Opportunity mà không ghi trùng, hiển thị Activity Timeline hợp nhất.
  - Quản lý `opportunity_next_actions` (`not_started`/`in_progress`/`completed`/computed `overdue`, ưu tiên A/B/C, kết quả, dời lịch bắt buộc lý do, hỗ trợ `no_next_action_reason`).
- [x] **M2-5.2. Giao diện Frontend Phase M2-5**
  - Dòng thời gian thống nhất (Activity Timeline) có lọc loại sự kiện & xem lịch sử chỉnh sửa Activity, form ghi nhận nhanh WhatsApp + ảnh chụp tối ưu mobile, modal gắn email Outlook vào nhiều Opportunity (trên cả trang Outlook Sync M1 và trang Opportunity), tab Đàm phán và tab Next Action.

**Kiểm thử đầu ra Phase M2-5:** Test 1 email Outlook gắn 2 Opportunity không ghi trùng & tải được file đính kèm đúng quyền; test chỉnh sửa Activity lưu cũ/mới + cấm xóa cứng + Trưởng phòng yêu cầu điều chỉnh; test WhatsApp thủ công & Next Action quá hạn.

---

### Phase M2-6 — Lõi `05-export-order`, Liên kết N–N, Actual Order Profit & Kết nối Read Ports về M1
**Phụ thuộc:** Phase M2-2, Phase M2-3.

- [x] **M2-6.1. Triển khai lõi tối thiểu `backend/app/modules/export_order/` (Quyết định B2)**
  - Migration tạo `seq_export_order_code`, `export_orders`, `export_order_profit_adjustments`, `export_order_post_won_events` (kèm trigger cấm xóa vĩnh viễn).
  - Xây dựng `ExportOrderPublicService` và API tạo/xem đơn hàng cơ bản (hỗ trợ cả đơn từ Opportunity lẫn **đơn trực tiếp từ Buyer không cần Opportunity**), nhập & đề xuất `Actual Order Profit`, Trưởng phòng xác nhận, khóa sửa sau xác nhận, yêu cầu & duyệt điều chỉnh sau xác nhận (lưu trước/sau), ghi nhận sự kiện hậu Won (không đảo trạng thái Won).
- [x] **M2-6.2. Liên kết N–N Opportunity–Order & Phân bổ Actual Order Profit**
  - Migration tạo `opportunity_order_links`, `opportunity_order_link_history`.
  - API liên kết 1–N và N–1 trong cùng phòng/Buyer, màn hình phân bổ thủ công `Actual Order Profit` với kiểm soát **khớp tổng tuyệt đối 100%** (chặn xác nhận nếu lệch) và đảm bảo không tính trùng lợi nhuận.
- [x] **M2-6.3. Kết nối thật Read Ports sang Module 1 (`01-buyer`)**
  - Triển khai `OpportunityPublicService` cho `OpportunityReadPort` và `ExportOrderPublicService` cho `OrderHistoryReadPort`, đăng ký tại `app/main.py` và Celery startup.
  - Kiểm chứng Hồ sơ Buyer 360° (Tab 5 & Tab 6), vòng đời Buyer (0 / 1 / ≥ 2 đơn), cảnh báo `churn_risk` và Dashboard/Báo cáo Module 1 hiển thị số liệu thật từ M2 & lõi M5.
- [x] **M2-6.4. Giao diện Frontend Phase M2-6**
  - Màn hình danh sách & chi tiết Đơn hàng cơ bản (Actual Order Profit), liên kết nhiều Opportunity/Order, công cụ phân bổ lợi nhuận thực tế, hàng đợi xác nhận & duyệt điều chỉnh lợi nhuận cho Trưởng phòng, và khu vực ghi nhận sự kiện hậu Won.

**Kiểm thử đầu ra Phase M2-6:** Test liên kết 1–N, N–1 và đơn trực tiếp từ Buyer; test chặn xác nhận phân bổ khi lệch `0.0001` USD; test khóa sửa sau xác nhận & luồng duyệt điều chỉnh; test chống tính trùng lợi nhuận; test tích hợp end-to-end với Hồ sơ Buyer 360° & vòng đời Buyer M1.

---

### Phase M2-7 — Cảnh báo 5 nhóm, Dashboard 4 vai trò, Báo cáo 12 bộ lọc & Nghiệm thu (Mục 46 A–G)
**Phụ thuộc:** Phase M2-4, Phase M2-5, Phase M2-6.

- [x] **M2-7.1. Hệ thống 5 nhóm Cảnh báo & Cấu hình ngưỡng cấp phòng**
  - Migration tạo `opportunity_alerts`, `opportunity_alert_history`; Celery Beat task quét định kỳ 5 nhóm cảnh báo (đảm bảo kiểm tra tương tác thực chất, đình trệ giai đoạn, sụt giảm lợi nhuận, Next Action, chờ phê duyệt) + chuyển cấp Escalation 4 cấp & tự động đóng khi vấn đề đã xử lý.
  - API & UI cấu hình `department_alert_thresholds` cho Trưởng phòng (và Giám đốc/IT quản trị) trong giới hạn `min–max` tại menu con **Quản trị & Nhật ký → Ngưỡng cảnh báo cấp phòng** (`/admin/dept-thresholds`).
- [x] **M2-7.2. Dashboard 4 vai trò (hợp nhất `/dashboard` & `GET /api/v1/dashboard/unified`) & 6 nhóm Chỉ số quản trị + Xuất Excel/PDF**
  - Dữ liệu dashboard `02-opportunity` kèm biểu đồ thống nhất được cung cấp qua `OpportunityPublicService.get_dashboard_snapshot` và hợp nhất vào **1 API duy nhất `GET /api/v1/dashboard/unified`** (không dùng `Win Probability %`, tách rõ `Estimated Profit` vs `Actual Order Profit` và `Won đủ Deposit` vs `Won ngoại lệ`; đã xóa 2 endpoint cũ); hiển thị trong màn hình **Tổng quan** (`/dashboard` — Tab 1 *Tổng hợp toàn diện* & Tab 3 *Phân tích Cơ hội & Đơn hàng* tại `/dashboard?tab=opportunity`), cố định đúng góc nhìn theo vai trò đăng nhập, không duy trì route `/opportunities/dashboard`.
  - Báo cáo hỗ trợ đủ 12 bộ lọc + so sánh kỳ trước + biểu đồ xu hướng + so sánh giữa các phòng; xuất Excel (chống Formula Injection) & PDF (font Unicode tiếng Việt) bất đồng bộ qua Celery, tuân thủ `role_export_policies`, ghi đầy đủ `export_logs` & `audit_logs`.
- [x] **M2-7.3. Bộ kiểm thử nghiệm thu Mục 46 (A–G) & Kiểm chứng PostgreSQL 16**
  - Hoàn tất bộ kiểm thử tự động `backend/tests/opportunity/test_section_46_acceptance.py` (6/6 test PASS, tổng 64/64 `pytest` không hồi quy M1, `ruff` 0 lỗi, `npm run typecheck` & `npm run build` sạch, migration `20261222_0002` + 11 triggers + seed chạy sạch trên PostgreSQL 16 Docker).
- [x] **UI-UX Đồng bộ Design System (Bento Grid + Dense Clean UI — áp dụng M1, M2, lõi M5 & làm chuẩn M3–M8)**
  - Chuẩn hóa tài liệu thiết kế [docs/shared/ui-design-system.md](docs/shared/ui-design-system.md) và tham chiếu bắt buộc trong `AGENTS.md`.
  - Nâng cấp trọn bộ 3 giai đoạn Frontend (thuần tầng trình bày, giữ nguyên hợp đồng API/DB & RBAC): tích hợp font `Inter` (`@fontsource/inter`) + `tabular-nums`, nền `#F4F7FE` & `.bento-card` giữ Sidebar xanh Navy Viet Delta (`bg-brand-950`) có badge đếm phê duyệt/cảnh báo, Topbar gọn + **Command Palette (`Ctrl+K`)** tuân thủ `AccessContext` & chặn `it_admin`, nâng cấp `Charts.tsx` lên **Recharts v3** (`SemiCircleGauge`, `MiniSparkline`, smooth `TrendAreaChart`), nâng cấp `UnifiedDashboardPage` sang Bento Grid + Hero KPI Card, chuẩn hóa `<DataTable>` (**TanStack Table v8** + Sticky Left Column + ẩn/hiện cột) cùng `SavedViewsBar`, đồng bộ URL filter cho `OpportunityListPage`, **Side Drawer (`Sheet` Radix/Shadcn)** xem nhanh Buyer/Opportunity, thẻ Kanban giàu thông tin, **Inline PDF/Image Preview (`FilePreviewModal`)** cho Báo giá & tệp đính kèm, và bố cục **Contextual Workspace** (Compact Sticky Header + Cột phải tra cứu nhanh kèm **Đồng hồ múi giờ Buyer** & **Quick Copy 1 chạm**) cho `BuyerDetailPage` (360°) & `OpportunityDetailPage`.
- [ ] **M2-7.4. Hồ sơ bàn giao & Nghiệm thu nghiệp vụ Module 2**
  - Lập bộ tài liệu bàn giao Module 2 tại `docs/modules/02-opportunity/handover/` và ký xác nhận nghiệm thu nghiệp vụ (sau khi chốt nghiệm thu M1).

---

## 7. Ma trận kiểm thử nghiệm thu bắt buộc — Module 2 (Ánh xạ Mục 46 A–G)

| Nhóm Mục 46 | Bộ test tự động (`backend/tests/opportunity/`) | Tiêu chí đạt bắt buộc |
|---|---|---|
| **A. Tạo Opportunity** | `test_section_46_acceptance.py::test_group_a_creation_and_line_items`<br>`test_m2_phase1_core.py` | Tạo được trước RFQ chỉ với `Buyer` + `Product`; 1 Buyer nhiều Opp; 1 Opp nhiều Line Items (`unit_based` & `lump_sum`) có gỡ mềm & lịch sử; mã `VD-OP000001` tự sinh bất biến; Buyer tự lên `has_opportunity`. |
| **B. Pipeline** | `test_section_46_acceptance.py::test_group_b_pipeline_won_lost_hold`<br>`test_m2_phase2_pipeline.py` | Đủ 7 giai đoạn & lịch sử; chặn `Won` khi thiếu Deposit; `Director Override` chỉ cho `director` (chặn `director_assistant`); tách rõ `Won đủ Deposit` vs `Won ngoại lệ`; xác nhận `Lost` (không đóng Buyer) & khôi phục giữ lịch sử; `On Hold` bắt buộc hạn/Next Action; cấm đảo ngược `Won`. |
| **C. Báo giá & Activity** | `test_section_46_acceptance.py::test_group_c_quotations_and_activities`<br>`test_m2_phase4_quotations.py`, `test_m2_phase5_engagement.py` | Chặn gửi báo giá chưa duyệt; duyệt đa cấp vượt thẩm quyền; sửa thương mại tạo phiên bản mới & duyệt lại; Timeline đầy đủ; Outlook liên kết N Opportunity + file đính kèm không ghi trùng; WhatsApp thủ công có ảnh; sửa Activity lưu cũ/mới; cấm xóa cứng. |
| **D. Estimated Profit** | `test_section_46_acceptance.py::test_group_d_estimated_profit_and_fx`<br>`test_m2_phase3_profit_fx.py` | Tự tính đúng bằng `Decimal` (cấm nhập tay; báo chưa đủ cơ sở); quản lý từng khoản chi phí xuất khẩu & phân bổ thủ công có cảnh báo lệch; quy đổi USD theo tỷ giá cố định từng phiên bản (không đổi khi tỷ giá hệ thống đổi); chặn NV sửa tỷ giá; duyệt tỷ giá riêng đúng thẩm quyền (**chỉ theo đồng tiền chính của Opportunity**). |
| **E. Order & Actual Order Profit** | `test_section_46_acceptance.py::test_group_e_orders_and_actual_profit`<br>`test_m2_phase6_orders_and_ports.py` | Liên kết 1–N, N–1 và Order trực tiếp từ Buyer; phân bổ `Actual Order Profit` thủ công chặn xác nhận khi lệch tổng; Trưởng phòng xác nhận; khóa sửa & yêu cầu điều chỉnh sau xác nhận có trước/sau; cập nhật đúng `OrderHistoryReadPort` về M1. |
| **F. Phân quyền** | `test_section_46_acceptance.py::test_group_f_rbac_and_isolation`<br>`test_m2_phase1_core.py` | Cô lập chặt theo phòng & chủ sở hữu (`404` không oracle); đủ 6 vai trò (kể cả `director_assistant` trừ `Director Override`/TK đặc quyền/ủy quyền, chặn `group_manager` tự quản lý Buyer/Opportunity/Order, chặn hoàn toàn `it_admin` khỏi trang & API nghiệp vụ); không vượt quyền khi xuất dữ liệu/tải file đính kèm; đồng bộ đúng `merge`, `offboard/transfer`, `dispute_lost` từ M1. |
| **G. Dashboard & Báo cáo** | `test_section_46_acceptance.py::test_group_g_dashboards_reports_alerts`<br>`test_m2_phase7_analytics_alerts.py` | 4 Dashboard đúng số liệu (không dùng `Win Probability %`); không tính trùng lợi nhuận; phân biệt `Estimated Profit` vs `Actual Order Profit` (lọc `profit_comparison` theo thuộc tính Opportunity chỉ tính phần `allocated_profit_usd` của các Opportunity khớp bộ lọc); đủ 12 bộ lọc + so sánh kỳ trước; xuất Excel/PDF qua Celery có `export_logs` & `audit_logs`; 5 nhóm cảnh báo & ngưỡng cấp phòng trong giới hạn `min–max`. |
