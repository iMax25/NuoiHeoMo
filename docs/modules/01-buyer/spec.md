# Đặc tả kỹ thuật Module 1 — Quản lý Buyer (`01-buyer`)

- **Mã module:** `01-buyer`
- **Thư mục backend:** `backend/app/modules/buyer/` (hoặc `backend/app/modules/m01_buyer/` — thống nhất đặt tên package Python hợp lệ `backend/app/modules/buyer/` gắn nhãn module `01-buyer`)
- **Thư mục frontend:** `frontend/src/modules/01-buyer/`
- **Tài liệu gốc:** [MODULE 1 QUẢN LÝ BUYER (BUYER MANAGEMENT).docx](<raw/MODULE 1 QUẢN LÝ BUYER (BUYER MANAGEMENT).docx>) — Phiên bản **1.1** (ngày **10/12/2026**)
- **Tài liệu dùng chung liên quan:**
  - [db-conventions.md](../../shared/db-conventions.md)
  - [api-conventions.md](../../shared/api-conventions.md)
  - [auth-rbac.md](../../shared/auth-rbac.md)
  - [catalogs.md](../../shared/catalogs.md)

---

## 1. Mục tiêu, nguyên tắc cốt lõi và phạm vi

### 1.1. Nguyên tắc quản trị tối thượng
> **Một hệ thống CRM thống nhất — Dữ liệu Buyer phân vùng logic theo phòng — Quản lý độc lập — Giám sát theo cấp quản trị — Không tự động can thiệp quyền khai thác khách hàng giữa các phòng.**

- Mỗi phòng kinh doanh (quản trị động trong DB, khởi tạo 14 phòng thuộc Nhóm A và Nhóm B) có **vùng dữ liệu Buyer độc lập**.
- **Không bắt buộc Buyer duy nhất toàn công ty:** Nhiều phòng được phép cùng tạo và quản lý hồ sơ riêng cho cùng một Buyer với `buyer_code` riêng.
- **Cấm tự động:** Hệ thống không bao giờ tự động chặn tạo mới liên phòng, tự động gộp hồ sơ giữa các phòng, tự động chuyển Buyer sang phòng khác hoặc tự động tước quyền khai thác khi phát hiện trùng lặp.
- **Phân quyền ở tầng dữ liệu/API:** Nhân viên và Trưởng phòng tuyệt đối không nhìn thấy dữ liệu chi tiết (hoặc sự tồn tại hồ sơ trùng) của phòng khác; phát hiện trùng liên phòng chỉ hiển thị cho Trưởng nhóm (trong nhóm) và Giám đốc (toàn công ty).

### 1.2. Phạm vi triển khai (In-scope)
1. Quản lý hồ sơ Buyer (thông tin công ty 3 trường tên, quốc gia/thị trường tự động, nguồn, loại Buyer, nhóm sản phẩm quan tâm, `buyer_code` tự sinh bất biến).
2. Quản lý nhiều Contact và lịch sử thay đổi `Primary Contact`.
3. Quản lý phân công, điều chuyển trong phòng, Buyer chưa phân công, thu hồi quyền ưu tiên khai thác và xử lý biến động nhân sự (nghỉ việc/chuyển phòng).
4. Quản lý 6 trạng thái chuẩn (kèm phê duyệt 2 trạng thái cuối), 2 phân loại đặc biệt (`Not Qualified`, `Inactive Business`) có khôi phục, và phân loại tiềm năng `A/B/C` có phê duyệt.
5. Quản lý lịch sử tương tác (`Buyer-level` vs `Opportunity-level`, `Ordinary` vs `Substantive`), `Next Action` và nhắc việc/quá hạn.
6. Tích hợp email Microsoft 365 Outlook qua **Microsoft Graph API** (đồng bộ nền qua Celery, chống ghi trùng, hàng đợi xác nhận email chưa rõ, hỗ trợ bàn giao hộp thư theo chức danh) + ghi nhận thủ công tương tác WhatsApp cá nhân.
7. Tìm kiếm gần đúng/một phần tên theo phân quyền; phát hiện và hợp nhất Buyer trùng trong cùng phòng; giám sát Buyer trùng liên phòng và quy trình ghi nhận giải quyết tranh chấp dựa trên bằng chứng.
8. Hồ sơ Buyer 360° (6 phần), tính vòng đời tự động và theo dõi nguy cơ mất giao dịch (tích hợp sẵn contract trống cho Module 2 & Module 5).
9. Dashboard theo 4 vai trò (Nhân viên, Trưởng phòng, Trưởng nhóm, Giám đốc).
10. 6 nhóm báo cáo có lọc kỳ & so sánh kỳ trước; xuất báo cáo Excel/PDF và xuất Buyer Data Excel theo chính sách phân quyền có ghi nhật ký.
11. Nhập dữ liệu Buyer từ Excel theo từng phòng (chuẩn hóa, quét trùng trong phòng, xem trước, không tự ghi đè, Trưởng phòng xác nhận trước khi nhập chính thức).
12. Hệ thống cảnh báo và chuyển cấp (Escalation 4 cấp, 5 trạng thái) + Nhật ký kiểm soát dữ liệu (Audit Log bất biến, cấm xóa vĩnh viễn).

### 1.3. Ngoài phạm vi Module 1 (Out-of-scope)
- Quy trình chi tiết Opportunity & báo giá (`02-opportunity`).
- Quản lý nhà cung cấp & hợp đồng mua hàng (`03-supplier`, `04-purchase-contract`).
- Quy trình chi tiết đơn hàng xuất khẩu, sản xuất, giao hàng, chứng từ, thanh toán, chi phí/lợi nhuận chi tiết (`05-export-order`, `06-order-fulfillment`, `07-profit-cost`).
- Tích hợp tự động WhatsApp cá nhân.

### 1.4. Các quyết định nghiệp vụ & kỹ thuật đã xác nhận (Bước 2)
- **A1 (Auth & Outlook):** Dùng Microsoft Entra ID (SSO tài khoản M365) làm chính + Local JWT dự phòng cho IT/dev-staging; tách `user_id` (UUID) độc lập khỏi địa chỉ email để khi tái cấp email chức danh (`sales1@vietdelta.com.vn`), nhân viên mới vẫn xem đủ lịch sử Buyer trên CRM sau khi được phân công lại trong khi audit log phân tách rạch ròi tác giả cũ/mới; chuẩn bị sẵn connector Microsoft Graph API (có chế độ mock/sandbox).
- **A2 (Module 2 & Module 5):** Chỉ xây dựng contract liên module (`OpportunityReadPort`, `OrderHistoryReadPort`) và giao diện trạng thái trống trên Hồ sơ 360° / Dashboard; không tạo màn hình nhập tay đơn hàng/KPI trong Module 1; kết nối thực qua service công khai khi triển khai Module 2 và Module 5.
- **A3 (Tranh chấp liên phòng):** Sau khi có quyết định giải quyết tranh chấp, hệ thống lưu biên bản tranh chấp (lý do + bằng chứng), tự động chuyển hồ sơ của phòng không thắng sang trạng thái `Ngừng khai thác` (`stopped`) và giữ nguyên toàn bộ lịch sử độc lập của cả hai phòng.
- **A4 (Xuất Excel & Trợ lý Giám đốc):** Quyền xuất danh sách Buyer ra Excel cấu hình động theo vai trò (mặc định bật từ Trưởng phòng trở lên); Giám đốc có thể cấp quyền ủy quyền linh hoạt cho Trợ lý Giám đốc từ chỉ xem (`read_only`), xem + xuất (`read_and_export`), đến **toàn quyền tương đương Giám đốc** (`full_director_authority`) trong phạm vi và thời hạn xác định.
- **A5 (Danh mục động):** Nhóm, Phòng, bảng quy đổi `Country` → `Market/Region`, nhóm sản phẩm, ngưỡng cảnh báo và đồng tiền báo cáo (mặc định `USD`) quản trị động hoàn toàn trong DB; seed mẫu 14 phòng (`A1–A7`, `B1–B7`).

---

## 2. Mô hình dữ liệu (`01-buyer`)

Tuân thủ [db-conventions.md](../../shared/db-conventions.md). Toàn bộ bảng dưới đây thuộc quyền sở hữu của module `01-buyer`.

### 2.1. Bảng lõi Buyer & Contact

#### `buyers`
- `id UUID PK`
- `buyer_code VARCHAR(32) UNIQUE NOT NULL` — sinh từ PostgreSQL sequence `seq_buyer_code` dạng `VD-B000001` (bất biến, cấm cập nhật, cấm tái sử dụng)
- `department_id UUID NOT NULL FK -> departments.id` — **khóa phân vùng logic bắt buộc**
- `legal_name VARCHAR(255) NULL`
- `trading_name VARCHAR(255) NULL`
- `abbreviated_name VARCHAR(120) NULL`
- `display_name VARCHAR(255) NOT NULL` — tự động suy ra theo ưu tiên `trading_name` → `legal_name` → `abbreviated_name` (phục vụ hiển thị & sắp xếp)
- **Ràng buộc:** `CHECK (COALESCE(NULLIF(TRIM(legal_name), ''), NULLIF(TRIM(trading_name), ''), NULLIF(TRIM(abbreviated_name), '')) IS NOT NULL)` (tối thiểu 1 trong 3 trường tên)
- `country_code CHAR(2) NOT NULL FK -> countries.code`
- `market_region_id UUID NOT NULL FK -> market_regions.id` — tự động ánh xạ từ `countries` khi tạo/đổi `country_code`
- `city_state_province VARCHAR(150) NULL`
- `detailed_address TEXT NULL`
- `website VARCHAR(255) NULL`
- `normalized_domain VARCHAR(255) NULL` — tự rút trích từ `website` phục vụ quét trùng
- `buyer_source VARCHAR(64) NOT NULL` (theo `catalogs.md`)
- `buyer_source_other_detail VARCHAR(255) NULL` — bắt buộc khi `buyer_source = 'other'`
- `buyer_type VARCHAR(64) NULL`
- `buyer_type_other_detail VARCHAR(255) NULL` — bắt buộc khi `buyer_type = 'other'`
- `status VARCHAR(64) NOT NULL DEFAULT 'newly_recorded'`
- `special_classification VARCHAR(64) NULL` (`not_qualified` | `inactive_business` | `NULL`)
- `potential_level VARCHAR(8) NULL` (`A` | `B` | `C` | `NULL`)
- `assignment_status VARCHAR(32) NOT NULL` (`assigned` | `unassigned` | `pending_reassignment`)
- `owner_user_id UUID NULL FK -> users.id` — `NOT NULL` khi `assignment_status = 'assigned'`, `NULL` khi `unassigned` hoặc `pending_reassignment`
- `is_merged BOOLEAN NOT NULL DEFAULT FALSE`
- `merged_into_buyer_id UUID NULL FK -> buyers.id`
- `merged_at TIMESTAMPTZ NULL`, `merged_by_user_id UUID NULL`
- Cột tổng hợp tối ưu truy vấn (cập nhật đồng bộ trong transaction của module `01-buyer`):
  - `last_interaction_at TIMESTAMPTZ NULL`
  - `last_substantive_interaction_at TIMESTAMPTZ NULL`
  - `next_action_due_date DATE NULL`
- Cột audit chuẩn: `created_at`, `created_by_user_id`, `updated_at`, `updated_by_user_id`.
- **Chỉ mục chính:**
  - `ix_buyers_dept_status (department_id, status) WHERE is_merged = FALSE`
  - `ix_buyers_dept_owner (department_id, owner_user_id) WHERE is_merged = FALSE`
  - `ix_buyers_dept_country (department_id, country_code)`
  - `ix_buyers_trgm_names` (`GIN` với `pg_trgm` trên `lower(coalesce(legal_name,'') || ' ' || coalesce(trading_name,'') || ' ' || coalesce(abbreviated_name,''))`)
  - `ix_buyers_normalized_domain (normalized_domain) WHERE normalized_domain IS NOT NULL`

#### `buyer_code_aliases`
Bảo toàn lịch sử mã Buyer cũ sau khi hợp nhất trong phòng để tra cứu và báo cáo lịch sử không bị đứt gãy:
- `id UUID PK`, `buyer_id UUID NOT NULL FK -> buyers.id` (hồ sơ chính), `legacy_buyer_code VARCHAR(32) UNIQUE NOT NULL`, `source_buyer_id UUID NOT NULL FK -> buyers.id`, `merged_at TIMESTAMPTZ NOT NULL`, `merged_by_user_id UUID NOT NULL`.

#### `buyer_product_interests`
- `buyer_id UUID NOT NULL FK -> buyers.id`, `product_group_id UUID NOT NULL FK -> product_groups.id`, `created_at TIMESTAMPTZ NOT NULL`, `created_by_user_id UUID NOT NULL`
- `PRIMARY KEY (buyer_id, product_group_id)`.

#### `buyer_contacts`
- `id UUID PK`
- `buyer_id UUID NOT NULL FK -> buyers.id`
- `department_id UUID NOT NULL FK -> departments.id` (đồng bộ với `buyers.department_id`)
- `contact_name VARCHAR(200) NOT NULL`
- `job_title VARCHAR(150) NULL`
- `email VARCHAR(255) NULL` (lưu `email_normalized VARCHAR(255)` viết thường để khớp Outlook nhanh)
- `phone VARCHAR(64) NULL`
- `whatsapp VARCHAR(64) NULL`
- `is_primary BOOLEAN NOT NULL DEFAULT FALSE`
- `is_active BOOLEAN NOT NULL DEFAULT TRUE` (cấm xóa cứng)
- `created_at`, `created_by_user_id`, `updated_at`, `updated_by_user_id`
- **Ràng buộc:** Partial unique index `uq_buyer_contacts_one_primary (buyer_id) WHERE is_primary = TRUE AND is_active = TRUE` bảo đảm mỗi Buyer chỉ có tối đa 1 `Primary Contact` tại một thời điểm.

#### `buyer_primary_contact_history`
- `id UUID PK`, `buyer_id UUID NOT NULL`, `previous_contact_id UUID NULL`, `new_contact_id UUID NOT NULL`, `changed_by_user_id UUID NOT NULL`, `changed_at TIMESTAMPTZ NOT NULL`, `reason TEXT NULL`.

### 2.2. Lịch sử phân công, trạng thái và phân loại tiềm năng

#### `buyer_assignment_history`
- `id UUID PK`, `buyer_id UUID NOT NULL`, `department_id UUID NOT NULL`, `previous_owner_user_id UUID NULL`, `new_owner_user_id UUID NULL`, `previous_assignment_status VARCHAR(32) NULL`, `new_assignment_status VARCHAR(32) NOT NULL`, `event_type VARCHAR(48) NOT NULL` (`initial_create` | `assign` | `reassign` | `revoke_priority` | `employee_offboarded` | `employee_transferred`), `reason TEXT NULL`, `acted_by_user_id UUID NOT NULL`, `acted_at TIMESTAMPTZ NOT NULL`.

#### `buyer_status_requests` (Luồng duyệt cho `paused`, `stopped`, `not_qualified`, `inactive_business` và khôi phục)
- `id UUID PK`, `buyer_id UUID NOT NULL`, `department_id UUID NOT NULL`
- `request_kind VARCHAR(32) NOT NULL` (`status_change` | `special_classification` | `restore_special_classification`)
- `target_status VARCHAR(64) NULL`, `target_special_classification VARCHAR(64) NULL`
- `proposal_reason TEXT NOT NULL`
- `proposed_by_user_id UUID NOT NULL`, `proposed_at TIMESTAMPTZ NOT NULL`
- `decision_status VARCHAR(32) NOT NULL DEFAULT 'pending'` (`pending` | `approved` | `rejected` | `cancelled`)
- `decided_by_user_id UUID NULL`, `decided_at TIMESTAMPTZ NULL`, `decision_note TEXT NULL`.

#### `buyer_status_history`
- `id UUID PK`, `buyer_id UUID NOT NULL`, `department_id UUID NOT NULL`, `field_changed VARCHAR(32) NOT NULL` (`status` | `special_classification`), `from_value VARCHAR(64) NULL`, `to_value VARCHAR(64) NULL`, `reason TEXT NOT NULL`, `request_id UUID NULL`, `acted_by_user_id UUID NOT NULL`, `acted_at TIMESTAMPTZ NOT NULL`.

#### `buyer_potential_proposals` & `buyer_potential_history`
- `buyer_potential_proposals`: `id UUID PK`, `buyer_id UUID NOT NULL`, `department_id UUID NOT NULL`, `proposed_level VARCHAR(8) NOT NULL`, `criteria_product_fit TEXT NULL`, `criteria_buying_scale TEXT NULL`, `criteria_decision_maker_access TEXT NULL`, `criteria_real_demand_evidence TEXT NULL`, `proposal_reason TEXT NOT NULL`, `proposed_by_user_id UUID NOT NULL`, `proposed_at TIMESTAMPTZ NOT NULL`, `decision_status VARCHAR(32) NOT NULL DEFAULT 'pending'` (`pending` | `approved` | `adjusted` | `rejected`), `approved_level VARCHAR(8) NULL`, `decided_by_user_id UUID NULL`, `decided_at TIMESTAMPTZ NULL`, `decision_reason TEXT NULL`.
- `buyer_potential_history`: `id UUID PK`, `buyer_id UUID NOT NULL`, `from_level VARCHAR(8) NULL`, `to_level VARCHAR(8) NOT NULL`, `proposed_by_user_id UUID NULL`, `approved_by_user_id UUID NOT NULL`, `reason TEXT NOT NULL`, `acted_at TIMESTAMPTZ NOT NULL`.

### 2.3. Tương tác, Next Action và Tích hợp Microsoft 365 Outlook

#### `buyer_activities`
- `id UUID PK`
- `buyer_id UUID NOT NULL FK -> buyers.id`
- `department_id UUID NOT NULL FK -> departments.id`
- `contact_id UUID NULL FK -> buyer_contacts.id`
- `activity_scope VARCHAR(32) NOT NULL DEFAULT 'buyer_level'` (`buyer_level` | `opportunity_level`)
- `opportunity_id UUID NULL` (tham chiếu logic tới Module 2 — bắt buộc có khi `activity_scope = 'opportunity_level'`; một hoạt động chỉ lưu **một bản ghi duy nhất**)
- `interaction_type VARCHAR(32) NOT NULL` (`email` | `whatsapp` | `phone_call` | `meeting` | `other`)
- `interaction_quality VARCHAR(32) NOT NULL DEFAULT 'ordinary'` (`ordinary` | `substantive`)
- `quality_proposed_by_user_id UUID NOT NULL`
- `quality_adjusted_by_user_id UUID NULL`, `quality_adjusted_at TIMESTAMPTZ NULL`, `quality_adjustment_reason TEXT NULL`
- `occurred_at TIMESTAMPTZ NOT NULL`
- `summary TEXT NOT NULL` (nội dung hoặc kết quả ngắn gọn; không bắt buộc nhập toàn bộ hội thoại)
- `source VARCHAR(32) NOT NULL DEFAULT 'manual'` (`manual` | `outlook_sync`)
- Trường riêng cho email Outlook đã liên kết:
  - `internet_message_id VARCHAR(512) NULL` — chống ghi trùng email trong cùng phòng (`uq_buyer_activities_dept_msgid (department_id, internet_message_id) WHERE internet_message_id IS NOT NULL`)
  - `outlook_graph_message_id VARCHAR(512) NULL`
  - `email_direction VARCHAR(16) NULL` (`inbound` | `outbound`)
  - `email_sender VARCHAR(255) NULL`, `email_recipients JSONB NULL`, `email_subject VARCHAR(500) NULL`, `email_body_preview TEXT NULL`
- `created_by_user_id UUID NOT NULL` (lưu đúng `user_id` của nhân viên thực hiện tại thời điểm phát sinh), `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`.

#### `buyer_next_actions`
- `id UUID PK`, `buyer_id UUID NOT NULL`, `department_id UUID NOT NULL`, `assigned_user_id UUID NOT NULL`
- `source_activity_id UUID NULL FK -> buyer_activities.id`
- `action_description TEXT NOT NULL`
- `due_date DATE NOT NULL`
- `status VARCHAR(32) NOT NULL DEFAULT 'pending'` (`pending` | `completed` | `rescheduled` | `cancelled`)
- `completed_at TIMESTAMPTZ NULL`, `completion_result TEXT NULL`
- `reschedule_count INT NOT NULL DEFAULT 0`, `last_reschedule_reason TEXT NULL`, `previous_due_date DATE NULL`
- `created_by_user_id UUID NOT NULL`, `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`.

#### `outlook_sync_states` & `outlook_unmatched_emails`
- `outlook_sync_states`: `user_id UUID PK`, `mailbox_email VARCHAR(255) NOT NULL`, `delta_link_inbox TEXT NULL`, `delta_link_sent TEXT NULL`, `last_synced_at TIMESTAMPTZ NULL`, `sync_status VARCHAR(32) NOT NULL`, `last_error TEXT NULL`, `mailbox_assigned_at TIMESTAMPTZ NOT NULL`.
- `outlook_unmatched_emails`: lưu tạm email công việc chưa nhận diện chắc chắn Buyer/Contact để nhân viên xác nhận gắn Buyer/Opportunity hoặc đánh dấu *Không liên quan / Cá nhân* (nếu đánh dấu cá nhân thì xóa nội dung khỏi hàng đợi và chỉ giữ `internet_message_id` để không đồng bộ lại).

### 2.4. Trùng lặp, Hợp nhất và Tranh chấp liên phòng

#### `buyer_duplicate_flags`
- `id UUID PK`
- `scope VARCHAR(32) NOT NULL` (`intra_department` | `cross_department_same_group` | `cross_group`)
- `match_level VARCHAR(32) NOT NULL` (`definite` | `possible`)
- `buyer_a_id UUID NOT NULL`, `buyer_b_id UUID NOT NULL` (ràng buộc `buyer_a_id < buyer_b_id` để chống cặp trùng đảo ngược)
- `department_a_id UUID NOT NULL`, `department_b_id UUID NOT NULL`
- `match_signals JSONB NOT NULL` (VD: `{"name_similarity": 0.91, "same_country": true, "same_domain": true, "same_contact_email": false}`)
- `status VARCHAR(32) NOT NULL DEFAULT 'open'` (`open` | `confirmed_not_duplicate` | `merged` | `monitoring` | `disputed`)
- `reviewed_by_user_id UUID NULL`, `reviewed_at TIMESTAMPTZ NULL`, `review_note TEXT NULL`.

#### `buyer_disputes` & `buyer_dispute_evidences`
- `buyer_disputes`:
  - `id UUID PK`, `dispute_code VARCHAR(32) UNIQUE NOT NULL`
  - `scope VARCHAR(32) NOT NULL` (`same_group` | `cross_group`)
  - `group_id UUID NULL` (nếu tranh chấp trong cùng 1 nhóm)
  - `supervisor_role VARCHAR(32) NOT NULL` (`group_manager` | `director`)
  - `buyer_ids JSONB NOT NULL` (danh sách ≥ 2 `buyer_id` tranh chấp từ các phòng khác nhau)
  - `department_ids JSONB NOT NULL`
  - `status VARCHAR(32) NOT NULL DEFAULT 'open'` (`open` | `under_review` | `resolved` | `closed`)
  - `winning_buyer_id UUID NULL`, `winning_department_id UUID NULL`
  - `resolution_reason TEXT NULL` (bắt buộc khi `resolved`)
  - `resolved_by_user_id UUID NULL`, `resolved_at TIMESTAMPTZ NULL`
  - `created_by_user_id UUID NOT NULL`, `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`.
- `buyer_dispute_evidences`:
  - `id UUID PK`, `dispute_id UUID NOT NULL FK -> buyer_disputes.id`, `buyer_id UUID NOT NULL`, `department_id UUID NOT NULL`, `evidence_type VARCHAR(48) NOT NULL` (`email_reply` | `whatsapp_log` | `rfq` | `negotiation` | `quotation` | `order_confirmation` | `other`), `activity_id UUID NULL`, `description TEXT NOT NULL`, `attachment_url TEXT NULL`, `submitted_by_user_id UUID NOT NULL`, `submitted_at TIMESTAMPTZ NOT NULL`.

### 2.5. Nhập Excel, Xuất dữ liệu và Cảnh báo Escalation

#### `buyer_import_jobs` & `buyer_import_rows`
- `buyer_import_jobs`: `id UUID PK`, `department_id UUID NOT NULL`, `uploaded_by_user_id UUID NOT NULL`, `file_name VARCHAR(255) NOT NULL`, `file_storage_key VARCHAR(512) NOT NULL`, `status VARCHAR(32) NOT NULL` (`uploaded` | `validating` | `preview_ready` | `awaiting_dept_mgr_confirmation` | `importing` | `completed` | `failed` | `cancelled`), `total_rows INT`, `valid_rows INT`, `error_rows INT`, `duplicate_warning_rows INT`, `imported_rows INT`, `confirmed_by_dept_mgr_id UUID NULL`, `confirmed_at TIMESTAMPTZ NULL`, `created_at`, `completed_at`.
- `buyer_import_rows`: `id UUID PK`, `job_id UUID NOT NULL`, `row_number INT NOT NULL`, `raw_payload JSONB NOT NULL`, `normalized_payload JSONB NULL`, `validation_errors JSONB NULL`, `duplicate_candidates JSONB NULL`, `resolution_action VARCHAR(32) NOT NULL DEFAULT 'pending'` (`pending` | `create_new` | `skip` | `verified_update`), `created_buyer_id UUID NULL`.

#### `alerts` & `alert_history`
- `alerts`: `id UUID PK`, `alert_type VARCHAR(64) NOT NULL` (`buyer_unattended` | `next_action_due_soon` | `next_action_overdue` | `priority_risk` | `churn_risk` | `opportunity_stalled` | `duplicate_intra_dept` | `duplicate_cross_dept` | `task_unhandled` | `dept_mgr_alert_unhandled`), `department_id UUID NULL`, `group_id UUID NULL`, `buyer_id UUID NULL`, `target_entity_id UUID NULL`, `current_level VARCHAR(32) NOT NULL` (`sales_rep` | `dept_manager` | `group_manager` | `director`), `assigned_to_user_id UUID NOT NULL`, `status VARCHAR(32) NOT NULL DEFAULT 'new'` (`new` | `accepted` | `in_progress` | `completed` | `no_action_required`), `resolution_reason TEXT NULL` (bắt buộc khi `status = 'no_action_required'`), `escalation_count INT NOT NULL DEFAULT 0`, `due_at TIMESTAMPTZ NULL`, `created_at`, `updated_at`.
- `alert_history`: lưu toàn bộ lịch sử nhận, chuyển cấp, đổi trạng thái, người xử lý, thời gian và kết quả.

#### `export_logs`
- `id UUID PK`, `exported_by_user_id UUID NOT NULL`, `delegation_grant_id UUID NULL`, `export_kind VARCHAR(32) NOT NULL` (`report` | `buyer_data`), `report_type VARCHAR(64) NULL`, `file_format VARCHAR(16) NOT NULL` (`xlsx` | `pdf`), `scope_summary JSONB NOT NULL` (phạm vi phòng/nhóm/bộ lọc), `row_count INT NOT NULL`, `exported_at TIMESTAMPTZ NOT NULL`.

---

## 3. Phân quyền và cô lập dữ liệu

Tuân thủ [auth-rbac.md](../../shared/auth-rbac.md). Mọi truy vấn API của `01-buyer` áp dụng bộ lọc phạm vi bắt buộc từ `AccessContext`:

1. **`sales_rep`:** `WHERE department_id = ctx.department_id AND owner_user_id = ctx.user_id AND is_merged = FALSE`.
   - Không thấy Buyer của nhân viên khác, không thấy Buyer chưa phân công của phòng (không tự ý nhận), không thấy bất kỳ dữ liệu/cảnh báo trùng nào của phòng khác.
2. **`dept_manager`:** `WHERE department_id = ctx.department_id AND is_merged = FALSE` (được phép tra cứu hồ sơ đã hợp nhất qua lịch sử hợp nhất trong phòng).
   - Có quyền chỉnh sửa, phân công, điều chuyển, thu hồi quyền ưu tiên và phê duyệt cho mọi Buyer thuộc phòng mình (bao gồm cả Buyer do nhân viên hoặc Trưởng nhóm tạo trong phòng).
   - Không thấy dữ liệu hoặc cảnh báo trùng của phòng khác. Không có endpoint chuyển `department_id` của Buyer.
3. **`group_manager`:** `WHERE department_id IN (ctx.group_department_ids)`.
   - Xem toàn bộ Buyer, báo cáo và cảnh báo trùng giữa các phòng thuộc nhóm mình; giám sát tranh chấp trong nhóm.
   - Có thể tự tạo Buyer trong phòng thuộc nhóm nhưng **chỉ được chuyển giao trực tiếp cho Trưởng phòng thuộc phòng đó** (không được tự phụ trách, không để chưa phân công và không gán trực tiếp nhân viên phòng).
   - **Không thể tự chăm sóc Buyer:** API luôn từ chối (`403`) khi Trưởng nhóm cố chỉnh sửa thông tin Buyer, Contact, trạng thái, hoạt động hay Next Action, điều chuyển Buyer giữa các phòng, phân công nhân viên phòng khác hoặc hợp nhất liên phòng.
4. **`director`:** Toàn công ty; xem so sánh Nhóm A/B và tất cả phòng; giám sát trùng liên phòng/liên nhóm; giám sát tranh chấp liên nhóm (áp dụng nguyên tắc bằng chứng thực tế); cấu hình danh mục & cấp/thu hồi `delegation_grants`.
5. **`director_assistant`:** Không có quyền nếu không có `delegation_grant` đang `active` và còn hạn. Khi có grant: áp dụng chính xác `scope_type`/`scope_ids` và `access_level` (`read_only`, `read_and_export`, hoặc `full_director_authority`).
6. **`it_admin`:** Toàn quyền tương đương Giám đốc trong toàn bộ menu **Quản trị & Nhật ký** (tài khoản & nhân sự, Nhóm/Phòng, Quốc gia & Thị trường, danh mục dùng chung, tham số ngưỡng hệ thống, chính sách xuất dữ liệu, ngưỡng cảnh báo cấp phòng, ủy quyền Trợ lý Giám đốc, và tra cứu toàn bộ Nhật ký hệ thống `audit_logs`); vẫn bảo toàn ràng buộc không tự khóa tài khoản chính mình và không khóa tài khoản Giám đốc hoạt động cuối cùng. Giao diện ẩn hoàn toàn các menu nghiệp vụ kinh doanh; API từ chối (`403`) mọi truy cập hoặc hành động nghiệp vụ trên dữ liệu Buyer/Opportunity/Order (quyền sở hữu, khai thác, phân công, hợp nhất, xuất dữ liệu hay giải quyết tranh chấp).

---

## 4. Chi tiết các luồng nghiệp vụ

### 4.1. Tạo Buyer, `Buyer Code`, Contact và `Product Interest`
1. Đầu vào bắt buộc: ít nhất 1 trong 3 trường tên (`legal_name`, `trading_name`, `abbreviated_name`), `country_code` và `buyer_source` (nếu `other` bắt buộc `buyer_source_other_detail`). `buyer_type` không bắt buộc (nếu `other` bắt buộc `buyer_type_other_detail`).
2. Hệ thống tự động: sinh `buyer_code` (`VD-B000001`), suy `market_region_id` từ `country_code`, ghi `created_by_user_id`, `created_at`, `updated_at`, và xác định quyền phụ trách ban đầu:
   - `sales_rep` tạo → `department_id = user.department_id`, `owner_user_id = user.id`, `assignment_status = 'assigned'`.
   - `dept_manager` tạo → `department_id = user.department_id`; có thể tự chăm sóc (`owner_user_id = user.id`), hoặc chuyển giao cho nhân viên cùng phòng, hoặc để `unassigned`.
   - `group_manager` tạo → bắt buộc chọn `department_id` thuộc nhóm mình và **chỉ chuyển giao trực tiếp cho Trưởng phòng của phòng đó** (không thể tự chăm sóc, không để `unassigned`, không gán trực tiếp nhân viên phòng).
3. **Không chặn trùng liên phòng:** Ngay sau khi tạo, hệ thống chạy quét trùng trong phòng (trả về cảnh báo *trùng rõ ràng* / *có khả năng trùng* nếu có, không tự gộp) và chạy job nền quét trùng liên phòng để tạo cờ giám sát chỉ hiển thị cho Trưởng nhóm/Giám đốc.
4. **Contact:** Một Buyer có nhiều Contact; tối đa 1 `Primary Contact`. Khi chỉ định Contact chính mới, hệ thống bỏ cờ `is_primary` ở Contact cũ (giữ nguyên bản ghi và lịch sử), cập nhật `buyer_primary_contact_history` và ghi audit log.
5. **Product Interest:** Chọn nhiều nhóm sản phẩm (`Frozen Food`, `Coconut Products`, `Sea Moss`, `Canned Food` hoặc nhóm sản phẩm mới trong danh mục). Việc thêm `Product Interest` **không** tự tạo Opportunity.

### 4.2. Phân công, Thu hồi ưu tiên và Biến động nhân sự
- **Buyer chưa phân công (`unassigned`):** Chỉ Trưởng phòng nhìn thấy và phân công cho nhân viên trong phòng. Nhân viên không được tự nhận.
- **Điều chuyển / Thu hồi quyền ưu tiên khai thác trong phòng:** Trưởng phòng thực hiện `reassign` hoặc `revoke_priority` kèm lý do; hệ thống ghi `buyer_assignment_history` + `audit_logs`, bảo toàn 100% Contact, Activity và Next Action (Next Action đang mở tự động chuyển sang người nhận mới hoặc chờ gán lại).
- **Nhân viên nghỉ việc hoặc chuyển phòng:**
  1. Khóa tài khoản / đổi phòng theo thông báo chính thức → hủy mọi phiên đăng nhập tức thời.
  2. Toàn bộ Buyer đang gắn với `owner_user_id` tại phòng cũ chuyển sang `assignment_status = 'pending_reassignment'`, `owner_user_id = NULL`, **giữ nguyên `department_id` cũ** (tuyệt đối không chuyển sang phòng mới).
  3. Gửi thông báo ưu tiên đến Trưởng phòng cũ để phân công lại.
  4. Khi nhân viên mới được phân công tiếp quản, nhân viên mới nhìn thấy đầy đủ lịch sử chăm sóc/email cũ trên Hồ sơ Buyer 360°.

### 4.3. Trạng thái Buyer, Trường hợp đặc biệt và Tiềm năng A/B/C
- **4 trạng thái thường** (`newly_recorded`, `approaching`, `developing_relationship`, `has_opportunity`): Nhân viên hoặc Trưởng phòng cập nhật trực tiếp kèm lý do; lưu `buyer_status_history`.
- **2 trạng thái cần duyệt** (`paused` — Tạm ngưng theo đuổi, `stopped` — Ngừng khai thác) **và khôi phục về trạng thái khai thác:**
  - Nhân viên tạo đề xuất kèm lý do bắt buộc → gửi Trưởng phòng phê duyệt/từ chối. (Trưởng phòng có thể cập nhật trực tiếp kèm lý do).
  - Khi Buyer đang ở trạng thái `paused` hoặc `stopped`, **nhân viên không được tự đổi trực tiếp về trạng thái hoạt động**; bắt buộc tạo đề xuất khôi phục (`request_kind = 'restore_status'` kèm `target_status` hoạt động và lý do) để Trưởng phòng phê duyệt.
  - Sau khi duyệt `paused`/`stopped`: hệ thống miễn yêu cầu `Next Action` bắt buộc và dừng cảnh báo thiếu Next Action cho Buyer này.
- **2 trường hợp đặc biệt** (`not_qualified`, `inactive_business`):
  - Lưu riêng tại cột `special_classification`, đề xuất bởi Nhân viên, xác nhận bởi Trưởng phòng, ghi lịch sử đầy đủ.
  - Hỗ trợ luồng **Khôi phục** (nhân viên đề xuất/Trưởng phòng xác nhận kèm thông tin mới và lý do) đưa `special_classification` về `NULL` và ghi lịch sử.
- **Phân loại tiềm năng `A/B/C`:**
  - Nhân viên đề xuất kèm các tiêu chí (độ phù hợp sản phẩm, quy mô mua, tiếp cận người quyết định, bằng chứng nhu cầu thực tế).
  - Trưởng phòng xác nhận hoặc điều chỉnh mức khác kèm lý do; lưu `buyer_potential_history`.
  - **Ràng buộc chống tự động gán A:** Không tự động xếp Buyer mới từ `alibaba` hoặc `tradesparq` vào mức `A` khi chưa có đề xuất kèm bằng chứng thực tế và xác nhận của Trưởng phòng.

### 4.4. Hoạt động chăm sóc, Tương tác thực chất và Next Action
- **Ghi nhận 1 lần:** Mỗi hoạt động gắn `buyer_id` (bắt buộc), `contact_id` (tùy chọn), `activity_scope` (`buyer_level` hoặc `opportunity_level`), và `opportunity_id` (khi gắn cơ hội ở Module 2). Không yêu cầu nhập toàn văn hội thoại.
- **Phân biệt `Ordinary` vs `Substantive`:**
  - Hệ thống cung cấp hướng dẫn/cảnh báo nhẹ: email gửi đi (`outbound`) chưa có phản hồi hoặc cuộc gọi không liên lạc được mặc định gợi ý `ordinary`, không được tính là `substantive` chỉ dựa trên hành động gửi đi.
  - Nhân viên đề xuất phân loại; Trưởng phòng có quyền kiểm tra và điều chỉnh kèm lý do (ghi audit log và cập nhật lại `buyers.last_substantive_interaction_at`).
- **Next Action & nhắc việc:**
  - Mọi Buyer đang theo đuổi (trạng thái khác `paused`/`stopped` và không ở `special_classification`) phải có ít nhất 1 `Next Action` đang `pending` với `due_date`.
  - Celery quét hằng ngày: tạo nhắc trước hạn (`alert.next_action_remind_before_days`), nhắc đúng hạn, cảnh báo quá hạn cho nhân viên và hiển thị danh sách quá hạn trên Dashboard Trưởng phòng.
  - Khi xử lý: nhân viên đánh dấu hoàn thành (nhập kết quả và khuyến nghị tạo Next Action tiếp theo) hoặc dời ngày dự kiến mới (**bắt buộc nhập lý do dời lịch**).

### 4.5. Tích hợp Microsoft 365 Outlook và WhatsApp
- **Kiến trúc Connector:** Đóng gói tại `backend/app/modules/buyer/integrations/outlook/` với interface `OutlookMailProvider` gồm 2 triển khai: `MicrosoftGraphProvider` (dùng Microsoft Graph API delta query cho Inbox & Sent Items) và `MockOutlookProvider` (dùng cho dev/test khi chưa có Azure App Registration).
- **Quy trình đồng bộ Celery (theo từng nhân viên đang `is_active = TRUE`):**
  1. Đọc danh sách email mới từ mốc `delta_link` (hoặc `mailbox_assigned_at` đối với hộp thư mới bàn giao).
  2. Kiểm tra chống trùng bằng `internet_message_id` trong phạm vi `department_id`: nếu đã tồn tại (kể cả email cũ của nhân viên nghỉ việc trước đây cùng hộp thư `sales1@...`), **bỏ qua không ghi trùng**.
  3. Đối chiếu địa chỉ email đối tác với `buyer_contacts.email_normalized` thuộc phạm vi Buyer của nhân viên/phòng đó:
     - Khớp duy nhất 1 Contact/Buyer → tự động tạo `buyer_activities` (`source = 'outlook_sync'`, `interaction_type = 'email'`, `email_direction = inbound/outbound`, gắn `created_by_user_id` của nhân viên hiện tại).
     - Không khớp hoặc khớp nhiều Buyer → đưa vào `outlook_unmatched_emails` để nhân viên xác nhận liên kết đúng Buyer/Opportunity hoặc chọn *Không liên quan / Cá nhân*.
  4. **Bảo vệ quyền riêng tư:** Tuyệt đối không tự động gắn email nội bộ công ty (`@vietdelta.com.vn` thuần nội bộ) hoặc email cá nhân không khớp Buyer; chỉ lưu nội dung email đã được xác nhận thuộc Buyer công việc theo phạm vi quyền truy cập.
- **WhatsApp cá nhân:** Không tích hợp tự động ở giai đoạn này; nhân viên ghi nhận thủ công các trao đổi quan trọng qua form Activity (`interaction_type = 'whatsapp'`).

### 4.6. Tìm kiếm, Chống trùng trong phòng, Giám sát trùng liên phòng và Tranh chấp
- **Tìm kiếm (XIII.1):** Hỗ trợ tìm gần đúng (`pg_trgm`) và một phần tên trên `legal_name`, `trading_name`, `abbreviated_name`, `website`, kết hợp lọc `country_code`, `market_region_id`, `product_group_id`, `buyer_type`, `status`, `potential_level`, `owner_user_id`. Bắt buộc tuân thủ bộ lọc phạm vi theo vai trò/phòng.
- **Phát hiện trùng trong phòng (XIII.2):**
  - *Trùng rõ ràng (`definite`):* Trùng chính xác `normalized_domain` hoặc trùng `email_normalized` của Contact, hoặc trùng tên chuẩn hóa + cùng `country_code`.
  - *Có khả năng trùng (`possible`):* Độ tương đồng tên `similarity >= duplicate.fuzzy_name_threshold` và cùng `country_code`.
  - Cảnh báo cho Trưởng phòng (không tự động gộp). Khi Trưởng phòng (hoặc người được chỉ định trong phòng) thực hiện hợp nhất:
    1. Chọn 1 hồ sơ chính (`target_buyer_id`) và ≥ 1 hồ sơ nguồn (`source_buyer_ids` cùng `department_id`).
    2. Chuyển toàn bộ Contact, Activity, Next Action, Product Interest, lịch sử trạng thái/tiềm năng sang hồ sơ chính (gộp Contact trùng email nếu người xử lý chọn, không xóa dữ liệu).
    3. Lưu mã cũ vào `buyer_code_aliases`, đánh dấu hồ sơ nguồn `is_merged = TRUE`, `merged_into_buyer_id = target_buyer_id`, ghi nhận người & thời gian hợp nhất vào `audit_logs`.
- **Giám sát trùng liên phòng (III.2, XIII.3):**
  - Job nền đối chiếu giữa các phòng theo tên chuẩn hóa/quốc gia/domain/email Contact và ghi `buyer_duplicate_flags` với `scope = 'cross_department_same_group'` hoặc `'cross_group'`.
  - Chỉ Trưởng nhóm (cùng nhóm) và Giám đốc (toàn công ty) nhìn thấy danh sách này. Nhân viên và Trưởng phòng không nhận được bất kỳ thông tin nào về bản ghi trùng của phòng khác.
- **Giải quyết tranh chấp liên phòng (III.4 & Quyết định A3):**
  1. Khi phát sinh tranh chấp giữa 2 (hoặc nhiều) phòng, tạo bản ghi `buyer_disputes` (Trưởng nhóm giám sát nếu cùng nhóm; Giám đốc giám sát nếu giữa Nhóm A và Nhóm B).
  2. Các phòng liên quan đính kèm/tham chiếu bằng chứng thực tế (`buyer_dispute_evidences`): lịch sử trao đổi, email phản hồi, WhatsApp đã ghi nhận, RFQ, đàm phán, báo giá, xác nhận đơn hàng.
  3. Người có thẩm quyền ghi nhận kết quả tranh chấp áp dụng đúng nguyên tắc *phòng thực sự phát triển và chốt được khách hàng trước tiếp tục quản lý*, bắt buộc nhập `winning_buyer_id`, `resolution_reason` và bằng chứng căn cứ.
  4. Ngay khi quyết định được chốt (trong cùng transaction):
     - Hồ sơ phòng thắng tiếp tục quản lý bình thường.
     - Hồ sơ của phòng không thắng tự động chuyển `status = 'stopped'` (`Ngừng khai thác`), ghi `buyer_status_history` kèm tham chiếu `dispute_code` và lý do tranh chấp.
     - Giữ nguyên lịch sử độc lập của từng phòng, không trộn dữ liệu nhạy cảm giữa hai phòng; ghi `audit_logs`.

### 4.7. Vòng đời, Nguy cơ mất giao dịch và Hồ sơ Buyer 360°
- **Vòng đời tự tính** (đọc tổng số đơn hàng thành công từ `OrderHistoryReadPort`):
  - `0` đơn → `Buyer mới` (`new_buyer`)
  - `≥ 1` đơn → `Buyer đã giao dịch` (`transacted_buyer`)
  - `≥ 2` đơn → `Buyer tái giao dịch` (`repeat_buyer`)
  - *(Khi chưa triển khai Module 5, `OrderHistoryReadPort` trả về danh sách rỗng và `total_successful_orders = 0` nên mọi Buyer hiển thị mặc định `Buyer mới` và phần Order History hiển thị trạng thái chờ kết nối Module 5).*
- **Theo dõi nguy cơ mất giao dịch (XV.1):** Job nền đọc ngày đơn hàng thành công gần nhất từ `OrderHistoryReadPort`; nếu quá ngưỡng `alert.churn_risk_no_order_days`, tạo cảnh báo gửi Nhân viên phụ trách và Trưởng phòng xem xét phát triển lại — **không tự động đánh dấu Buyer đã mất**.
- **Hồ sơ Buyer 360° (XVII):** Gồm 6 tab/khối chuẩn và thanh tóm tắt đầu trang (`status`, `potential_level`, `department`, `owner_user`, `product_interests`, `active_opportunity_count`, `latest_substantive_interaction`, `last_order_date`, `cumulative_order_profit`):
  1. Company Information
  2. Contacts (kèm lịch sử Primary Contact)
  3. Buyer Classification & Potential (trạng thái, đặc biệt, tiềm năng A/B/C, lịch sử phê duyệt)
  4. Activity History & Next Actions (gồm cả email Outlook đã đồng bộ)
  5. Active & Historical Opportunities *(đọc dữ liệu thực từ Module 2 qua `OpportunityReadPort`)*
  6. Order History & Trade Results *(đọc dữ liệu thực từ lõi Module 5 qua `OrderHistoryReadPort`)*

### 4.8. Dashboard 4 vai trò và 6 nhóm Báo cáo
- **Dashboard (XVIII):**
  - *Tổ chức giao diện & API hợp nhất:* Trên Web UI, màn hình **Tổng quan** (`/dashboard`) đặt ở vị trí mục cấp 1 đầu tiên trên thanh điều hướng, chỉ hiển thị **đúng 1 góc nhìn cố định theo vai trò tài khoản đăng nhập** (không hiển thị nút chuyển góc nhìn vai trò khác và không đặt nút tạo mới), gọi duy nhất **1 API tổng hợp `GET /api/v1/dashboard/unified`** (tầng tổng hợp `shared/dashboard` chỉ gọi qua `BuyerPublicService` và `OpportunityPublicService`, không truy vấn/JOIN chéo bảng DB; không duy trì 2 endpoint dashboard riêng lẻ cũ) để phục vụ cả 3 tab: **Tổng hợp toàn diện**, **Phân tích Khách hàng** (`/dashboard?tab=buyer`) và **Phân tích Cơ hội & Đơn hàng** (`/dashboard?tab=opportunity`).
  - *Nhân viên — Công việc của tôi:* Công việc hôm nay, công việc quá hạn, Buyer mới phân công, Buyer chưa có tương tác thực chất, Buyer đang phát triển, Opportunity đang theo đuổi *(đọc qua `OpportunityReadPort`)*.
  - *Trưởng phòng — Tình hình kinh doanh phòng:* Khối kết quả kinh doanh *(đọc qua `OrderHistoryReadPort`)*; khối Buyer (mới, có tương tác thực chất, bị bỏ quên, chưa phân công, có nguy cơ mất giao dịch); khối Opportunity *(đọc qua `OpportunityReadPort`)*; khối cảnh báo quản trị (nhân viên chậm chăm sóc, Opportunity đình trệ, nguy cơ mất quyền ưu tiên, Buyer trùng trong phòng).
  - *Trưởng nhóm — Tình hình kinh doanh nhóm:* So sánh các phòng trong nhóm, sức khỏe dữ liệu Buyer, phát triển Buyer, cảnh báo quản trị, Buyer trùng giữa các phòng trong nhóm, danh sách vấn đề cần Trưởng phòng xử lý; khối Lợi nhuận/Pipeline Opportunity *(kết nối trực tiếp từ M2 & lõi M5)*.
  - *Giám đốc — Toàn công ty:* So sánh Nhóm A vs Nhóm B và toàn bộ các phòng, phát triển Buyer, tỷ lệ chuyển đổi Buyer thành khách hàng, Buyer trùng giữa các phòng & các nhóm, rủi ro cần can thiệp quản trị; khối Kết quả/Pipeline *(kết nối trực tiếp từ M2 & lõi M5)*.
- **6 nhóm Báo cáo (XIX):**
  1. `Buyer Database` (theo quốc gia, khu vực thị trường, Buyer Type, Buyer Source, Product Interest, phòng/nhóm)
  2. `Buyer Development` (phễu chuyển đổi trạng thái, tương tác thực chất, Buyer mới theo kỳ)
  3. `Buyer Ownership` (phân bổ theo nhân viên/phòng, Buyer chưa phân công, chờ phân công lại, lịch sử điều chuyển)
  4. `Buyer Potential` (phân bổ A/B/C, tỷ lệ duyệt/điều chỉnh)
  5. `Customer Retention` (vòng đời mới/đã giao dịch/tái giao dịch, danh sách nguy cơ mất giao dịch)
  6. `Buyer Performance` (tổng hợp đơn hàng, lợi nhuận xuất khẩu theo Buyer/phòng/thị trường — gắn `OrderHistoryReadPort`)
- Mọi báo cáo hỗ trợ bộ lọc thời gian chuẩn (`today`, `this_week`, `this_month`, `this_quarter`, `this_year`, `custom`), so sánh kỳ trước tương ứng, xuất **Excel (`.xlsx`) và PDF (`.pdf`)** qua Celery đúng phạm vi quyền và ghi `export_logs` + `audit_logs`.

### 4.9. Nhập dữ liệu Buyer từ Excel theo từng phòng (XX)
1. Tải mẫu Excel chuẩn Viet Delta (kèm danh mục hợp lệ cho `Country`, `Buyer Source`, `Buyer Type`, `Product Interest`).
2. Upload file Excel của **một phòng cụ thể** (`department_id` được khóa theo phòng của Trưởng phòng hoặc phòng chỉ định khi IT hỗ trợ kỹ thuật).
3. Celery xử lý nền:
   - Kiểm tra trường bắt buộc (`Company Name` ≥ 1 trường, `Country`, `Buyer Source`, chi tiết `Other` nếu chọn).
   - Xác thực mã phòng và nhân viên phụ trách (nhân viên phải thuộc đúng phòng đó; nếu để trống thì đưa vào `unassigned`).
   - Quét trùng **trong cùng phòng** với dữ liệu hiện có và giữa các dòng trong chính file Excel.
4. Hiển thị màn hình **Xem trước (Preview)**: tách rõ dòng hợp lệ, dòng lỗi, dòng nghi trùng (mặc định **không tự động ghi đè** dữ liệu hiện có; từng dòng nghi trùng phải được đánh dấu bỏ qua / tạo mới / xác nhận cập nhật).
5. **Xác nhận nhập chính thức:** Bắt buộc **Trưởng phòng** của phòng đó xác nhận (`confirmed_by_dept_mgr_id`) trước khi hệ thống commit ghi vào bảng `buyers`. IT không tự quyết định quyền quản lý Buyer.
6. Lưu nhật ký nhập (`buyer_import_jobs`, `buyer_import_rows`, `audit_logs`).

### 4.10. Cảnh báo và Escalation (XXI)
- **Chuỗi chuyển cấp:** Nhân viên → Trưởng phòng → Trưởng nhóm → Giám đốc theo ngưỡng thời hạn trong `system_settings` và thẩm quyền từng loại cảnh báo.
- **5 trạng thái xử lý:** `new`, `accepted`, `in_progress`, `completed`, `no_action_required`. Khi chọn `no_action_required`, API **bắt buộc** nhận `resolution_reason` (trả `422` nếu trống).
- **Bất biến quyền quản lý:** Sinh cảnh báo hay chuyển cấp **tuyệt đối không** tự động thay đổi `owner_user_id`, `department_id` hay thu hồi quyền quản lý Buyer.

---

## 5. Tổng quan REST API (`01-buyer`)

Tuân thủ [api-conventions.md](../../shared/api-conventions.md):

| Nhóm | Endpoint tiêu biểu |
|---|---|
| Buyers CRUD & 360° | `GET/POST /api/v1/buyers`, `GET/PATCH /api/v1/buyers/{id}`, `GET /api/v1/buyers/{id}/profile-360` |
| Contacts | `GET/POST /api/v1/buyers/{id}/contacts`, `PATCH /api/v1/buyers/{id}/contacts/{cid}`, `POST /api/v1/buyers/{id}/contacts/{cid}/set-primary`, `GET /api/v1/buyers/{id}/primary-contact-history` |
| Assignment | `POST /api/v1/buyers/{id}/assign`, `POST /api/v1/buyers/{id}/reassign`, `POST /api/v1/buyers/{id}/revoke-priority`, `GET /api/v1/buyers/{id}/assignment-history` |
| Status & Potential | `POST /api/v1/buyers/{id}/status`, `POST /api/v1/buyers/{id}/status-requests`, `POST /api/v1/buyer-status-requests/{req_id}/decide`, `POST /api/v1/buyers/{id}/potential-proposals`, `POST /api/v1/buyer-potential-proposals/{pid}/decide` |
| Activities & Next Action | `GET/POST /api/v1/buyers/{id}/activities`, `PATCH /api/v1/buyer-activities/{aid}/quality`, `GET/POST /api/v1/buyers/{id}/next-actions`, `POST /api/v1/next-actions/{nid}/complete`, `POST /api/v1/next-actions/{nid}/reschedule` |
| Outlook Sync | `POST /api/v1/outlook/sync-now`, `GET /api/v1/outlook/unmatched-emails`, `POST /api/v1/outlook/unmatched-emails/{eid}/link`, `POST /api/v1/outlook/unmatched-emails/{eid}/ignore` |
| Duplicates & Merge | `GET /api/v1/buyer-duplicates`, `POST /api/v1/buyer-duplicates/{fid}/dismiss`, `POST /api/v1/buyers/merge` |
| Disputes | `GET/POST /api/v1/buyer-disputes`, `GET /api/v1/buyer-disputes/{did}`, `POST /api/v1/buyer-disputes/{did}/evidences`, `POST /api/v1/buyer-disputes/{did}/resolve` |
| Import / Export | `GET /api/v1/buyer-imports/template`, `POST /api/v1/buyer-imports`, `GET /api/v1/buyer-imports/{jid}/preview`, `PATCH /api/v1/buyer-imports/{jid}/rows/{rid}`, `POST /api/v1/buyer-imports/{jid}/confirm`, `POST /api/v1/buyers/export` |
| Dashboard & Reports | `GET /api/v1/dashboard/unified` *(API tổng hợp qua `BuyerPublicService` & `OpportunityPublicService`)*, `GET /api/v1/reports/{report_type}`, `POST /api/v1/reports/{report_type}/export` |
| Alerts | `GET /api/v1/alerts`, `PATCH /api/v1/alerts/{aid}/status`, `GET /api/v1/alerts/{aid}/history` |
| Shared Admin / Auth / Delegation | `POST /api/v1/auth/entra/callback`, `POST /api/v1/auth/local/login`, `POST /api/v1/users/{uid}/offboard`, `POST /api/v1/users/{uid}/transfer-department`, `GET/POST/PATCH /api/v1/delegation-grants`, `GET/POST/PATCH /api/v1/admin/groups`, `/departments`, `/countries`, `/settings`, `/export-policies`, `GET /api/v1/audit-logs` |

---

## 6. Giao tiếp liên module (Public Service & Read Ports)

### 6.1. Service công khai do `01-buyer` cung cấp (`BuyerPublicService`)
Đặt tại `backend/app/modules/buyer/public_service.py` để `02-opportunity`, `05-export-order`, `08-executive-report` gọi (cấm JOIN trực tiếp bảng của `01-buyer`):
- `get_buyer_summary(buyer_id: UUID, ctx: AccessContext) -> BuyerSummaryDTO` — xác thực quyền truy cập theo phòng và trả thông tin Buyer chuẩn (tự ánh xạ sang hồ sơ chính nếu `buyer_id` là hồ sơ đã hợp nhất).
- `get_buyers_batch(buyer_ids: list[UUID], ctx: AccessContext) -> dict[UUID, BuyerSummaryDTO]` — nạp hàng loạt chống N+1 cho báo cáo/danh sách liên module.
- `get_primary_contact(buyer_id: UUID, ctx: AccessContext) -> ContactSummaryDTO | None`
- `verify_buyer_belongs_to_department(buyer_id: UUID, department_id: UUID) -> bool`
- `on_opportunity_created(buyer_id: UUID, opportunity_id: UUID, actor: AccessContext) -> None` — chuyển trạng thái Buyer sang `has_opportunity` nếu đang ở trạng thái trước đó và ghi lịch sử.
- `record_opportunity_activity(dto: OpportunityActivityInput, ctx: AccessContext) -> UUID` — ghi nhận `Opportunity-level Activity` một lần duy nhất gắn cả `buyer_id` và `opportunity_id`.
- `handle_employee_offboarding_or_transfer(user_id: UUID, old_department_id: UUID, event_type: str, actor: AccessContext) -> int` — đưa toàn bộ Buyer của nhân viên tại phòng cũ sang `pending_reassignment` và báo Trưởng phòng cũ.

### 6.2. Read Ports `01-buyer` tiêu thụ từ Module 2 & Module 5 (Quyết định A2)
Đặt tại `backend/app/modules/buyer/ports.py`:
- **`OpportunityReadPort`** (triển khai mặc định ở Module 1: `EmptyOpportunityReadPort` trả rỗng/0):
  - `get_buyer_opportunities(buyer_id: UUID, ctx: AccessContext) -> list[OpportunitySummaryDTO]`
  - `get_pipeline_metrics(scope: ScopeFilter, period: PeriodFilter) -> PipelineMetricsDTO`
  - `get_stalled_opportunities(scope: ScopeFilter) -> list[StalledOpportunityDTO]`
- **`OrderHistoryReadPort`** (triển khai mặc định ở Module 1: `EmptyOrderHistoryReadPort` trả rỗng/0):
  - `get_buyer_order_history(buyer_id: UUID, ctx: AccessContext) -> BuyerOrderHistoryDTO` (gồm danh sách đơn với `order_code`, `confirmation_date`, `product_group`, `market_region`, `order_profit: Decimal`, `currency_code`, `salesperson_id`, `department_id`, `opportunity_id`, và các chỉ số tổng hợp `total_orders`, `repeat_orders`, `cumulative_profit: Decimal`, `last_order_date`)
  - `get_buyer_lifecycle_counts(buyer_ids: list[UUID]) -> dict[UUID, int]`
  - `get_churn_risk_candidates(inactive_days: int, scope: ScopeFilter) -> list[ChurnRiskOrderDTO]`
  - `get_business_performance_metrics(scope: ScopeFilter, period: PeriodFilter) -> BusinessPerformanceDTO`

---

## 7. Yêu cầu phi chức năng và kỹ thuật

- **Web Responsive:** Tương thích đầy đủ màn hình desktop và điện thoại (tối thiểu từ `360px` trở lên); bảng dữ liệu tự chuyển bố cục thẻ (card view) trên mobile; form ghi nhận Activity/Next Action thao tác nhanh trên điện thoại.
- **Bảo mật & kiểm soát dữ liệu:**
  - Thực thi phân vùng `department_id` và RBAC ở cả tầng API/Service/SQL lẫn UI.
  - Không dùng chung tài khoản; khóa tài khoản có hiệu lực tức thời.
  - Cấm xóa vĩnh viễn Buyer ở mọi cấp quyền; sao lưu PostgreSQL định kỳ và có quy trình phục hồi kiểm chứng được.
- **Độ chính xác số liệu:** Mọi trường lợi nhuận/tiền tệ/tỷ lệ dùng `Decimal` + `NUMERIC(18,4)` + serialize dạng chuỗi trên API/Excel.
- **Hiệu năng:** Tìm kiếm Buyer (kể cả tìm gần đúng trên hàng trăm nghìn bản ghi trong phân vùng phòng) phản hồi `< 500ms` ở p95 nhờ chỉ mục composite `department_id` và `pg_trgm`.

---

## 8. Tiêu chí nghiệm thu (Acceptance Criteria — Mục XXIV)

Trước khi nghiệm thu Module 1 và chuyển sang Module 2, phải vượt qua kiểm thử tự động (`pytest`) và kiểm thử chấp nhận nghiệp vụ cho đủ **6 nhóm tình huống tối thiểu**:

1. **Nhóm 1 — Kiểm tra quyền truy cập:**
   - Nhân viên chỉ xem/sửa được Buyer mình tạo hoặc được phân công; không thấy Buyer nhân viên khác, không tự nhận Buyer chưa phân công, gọi thẳng API `buyer_id` phòng khác bị chặn (`403`/`404`) không lộ thông tin.
   - Trưởng phòng xem/quản lý toàn bộ phòng, không xem được chi tiết phòng khác.
   - Trưởng nhóm xem toàn bộ các phòng thuộc nhóm, không xem nhóm khác.
   - Giám đốc xem toàn công ty.
   - Trợ lý Giám đốc không có quyền khi chưa cấp grant; hoạt động đúng phạm vi/mức quyền (gồm cả `full_director_authority`) khi còn hạn và mất quyền ngay khi hết hạn/thu hồi.
   - IT không thể thực hiện thao tác quyết định quyền sở hữu/chuyển phòng/hợp nhất nghiệp vụ.
2. **Nhóm 2 — Kiểm tra Buyer trùng:**
   - Hai phòng khác nhau (VD: A1 và A3) tạo cùng một Buyer thành công với 2 `buyer_code` độc lập.
   - Hệ thống không tự động chặn, không tự động gộp, không tự động chuyển phòng.
   - Buyer trùng trong cùng phòng được cảnh báo (`definite`/`possible`) để Trưởng phòng xác minh và hợp nhất; bảo toàn mã cũ và lịch sử sau hợp nhất.
   - Trưởng nhóm nhận biết trùng giữa các phòng trong nhóm; Giám đốc nhận biết trùng toàn công ty; Nhân viên & Trưởng phòng không thấy thông tin trùng của phòng khác.
   - Khi giải quyết tranh chấp liên phòng: lưu đủ biên bản + bằng chứng, hồ sơ phòng không thắng tự chuyển `Ngừng khai thác`, lịch sử hai phòng giữ độc lập.
3. **Nhóm 3 — Kiểm tra quyền điều chuyển:**
   - Trưởng phòng phân công và điều chuyển Buyer giữa các nhân viên trong phòng; thu hồi quyền ưu tiên khai thác trong phòng.
   - Trưởng nhóm bị chặn (`403`) khi cố tự ý chuyển Buyer giữa các phòng hoặc phân công nhân viên phòng khác.
   - Khi nhân viên nghỉ việc/chuyển phòng: tài khoản bị khóa ngay, phiên bị thu hồi tức thời, Buyer chuyển sang `Chờ phân công lại`, giữ nguyên phòng cũ và lịch sử; nhân viên mới tiếp quản đọc được toàn bộ lịch sử chăm sóc cũ.
   - Mọi thao tác điều chuyển được ghi `buyer_assignment_history` và `audit_logs`.
4. **Nhóm 4 — Kiểm tra quản lý hoạt động:**
   - Ghi nhận hoạt động chăm sóc gắn Buyer/Contact; phân biệt `Ordinary` vs `Substantive` (gửi email chưa phản hồi không tự tính thực chất; Trưởng phòng điều chỉnh được).
   - Bắt buộc `Next Action` với Buyer đang theo đuổi, miễn cho Buyer đã duyệt `Tạm ngưng theo đuổi` / `Ngừng khai thác`.
   - Nhắc trước hạn, đúng hạn, cảnh báo quá hạn lên Trưởng phòng; dời lịch bắt buộc có lý do; chọn `No Action Required` trên cảnh báo bắt buộc có lý do.
   - Đồng bộ Outlook (mock/Graph API) tự nhận diện Contact theo email, chống ghi trùng qua `internet_message_id` (kể cả khi bàn giao hộp thư), đưa email chưa rõ vào hàng đợi xác nhận.
5. **Nhóm 5 — Kiểm tra báo cáo & xuất dữ liệu:**
   - 4 Dashboard và 6 nhóm báo cáo trả số liệu chính xác theo đúng phạm vi quyền và bộ lọc kỳ/so sánh kỳ trước.
   - Xuất báo cáo ra Excel và PDF thành công; xuất Buyer Data Excel tuân thủ chính sách cấu hình vai trò; không xuất vượt phạm vi quyền.
   - Mọi lần xuất đều được ghi vào `export_logs` và `audit_logs`.
6. **Nhóm 6 — Kiểm tra dữ liệu & bảo toàn:**
   - Không mất Contact, Activity, Next Action khi phân công lại, đổi `Primary Contact` hoặc hợp nhất trong phòng.
   - Không tồn tại cơ chế xóa vĩnh viễn Buyer ở mọi vai trò.
   - Nhập Excel theo phòng: kiểm tra trường bắt buộc, cảnh báo trùng trong phòng, xem trước, không tự ghi đè, chỉ nhập chính thức sau khi Trưởng phòng xác nhận, ghi nhật ký đầy đủ.

**Điều kiện chốt chuyển sang Module 2:** IT xác nhận tính khả thi, hoàn tất kiểm thử 6 nhóm trên và có **biên bản nghiệm thu nghiệp vụ** được **Giám đốc cùng đại diện các cấp quản lý kinh doanh** xác nhận (IT không phải đơn vị duy nhất quyết định nghiệm thu).

---

## 9. Bảng truy vết nguồn (Source Traceability)

| Phần trong `spec.md` | Mục tương ứng trong Tài liệu gốc v1.1 (10/12/2026) | Quyết định Bước 2 / Tài liệu dùng chung |
|---|---|---|
| 1. Mục tiêu, nguyên tắc & phạm vi | I, II, XXVI, XXVII, Ghi chú cuối tài liệu | A1–A5 |
| 2. Mô hình dữ liệu | III, V, VI, VII, VIII, IX, X, XI, XII, XIII, XIV, XV, XVI, XX, XXI, XXII | `db-conventions.md`, `catalogs.md`, A5 |
| 3. Phân quyền & cô lập dữ liệu | III.1, IV (4.1–4.6), XXIII, Ghi chú kỹ thuật | `auth-rbac.md`, A1, A4 |
| 4.1 Tạo Buyer, Contact, Product Interest | V, VI, IX, XIV | `catalogs.md` |
| 4.2 Phân công & Biến động nhân sự | III.1, IV.1–4.3, XVI (16.1–16.3) | `auth-rbac.md`, A1 |
| 4.3 Trạng thái & Tiềm năng A/B/C | VII, VIII | `catalogs.md` |
| 4.4 Hoạt động & Next Action | X (10.1–10.3), XI | `catalogs.md` |
| 4.5 Tích hợp Outlook & WhatsApp | XII, XXIII | `auth-rbac.md`, `api-conventions.md`, A1 |
| 4.6 Tìm kiếm, Trùng lặp & Tranh chấp | III.2–3.4, XIII (13.1–13.3) | A3 |
| 4.7 Vòng đời, Churn Risk & Hồ sơ 360° | XV (15.1–15.3), XVII | A2 |
| 4.8 Dashboard & Báo cáo | XVIII (18.1–18.4), XIX (19.1–19.3) | `api-conventions.md`, A2, A4 |
| 4.9 Nhập dữ liệu Excel | XX | `api-conventions.md` |
| 4.10 Cảnh báo & Escalation | XXI | `catalogs.md` |
| 6. Giao tiếp liên module | II, XV.3, XXVI | `db-conventions.md`, A2 |
| 7. Phi chức năng & Bảo mật | XXII, XXIII | `db-conventions.md`, `api-conventions.md` |
| 8. Tiêu chí nghiệm thu | XXIV, XXV, Ghi chú cuối tài liệu | — |
