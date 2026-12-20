# Tài liệu Kỹ thuật & Quản trị Hệ thống — Module 1 (`01-buyer`)

- **Hệ thống:** NuoiHeoMo — Modular Monolith CRM (Viet Delta)
- **Phạm vi:** Hạ tầng lõi (`core`, `shared`) và Module 1 (`01-buyer` — Buyer Management)
- **Đối tượng đọc:** Bộ phận IT / Quản trị hệ thống (`it_admin`) và kỹ sư bảo trì/mở rộng Module 2–8

---

## 1. Kiến trúc hệ thống & Cấu trúc mã nguồn

Hệ thống tuân thủ kiến trúc **Modular Monolith**:

```text
NuoiHeoMo/
├── docker-compose.yml              # PostgreSQL 16, Redis 7, FastAPI, Celery Worker/Beat, Vite Frontend
├── .env.example                    # Mẫu biến môi trường chuẩn
├── infra/
│   ├── postgres/init.sql           # Bật extension pg_trgm, unaccent, pgcrypto
│   └── scripts/
│       ├── backup_postgres.ps1     # Sao lưu pg_dump (-Fc) + SHA-256 + retention
│       └── restore_postgres.ps1    # Phục hồi pg_restore + kiểm chứng dữ liệu & audit_logs
├── backend/
│   ├── alembic/versions/           # 7 migrations tuần tự (0001 -> 0007)
│   └── app/
│       ├── core/                   # config, database, security, celery_app, middleware, exceptions, schemas
│       ├── shared/                 # models, enums, audit, seed, auth/*, catalogs/*
│       └── modules/buyer/          # Toàn bộ nghiệp vụ Module 1 + PublicService + Read Ports M2/M5
└── frontend/
    └── src/
        ├── shared/                 # API client, AuthContext, AppShell, LoginPage, AdminCatalogsPage
        └── modules/buyer/          # Pages & Components của Module 1 (Responsive Desktop + Mobile)
```

### Ranh giới liên module bắt buộc
- Module khác (`02-opportunity`, `05-export-order`, `08-executive-report`) **tuyệt đối không đọc/ghi/JOIN trực tiếp** các bảng của `01-buyer`; chỉ gọi qua `BuyerPublicService` tại `backend/app/modules/buyer/public_service.py`.
- `01-buyer` đọc tóm tắt cơ hội và lịch sử đơn hàng qua 2 Read Ports (`OpportunityReadPort`, `OrderHistoryReadPort` tại `backend/app/modules/buyer/ports.py`). Hiện tại đang gắn `EmptyOpportunityReadPort` và `EmptyOrderHistoryReadPort` cho đến khi triển khai Module 2 và Module 5.
- Mọi giá trị tiền tệ/tỷ giá/khối lượng/lợi nhuận sử dụng `Decimal` (Python) + `NUMERIC` (PostgreSQL), serialize ra JSON dạng chuỗi (không dùng `float`). Toàn bộ timestamp lưu theo UTC (`TIMESTAMPTZ`).

---

## 2. Cấu trúc dữ liệu & Migrations (`0001` → `0007`)

| Thứ tự | Migration | Các bảng & đối tượng chính |
|---|---|---|
| `0001` | `phase0_core_shared` | `sales_groups`, `departments`, `countries`, `product_groups`, `users`, `user_sessions`, `delegation_grants`, `system_settings`, `role_export_policies`, `audit_logs`, `export_logs`, partial unique index email hoạt động (`WHERE is_active IS TRUE`) |
| `0002` | `phase1_buyer_core` | Sequence `seq_buyer_code`, `buyers`, `buyer_contacts`, `buyer_contact_history`, `buyer_product_interests`, `buyer_assignment_history`, `buyer_priority_logs`, trigger bảo vệ chống xóa cứng `buyers`, index tìm kiếm `pg_trgm` |
| `0003` | `phase2_status_potential_activities` | `buyer_status_history`, `buyer_potential_history`, `buyer_activities`, `buyer_next_actions` |
| `0004` | `phase3_outlook_sync` | `outlook_mailboxes`, `outlook_excluded_patterns`, `outlook_sync_runs`, `outlook_email_messages` (chống trùng theo `internet_message_id`) |
| `0005` | `phase4_duplicates_and_disputes` | `buyer_duplicate_clusters`, `buyer_duplicate_members`, `buyer_merge_logs`, `buyer_disputes`, `buyer_dispute_evidences` |
| `0006` | `phase5_imports_and_exports` | `buyer_import_jobs`, `buyer_import_rows` |
| `0007` | `phase6_alerts_escalation` | `alerts`, `alert_history` |

### Quy tắc bảo mật dữ liệu tầng hệ thống (Mục XXII–XXIII)
- **Phân vùng dữ liệu theo phòng:** Được thực thi trực tiếp trong truy vấn SQL ở tầng Service/API (`department_id` & `assigned_to_user_id`), không bao giờ chỉ ẩn trên UI.
- **Chống xóa cứng Buyer:** Không có API `DELETE /api/v1/buyers/{id}`; tầng PostgreSQL có trigger chặn `DELETE` trên bảng `buyers`.
- **Phạm vi quyền `it_admin`:** Toàn quyền tương đương Giám đốc trong toàn bộ khu vực **Quản trị & Nhật ký** (tài khoản & nhân sự, Nhóm/Phòng, danh mục động, tham số hệ thống, chính sách xuất dữ liệu, ngưỡng cảnh báo cấp phòng, ủy quyền Trợ lý Giám đốc và toàn bộ nhật ký hệ thống `audit_logs`), nhưng vẫn ẩn hoàn toàn các menu nghiệp vụ và bị chặn (`403`) ở mọi thao tác xem/sở hữu/phân công/duyệt nghiệp vụ/giải quyết tranh chấp kinh doanh.

---

## 3. Triển khai & Vận hành với Docker Compose

### 3.1. Chuẩn bị môi trường
1. Cài đặt Docker Engine / Docker Compose (hoặc Docker Desktop trên Windows Server/Workstation).
2. Sao chép `.env.example` thành `.env` tại gốc dự án và cập nhật các giá trị bí mật production:
   - `APP_ENV=production`, `APP_DEBUG=false`
   - `POSTGRES_PASSWORD`: mật khẩu mạnh tối thiểu 24 ký tự
   - `JWT_SECRET_KEY`: chuỗi ngẫu nhiên 64 byte
   - `ALLOW_LOCAL_AUTH=false` (chỉ bật `true` tạm thời khi IT cần đăng nhập cứu hộ khẩn cấp)
   - `SEED_DEV_USERS=false` (tuyệt đối tắt ở production)
   - `CORS_ORIGINS`: domain HTTPS chính thức của CRM Viet Delta

### 3.2. Khởi chạy hệ thống
```powershell
# Tại thư mục gốc c:\Projects\NuoiHeoMo
docker compose up -d --build

# Kiểm tra trạng thái container & log
docker compose ps
docker compose logs -f backend celery_worker celery_beat
```

### 3.3. Chạy migration và khởi tạo danh mục chuẩn (idempotent)
```powershell
# Áp dụng toàn bộ migration 0001 -> 0007
docker compose exec backend alembic upgrade head

# Nạp danh mục mặc định (2 nhóm A/B, 14 phòng A1-A7/B1-B7, bảng Country->Market/Region,
# 4 nhóm sản phẩm, system_settings, role_export_policies)
docker compose exec backend python -m app.shared.seed
```

---

## 4. Cấu hình Microsoft Entra ID (SSO) & Microsoft Graph API (Outlook)

### 4.1. Đăng ký ứng dụng trên Microsoft Entra Admin Center (Azure Portal)
1. Vào **Microsoft Entra ID** → **App registrations** → **New registration**:
   - **Name:** `VietDelta-CRM-NuoiHeoMo`
   - **Supported account types:** *Accounts in this organizational directory only (Single tenant — Viet Delta)*
   - **Redirect URI (Web):** `https://<crm-domain>/auth/entra/callback`
2. Tạo **Client Secret** tại mục **Certificates & secrets** và lưu lại giá trị.
3. Cấp **API permissions** (Delegated permissions — Microsoft Graph):
   - `openid`, `profile`, `email`, `offline_access`
   - `User.Read`
   - `Mail.Read` *(chỉ đọc email công ty phục vụ đồng bộ Outlook vào CRM, không cần quyền xóa hay gửi thay mặt)*
4. Thực hiện **Grant admin consent for Viet Delta**.

### 4.2. Cập nhật biến môi trường `.env`
```env
ENTRA_AUTH_MODE=oidc
ENTRA_TENANT_ID=<Tenant-ID-cua-Viet-Delta>
ENTRA_CLIENT_ID=<Application-Client-ID>
ENTRA_CLIENT_SECRET=<Client-Secret>
ENTRA_REDIRECT_URI=https://<crm-domain>/auth/entra/callback
```
Sau khi cập nhật `.env`, khởi động lại `backend`, `celery_worker`, `celery_beat`:
```powershell
docker compose up -d backend celery_worker celery_beat
```

---

## 5. Quy trình quản trị nhân sự & Bàn giao hộp thư công ty (Quyết định A1)

Khi nhân viên kinh doanh nghỉ việc hoặc chuyển phòng (ví dụ bàn giao hộp thư dùng chung theo vị trí `sales1@vietdelta.com.vn`):

1. **Bước 1 — IT khóa tài khoản / chuyển phòng theo thông báo chính thức:**
   - Gọi màn hình Quản trị hoặc API `POST /api/v1/users/{old_user_id}/deactivate` (nghỉ việc) hoặc `POST /api/v1/users/{old_user_id}/transfer-department` (chuyển phòng).
   - Hệ thống tự động:
     - Đánh dấu `is_active = false`, thu hồi ngay lập tức toàn bộ `user_sessions` (refresh/access token).
     - Giữ nguyên 100% dữ liệu Buyer, Contact, Activity, Outlook email, Audit Logs của nhân viên cũ.
     - Chuyển tất cả Buyer đang phụ trách của nhân viên cũ sang trạng thái `assignment_status = pending_reassignment` **tại đúng phòng cũ** (tuyệt đối không chuyển sang phòng mới).
     - Gửi cảnh báo thông báo Trưởng phòng phân công lại.
2. **Bước 2 — Cấp tài khoản mới kế thừa cùng địa chỉ email vị trí:**
   - Do bảng `users` dùng **partial unique index** trên `email WHERE is_active IS TRUE`, IT tạo mới một `user_id` (UUID mới) cho nhân viên mới với cùng email `sales1@vietdelta.com.vn` mà không làm mất định danh lịch sử của `old_user_id`.
3. **Bước 3 — Trưởng phòng phân công lại Buyer:**
   - Trưởng phòng phân công các Buyer `pending_reassignment` cho nhân viên mới.
   - Nhân viên mới lập tức đọc được toàn bộ lịch sử chăm sóc và email Outlook cũ gắn trên Buyer. Khi hộp thư `sales1@vietdelta.com.vn` đồng bộ lại qua Microsoft Graph API, cơ chế chống trùng theo `internet_message_id` ngăn tuyệt đối việc tạo bản sao email cũ.

---

## 6. Quản trị danh mục động & Chính sách hệ thống

Toàn bộ danh mục được quản lý trực tiếp trong PostgreSQL (không hardcode), cập nhật qua màn hình **Quản trị hệ thống** (`/admin/catalogs`) bởi `it_admin` hoặc `director`:

- **Nhóm & Phòng kinh doanh:** Thêm/sửa/ngừng kích hoạt Nhóm hoặc Phòng ngoài 14 phòng mặc định (`A1–A7`, `B1–B7`).
- **Bảng Quốc gia → Thị trường/Khu vực (`countries`):** Ánh xạ tự động `Market/Region` khi tạo/nhập Buyer.
- **Nhóm sản phẩm (`product_groups`):** Mặc định 4 nhóm (`Frozen Food`, `Coconut Products`, `Sea Moss`, `Canned Food`), mở rộng không cần sửa mã nguồn.
- **Cấu hình ngưỡng (`system_settings`):** Ngưỡng ngày cảnh báo chưa chăm sóc, quá hạn Next Action, ngưỡng nguy cơ mất giao dịch, ngưỡng chuyển cấp Escalation, tiền tệ mặc định (`USD`).
- **Chính sách xuất Excel (`role_export_policies`):** Bật/tắt quyền xuất Excel theo từng vai trò (mặc định mở cho `dept_manager`, `group_manager`, `director`; tắt cho `sales_rep`).

---

## 7. Sao lưu (Backup) & Phục hồi (Restore) PostgreSQL

### 7.1. Sao lưu định kỳ
Chạy kịch bản `infra/scripts/backup_postgres.ps1` (khuyến nghị lập lịch Task Scheduler hàng ngày lúc `02:00` giờ VN và đồng bộ bản sao ra ổ lưu trữ ngoài/cloud):
```powershell
.\infra\scripts\backup_postgres.ps1 -BackupDir "D:\Backups\NuoiHeoMo" -RetentionDays 30
```
- Xuất tệp định dạng nhị phân nén `pg_dump -Fc` kèm tệp `.sha256` kiểm tra toàn vẹn.
- Tự động dọn bản sao lưu cũ hơn `RetentionDays`.

### 7.2. Phục hồi & Kiểm chứng bảo toàn dữ liệu
```powershell
.\infra\scripts\restore_postgres.ps1 -BackupFile "D:\Backups\NuoiHeoMo\nuoiheomo_20261215T020000Z.dump"
```
- Xác thực checksum SHA-256 trước khi chạy `pg_restore --clean --if-exists`.
- Tự động chạy truy vấn đối chiếu số lượng bản ghi trên `buyers`, `buyer_contacts`, `buyer_activities`, `buyer_next_actions`, `audit_logs`.

---

## 8. Lệnh kiểm tra kỹ thuật nhanh (Dev / CI)

| Thành phần | Thư mục | Lệnh kiểm tra |
|---|---|---|
| Backend Lint | `backend/` | `.\.venv\Scripts\ruff.exe check app tests` |
| Backend Tests | `backend/` | `.\.venv\Scripts\pytest.exe -v` |
| Frontend Typecheck | `frontend/` | `npm.cmd run typecheck` |
| Frontend Production Build | `frontend/` | `npm.cmd run build` |
