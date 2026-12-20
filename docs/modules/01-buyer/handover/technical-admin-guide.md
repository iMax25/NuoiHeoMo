# Tài liệu Kỹ thuật & Quản trị Hệ thống — Module 1 (`01-buyer`)

- **Phiên bản tài liệu:** 2.0 (01/01/2027)
- **Hệ thống:** NuoiHeoMo — Modular Monolith CRM (Viet Delta)
- **Phạm vi:** Hạ tầng lõi (`core`, `shared`) và Module 1 (`01-buyer` — Quản lý Buyer)
- **Đối tượng đọc:** Bộ phận IT / Quản trị hệ thống (`it_admin`) và kỹ sư bảo trì/mở rộng Module 2–8

---

## 1. Kiến trúc hệ thống & Cấu trúc mã nguồn

Hệ thống tuân thủ kiến trúc **Modular Monolith**:

```text
NuoiHeoMo/
├── docker-compose.yml              # PostgreSQL 16, Redis 7, FastAPI, Celery Worker/Beat, Frontend
├── .env.example                    # Mẫu biến môi trường chuẩn
├── infra/
│   ├── postgres/init.sql           # Bật extension pg_trgm, unaccent, pgcrypto
│   └── scripts/
│       ├── backup_postgres.ps1     # Sao lưu pg_dump (-Fc) + SHA-256 + retention
│       └── restore_postgres.ps1    # Phục hồi pg_restore + kiểm chứng dữ liệu & audit_logs
├── backend/
│   ├── alembic/versions/           # 2 migrations hợp nhất: 20261222_0001 (M1) & 20261222_0002 (M2 + lõi M5)
│   └── app/
│       ├── core/                   # config, database, security, celery_app, middleware, exceptions, schemas
│       ├── shared/                 # models, enums, audit, seed, auth/*, catalogs/*, attachments/*, dashboard/*
│       └── modules/
│           ├── buyer/              # Nghiệp vụ Module 1 (Master Data + Dept Buyer) + BuyerPublicService + Read Ports
│           ├── opportunity/        # Nghiệp vụ Module 2 + OpportunityPublicService
│           └── export_order/       # Lõi Module 5 (Export Orders & Actual Order Profit) + ExportOrderPublicService
└── frontend/
    └── src/
        ├── shared/                 # API client, AuthContext, AppShell, LoginPage, AdminCatalogsPage, CommandPalette
        └── modules/01-buyer/       # Pages & Components của Module 1 (gồm BuyerMasterGovernancePage 2 Tab)
```

### Ranh giới liên module bắt buộc
- Các module khác (`02-opportunity`, `05-export-order`, `08-executive-report`) **tuyệt đối không đọc/ghi/JOIN trực tiếp** các bảng thuộc `01-buyer` (`buyer_masters`, `buyers`, `buyer_contacts`, ...); mọi truy cập đi qua `BuyerPublicService` tại `backend/app/modules/buyer/public_service.py` (`BuyerSummaryDTO` tự động ẩn `buyer_master_id`/`master_buyer_code` thành `None` cho cấp phòng; `get_buyer_master_summary` kiểm tra quyền quan sát, giải chuỗi hợp nhất qua `resolve_canonical_master` và kiểm tra phạm vi nhóm/phòng).
- `01-buyer` đọc dữ liệu Cơ hội và Đơn hàng qua 2 Read Ports (`OpportunityReadPort`, `OrderHistoryReadPort` tại `backend/app/modules/buyer/ports.py`), kết nối trực tiếp tới `OpportunityPublicService` và `ExportOrderPublicService` khi khởi động (`app/main.py` & Celery), kèm `Empty*ReadPort` dự phòng cho kiểm thử cô lập.
- Mọi giá trị tiền tệ, tỷ giá, khối lượng và lợi nhuận sử dụng `Decimal` (Python) + `NUMERIC` (PostgreSQL), serialize ra JSON dạng chuỗi (không dùng `float`). Toàn bộ mốc thời gian lưu theo UTC (`TIMESTAMPTZ`), ngày nghiệp vụ tính theo `Asia/Ho_Chi_Minh (UTC+7)`.

---

## 2. Cấu trúc dữ liệu & Migrations (`backend/alembic/versions/`)

Toàn bộ lược đồ CSDL hiện tại được chuẩn hóa gọn trong **2 tệp migration sạch** (hỗ trợ đầy đủ `alembic upgrade head` và `alembic downgrade base`):

| Thứ tự | Tệp Migration | Phạm vi & Đối tượng chính |
|---|---|---|
| `20261222_0001` | `20261222_0001_module1_core_and_buyer.py` | **Hạ tầng lõi & Module 1 (`01-buyer`) hợp nhất:** Extensions (`pg_trgm`, `unaccent`, `pgcrypto`), hàm `IMMUTABLE fn_normalize_search_text(text)`, sequences `seq_buyer_master_code` & `seq_buyer_code`; toàn bộ bảng dùng chung (`sales_groups`, `departments`, `users` với partial unique index email hoạt động, `delegation_grants`, `market_regions`, `countries`, `product_groups`, `buyer_sources`, `buyer_types`, `system_settings`, `role_export_policies`, `audit_logs`, `export_logs`); Tầng 1 Master (`buyer_master_code_sequences`, `buyer_masters` kèm chỉ mục GIN `ix_buyer_masters_trgm_names`, `buyer_master_code_aliases`, `buyer_master_change_requests`, `buyer_master_edit_history`); Tầng 2 Phòng (`buyer_code_sequences`, `buyers` kèm `buyer_master_id NOT NULL` & `uq_buyers_master_department`, `buyer_code_aliases`, `buyer_product_interests`, `buyer_contacts`, `buyer_primary_contact_history`, `buyer_assignment_history`, `buyer_status_requests`, `buyer_status_history`, `buyer_potential_proposals`, `buyer_potential_history`, `buyer_activities`, `buyer_activity_edit_history`, `buyer_next_actions`, `outlook_sync_states`, `outlook_unmatched_emails`, `buyer_duplicate_flags`, `buyer_disputes`, `buyer_dispute_evidences`, `buyer_import_jobs`, `buyer_import_rows`, `alerts`, `alert_history`); cùng đầy đủ PostgreSQL triggers bảo vệ bất biến `master_buyer_code`/`buyer_code`, cấm `DELETE` cứng và append-only trên toàn bộ bảng lịch sử & nhật ký. |
| `20261222_0002` | `20261222_0002_module2_opportunity_and_export_order_core.py` | **Module 2 (`02-opportunity`) + Lõi `05-export-order`:** Mở rộng `shared` (`products`, `export_cost_categories`, `exchange_rates`, `company_bank_accounts`, `attachments`, `department_alert_thresholds`, `can_export_opportunity_excel`), toàn bộ bảng Opportunity (`opportunities`, `opportunity_line_items`, `opportunity_quotations*`, `opportunity_profit_versions`, `opportunity_order_links*`, `opportunity_alerts*`, ...), lõi `export_orders*` và triggers bảo vệ tương ứng. |

### Quy tắc bảo mật & toàn vẹn tầng hệ thống
- **Cô lập tầng Master & Phân vùng theo phòng:** Thực thi ở tầng SQL/Service (`master_service.py`, `service.py`, `profile360_service.py`, `public_service.py`, `import_export_service.py`):
  - Toàn bộ `/api/v1/buyer-masters/*` trả `403` cho `sales_rep`, `dept_manager`, `it_admin` và `director_assistant` chưa có ủy quyền; các DTO và Excel Export trả về cấp phòng ẩn toàn bộ mã/ID Master.
  - Quản trị sửa/xác minh/hợp nhất Master (`can_govern_master`) yêu cầu `director` hoặc `director_assistant` có `full_director_authority` phạm vi `company` (`ctx.has_director_authority()`).
  - `group_manager` và Trợ lý phạm vi hẹp chỉ quan sát Master có hồ sơ hoạt động trong phạm vi quyền (`404` ngoài phạm vi) và được ẩn danh tác nhân/lý do ngoài phạm vi trên `edit-history`.
- **Chống xóa cứng & Bất biến lịch sử:** Không có endpoint `DELETE` trên `/api/v1/buyers` và `/api/v1/buyer-masters`; tầng PostgreSQL cưỡng chế trigger cấm `DELETE` và trigger `BEFORE UPDATE OR DELETE` trên các bảng lịch sử (`audit_logs`, `export_logs`, `buyer_master_edit_history`, `buyer_activity_edit_history`, `buyer_*_history`, `alert_history`).
- **Phạm vi quyền `it_admin`:** Quản trị tài khoản/nhân sự, cơ cấu Nhóm–Phòng, danh mục dùng chung, tham số kỹ thuật, sao lưu/phục hồi và **chỉ nhật ký kỹ thuật** (`shared-auth`, `shared-catalogs`, `system`). Bị chặn `403` khỏi mọi trang giao diện, API nghiệp vụ, nhật ký dữ liệu kinh doanh và quản trị ủy quyền Trợ lý Giám đốc (`delegation_grants`).

---

## 3. Triển khai & Vận hành với Docker Compose

### 3.1. Chuẩn bị môi trường Production
Sao chép `.env.example` thành `.env` tại gốc dự án và cấu hình đầy đủ thông số sản xuất (lưu ý `backend/app/core/config.py` áp dụng cơ chế Fail-Fast chặn khởi động nếu cấu hình không an toàn ngoài môi trường `development`/`testing`):
- `APP_ENV=production`, `APP_DEBUG=false`, `SEED_DEV_USERS=false`
- `POSTGRES_PASSWORD`: mật khẩu mạnh tối thiểu 24 ký tự
- `REDIS_PASSWORD`: mật khẩu mạnh riêng cho Redis
- `JWT_SECRET_KEY`: chuỗi ngẫu nhiên ≥ 32–64 byte (không dùng giá trị mặc định)
- `ALLOW_LOCAL_AUTH=false` *(chỉ bật tạm khi IT cần đăng nhập cứu hộ hoặc khi công ty chốt dùng đăng nhập nội bộ)*
- `ENTRA_AUTH_MODE=oidc` kèm `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_CLIENT_SECRET`, `ENTRA_REDIRECT_URI`
- `CORS_ORIGINS`: domain HTTPS chính thức của CRM Viet Delta
- `ATTACHMENTS_STORAGE_DIR`: gắn volume lưu trữ bền vững cho tệp đính kèm (tránh lưu trong `/tmp`)

### 3.2. Khởi chạy, Migration và Seed danh mục chuẩn
```powershell
# Khởi động dịch vụ
docker compose up -d --build

# Áp dụng migration (20261222_0001 -> 20261222_0002)
docker compose exec backend alembic upgrade head

# Nạp danh mục mặc định (idempotent: 2 nhóm A/B, 14 phòng A1-A7/B1-B7, bảng Country->Market/Region,
# 4 nhóm sản phẩm, system_settings gồm buyer_master.code_prefix = VD-BM, role_export_policies)
docker compose exec backend python -m app.shared.seed
```

---

## 4. Cấu hình Microsoft Entra ID (SSO) & Lộ trình Outlook

### 4.1. Đăng ký ứng dụng trên Microsoft Entra Admin Center
1. Tạo **App registration** (Single tenant — Viet Delta) với **Redirect URI (Web):** `https://<crm-domain>/auth/entra/callback`.
2. Tạo **Client Secret** và cấp Delegated permissions: `openid`, `profile`, `email`, `offline_access`, `User.Read` (và `Mail.Read` khi kích hoạt đồng bộ Outlook ở giai đoạn sau).
3. Thực hiện **Grant admin consent** và cập nhật `.env` (`ENTRA_AUTH_MODE=oidc`, `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_CLIENT_SECRET`, `ENTRA_REDIRECT_URI`).

> **Luồng xác thực Microsoft Entra ID OIDC v2.0 đã hoàn thiện đầy đủ:**
> - Frontend gọi `POST /api/v1/auth/entra/authorize` để sinh `state` (single-use lưu trong Redis TTL 10 phút), `nonce` và `PKCE S256 (code_verifier / code_challenge)`, chuyển hướng sang `https://login.microsoftonline.com/{ENTRA_TENANT_ID}/oauth2/v2.0/authorize`.
> - Khi Microsoft chuyển hướng về `/auth/entra/callback`, trang `EntraCallbackPage` gửi `{ code, state }` lên `POST /api/v1/auth/entra/callback`; Backend đổi token với `client_secret` + `code_verifier`, xác thực chữ ký `RS256` qua JWKS của Microsoft Entra ID, kiểm tra chặt `aud`, `iss`, `tid`, `nonce`, tên miền email (`ALLOWED_COMPANY_DOMAINS`) và tự liên kết `microsoft_oid` ở lần đăng nhập đầu tiên cho tài khoản đã được IT cấp trước trên CRM (chặn chiếm đoạt nếu `oid` không khớp).
> - Triển khai Production chạy bằng `docker compose -f docker-compose.prod.yml --env-file .env up -d --build` (gồm Nginx phục vụ static Frontend + proxy `/api/` và volume bền vững `attachments_data_prod` gắn tại `ATTACHMENTS_STORAGE_DIR`).

---

## 5. Quy trình quản trị nhân sự & Bàn giao hộp thư

1. **Khóa tài khoản / chuyển phòng (`POST /api/v1/users/{id}/offboard` hoặc `/transfer-department`):** Đánh dấu `is_active = false` (hoặc đổi `department_id`), tăng `token_version` thu hồi phiên tức thời, giữ nguyên 100% dữ liệu/lịch sử và chuyển toàn bộ Buyer tại phòng cũ sang `assignment_status = pending_reassignment` kèm cảnh báo Trưởng phòng cũ.
2. **Cấp tài khoản mới kế thừa email chức danh:** Nhờ partial unique index `uq_users_active_email (email) WHERE is_active IS TRUE`, IT tạo `user_id` mới cho nhân sự mới với cùng email chức danh mà không làm mất định danh lịch sử của `user_id` cũ.
3. **Phân công lại:** Trưởng phòng phân công các Buyer `pending_reassignment` cho nhân viên mới để tiếp nối toàn bộ lịch sử chăm sóc.

---

## 6. Quản trị danh mục động & Sao lưu / Phục hồi

- **Danh mục động (`/admin/catalogs`):** Nhóm/Phòng kinh doanh, Quốc gia → Thị trường, Nhóm sản phẩm, Nguồn/Loại Buyer, ngưỡng cảnh báo, tiền tố mã Master (`buyer_master.code_prefix`, 2–10 ký tự), phân trang (`ui.default_page_size = 20`), tiền tệ (`USD`). Riêng `delegation_grants`, `role_export_policies` và `kpi.profit_targets_usd` thuộc thẩm quyền Giám đốc.
- **Sao lưu định kỳ (mục tiêu RPO ≤ 24 giờ, RTO ≤ 4 giờ):**
  ```powershell
  .\infra\scripts\backup_postgres.ps1 -BackupDir "D:\Backups\NuoiHeoMo" -RetentionDays 30
  ```
- **Phục hồi & Kiểm chứng SHA-256:**
  ```powershell
  .\infra\scripts\restore_postgres.ps1 -BackupFile "D:\Backups\NuoiHeoMo\nuoiheomo_YYYYMMDDTHHMMSSZ.dump"
  ```

---

## 7. Lệnh kiểm tra kỹ thuật nhanh

| Thành phần | Lệnh kiểm tra |
|---|---|
| Backend Lint | `docker compose exec backend ruff check app tests alembic` |
| Backend Tests | `docker compose exec backend pytest -q` |
| Frontend Typecheck | `docker compose exec frontend npm run typecheck` |
| Frontend Production Build | `docker compose exec frontend npm run build` |
