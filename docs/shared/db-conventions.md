# Quy ước cơ sở dữ liệu dùng chung (`docs/shared/db-conventions.md`)

Tài liệu quy định các chuẩn thiết kế PostgreSQL và SQLAlchemy/Alembic áp dụng cho toàn bộ các module trong hệ thống CRM **NuoiHeoMo (Viet Delta)**.

## 1. Kiến trúc dữ liệu Modular Monolith

- Hệ thống sử dụng **một cụm PostgreSQL tập trung**, chia tách rõ sở hữu bảng theo từng module:
  - Thành phần lõi dùng chung (`core` / `shared`): các bảng tổ chức, người dùng, phân quyền, ủy quyền, danh mục chuẩn, cấu hình hệ thống, nhật ký hệ thống (`audit_logs`), tác vụ nền.
  - Mỗi module nghiệp vụ sở hữu bộ bảng riêng đặt tiền tố hoặc nhóm tên nhất quán (ví dụ: `01-buyer` sở hữu tầng dữ liệu chủ toàn công ty `buyer_masters` và các bảng khai thác phân vùng theo phòng `buyers`, `buyer_contacts`, `buyer_activities`, ...).
- **Cấm truy cập chéo bảng trực tiếp:** Module khác không được `SELECT`, `INSERT`, `UPDATE`, `DELETE` hoặc `JOIN` trực tiếp vào bảng thuộc quyền sở hữu của module khác (kể cả khi lập báo cáo). Mọi tương tác liên module phải đi qua `service` công khai của module sở hữu.
- Không bắt buộc tạo 14 cơ sở dữ liệu vật lý riêng cho 14 phòng kinh doanh; áp dụng **kiến trúc dữ liệu 2 tầng**: **tầng dữ liệu chủ doanh nghiệp cấp quản trị** (`buyer_masters`, ẩn hoàn toàn với cấp phòng, tự động đối khớp ngầm ở backend để chống đếm trùng và quan sát đa phòng cho Trưởng nhóm/Giám đốc) kết hợp **phân vùng dữ liệu logic độc lập theo `department_id`** cho toàn bộ hồ sơ khai thác phòng (`buyers`), Contact, hoạt động, Opportunity và đơn hàng, đi kèm kiểm tra phân quyền nghiêm ngặt ở tầng dịch vụ/truy vấn.

## 2. Phân vùng dữ liệu logic theo phòng kinh doanh & Dữ liệu chủ toàn công ty

- **Dữ liệu chủ doanh nghiệp cấp quản trị (`buyer_masters`):** Lưu 1 bản ghi Golden Record cho mỗi pháp nhân doanh nghiệp khách hàng (chặn trùng cứng theo `normalized_domain` và `(normalized_company_name, country_code)`), **không** chứa dữ liệu thương mại riêng phòng và **ẩn hoàn toàn đối với `sales_rep`, `dept_manager` và `it_admin`** (không phơi mã hay danh bạ công khai ra cấp phòng). Giám đốc chỉnh sửa/gộp `buyer_masters` không ghi đè ngược dữ liệu phòng đã lưu trên `buyers`.
- **Mọi bảng dữ liệu nghiệp vụ khai thác gắn với phòng kinh doanh** (ví dụ: `buyers` gắn `buyer_master_id` với ràng buộc `UNIQUE(buyer_master_id, department_id)` trên hồ sơ chưa hợp nhất, `buyer_contacts` riêng phòng, `buyer_activities`, `buyer_import_jobs`, `opportunities`, `export_orders`, ...) bắt buộc có cột `department_id UUID NOT NULL` (hoặc truy vết trực tiếp về `buyers.department_id` đối với bảng con thuần túy, đồng thời cân nhắc lưu kèm `department_id` ở các bảng truy vấn độc lập để đánh chỉ mục nhanh và phòng chống rò rỉ dữ liệu).
- Mọi truy vấn ở tầng Repository/Service **bắt buộc nhận đối tượng ngữ cảnh quyền (`AccessContext`)** và chèn điều kiện lọc phạm vi (`owner_user_id`, `department_id IN (...)`, hoặc toàn công ty) trực tiếp trong câu lệnh SQL. Không lọc quyền ở tầng frontend.
- Hỗ trợ bổ sung PostgreSQL Row-Level Security (RLS) hoặc bắt buộc kiểm tra tự động trong integration test để bảo đảm không tồn tại truy vấn bỏ sót điều kiện phân vùng phòng.

## 3. Kiểu dữ liệu chuẩn

| Loại dữ liệu | Kiểu PostgreSQL | Kiểu Python / SQLAlchemy | Ghi chú |
|---|---|---|---|
| Khóa chính | `UUID` | `uuid.UUID` (sinh `uuid7` ở tầng app hoặc `gen_random_uuid()`) | Không dùng `SERIAL`/`BIGSERIAL` cho khóa chính phơi ra API. |
| Mã nghiệp vụ bất biến | `VARCHAR(32)` | `str` | VD: `VD-BM000001` (Master Buyer), `VD-B000001` (Hồ sơ Buyer phòng), `VD-OP000001`, `VD-OR000001`, sinh từ PostgreSQL `SEQUENCE` riêng; **bất biến tuyệt đối ở mọi cấp quyền (kể cả Giám đốc & IT trên UI/API và DB)**, không bao giờ tái sử dụng. |
| Tiền tệ, lợi nhuận, giá trị | `NUMERIC(18, 4)` | `decimal.Decimal` | **Tuyệt đối không dùng `FLOAT`/`DOUBLE PRECISION`.** Luôn đi kèm cột `currency_code CHAR(3)` (ISO 4217). |
| Tỷ giá, khối lượng, tỷ lệ % | `NUMERIC(18, 6)` | `decimal.Decimal` | Không làm tròn qua số thực nhị phân. |
| Thời điểm | `TIMESTAMPTZ` | `datetime` (timezone-aware UTC) | Mọi thời điểm lưu theo **UTC**. Chuyển múi giờ hiển thị (VD: `Asia/Ho_Chi_Minh`) thực hiện ở frontend hoặc khi xuất báo cáo. |
| Ngày nghiệp vụ (không giờ) | `DATE` | `date` | Dùng cho ngày dự kiến Next Action, ngày xác nhận đơn hàng, khoảng lọc báo cáo. |
| Trạng thái / danh mục chuẩn | `VARCHAR(64)` + `CHECK` hoặc FK tới bảng danh mục | `str` / `Enum` | Ưu tiên `VARCHAR` + ràng buộc thay cho PostgreSQL native `ENUM` để migration Alembic linh hoạt khi bổ sung giá trị. |
| Dữ liệu cấu trúc linh hoạt / snapshot | `JSONB` | `dict` / Pydantic model | Dùng cho `before_data` / `after_data` trong audit log, cấu hình động, metadata cảnh báo. |

## 4. Quy ước đặt tên và cột chuẩn

- **Tên bảng & cột:** `snake_case`, tên bảng số nhiều (`buyers`, `buyer_contacts`), khóa ngoại dạng `<singular>_id` (`department_id`, `created_by_user_id`).
- **Tên ràng buộc & chỉ mục:**
  - Primary key: `pk_<table>`
  - Foreign key: `fk_<table>_<col>_<ref_table>`
  - Unique: `uq_<table>_<cols>`
  - Index: `ix_<table>_<cols>`
  - Check: `ck_<table>_<rule>`
- **Cột theo dõi tạo/cập nhật chuẩn** trên mọi thực thể nghiệp vụ chính:
  - `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`
  - `created_by_user_id UUID NOT NULL`
  - `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`
  - `updated_by_user_id UUID NOT NULL`
- **Khóa ngoại liên module:** Không tạo ràng buộc `FOREIGN KEY` trực tiếp sang bảng của module khác nếu gây phụ thuộc vòng hoặc phá vỡ biên module; thay vào đó lưu `<entity>_id UUID` và kiểm tra tính hợp lệ qua service công khai của module sở hữu. Cho phép FK tới bảng lõi `shared` (`users`, `departments`, `countries`).
- **Quy ước ngôn ngữ dữ liệu & giao diện:**
  - Các mã định danh kỹ thuật trong CSDL và API (`code`, trạng thái enum, khóa `system_settings`, mã `action` nhật ký) **sử dụng tiếng Anh** (`snake_case` hoặc `UPPER_SNAKE_CASE`, VD: `google_search`, `importer`, `frozen_food`, `GROUP_A`, `NORTH_AMERICA`).
  - Các cột tên hiển thị (`name`, `description`) của danh mục trong CSDL sử dụng **tiếng Việt** (`Tìm kiếm trực tuyến`, `Nhà nhập khẩu`, `Thực phẩm đông lạnh`, `Nhóm A`, `Bắc Mỹ`).
  - **Giao diện người dùng (UI)** bắt buộc hiển thị **tiếng Việt** 100%; mọi mã `code`/enum từ API phải được ánh xạ sang tên hiển thị tiếng Việt tương ứng.

## 5. Chính sách không xóa vĩnh viễn & bảo toàn dữ liệu

- **Cấm xóa vĩnh viễn (`DELETE`)** đối với bản ghi Dữ liệu chủ (`buyer_masters`, `buyer_master_code_aliases`, `buyer_master_edit_history`), hồ sơ Buyer phòng, mọi Contact (chính lẫn phụ), Activity (cùng lịch sử chỉnh sửa), Next Action, Opportunity, Opportunity Line Item, Quotation Version, Estimated Profit Version, Export Order, Opportunity-Order Link, Attachment nghiệp vụ, Import Job, Export Log, toàn bộ bảng lịch sử (`*_history`) và Audit Log ở mọi cấp quyền (kể cả Giám đốc và IT Admin trong ứng dụng).
- Khi thực thể không còn hiệu lực:
  - Buyer Master: đánh dấu đã hợp nhất (`is_merged = TRUE`, `merged_into_master_id = <target_master_id>`) và lưu mã cũ vào `buyer_master_code_aliases`, không xóa bản ghi.
  - Buyer (hồ sơ khai thác phòng): chuyển trạng thái nghiệp vụ (`Ngừng khai thác`), gắn phân loại đặc biệt (`Not Qualified`, `Inactive Business`), hoặc đánh dấu đã hợp nhất (`is_merged = TRUE`, `merged_into_buyer_id = <target_id>`).
  - Opportunity / Line Item / Quotation / Order: chuyển trạng thái nghiệp vụ (`lost`, `is_on_hold = TRUE`, `superseded`, `cancelled`) hoặc soft-deactivate (`is_active = FALSE` kèm lý do và lịch sử thay đổi), không xóa bản ghi.
  - Contact: đánh dấu `is_active = FALSE` / `is_primary = FALSE`, không xóa bản ghi.
  - Next Action: chuyển trạng thái `cancelled` (hoặc `completed`), không xóa bản ghi.
  - User / Department / Group: dùng `is_active = FALSE` và `deactivated_at TIMESTAMPTZ`, không xóa để giữ toàn vẹn lịch sử.
- **Yêu cầu sao lưu & phục hồi (Backup/Restore):** Sao lưu PostgreSQL định kỳ tự động hàng ngày kèm kiểm tra checksum SHA-256, bảo đảm mục tiêu vận hành tối thiểu **RPO ≤ 24 giờ** và **RTO ≤ 4 giờ**, diễn tập phục hồi định kỳ.

## 6. Bảng Nhật ký hệ thống (`audit_logs`) bất biến

Mọi thao tác nghiệp vụ quan trọng và thao tác quản trị kỹ thuật ảnh hưởng dữ liệu phải ghi vào `audit_logs` trong **cùng transaction** với thao tác dữ liệu (nếu hành động thay đổi DB):

- Cột bắt buộc:
  - `id UUID PK`
  - `occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()`
  - `actor_user_id UUID NOT NULL` — người trực tiếp thực hiện thao tác
  - `actor_role VARCHAR(64) NOT NULL`
  - `delegation_grant_id UUID NULL` — ghi rõ quyết định ủy quyền nếu thao tác được thực hiện dưới quyền ủy quyền (VD: Trợ lý Giám đốc)
  - `department_id UUID NULL` — phòng liên quan tới dữ liệu bị tác động
  - `module_name VARCHAR(64) NOT NULL` (VD: `01-buyer`, `shared-auth`)
  - `entity_type VARCHAR(64) NOT NULL` (VD: `buyer`, `buyer_contact`, `delegation_grant`, `report_export`)
  - `entity_id UUID NULL`
  - `action VARCHAR(64) NOT NULL` (VD: `buyer.created`, `buyer.reassigned`, `buyer.merged`, `buyer.exported`, `user.locked`)
  - `before_data JSONB NULL`
  - `after_data JSONB NULL`
  - `reason TEXT NULL`
  - `ip_address INET NULL`, `user_agent TEXT NULL`, `request_id VARCHAR(64) NULL`
- **Bất biến:** Ứng dụng chỉ được phép `INSERT` và `SELECT` trên `audit_logs`; cấm `UPDATE` và `DELETE`.

## 7. Quy ước Migration (Alembic)

- Mọi thay đổi schema phải đi qua migration Alembic đặt trong `backend/alembic/versions/`, rà soát thủ công sau khi chạy `alembic revision --autogenerate`.
- Không chỉnh sửa file migration đã áp dụng lên môi trường chung; luôn tạo migration mới cho thay đổi tiếp theo.
- Dữ liệu danh mục khởi tạo (seed) được quản lý bằng script idempotent riêng (`backend/app/shared/seed.py`) để không làm nhiễu schema migration.
