# Đặc tả kỹ thuật Module 1 — Quản lý Buyer (`01-buyer`)

- **Mã module:** `01-buyer`
- **Phiên bản đặc tả:** 2.0 (01/01/2027)
- **Mã nguồn:** Backend `backend/app/modules/buyer/` · Frontend `frontend/src/modules/01-buyer/` · Migration `backend/alembic/versions/20261222_0001_module1_core_and_buyer.py`
- **Tài liệu nghiệp vụ gốc:** [MODULE 1 QUẢN LÝ BUYER (BUYER MANAGEMENT).docx](<raw/MODULE 1 QUẢN LÝ BUYER (BUYER MANAGEMENT).docx>) (Phiên bản 1.2)
- **Tài liệu dùng chung tham chiếu:**
  - [raci-governance.md](../../shared/raci-governance.md) — Mô hình quản trị & Ma trận RACI (74 hạng mục A–J)
  - [db-conventions.md](../../shared/db-conventions.md) — Quy ước cơ sở dữ liệu
  - [api-conventions.md](../../shared/api-conventions.md) — Chuẩn REST API & mã lỗi
  - [auth-rbac.md](../../shared/auth-rbac.md) — Xác thực, phân quyền 6 vai trò & ủy quyền
  - [catalogs.md](../../shared/catalogs.md) — Danh mục dùng chung & ngưỡng cảnh báo
  - [ui-design-system.md](../../shared/ui-design-system.md) — Chuẩn giao diện Web Responsive

---

## 1. Mục tiêu, kiến trúc và phạm vi

### 1.1. Nguyên tắc kiến trúc cốt lõi
> **Dữ liệu chủ doanh nghiệp (`Master Buyer`) chạy ngầm ở tầng Quản trị — Hồ sơ khai thác (`Buyer`) phân vùng độc lập tuyệt đối theo từng phòng kinh doanh — Bảo mật 100% danh bạ khách hàng giữa 14 phòng — Không tự động can thiệp quyền khai thác.**

Module 1 tổ chức dữ liệu khách hàng theo **kiến trúc 2 tầng**:

1. **Tầng 1 — Dữ liệu chủ doanh nghiệp cấp quản trị (`buyer_masters`, mã bất biến `VD-BM000001`):**
   - Đại diện duy nhất cho pháp nhân doanh nghiệp khách hàng ngoài đời thực trên toàn công ty (Golden Record).
   - **Ẩn hoàn toàn với cấp phòng (`sales_rep`, `dept_manager`) và bộ phận IT (`it_admin`)**: toàn bộ nhánh `/api/v1/buyer-masters/*` trả `403`, đồng thời mọi API/DTO/Excel trả về cấp phòng đều không chứa `buyer_master_id`, `master_buyer_code` hay bất kỳ dấu hiệu nào của phòng khác.
   - Chỉ phục vụ **Trưởng nhóm** (quan sát đa phòng & Master Buyer 360° trong phạm vi các phòng thuộc nhóm) và **Giám đốc / Trợ lý Giám đốc được ủy quyền toàn công ty** (chuẩn hóa Golden Record, xác minh `verified`, rà soát nghi trùng `master_level`, hợp nhất tầng Master và thống kê chống đếm trùng).
2. **Tầng 2 — Hồ sơ khai thác độc lập theo phòng (`buyers`, mã bất biến `VD-B000001`):**
   - Mỗi phòng kinh doanh (quản trị động trong DB, khởi tạo 14 phòng thuộc Văn phòng/Nhóm A `A1–A7` và Văn phòng/Nhóm B `B1–B7`) quản lý một hồ sơ khai thác độc lập trỏ ngầm về `buyer_master_id` (ràng buộc `UNIQUE(buyer_master_id, department_id)` trên hồ sơ chưa hợp nhất).
   - Nhân viên và Trưởng phòng **chỉ thao tác trực tiếp, 1 bước và tự do trên hồ sơ `buyers` của phòng mình**. Khi tạo, sửa hoặc nhập Excel, hệ thống tự động đối khớp ngầm theo `normalized_domain` và `(normalized_company_name, country_code)` để liên kết cùng `buyer_master_id` mà không làm lộ thông tin giữa các phòng.
   - **Độc lập 2 chiều:** Mọi thông tin công ty do phòng nhập, `buyer_contacts`, nguồn Buyer, nhóm sản phẩm quan tâm, trạng thái, tiềm năng, lịch sử chăm sóc, Opportunity và Đơn hàng được lưu riêng tuyệt đối theo từng phòng. Chỉnh sửa Golden Record hoặc hợp nhất tầng Master của Giám đốc **không ghi đè dữ liệu riêng của các phòng** (chỉ đồng bộ 1 chiều từ phòng lên Master khi Master thuộc duy nhất 1 phòng và chưa `verified`).
   - **Không tự động can thiệp & Tranh chấp xử lý nội bộ (offline):** Hệ thống không bao giờ chặn phòng khác khai thác cùng một khách hàng, không tự động gộp hồ sơ giữa các phòng, không chuyển hồ sơ giữa các phòng và không tự động tước quyền khai thác. Nếu phát sinh tranh chấp giữa các phòng, công ty xử lý nội bộ ngoài hệ thống; phòng dừng khai thác tự chuyển hồ sơ phòng mình sang `Ngừng khai thác` kèm lý do.

### 1.2. Phạm vi chức năng (In-scope)
1. **Quản lý Hồ sơ Buyer theo phòng & Lớp Master Buyer ẩn:** Tạo/sửa 1 bước không ma sát ở cấp phòng, tự động đối khớp ngầm tầng Master, quản trị Golden Record, xác minh và hợp nhất tầng Master ở cấp điều hành.
2. **Quản lý Contact riêng phòng:** Nhiều Contact trên mỗi hồ sơ Buyer phòng, 1 `Primary Contact` tại một thời điểm, giữ nguyên Contact cũ và lưu lịch sử đổi `Primary Contact`.
3. **Phân công, điều chuyển & biến động nhân sự:** Phân công/điều chuyển thủ công trong nội bộ phòng, cảnh báo nhắc việc nguy cơ mất ưu tiên (không tự chuyển Buyer), xử lý nghỉ việc/chuyển phòng (thu hồi phiên tức thời, chuyển `pending_reassignment` tại đúng phòng cũ, yêu cầu bàn giao đối với cấp quản lý).
4. **Trạng thái, phân loại đặc biệt & tiềm năng A/B/C:** 6 trạng thái chuẩn (phê duyệt 2 trạng thái cuối và khôi phục `restore_status`), 2 phân loại đặc biệt chạy song song (`Not Qualified`, `Inactive Business` — miễn Next Action, có khôi phục), và mức tiềm năng `A/B/C` có duyệt/gán trực tiếp của Trưởng phòng.
5. **Hoạt động chăm sóc & Next Action:** Chuẩn 8 loại tương tác thống nhất liên module (`Buyer-level` vs `Opportunity-level` ghi 1 lần, `Ordinary` vs `Substantive`, chỉnh sửa lưu lịch sử cũ/mới, đính kèm tệp, cấm xóa cứng); `Next Action` bắt buộc với Buyer đang theo đuổi, tính hạn và quá hạn theo múi giờ `Asia/Ho_Chi_Minh (UTC+7)`.
6. **Tìm kiếm & Chống trùng 2 tầng:** Tìm kiếm gần đúng/không dấu tiếng Việt (`unaccent` + `fn_normalize_search_text` + `pg_trgm`) đúng phạm vi quyền; chống trùng rõ ràng/mờ trong nội bộ phòng (`intra_department`) và rà soát/hợp nhất nghi trùng mờ tầng Master (`master_level`).
7. **Hồ sơ Buyer 360° (Phòng) & Master Buyer 360° (Quản trị):** Kết nối sống với `02-opportunity` và phần lõi `05-export-order`, tự tính vòng đời Buyer và cảnh báo nguy cơ mất giao dịch.
8. **Dashboard KPI lợi nhuận 3 tầng & 6 nhóm Báo cáo:** 4 góc nhìn vai trò (`sales_rep`, `dept_manager`, `group_manager`, `director`), KPI lợi nhuận thực tế (USD) liên kết 3 tầng (Nhân viên → Phòng → Văn phòng → Toàn công ty), 6 nhóm báo cáo lọc kỳ (`UTC+7`, đầu tuần Thứ Hai) & so sánh kỳ trước, xuất Excel/PDF có kiểm soát chính sách và chống Formula Injection.
9. **Nhập dữ liệu Excel theo phòng:** Kiểm tra định dạng, quét trùng nội bộ phòng & trong cùng tệp, xem trước không lộ tầng Master/phòng khác, không tự ghi đè, Trưởng phòng xác nhận mới ghi chính thức (mẫu Excel chuẩn Viet Delta cập nhật theo mẫu ban hành chính thức).
10. **Cảnh báo Escalation 4 cấp & Kiểm soát dữ liệu:** Chuyển cấp trên cùng 1 bản ghi cảnh báo, tự đóng `completed` khi hết vi phạm, `no_action_required` chỉ từ cấp Trưởng phòng trở lên (bắt buộc lý do), Audit Log bất biến và cấm xóa cứng toàn bộ dữ liệu nghiệp vụ/lịch sử ở cả tầng API lẫn trigger PostgreSQL.

### 1.3. Ngoài phạm vi giai đoạn hiện tại
- Quy trình chi tiết Opportunity & Báo giá (thuộc `02-opportunity`, triển khai song song).
- Quản lý Nhà cung cấp, Hợp đồng mua, Đơn hàng xuất khẩu đầy đủ, Thực hiện đơn hàng và Lợi nhuận/Chi phí chi tiết (`03-supplier` → `08-executive-report`; hiện tích hợp phần lõi tối thiểu `05-export-order` để đọc lịch sử đơn hàng và `Actual Order Profit`).
- **Tích hợp đồng bộ tự động Microsoft 365 Outlook (Microsoft Graph API):** Thuộc lộ trình triển khai giai đoạn sau (CSDL và hạ tầng đồng bộ đã chuẩn bị sẵn; giai đoạn hiện tại nhân viên ghi nhận thủ công các tương tác Email và WhatsApp quan trọng).
- Quy trình giải quyết tranh chấp liên phòng trên CRM (xử lý nội bộ offline).
- Tích hợp tự động WhatsApp cá nhân.

---

## 2. Mô hình dữ liệu (`01-buyer`)

Toàn bộ lược đồ lõi dùng chung và Module 1 được quản lý trong **1 tệp migration hợp nhất duy nhất**: `backend/alembic/versions/20261222_0001_module1_core_and_buyer.py`. Tuân thủ [db-conventions.md](../../shared/db-conventions.md).

### 2.1. Tầng 1 — Dữ liệu chủ doanh nghiệp (`buyer_masters`)

| Bảng | Mục đích & Trường khóa chính | Chỉ mục / Ràng buộc & Bảo vệ PG16 |
|---|---|---|
| `buyer_masters` | Golden Record doanh nghiệp toàn công ty: `id`, `master_buyer_code` (`VD-BM000001`, sequence `seq_buyer_master_code`), `legal_name`, `trading_name`, `abbreviated_name`, `display_name` (ưu tiên `Trading → Legal → Abbreviated`), `normalized_company_name`, `country_code`, `market_region_id` (snapshot), `city_state_province`, `detailed_address`, `website`, `normalized_domain`, `buyer_type`, `buyer_type_other_detail`, `verification_status` (`unverified` \| `verified`), `verified_by_user_id`, `verified_at`, `is_merged`, `merged_into_master_id`, `version` (Optimistic Locking), audit columns. | `CHECK` tối thiểu 1 tên công ty & bắt buộc chi tiết khi `buyer_type = 'other'`; partial unique `uq_buyer_masters_normalized_domain` và `uq_buyer_masters_norm_name_country` (`WHERE is_merged IS FALSE`); GIN `ix_buyer_masters_trgm_names` trên `fn_normalize_search_text(...)`; trigger cấm sửa `master_buyer_code` & cấm `DELETE`. |
| `buyer_master_code_aliases` | Bảo toàn mã Master cũ sau hợp nhất tầng Master: `id`, `master_id`, `legacy_master_buyer_code` (UNIQUE), `source_master_id`, `merged_at`, `merged_by_user_id`. | `ix_buyer_master_code_aliases_master_id`; trigger cấm `DELETE`. |
| `buyer_master_edit_history` | Nhật ký bất biến mọi lần cập nhật Golden Record, đồng bộ Master độc quyền và sự kiện hợp nhất Master: `id`, `buyer_master_id`, `before_data`, `after_data`, `change_reason`, `acted_by_user_id`, `acted_at`. | `ix_buyer_master_edit_history_master_time`; trigger append-only cấm `UPDATE` & `DELETE`. |

*(Bảng `buyer_master_code_sequences` hỗ trợ phát sinh mã dự phòng khi chạy kiểm thử SQLite.)*

### 2.2. Tầng 2 — Hồ sơ khai thác theo phòng & Liên hệ riêng phòng

| Bảng | Mục đích & Trường khóa chính | Chỉ mục / Ràng buộc & Bảo vệ PG16 |
|---|---|---|
| `buyers` | Hồ sơ khai thác độc lập của phòng (khóa liên kết xuyên suốt sang `02-opportunity` & `05-export-order`): `id`, `buyer_master_id` (`NOT NULL FK -> buyer_masters.id`), `buyer_code` (`VD-B000001`, sequence `seq_buyer_code`), `department_id` (khóa phân vùng), các trường định danh công ty riêng phòng (`legal_name`, `trading_name`, `abbreviated_name`, `display_name`, `country_code`, `market_region_id`, `city_state_province`, `detailed_address`, `website`, `normalized_domain`, `buyer_type`, `buyer_type_other_detail`), `buyer_source`, `buyer_source_other_detail`, `status` (mặc định `newly_recorded`), `special_classification`, `potential_level`, `assignment_status`, `owner_user_id`, `is_merged`, `merged_into_buyer_id`, `last_interaction_at`, `last_substantive_interaction_at`, `next_action_due_date`, audit columns. | `CHECK` tối thiểu 1 tên, bắt buộc chi tiết khi `source/type = 'other'`; partial unique `uq_buyers_master_department (buyer_master_id, department_id) WHERE is_merged IS FALSE`; chỉ mục `ix_buyers_master_id`, `ix_buyers_dept_status`, `ix_buyers_dept_owner`, `ix_buyers_dept_country`, `ix_buyers_normalized_domain`, GIN `ix_buyers_trgm_names`; trigger cấm sửa `buyer_code` & cấm `DELETE`. |
| `buyer_code_aliases` | Bảo toàn mã `VD-B...` cũ sau hợp nhất nội bộ phòng (`buyer_id`, `legacy_buyer_code`, `source_buyer_id`). | `uq_buyer_code_aliases_legacy_buyer_code`, `ix_buyer_code_aliases_buyer_id`. |
| `buyer_product_interests` | Nhóm sản phẩm quan tâm riêng theo phòng (`PK (buyer_id, product_group_id)`). | Liên kết nhiều-nhiều với `product_groups`. |
| `buyer_contacts` | Người liên hệ riêng tuyệt đối theo phòng: `id`, `buyer_id`, `department_id`, `contact_name`, `job_title`, `email`, `email_normalized`, `phone`, `whatsapp`, `is_primary`, `is_active`. | Partial unique `uq_buyer_contacts_one_primary (buyer_id) WHERE is_primary AND is_active`; kiểm tra tầng nghiệp vụ bắt buộc ≥ 1 kênh liên hệ & chặn trùng `email_normalized` trong cùng Buyer / cùng phòng; trigger cấm `DELETE`. |
| `buyer_primary_contact_history` | Lịch sử đổi `Primary Contact` (`buyer_id`, `previous_contact_id`, `new_contact_id`, `changed_by_user_id`, `changed_at`, `reason`). | Trigger append-only cấm `UPDATE` & `DELETE`. |

### 2.3. Phân công, Trạng thái, Tiềm năng, Hoạt động & Next Action

- **`buyer_assignment_history`:** Toàn bộ lịch sử tạo mới, phân công, điều chuyển, thu hồi ưu tiên, nghỉ việc và chuyển phòng (`event_type`, `previous_owner_user_id`, `new_owner_user_id`, `reason`, `acted_by_user_id`, `acted_at`). Bảo vệ append-only.
- **`buyer_status_requests` & `buyer_status_history`:** Luồng đề xuất và phê duyệt cho `paused`, `stopped`, `restore_status`, `special_classification` (`not_qualified` / `inactive_business`), và `restore_special_classification`; lịch sử trạng thái bảo vệ append-only.
- **`buyer_potential_proposals` & `buyer_potential_history`:** Đề xuất 4 tiêu chí đánh giá và lịch sử duyệt/gán trực tiếp mức `A/B/C`; lịch sử bảo vệ append-only.
- **`buyer_activities` & `buyer_activity_edit_history`:** Ghi nhận 1 lần theo chuẩn **8 loại tương tác** (`email`, `whatsapp`, `phone_call`, `online_meeting`, `physical_meeting`, `quotation_follow_up`, `negotiation`, `other`), `activity_scope` (`buyer_level` | `opportunity_level`), `interaction_quality` (`ordinary` | `substantive`), `occurred_at <= now()`, `summary`, `result`, hỗ trợ đính kèm tệp qua bảng dùng chung `attachments`. `buyer_activities` cấm `DELETE`; `buyer_activity_edit_history` bảo vệ append-only.
- **`buyer_next_actions`:** Nhắc việc chăm sóc (`action_description`, `due_date`, `status`, `completed_at`, `completion_result`, `reschedule_count`, `last_reschedule_reason`, `previous_due_date`). Cấm `DELETE`.
- **`outlook_sync_states` & `outlook_unmatched_emails`:** Hạ tầng dữ liệu dự phòng cho giai đoạn triển khai tích hợp Microsoft 365 Outlook.

### 2.4. Trùng lặp, Nhập/Xuất dữ liệu, Cảnh báo & Chỉ tiêu KPI

- **`buyer_duplicate_flags`:** Lưu 2 tầng cờ tách biệt:
  - `scope = 'intra_department'` (`buyer_a_id`, `buyer_b_id`, `department_a_id`, `department_b_id`): nghi trùng mờ trong cùng phòng kinh doanh để Trưởng phòng xác minh/hợp nhất.
  - `scope = 'master_level'` (`master_a_id`, `master_b_id`): nghi trùng mờ giữa 2 bản ghi `buyer_masters` để Giám đốc xác minh/hợp nhất.
- **`buyer_import_jobs` & `buyer_import_rows`:** Quản lý phiên nhập Excel theo phòng, xem trước, dòng lỗi, trùng nội bộ phòng/cùng tệp, hướng xử lý (`pending` | `create_new` | `skip` | `verified_update`), và xác nhận chính thức của Trưởng phòng (`confirmed_by_dept_mgr_id`).
- **`export_logs`:** Nhật ký xuất báo cáo Excel/PDF và xuất dữ liệu Buyer (kèm `delegation_grant_id`, phạm vi lọc, số dòng). Bảo vệ append-only.
- **`alerts` & `alert_history`:** Hệ thống cảnh báo 4 cấp chuyển cấp trên cùng 1 bản ghi (`buyer_unattended`, `next_action_due_soon`, `next_action_overdue`, `priority_risk`, `churn_risk`, `duplicate_intra_dept`, `duplicate_master_level`, `buyer_pending_reassignment`, ...). `alert_history` bảo vệ append-only.
- **Chỉ tiêu KPI lợi nhuận 3 tầng (USD):** Quản trị động trong `system_settings` (`key = 'kpi.profit_targets_usd'`) theo 4 cấp (`sales_rep`, `department`, `sales_group`, `company`) và kỳ (`month`, `quarter`, `year`), phân quyền độc quyền cho Giám đốc / Trợ lý toàn quyền công ty.

---

## 3. Phân quyền và cô lập dữ liệu

Mọi API đều thực thi kiểm tra phân quyền và phân vùng dữ liệu trực tiếp trong tầng SQL/Service dựa trên `AccessContext` (xem chi tiết tại [auth-rbac.md](../../shared/auth-rbac.md)):

| Vai trò | Phạm vi Tầng 1 (`buyer_masters`) | Phạm vi Tầng 2 (`buyers`, `contacts`, `activities`, ...) | Giới hạn bắt buộc |
|---|---|---|---|
| **`sales_rep`** | **Ẩn tuyệt đối (`403` toàn bộ `/buyer-masters/*`; `NULL` trên mọi DTO/Excel)** | Chỉ hồ sơ `buyers` đang gán cho mình (`department_id = mine AND owner_user_id = me AND is_merged = FALSE`) | Mất quyền xem ngay khi bị điều chuyển/thu hồi; không thấy Buyer chưa phân công; truy cập ID ngoài phạm vi trả `404`; không tự chọn `no_action_required` trên cảnh báo. |
| **`dept_manager`** | **Ẩn tuyệt đối (`403` toàn bộ `/buyer-masters/*`; `NULL` trên mọi DTO/Excel)** | Toàn bộ hồ sơ `buyers` trong phòng mình (`department_id = mine`) | Tự chăm sóc, phân công, điều chuyển, phê duyệt, nhập Excel & hợp nhất trùng trong phòng; không xem phòng khác; không chuyển Buyer sang phòng khác. |
| **`group_manager`** | **Quan sát trong phạm vi nhóm:** `/multi-department`, `/{mid}/overview`, `/{mid}/edit-history` (`404` nếu Master ngoài nhóm; ẩn danh tác nhân/lý do từ nhóm khác) | Toàn bộ hồ sơ `buyers` thuộc các phòng trong nhóm mình | Tạo Buyer chỉ chuyển giao trực tiếp cho Trưởng phòng cùng nhóm (không tự chăm sóc/sửa Buyer); không sửa/xác minh/hợp nhất Master; không chuyển phòng hay phân công lại nhân viên phòng khác. |
| **`director`** | **Toàn quyền quản trị tầng Master:** tìm kiếm toàn bộ danh mục, xem `multi-department` & Master 360°, sửa Golden Record, xác minh `verified`, rà soát `master_level`, hợp nhất Master | Toàn công ty (tất cả phòng kinh doanh) | Duy nhất có quyền cấp/sửa/thu hồi Ủy quyền Trợ lý Giám đốc (`delegation_grants`), thiết lập KPI lợi nhuận 3 tầng & chính sách xuất dữ liệu. |
| **`director_assistant`** | Mặc định **không có quyền (`403`)**. Khi có grant hoạt động: quan sát Master trong đúng phạm vi được cấp; chỉ được quản trị sửa/xác minh/hợp nhất Master khi có `full_director_authority` phạm vi **`company`** | Đúng phạm vi nhóm/phòng, loại báo cáo & thời hạn ghi trong `delegation_grants` | Truy vết kép `actor_user_id` + `delegation_grant_id`; tự động khóa ngay khi hết hạn hoặc bị thu hồi. |
| **`it_admin`** | **Bị chặn hoàn toàn (`403`)** | **Bị chặn hoàn toàn (`403`)** khỏi mọi trang, API nghiệp vụ, nhập/xuất Excel & nhật ký dữ liệu kinh doanh | Chỉ quản trị tài khoản/nhân sự, cơ cấu Nhóm–Phòng, danh mục dùng chung, tham số kỹ thuật, sao lưu/phục hồi và **chỉ nhật ký kỹ thuật** (`shared-auth`, `shared-catalogs`, `system`); không có quyền quản trị `delegation_grants`. |

---

## 4. Chi tiết luồng nghiệp vụ

### 4.1. Tạo & Chỉnh sửa hồ sơ phòng — Đối khớp ngầm tầng Master
1. **Tạo Buyer phòng (`POST /api/v1/buyers`):**
   - Bắt buộc ≥ 1 tên công ty (`legal_name`, `trading_name`, `abbreviated_name`), `country_code` (tự suy `market_region_id`), `buyer_source` (chọn `other` bắt buộc chi tiết). `buyer_type` tùy chọn (chọn `other` bắt buộc chi tiết).
   - Kiểm tra trùng rõ ràng **trong cùng phòng** (`normalized_domain`, `(normalized_company_name, country_code)`, hoặc `email_normalized` của Contact ban đầu) → trùng trả `409 DUPLICATE_BUYER_INTRA_DEPARTMENT` (với `sales_rep` không lộ mã/tên người phụ trách).
   - **Đối khớp ngầm tầng Master:** Tìm Master chưa hợp nhất khớp `normalized_domain` hoặc `(normalized_company_name, country_code)`:
     - Nếu có Master sẵn: gắn ngầm `buyer.buyer_master_id = matched_master.id` (vẫn bảo toàn nguyên thông tin phòng tự nhập trên `buyers`, không sửa `buyer_masters`).
     - Nếu chưa có: tự sinh ngầm `buyer_masters` (`VD-BM...`, `unverified`) và quét nghi trùng mờ (`≥ 0.75` + cùng quốc gia) để tạo cờ `master_level` + cảnh báo `duplicate_master_level` cho Giám đốc.
   - Quyền phụ trách ban đầu: `sales_rep` tự sở hữu; `dept_manager` tự chăm sóc, giao nhân viên cùng phòng hoặc để `unassigned`; `group_manager` bắt buộc chọn phòng trong nhóm và chuyển giao trực tiếp cho Trưởng phòng của phòng đó.
2. **Chỉnh sửa Buyer phòng (`PATCH /api/v1/buyers/{id}`):**
   - Cấp phòng tự do chỉnh sửa toàn bộ thông tin trên hồ sơ `buyers` của phòng mình (kiểm tra trùng cứng nội bộ phòng và Optimistic Locking `expected_updated_at`).
   - Nếu Master đang gắn chỉ thuộc **duy nhất 1 phòng (`active_department_count <= 1`) và chưa `verified`**: nếu thông tin mới khớp chính xác 1 Master sẵn có khác (`other_master`) mà phòng chưa có hồ sơ, hệ thống chuyển liên kết sang `other_master` và tự động hợp nhất Master cũ rỗng vào `other_master`; ngược lại cập nhật 1 chiều lên Master hiện tại kèm ghi `buyer_master_edit_history`.
   - Nếu Master đang có `≥ 2` phòng khai thác hoặc đã `verified`: thay đổi chỉ lưu trên `buyers` của phòng, không tác động tới `buyer_masters` hay phòng khác.
3. **Contact riêng phòng & Product Interest:**
   - Contact bắt buộc `contact_name` và ≥ 1 kênh (`email`/`phone`/`whatsapp`); Contact đầu tiên tự là `Primary Contact`; chặn trùng Email giữa 2 Contact hoạt động trên cùng Buyer hoặc giữa 2 Buyer trong cùng phòng; đổi Contact chính giữ nguyên Contact cũ và lưu lịch sử.
   - Một Buyer phòng chọn nhiều `Product Interest`; việc gắn nhóm sản phẩm không tự tạo Opportunity.

### 4.2. Quản trị Golden Record & Hợp nhất tầng Master (Chỉ cấp điều hành)
1. **Chuẩn hóa Golden Record (`PATCH /api/v1/buyer-masters/{mid}`) & Xác minh (`POST /verify`):**
   - Dành riêng cho Giám đốc và Trợ lý có `full_director_authority` phạm vi `company`.
   - Bắt buộc nhập lý do chỉnh sửa, ghi `buyer_master_edit_history` và `audit_logs`. Thay đổi trên `buyer_masters` **không ghi đè xuống các trường công ty trên bảng `buyers` của từng phòng**.
   - Đánh dấu `verified` bảo vệ Golden Record đã chuẩn hóa khỏi đồng bộ 1 chiều từ hồ sơ phòng độc quyền.
2. **Hợp nhất tầng Master (`POST /api/v1/buyer-masters/merge`):**
   - Kiểm tra xung đột: nếu tồn tại bất kỳ phòng nào đang có đồng thời 2 hồ sơ chưa hợp nhất thuộc cả Master nguồn và Master đích → chặn **`409 MASTER_MERGE_INTRA_DEPT_CONFLICT`** (kèm danh sách phòng xung đột) để Trưởng phòng gộp nội bộ trước.
   - Trong cùng transaction: lưu `legacy_master_buyer_code` vào `buyer_master_code_aliases`, đánh dấu Master nguồn `is_merged = TRUE`, chuyển `buyers.buyer_master_id` của các phòng sang Master chính (**giữ nguyên 100% thông tin phòng, `buyer_code`, Contact, Activity, Opportunity, Order**), ghi nhận sự kiện hợp nhất append-only vào `buyer_master_edit_history` (lịch sử hiển thị gộp xuyên chuỗi qua `buyer_master_code_aliases.source_master_id`), và tự động đóng cờ `master_level` + cảnh báo `duplicate_master_level`.
3. **Dọn Master mồ côi khi hợp nhất nội bộ phòng (`POST /api/v1/buyers/merge`):**
   - Khi Trưởng phòng hợp nhất 2 hồ sơ phòng trỏ về 2 Master khác nhau (`M2 → M1`): nếu `M2` còn `0` phòng hoạt động và chưa `verified`, hệ thống tự động hợp nhất sạch `M2 → M1` (bảo toàn alias); nếu `M2` đã `verified`, giữ nguyên `M2` và ghi cờ `master_level` cho Giám đốc quyết định.

### 4.3. Phân công, Nhắc việc ưu tiên & Biến động nhân sự
- Buyer `unassigned` chỉ hiển thị với Trưởng phòng để phân công; nhân viên không tự nhận.
- Cảnh báo *"nguy cơ mất quyền ưu tiên khai thác"* (quá `30` ngày chưa có tương tác thực chất) chỉ nhằm nhắc việc nhân viên và báo Trưởng phòng theo dõi — **tuyệt đối không tự động chuyển Buyer**.
- Điều chuyển (`reassign`) hoặc thu hồi (`revoke_priority`) trong phòng do Trưởng phòng thực hiện thủ công kèm lý do, lưu lịch sử, thu hồi quyền xem của nhân viên cũ ngay lập tức, bảo toàn 100% Contact/Activity và bàn giao Next Action đang mở.
- **Nhân viên nghỉ việc / chuyển phòng:** Khóa tài khoản / cập nhật phòng theo thông báo chính thức → tăng `token_version` thu hồi phiên tức thời → chuyển toàn bộ Buyer ở phòng cũ sang `pending_reassignment` (`owner_user_id = NULL`, giữ nguyên `department_id` cũ & toàn bộ lịch sử) và gửi thông báo Trưởng phòng cũ phân công lại.
- **Trưởng phòng / Trưởng nhóm nghỉ việc / chuyển vị trí:** Bắt buộc thực hiện bàn giao Buyer và đầu mối quản lý cho người kế nhiệm trước khi khóa tài khoản; trường hợp đột xuất chuyển `pending_reassignment` và chuyển tiếp cảnh báo lên cấp quản lý kế tiếp.

### 4.4. Trạng thái Buyer, Phân loại đặc biệt & Tiềm năng A/B/C
- **4 trạng thái vận hành đầu** (`newly_recorded`, `approaching`, `developing_relationship`, `has_opportunity`): Nhân viên phụ trách hoặc Trưởng phòng cập nhật trực tiếp kèm lý do và ghi lịch sử.
- **2 trạng thái cần duyệt (`paused`, `stopped`) & Khôi phục (`restore_status`):** Nhân viên gửi đề xuất kèm lý do chờ Trưởng phòng duyệt; Trưởng phòng có thể xác nhận trực tiếp (kể cả Buyer tự chăm sóc). Nhân viên không được tự mở lại Buyer đang ở `paused`/`stopped`, phải gửi đề xuất `restore_status`. Từ chối bắt buộc nhập lý do + thông báo ngược; nhân viên có quyền hủy yêu cầu đang `pending`. Buyer đã duyệt `paused`/`stopped` được miễn Next Action và tự đóng cảnh báo Next Action.
- **Phân loại đặc biệt (`not_qualified`, `inactive_business`):** Chạy song song trên cột `special_classification`, cần Trưởng phòng xác nhận, **miễn Next Action**, lưu lịch sử và cho phép khôi phục về `NULL`.
- **Tiềm năng `A/B/C`:** Mặc định `NULL`. Nhân viên đề xuất theo 4 tiêu chí (nguồn `alibaba`/`tradesparq` đề xuất mức `A` bắt buộc có bằng chứng nhu cầu thực tế); Trưởng phòng duyệt, điều chỉnh hoặc gán trực tiếp kèm lý do & lịch sử.

### 4.5. Hoạt động chăm sóc & Next Action
- **8 loại tương tác chuẩn:** `email`, `whatsapp`, `phone_call`, `online_meeting`, `physical_meeting`, `quotation_follow_up`, `negotiation`, `other`. Ghi 1 lần cho `buyer_level` hoặc `opportunity_level`, hỗ trợ đính kèm tệp, cho phép sửa kèm lý do (lưu `buyer_activity_edit_history`), cấm xóa cứng.
- **`Ordinary` vs `Substantive`:** Thư/tin nhắn gửi đi chưa có phản hồi hoặc cuộc gọi không liên lạc được không tính là thực chất; Trưởng phòng có quyền kiểm tra và điều chỉnh phân loại kèm lý do.
- **Next Action (`Asia/Ho_Chi_Minh`, `UTC+7`):** Bắt buộc có ít nhất 1 `Next Action` đang mở cho Buyer đang theo đuổi (miễn cho `paused`, `stopped`, `not_qualified`, `inactive_business`). Hoàn thành nhập kết quả; dời lịch bắt buộc nhập lý do. Celery quét hằng ngày nhắc trước hạn (`1` ngày), đến hạn và cảnh báo quá hạn (`2` ngày).

### 4.6. Tìm kiếm, Chống trùng 2 tầng & Quan sát đa phòng
- **Tìm kiếm hồ sơ phòng (`GET /api/v1/buyers`):** Hỗ trợ `Buyer Code` (kể cả mã cũ sau hợp nhất trong phòng), tên công ty, `Contact (Name/Email/Phone)`, website (và `Master Buyer Code` / mã Master cũ đối với cấp Quản trị), tìm gần đúng & không dấu tiếng Việt (`fn_normalize_search_text` + `pg_trgm`), lọc đa tiêu chí, cưỡng chế phạm vi quyền (trả `404` ngoài phạm vi).
- **Chống trùng nội bộ phòng (`intra_department`):** Chặn cứng `409 DUPLICATE_BUYER_INTRA_DEPARTMENT` khi trùng rõ ràng trong cùng phòng; cảnh báo nghi trùng mờ (`≥ 0.75` + cùng quốc gia) để Trưởng phòng xác minh và hợp nhất thủ công (`POST /api/v1/buyers/merge`, bảo toàn `buyer_code_aliases`).
- **Chống trùng & Quan sát tầng Master:** Tự động đối khớp ngầm trùng rõ ràng giữa các phòng mà không tạo cờ trùng nhiễu; quét nghi trùng mờ `master_level` cho Giám đốc rà soát/hợp nhất; Trưởng nhóm (trong nhóm) và Giám đốc (toàn công ty) quan sát chính xác doanh nghiệp có `≥ 2` phòng khai thác qua `GET /api/v1/buyer-masters/multi-department` và `Master Buyer 360°`.

### 4.7. Vòng đời, Nguy cơ mất giao dịch & Hồ sơ 360°
- **Vòng đời tự tính** (từ đơn hàng thành công đã xác nhận & chưa hủy qua `OrderHistoryReadPort`): `Buyer mới` (`0` đơn), `Buyer giao dịch 1 lần` (`= 1` đơn), `Buyer tái giao dịch` (`≥ 2` đơn); `Số đơn tái giao dịch = max(0, Tổng đơn thành công - 1)`.
- **Nguy cơ mất giao dịch:** Quét ngày đơn hàng thành công gần nhất theo `UTC+7`; quá ngưỡng cấu hình (`180` ngày) phát cảnh báo nhắc Nhân viên & Trưởng phòng chăm sóc lại (không tự kết luận đã mất).
- **Hồ sơ Buyer 360° phòng (`GET /api/v1/buyers/{id}/profile-360`):** 6 khối chuẩn (`Company Information`, `Contacts`, `Classification & Potential`, `Activity History & Next Actions`, `Opportunities`, `Order History`), hiển thị trạng thái rỗng rõ ràng khi chưa có dữ liệu liên module.
- **Tổng quan Master Buyer 360° (`GET /api/v1/buyer-masters/{mid}/overview`):** Dành cho Trưởng nhóm (trong nhóm) và Giám đốc (toàn công ty), tổng hợp số phòng, Opportunity, số đơn hàng, tổng `Actual Order Profit (USD)` không đếm trùng, mã Master cũ và lịch sử chỉnh sửa Master.

### 4.8. Dashboard KPI 3 tầng & 6 nhóm Báo cáo
- **KPI lợi nhuận (USD) 3 tầng:** `KPI Thực đạt (USD)` = Tổng `Actual Order Profit (USD)` đã xác nhận của các đơn hàng thành công trong kỳ (không tính trùng), liên kết từ Nhân viên → Phòng (Trưởng phòng) → Văn phòng 7 phòng (Trưởng nhóm) → Toàn công ty (Giám đốc).
- **Dashboard hợp nhất (`/dashboard` — `GET /api/v1/dashboard/unified`):** 4 góc nhìn theo vai trò (`sales_rep`, `dept_manager`, `group_manager`, `director`), bổ sung chỉ số `Master duy nhất` & `Đa phòng` ở góc nhìn Trưởng nhóm và Giám đốc.
- **6 nhóm Báo cáo (`GET /api/v1/reports/{report_type}`):**
  1. `Buyer Database` *(tổng hồ sơ phòng + `unique_master_buyers` cho cấp quản trị, phân bổ Quốc gia/Khu vực/Nguồn/Loại/Nhóm SP)*
  2. `Buyer Development` *(Buyer mới, tương tác thực chất, phễu 6 trạng thái + phân loại đặc biệt)*
  3. `Buyer Ownership` *(phân công / chưa phân công / chờ phân công lại / điều chuyển)*
  4. `Buyer Potential` *(phân bổ `A / B / C / Chưa phân loại`, tỷ lệ duyệt/điều chỉnh)*
  5. `Customer Retention` *(phân nhóm loại trừ `0` / `= 1` / `≥ 2` đơn, nguy cơ mất giao dịch)*
  6. `Buyer Performance` *(đơn hàng thành công, `Actual Order Profit (USD)`, tiến độ KPI lợi nhuận)*
- Hỗ trợ kỳ chuẩn (`today`, `this_week` đầu tuần Thứ Hai, `this_month`, `this_quarter`, `this_year`, `custom`) theo `UTC+7`, so sánh kỳ trước, xuất Excel (chống Formula Injection; ẩn cột `"Master Buyer Code"` với cấp phòng) & PDF qua Celery, ghi `export_logs` & `audit_logs`.

### 4.9. Nhập dữ liệu Buyer từ Excel theo từng phòng
1. Tải tệp `.xlsx` (≤ `10 MB`, ≤ `5.000 dòng`, chống Zip Bomb/XXE) theo mẫu 18 cột phòng (`TEMPLATE_COLUMNS`, không có cột mã Master). `it_admin` bị chặn `403`.
2. Hệ thống kiểm tra trường bắt buộc, người phụ trách cùng phòng, quét trùng **trong nội bộ phòng** và **trong cùng tệp** (chuẩn hóa khoảng trắng/chữ hoa/tên hiển thị).
3. Màn hình **Xem trước (Preview)** không hiển thị bất kỳ dữ liệu Master hay phòng khác nào: dòng lỗi bỏ qua & cho tải tệp lỗi; dòng trùng nội bộ/cùng tệp chặn `create_new`, buộc chọn `skip` hoặc `verified_update` (bổ sung trường trống, đồng bộ lịch sử Master nếu hồ sơ độc quyền chưa `verified`); dòng hợp lệ mặc định `create_new`.
4. **Trưởng phòng xác nhận chính thức (`confirm`)** mới ghi dữ liệu vào phòng và tự động đối khớp ngầm tầng Master, ghi đầy đủ `buyer_import_jobs`, `buyer_import_rows`, `audit_logs`.

### 4.10. Cảnh báo & Chuyển cấp Escalation 4 cấp
- Chuyển cấp theo chuỗi `sales_rep → dept_manager → group_manager → director` theo ngưỡng động (`1 / 2 / 5 / 7` ngày) trên **cùng 1 bản ghi `alerts`**, ghi đầy đủ `alert_history`.
- Tự động chuyển `completed` khi điều kiện vi phạm chấm dứt; khóa sửa sau khi đóng (`completed` / `no_action_required`).
- Chỉ cấp quản lý từ **Trưởng phòng trở lên** được chọn `no_action_required` (bắt buộc nhập lý do); không bao giờ tự động thay đổi người phụ trách Buyer.

---

## 5. Tổng quan REST API (`01-buyer`)

Tuân thủ [api-conventions.md](../../shared/api-conventions.md):

| Nhóm chức năng | Endpoint chính |
|---|---|
| Quản trị Master Buyer *(chỉ cấp Quản trị)* | `GET /api/v1/buyer-masters/search`, `GET/PATCH /api/v1/buyer-masters/{mid}`, `POST /api/v1/buyer-masters/{mid}/verify`, `POST /api/v1/buyer-masters/merge`, `GET /api/v1/buyer-masters/multi-department`, `GET /api/v1/buyer-masters/{mid}/overview`, `GET /api/v1/buyer-masters/{mid}/edit-history` |
| Hồ sơ Buyer phòng & 360° | `GET/POST /api/v1/buyers`, `GET/PATCH /api/v1/buyers/{id}`, `GET /api/v1/buyers/{id}/profile-360` |
| Người liên hệ (Contacts) | `GET/POST /api/v1/buyers/{id}/contacts`, `PATCH /api/v1/buyers/{id}/contacts/{cid}`, `POST /api/v1/buyers/{id}/contacts/{cid}/set-primary`, `GET /api/v1/buyers/{id}/primary-contact-history` |
| Phân công & Điều chuyển | `POST /api/v1/buyers/{id}/assign`, `POST /api/v1/buyers/{id}/reassign`, `POST /api/v1/buyers/{id}/revoke-priority`, `GET /api/v1/buyers/{id}/assignment-history` |
| Trạng thái & Tiềm năng | `POST /api/v1/buyers/{id}/status`, `POST /api/v1/buyers/{id}/status-requests`, `POST /api/v1/buyer-status-requests/{req_id}/decide`, `POST /api/v1/buyers/{id}/potential-proposals`, `POST /api/v1/buyer-potential-proposals/{pid}/decide` |
| Hoạt động & Next Action | `GET/POST /api/v1/buyers/{id}/activities`, `PATCH /api/v1/buyer-activities/{aid}`, `PATCH /api/v1/buyer-activities/{aid}/quality`, `GET /api/v1/buyer-activities/{aid}/edit-history`, `GET/POST /api/v1/buyers/{id}/next-actions`, `POST /api/v1/next-actions/{nid}/complete`, `POST /api/v1/next-actions/{nid}/reschedule` |
| Trùng lặp & Hợp nhất | `GET /api/v1/buyer-duplicates`, `POST /api/v1/buyer-duplicates/scan`, `POST /api/v1/buyer-duplicates/{fid}/dismiss`, `POST /api/v1/buyers/merge` |
| Nhập / Xuất Excel | `GET /api/v1/buyer-imports/template`, `POST /api/v1/buyer-imports`, `GET /api/v1/buyer-imports/{jid}/preview`, `PATCH /api/v1/buyer-imports/{jid}/rows/{rid}`, `POST /api/v1/buyer-imports/{jid}/confirm`, `POST /api/v1/buyers/export`, `POST /api/v1/buyers/export-jobs` |
| Dashboard, Báo cáo & KPI | `GET /api/v1/dashboard/unified`, `GET /api/v1/reports/{report_type}`, `POST /api/v1/reports/{report_type}/export`, `GET/PUT /api/v1/admin/kpi-targets` |
| Cảnh báo & Escalation | `GET /api/v1/alerts`, `POST /api/v1/alerts/sweep`, `PATCH /api/v1/alerts/{aid}/status`, `GET /api/v1/alerts/{aid}/history` |
| Hạ tầng Auth, HR & Quản trị | `POST /api/v1/auth/entra/callback`, `POST /api/v1/auth/local/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/users/{uid}/offboard`, `POST /api/v1/users/{uid}/transfer-department`, `GET/POST/PATCH /api/v1/delegation-grants`, `GET/POST/PATCH /api/v1/admin/*`, `GET /api/v1/audit-logs` |

---

## 6. Giao tiếp liên module (Public Service & Read Ports)

### 6.1. Public Service do `01-buyer` cung cấp (`BuyerPublicService`)
Đặt tại `backend/app/modules/buyer/public_service.py` (cấm module khác đọc/JOIN trực tiếp bảng của `01-buyer`). Mọi module liên kết (`02-opportunity`, `05-export-order`, `08-executive-report`) tham chiếu `buyer_id = buyers.id` để giữ nguyên phân vùng phòng:
- `get_buyer_summary(db, buyer_id, ctx) -> BuyerSummaryDTO` — xác thực phân quyền phòng, tự giải mã hồ sơ đã hợp nhất; chỉ điền `buyer_master_id` & `master_buyer_code` khi `can_observe_master(ctx) == True` (`None` cho cấp phòng).
- `get_buyers_batch(db, buyer_ids, ctx) -> dict[UUID, BuyerSummaryDTO]` — nạp hàng loạt chống N+1.
- `get_buyer_master_summary(db, master_id, ctx) -> BuyerMasterPublicDTO` — kiểm tra quyền quan sát Master, giải chuỗi hợp nhất nhiều chặng qua `resolve_canonical_master`, kiểm tra phạm vi nhóm/phòng (`404` ngoài phạm vi).
- `get_primary_contact`, `verify_buyer_belongs_to_department`, `on_opportunity_created`, `record_opportunity_activity`, `handle_employee_offboarding_or_transfer`.

### 6.2. Read Ports `01-buyer` tiêu thụ
Đặt tại `backend/app/modules/buyer/ports.py`, kết nối trực tiếp tới `OpportunityPublicService` (`02-opportunity`) và `ExportOrderPublicService` (lõi `05-export-order`) khi khởi động ứng dụng (có `Empty*ReadPort` dự phòng cho kiểm thử cô lập):
- **`OpportunityReadPort`:** `get_buyer_opportunities`, `get_pipeline_metrics`, `get_stalled_opportunities`.
- **`OrderHistoryReadPort`:** `get_buyer_order_history`, `get_buyer_lifecycle_counts`, `get_churn_risk_candidates`, `get_business_performance_metrics`.

---

## 7. Yêu cầu phi chức năng

- **Web Responsive:** Hỗ trợ đầy đủ desktop và thiết bị di động từ `360px` trở lên, tuân thủ [ui-design-system.md](../../shared/ui-design-system.md).
- **Bảo mật & Toàn vẹn dữ liệu:** Phân vùng `department_id` & cô lập tầng Master thực thi ở tầng SQL/Service; trả `404` đồng nhất chống IDOR; Optimistic Locking (`409`); thu hồi phiên tức thời qua `token_version`; mã `VD-BM...` & `VD-B...` bất biến; cấm xóa cứng toàn bộ dữ liệu nghiệp vụ và lịch sử bằng PostgreSQL trigger; sao lưu/phục hồi mục tiêu **RPO ≤ 24 giờ, RTO ≤ 4 giờ**.
- **Độ chính xác & Hiệu năng:** Tiền tệ/tỷ giá/KPI dùng `Decimal` + `NUMERIC(18,4)` (serialize chuỗi trên JSON/Excel); phân trang mặc định `20` bản ghi/trang; múi giờ nghiệp vụ `Asia/Ho_Chi_Minh (UTC+7)`, đầu tuần Thứ Hai; tìm kiếm gần đúng/không dấu đạt p95 `< 500ms`.

---

## 8. Tiêu chí nghiệm thu bắt buộc (6 nhóm Mục XXIV)

Trước khi đưa vào vận hành chính thức (go-live), hệ thống phải vượt qua kiểm thử tự động và nghiệm thu nghiệp vụ (có ký xác nhận của Giám đốc, đại diện Trưởng nhóm, đại diện Trưởng phòng và IT) trên đủ **6 nhóm tình huống**:

1. **Nhóm 1 — Quyền truy cập & Cô lập tầng Master:** `sales_rep`, `dept_manager`, `it_admin` và Trợ lý chưa ủy quyền bị chặn `403` trên toàn bộ `/api/v1/buyer-masters/*` và không nhận `buyer_master_id`/`master_buyer_code` trên mọi API/Excel; Sales chỉ xem hồ sơ được phân công; Dept Mgr chỉ xem phòng mình; Group Mgr chỉ quan sát Master thuộc phạm vi nhóm (`404` ngoài nhóm, ẩn danh `edit-history`, tạo Buyer chỉ chuyển giao Trưởng phòng); Trợ lý chỉ quản trị Master toàn công ty khi có `full_director_authority` phạm vi `company`; `it_admin` bị chặn `403` khỏi toàn bộ nghiệp vụ và nhật ký kinh doanh.
2. **Nhóm 2 — Đối khớp ngầm Master, Độc lập phòng & Đa phòng:** Nhiều phòng tự do tạo/sửa Buyer trong 1 bước, backend tự liên kết cùng `buyer_master_id` với `buyer_code` và Contact độc lập, không lộ phòng khác; chỉnh sửa Golden Record hoặc hợp nhất Master không ghi đè dữ liệu phòng; trùng rõ ràng cùng phòng bị chặn `409 DUPLICATE_BUYER_INTRA_DEPARTMENT`; hợp nhất nội bộ phòng tự dọn Master mồ côi `0` phòng chưa xác minh; hợp nhất tầng Master bảo toàn alias & `buyer_master_edit_history`, giải chuỗi nhiều chặng, tự đóng cảnh báo `duplicate_master_level` và chặn `409 MASTER_MERGE_INTRA_DEPT_CONFLICT`; lãnh đạo quan sát đa phòng qua `multi-department` và `Master 360°`.
3. **Nhóm 3 — Quyền điều chuyển & Biến động nhân sự:** Trưởng phòng phân công/điều chuyển trong phòng; cảnh báo ưu tiên chỉ nhắc việc, không tự chuyển Buyer; Trưởng nhóm bị chặn `403` khi chuyển phòng/gán nhân viên phòng khác; nhân sự nghỉ việc/chuyển phòng bị khóa tức thời, Buyer chuyển `pending_reassignment` tại đúng phòng cũ; quản lý nghỉ việc thực hiện bàn giao trước khi khóa tài khoản.
4. **Nhóm 4 — Quản lý hoạt động & Next Action:** Ghi nhận 8 loại tương tác 1 lần, sửa có lịch sử, cấm xóa cứng; phân biệt `ordinary` vs `substantive`; bắt buộc Next Action (miễn cho `paused`, `stopped`, `not_qualified`, `inactive_business`), tính quá hạn theo `UTC+7`; dời lịch & `no_action_required` (chỉ từ Trưởng phòng trở lên) bắt buộc lý do; tự đóng cảnh báo khi hết vi phạm.
5. **Nhóm 5 — Dashboard KPI 3 tầng, Báo cáo & Xuất dữ liệu:** 4 Dashboard và 6 nhóm báo cáo đúng phạm vi quyền, đúng kỳ (`UTC+7`, đầu tuần Thứ Hai) & so sánh kỳ trước, hiển thị `unique_master_buyers` chỉ cho cấp quản trị; xuất Excel (chống Formula Injection, ẩn cột Master với cấp phòng) & PDF theo `role_export_policies`, ghi đủ `export_logs` & `audit_logs`.
6. **Nhóm 6 — Toàn vẹn dữ liệu & Nhập Excel:** Không mất Contact/Activity/Next Action khi điều chuyển, đổi `Primary Contact`, hợp nhất phòng hay hợp nhất Master; mã `VD-BM...` & `VD-B...` bất biến; cấm xóa vĩnh viễn mọi cấp quyền; Import Excel 18 cột quét trùng nội bộ phòng & cùng tệp (chuẩn hóa), ẩn hoàn toàn Master khi xem trước, tự đối khớp ngầm lúc commit, không tự ghi đè, chỉ commit sau xác nhận của Trưởng phòng.

---

## 9. Nguồn đối chiếu
- [MODULE 1 QUẢN LÝ BUYER (BUYER MANAGEMENT).docx](<raw/MODULE 1 QUẢN LÝ BUYER (BUYER MANAGEMENT).docx>) — Phiên bản 1.2 (Mục I–XXV).
- [raci-governance.md](../../shared/raci-governance.md), [db-conventions.md](../../shared/db-conventions.md), [api-conventions.md](../../shared/api-conventions.md), [auth-rbac.md](../../shared/auth-rbac.md), [catalogs.md](../../shared/catalogs.md), [ui-design-system.md](../../shared/ui-design-system.md).
