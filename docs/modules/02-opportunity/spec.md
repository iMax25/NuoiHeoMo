# Đặc tả kỹ thuật Module 2 — Quản lý Cơ hội Kinh doanh (`02-opportunity`)

- **Mã module:** `02-opportunity`
- **Thư mục backend chính:** `backend/app/modules/opportunity/`
- **Thư mục backend lõi Order tối thiểu:** `backend/app/modules/export_order/` *(thuộc biên sở hữu bảng của `05-export-order`, triển khai lớp lõi tối thiểu phục vụ liên kết Order & Actual Order Profit ngay trong giai đoạn Module 2 để giữ nguyên biên dữ liệu về sau)*
- **Thư mục frontend:** `frontend/src/modules/02-opportunity/`
- **Tài liệu gốc:** [MODULE 2 QUẢN LÝ CƠ HỘI KINH DOANH (OPPORTUNITY MANAGEMENT).docx](<raw/MODULE 2 QUẢN LÝ CƠ HỘI KINH DOANH (OPPORTUNITY MANAGEMENT).docx>) — Phiên bản **1.1** (ngày **29/12/2026**)
- **Tài liệu dùng chung & phụ thuộc liên quan:**
  - [AGENTS.md](../../../AGENTS.md)
  - [raci-governance.md](../../shared/raci-governance.md)
  - [db-conventions.md](../../shared/db-conventions.md)
  - [api-conventions.md](../../shared/api-conventions.md)
  - [auth-rbac.md](../../shared/auth-rbac.md)
  - [catalogs.md](../../shared/catalogs.md)
  - [Đặc tả Module 1 — `01-buyer`](../01-buyer/spec.md)

---

## 1. Mục tiêu, nguyên tắc cốt lõi và phạm vi

### 1.1. Nguyên tắc quản trị xuyên suốt (Phần I & Phần IX)
> **Lợi nhuận kinh doanh là đích đến cuối cùng. Mọi quy trình, chức năng và dữ liệu của CRM phải đơn giản, thiết thực và hiệu quả để tạo ra hoặc bảo vệ kết quả lợi nhuận.**

Các ràng buộc bất biến khi triển khai Module 2:
1. **Hỗ trợ bán hàng thực tế:** Ưu tiên thao tác nhanh cho nhân viên phát triển cơ hội và chốt đơn; giảm tối đa trường bắt buộc lúc đầu, cho phép bổ sung từng bước theo tiến trình đàm phán.
2. **Phân vùng dữ liệu theo phòng kinh doanh (kiến trúc 2 tầng của Module 1):** Kế thừa tuyệt đối mô hình phân vùng logic theo `department_id` của Module 1; mọi Opportunity và Export Order tiếp tục gắn `buyer_id` tới **hồ sơ khai thác Buyer của phòng (`buyers.id`)** thuộc phòng kinh doanh tương ứng (không trỏ trực tiếp sang `buyer_masters.id` để giữ nguyên cô lập phòng và KPI 3 tầng), đồng thời nhận thêm `buyer_master_id` / `master_buyer_code` qua `BuyerPublicService` **chỉ cho cấp quản trị (Trưởng nhóm, Giám đốc, Trợ lý có ủy quyền)** — trả `NULL` cho Nhân viên và Trưởng phòng để bảo mật tuyệt đối tầng Master.
3. **Kiểm soát thương mại cốt lõi:** Báo giá bắt buộc được phê duyệt trước khi gửi Buyer; xác nhận `Won` bắt buộc dựa trên nhận đủ tiền `Deposit` (hoặc `Director Override` do Giám đốc — hoặc Trợ lý Giám đốc nếu được Giám đốc chủ động cấp rõ quyền này trong `delegation_grants` — phê duyệt).
4. **Kiểm soát lợi nhuận chính xác:** Phân biệt rõ `Estimated Profit` và `Actual Order Profit`; chi phí xuất khẩu bắt buộc được tính vào lợi nhuận; **cấm ghi nhận trùng lặp lợi nhuận** giữa các Opportunity hoặc phòng kinh doanh; mọi tính toán tiền tệ/tỷ giá/khối lượng dùng `Decimal` + `NUMERIC`.
5. **Trách nhiệm xác nhận giai đoạn đầu:** Trưởng phòng chịu trách nhiệm xác nhận `Actual Order Profit` trong giai đoạn đầu; **không xây dựng hệ thống kế toán hay tích hợp ngân hàng** trong Module 2.
6. **KPI lợi nhuận 3 tầng & không phức tạp hóa sớm:** Áp dụng theo dõi **KPI lợi nhuận (USD) 3 tầng** (Nhân viên → Phòng/Trưởng phòng → Văn phòng/Trưởng nhóm) gắn trực tiếp với `Actual Order Profit` đã xác nhận; **không sử dụng `Win Probability (%)`** và **không tự động biến mọi chỉ số hoạt động chăm sóc đơn lẻ thành KPI tính thưởng**; không tạo phê duyệt nhiều tầng thừa; không tự động hóa quyết định cần đánh giá thực tế của quản lý.
7. **Bảo toàn dữ liệu & truy vết:** Cấm xóa vĩnh viễn Opportunity, Line Item, Quotation Version, Activity, Profit Version, Export Order và lịch sử duyệt ở mọi cấp quyền; mọi dữ liệu quan trọng phải có lịch sử thay đổi và Audit Log.

### 1.2. Phạm vi triển khai (In-scope — Mục 3)
1. Tạo và quản lý Opportunity ngay khi xác định nhu cầu mua hàng cụ thể (không cần chờ RFQ chính thức).
2. Quản lý nhiều sản phẩm trong một Opportunity qua `Opportunity Line Items` (hỗ trợ cả đơn giá × số lượng lẫn tổng tiền trực tiếp; lịch sử chỉnh sửa/gỡ bỏ không xóa cứng).
3. Quản lý 7 giai đoạn Pipeline, quy trình xác nhận `Won` (đủ Deposit & ngoại lệ `Director Override`), `Lost` + khôi phục `Lost`, `On Hold` và ghi nhận sự kiện hậu `Won`.
4. Quản lý nhiều phiên bản báo giá (bất biến) và quy trình phê duyệt báo giá (Trưởng phòng; vượt thẩm quyền qua Trưởng nhóm → Giám đốc; phê duyệt lại khi thay đổi nội dung thương mại).
5. Quản lý ghi chú đàm phán, 8 loại Activity (có lịch sử chỉnh sửa, cấm xóa cứng), ghi nhận thủ công Email & WhatsApp (có ảnh/file đính kèm), Activity Timeline thống nhất và Next Action trên Opportunity *(tích hợp tự động Microsoft 365 Outlook qua Microsoft Graph API thuộc lộ trình triển khai giai đoạn sau)*.
6. Tính `Estimated Profit` tự động, quản lý từng khoản `Estimated Export Cost`, phân bổ chi phí xuất khẩu thủ công theo Line Item, quản trị đồng tiền/tỷ giá (USD là đồng tiền báo cáo chuẩn; tỷ giá cố định theo phiên bản; đề xuất & duyệt tỷ giá riêng), lưu & so sánh các phiên bản `Estimated Profit`, xác nhận bởi Trưởng phòng.
7. Liên kết Many-to-Many giữa Opportunity và Order (hỗ trợ Order trực tiếp từ Buyer không cần Opportunity), ghi nhận `Actual Order Profit` ở mức nghiệp vụ cơ bản (đặt bảng lõi tại `05-export-order`), phân bổ `Actual Order Profit` thủ công khớp 100%, xác nhận và quy trình điều chỉnh sau xác nhận.
8. Phân quyền 6 vai trò, 5 nhóm cảnh báo (kèm cấu hình ngưỡng trong giới hạn cho phép), Dashboard 4 vai trò, 6 nhóm chỉ số quản trị với bộ lọc 12 tiêu chí, so sánh kỳ trước, xuất Excel/PDF có nhật ký xuất.
9. Kết nối ngược `OpportunityReadPort` và `OrderHistoryReadPort` sang Module 1 (`01-buyer`) để Hồ sơ Buyer 360°, vòng đời Buyer và Dashboard/Báo cáo M1 hiển thị số liệu thật.

### 1.3. Ngoài phạm vi Module 2 (Out-of-scope — Mục 3)
- Quản lý cơ sở dữ liệu Nhà cung cấp (`03-supplier`).
- Quản lý Hợp đồng mua hàng (`04-purchase-contract`).
- Quản lý sản xuất, đóng hàng, vận tải và chứng từ xuất khẩu chi tiết (`05-export-order` mở rộng & `06-order-fulfillment`).
- Quản lý chi phí/lợi nhuận kế toán chi tiết (`07-profit-cost`), công nợ, thanh toán, tích hợp hệ thống kế toán và kết nối ngân hàng.
- Tích hợp tự động Microsoft 365 Outlook *(triển khai giai đoạn sau)* và tích hợp tự động WhatsApp cá nhân.
- Chỉ số `Win Probability (%)` và công thức tự động tính thưởng theo các chỉ số hoạt động chăm sóc đơn lẻ *(chỉ áp dụng KPI lợi nhuận thực tế bằng USD theo 3 tầng)*.

### 1.4. Các nguyên tắc thiết kế và triển khai cốt lõi
- **Triển khai song song M1, M2 và phần lõi tối thiểu M5:** Triển khai kỹ thuật song song Module 1 (`01-buyer`), Module 2 (`02-opportunity`) và phần lõi tối thiểu Module 5 (`05-export-order`, phục vụ liên kết đơn hàng và lợi nhuận thực tế trong khi chưa có tài liệu nghiệp vụ đầy đủ của M5), đồng thời bắt buộc hoàn tất biên bản nghiệm thu nghiệp vụ cả M1 và M2 trước khi vận hành chính thức.
- **Kiến trúc Order tối thiểu và Actual Order Profit:** Đặt các bảng dữ liệu đơn hàng cơ bản (`export_orders`, `export_order_profit_adjustments`, `export_order_post_won_events`) trực tiếp tại biên module **`05-export-order`** (`backend/app/modules/export_order/`) và giao tiếp với `02-opportunity` hoàn toàn qua **`ExportOrderPublicService`**, đồng thời hiện thực hóa **`OrderHistoryReadPort`** cho `01-buyer`. Cách tổ chức này đáp ứng trọn vẹn Mục 33–36 và Tiêu chí 46E mà không phải di dời bảng khi phát triển đầy đủ Module 5 sau này.
- **Danh mục Sản phẩm và Chế độ nhập giá Line Item:** Quản trị bảng danh mục động **`products`** (tại `shared`) gắn với `product_group_id`. Khi tạo/cập nhật Line Item, bắt buộc chọn `product_group_id` và chọn sản phẩm từ `products` hoặc nhập tên sản phẩm cụ thể (`product_name`) nếu chưa có trong danh mục. Mỗi Line Item hỗ trợ hai chế độ nhập giá linh hoạt: `unit_based` (tự tính tổng từ `đơn giá × số lượng`) hoặc `lump_sum` (nhập thẳng tổng doanh thu dự kiến / tổng giá mua dự kiến khi chưa chốt đơn giá hoặc số lượng).
- **Quyền xuất dữ liệu, Trợ lý Giám đốc, Bộ phận IT và Trưởng nhóm:**
  - Quản trị động quyền xuất Opportunity Excel/PDF qua bảng **`role_export_policies`** (cột `can_export_opportunity_excel`, mặc định **tắt cho `sales_rep`** đồng bộ với M1 để bảo vệ giá vốn/giá mua/lợi nhuận, Giám đốc có thể bật/tắt linh hoạt; bật mặc định từ `dept_manager` trở lên).
  - **Trợ lý Giám đốc (`director_assistant`)** mặc định không có quyền (`none`); **chỉ duy nhất Giám đốc** có quyền cấp/sửa/thu hồi `delegation_grants` (**IT không có quyền cấp/thu hồi ủy quyền**). **Giám đốc có thể cấp linh hoạt mọi quyền có thể của Giám đốc** cho Trợ lý Giám đốc (từ `read_only`, `read_and_export` đến `full_director_authority` — kể cả `Director Override` và quản trị đặc quyền nếu Giám đốc chủ động cấp rõ trong quyết định ủy quyền), luôn ghi truy vết kép `actor_user_id` + `delegation_grant_id`.
  - **Bộ phận IT (`it_admin`)** bị chặn hoàn toàn (`403`) khỏi toàn bộ UI và API nghiệp vụ (kể cả nhập/xuất Excel) và không có quyền cấp/thu hồi ủy quyền Trợ lý Giám đốc.
  - **Trưởng nhóm (`group_manager`)** chỉ xem, giám sát Opportunity toàn nhóm và xem xét/chuyển tiếp báo giá vượt thẩm quyền (tại M1 chỉ tạo và chuyển giao Buyer cho Trưởng phòng — mặc định Trưởng phòng quản lý — không tự chăm sóc Buyer, không tạo/chỉnh sửa Opportunity hay Đơn hàng, không can thiệp điều chuyển nhân viên trong phòng).
- **Kiến trúc Activity, File đính kèm và Lộ trình Outlook:** Giữ nguyên nguyên tắc ghi nhận 1 lần qua **`BuyerPublicService`** mở rộng (8 loại tương tác chuẩn, thêm cột `result`, bảng lịch sử chỉnh sửa `buyer_activity_edit_history`, thành phần quản lý file đính kèm dùng chung `shared/attachments` có kiểm soát `AccessContext`, và bảng liên kết N–N **`opportunity_activity_links`** tại `02-opportunity`). **Tích hợp tự động Microsoft 365 Outlook sẽ triển khai ở giai đoạn sau** (giai đoạn đầu nhân viên ghi nhận thủ công email/WhatsApp quan trọng).
- **Biến động Buyer từ M1, Báo giá vượt thẩm quyền và Tỷ giá riêng:**
  - Giữ nguyên luật phân vùng M1 (**cấm chuyển Buyer/Opportunity giữa các phòng; không xây dựng luồng tranh chấp liên phòng trên CRM — tranh chấp được xử lý nội bộ ngoài hệ thống**):
    - *Hợp nhất Buyer trong cùng phòng:* cập nhật `buyer_id` của các Opportunity thuộc hồ sơ nguồn sang hồ sơ chính thông qua hook liên module.
    - *Nhân viên nghỉ việc / chuyển phòng:* giữ nguyên toàn bộ Opportunity đang mở tại **phòng cũ**, chuyển `assignment_status = 'pending_reassignment'`, `owner_user_id = NULL`, bàn giao Next Action/Alert mở và thông báo ưu tiên cho Trưởng phòng cũ phân công lại (Trưởng phòng/Trưởng nhóm nghỉ việc phải bàn giao trước khi khóa tài khoản).
    - *Buyer chuyển `stopped` tại phòng:* khóa tạo mới Opportunity và cảnh báo để Trưởng phòng xem xét đóng (`Lost`) các Opportunity đang mở của Buyer đó nếu cần, giữ nguyên 100% lịch sử.
  - *Báo giá vượt thẩm quyền Trưởng phòng:* xác định theo **ngưỡng cấu hình động** (biên lợi nhuận thấp hơn ngưỡng tối thiểu, tổng giá trị USD vượt hạn mức Trưởng phòng, hoặc lợi nhuận dự kiến âm) **hoặc** Trưởng phòng chủ động nhấn trình vượt cấp lên Trưởng nhóm → Giám đốc.
  - *Tỷ giá riêng cho Opportunity:* **chỉ áp dụng cho đồng tiền chính (`opportunities.currency_code`) của Opportunity** (khi đồng tiền chính khác `USD`; chi phí xuất khẩu thuộc đồng tiền khác quy đổi theo tỷ giá hệ thống `exchange_rates`). Nhân viên đề xuất kèm lý do → **Trưởng phòng phê duyệt** nếu độ lệch so với tỷ giá hệ thống nằm trong biên độ cấu hình; nếu vượt biên độ đó bắt buộc trình **Giám đốc phê duyệt**.

### 1.5. Các quy ước chuẩn hóa bổ sung áp dụng mặc định
- **Mã định danh tự sinh bất biến:**
  - Opportunity: `VD-OP000001` (tiền tố cấu hình `opportunity.code_prefix = "VD-OP"`, đệm 6 chữ số, sinh từ `seq_opportunity_code`, không sửa, không tái sử dụng).
  - Quotation: `<Opportunity Code>-Q<version>` (VD: `VD-OP000001-Q01`, tăng tuần tự theo từng Opportunity).
  - Export Order (lõi `05-export-order`): `VD-OR000001` (tiền tố `export_order.code_prefix = "VD-OR"`, đệm 6 chữ số, sinh từ `seq_export_order_code`).
- **`Opportunity Name` tự tạo (Mục 8):** Tự động tạo theo mẫu `<Tên hiển thị Buyer> - <Sản phẩm chính> (<MM/YYYY>)` khi tạo mới; cho phép người có quyền chỉnh sửa lại cho dễ nhận diện.
- **Trạng thái `On Hold` (Mục 16):** Lưu tách biệt bằng cờ `is_on_hold = TRUE` (kèm `on_hold_reason`, `on_hold_review_date`) trong khi **giữ nguyên `pipeline_stage` trước khi tạm ngưng**, giúp khi Buyer quay lại giao dịch, Opportunity khôi phục chính xác về đúng giai đoạn Pipeline trước đó mà không mất lịch sử.
- **Độ đầy đủ dữ liệu (`data_completeness` — Mục 11):** Tự động tính lại mỗi khi lưu Opportunity/Line Item/Export Cost:
  - `incomplete` (*Thiếu thông tin*): mới chỉ có Buyer + Product (chưa có số lượng/quy cách và chưa có thông tin giao hàng/thương mại).
  - `updating` (*Đang cập nhật*): đã bổ sung một phần thông tin nhu cầu, thị trường/giao hàng hoặc giá dự kiến nhưng chưa đủ để tính trọn vẹn `Estimated Profit` hoặc thiếu Incoterms/Payment Terms.
  - `basic_complete` (*Đủ thông tin cơ bản*): có ít nhất 1 Line Item đủ sản phẩm + số lượng/đơn vị, đã có `destination_country_code` + `incoterms` + `payment_terms` + `currency_code`, và `is_profit_calculable = TRUE` (đủ dữ liệu tính `Estimated Profit`).
- **Trưởng phòng tự phụ trách Opportunity:** Trưởng phòng tự xác nhận Won (đủ Deposit), Lost, On Hold, Priority, Estimated Profit và Actual Order Profit trong thẩm quyền phòng mình; riêng **Won ngoại lệ (`Director Override`)** vẫn bắt buộc Giám đốc duyệt, **Báo giá vượt thẩm quyền** vẫn trình Trưởng nhóm → Giám đốc, và **Tỷ giá riêng vượt biên độ** vẫn trình Giám đốc.

---

## 2. Mô hình dữ liệu

Tuân thủ tuyệt đối [db-conventions.md](../../shared/db-conventions.md): khóa chính `UUID`, tiền tệ/lợi nhuận `NUMERIC(18, 4)`, tỷ giá/khối lượng/tỷ lệ `%` `NUMERIC(18, 6)`, thời điểm `TIMESTAMPTZ` UTC, phân vùng logic bắt buộc theo `department_id`, cấm truy cập/JOIN chéo bảng giữa các module, và **cấm xóa vĩnh viễn** (kèm PostgreSQL triggers bảo vệ như Module 1).

### 2.1. Thành phần mở rộng tại tầng dùng chung (`backend/app/shared/`)

#### `products` (Danh mục sản phẩm động)
- `id UUID PK`, `product_group_id UUID NOT NULL FK -> product_groups.id`
- `code VARCHAR(64) UNIQUE NOT NULL`, `name VARCHAR(200) NOT NULL`, `default_unit VARCHAR(32) NULL`
- `description TEXT NULL`, `display_order INT NOT NULL DEFAULT 0`, `is_active BOOLEAN NOT NULL DEFAULT TRUE`
- Cột audit chuẩn (`created_at`, `updated_at`).

#### `export_cost_categories` (Danh mục khoản chi phí xuất khẩu động — Mục 28)
- `code VARCHAR(64) PK`, `name VARCHAR(150) NOT NULL`, `display_order INT NOT NULL DEFAULT 0`, `is_active BOOLEAN NOT NULL DEFAULT TRUE`
- Seed 8 danh mục chuẩn: `inland_transportation`, `customs_documentation`, `inspection_certification`, `phytosanitary_health_cert`, `co_cost`, `forwarding_handling`, `bank_charges`, `other_export_costs`.

#### `exchange_rates` (Bảng tỷ giá công ty quản trị — Mục 30)
- `id UUID PK`
- `from_currency CHAR(3) NOT NULL` (ISO 4217, VD: `VND`, `EUR`, `JPY`, `CNY`, `GBP`, `USD`)
- `to_currency CHAR(3) NOT NULL DEFAULT 'USD'`
- `rate NUMERIC(18, 6) NOT NULL` (`CHECK (rate > 0)` — số USD tương ứng với 1 đơn vị `from_currency`, hoặc quy ước nhất quán `1 from_currency = rate to_currency` để tránh nhầm chiều chia/nhân)
- `effective_date DATE NOT NULL`
- `source_note VARCHAR(255) NULL`
- `is_active BOOLEAN NOT NULL DEFAULT TRUE`
- `created_by_user_id UUID NOT NULL FK -> users.id`, `created_at TIMESTAMPTZ NOT NULL`
- Unique: `uq_exchange_rates_pair_date (from_currency, to_currency, effective_date) WHERE is_active = TRUE`.

#### `company_bank_accounts` (Danh mục tài khoản nhận Deposit tham chiếu — Mục 13)
- `id UUID PK`, `account_code VARCHAR(32) UNIQUE NOT NULL`, `bank_name VARCHAR(200) NOT NULL`, `account_number VARCHAR(64) NOT NULL`, `account_holder VARCHAR(200) NOT NULL`, `currency_code CHAR(3) NOT NULL`, `is_active BOOLEAN NOT NULL DEFAULT TRUE`, `created_at`, `updated_at`.
- *Lưu ý:* Chỉ là danh mục tham chiếu tên/số tài khoản công ty khi Trưởng phòng ghi nhận xác nhận đã nhận Deposit — tuyệt đối không kết nối ngân hàng hay lưu số dư tài khoản.

#### `attachments` (Quản lý file đính kèm dùng chung có kiểm soát quyền)
- `id UUID PK`, `module_name VARCHAR(64) NOT NULL`, `entity_type VARCHAR(64) NOT NULL`, `entity_id UUID NOT NULL`, `department_id UUID NOT NULL FK -> departments.id`
- `file_name VARCHAR(255) NOT NULL`, `content_type VARCHAR(128) NOT NULL`, `file_size_bytes BIGINT NOT NULL` (`CHECK (file_size_bytes > 0)`), `sha256_checksum CHAR(64) NOT NULL`
- `storage_key VARCHAR(512) UNIQUE NOT NULL` (lưu trên local storage volume hoặc S3-compatible object storage, không lộ đường dẫn trực tiếp)
- `uploaded_by_user_id UUID NOT NULL FK -> users.id`, `uploaded_at TIMESTAMPTZ NOT NULL`
- `is_active BOOLEAN NOT NULL DEFAULT TRUE` (cấm xóa cứng file đính kèm nghiệp vụ).

#### `department_alert_thresholds` (Ngưỡng cảnh báo tùy chỉnh cấp phòng trong giới hạn Giám đốc — Mục 39)
- `id UUID PK`, `department_id UUID NOT NULL FK -> departments.id`, `setting_key VARCHAR(128) NOT NULL`, `value_json JSONB NOT NULL`, `updated_by_user_id UUID NOT NULL FK -> users.id`, `updated_at TIMESTAMPTZ NOT NULL`
- Unique: `uq_dept_alert_thresholds (department_id, setting_key)`.
- Bắt buộc validate giá trị nằm trong khoảng `[min_value, max_value]` do Giám đốc thiết lập tại `system_settings`.

#### Bổ sung trên bảng `role_export_policies`
- Thêm cột `can_export_opportunity_excel BOOLEAN NOT NULL DEFAULT FALSE` (seed mặc định `TRUE` cho `director`, `group_manager`, `dept_manager`; `FALSE` cho `sales_rep`, `director_assistant`, `it_admin`).

### 2.2. Thành phần mở rộng tại `01-buyer` (chỉ truy cập qua `BuyerPublicService`)
- Mở rộng `interaction_type` lên **8 loại** chuẩn: `email`, `whatsapp`, `phone_call`, `online_meeting`, `physical_meeting`, `quotation_follow_up`, `negotiation`, `other`.
- Bổ sung trên `buyer_activities`:
  - `result TEXT NULL` (kết quả tương tác)
  - `email_body_text TEXT NULL` (nội dung văn bản thuần đã làm sạch của email — chuẩn bị sẵn cho giai đoạn tích hợp Microsoft 365 Outlook)
  - `adjustment_requested BOOLEAN NOT NULL DEFAULT FALSE`, `adjustment_request_note TEXT NULL`, `adjustment_requested_by_user_id UUID NULL`, `adjustment_requested_at TIMESTAMPTZ NULL` (phục vụ quyền Trưởng phòng yêu cầu điều chỉnh Activity sai lệch theo Mục 25).
- Bổ sung bảng **`buyer_activity_edit_history`**:
  - `id UUID PK`, `activity_id UUID NOT NULL FK -> buyer_activities.id`, `department_id UUID NOT NULL`, `previous_payload JSONB NOT NULL`, `new_payload JSONB NOT NULL`, `edit_reason TEXT NOT NULL`, `edited_by_user_id UUID NOT NULL`, `edited_at TIMESTAMPTZ NOT NULL`.
- Thiết kế mở rộng `OutlookSyncService` cho giai đoạn tích hợp Microsoft 365 Outlook sau này: tải metadata & lưu file đính kèm email công việc (giới hạn dung lượng & MIME an toàn) vào `shared/attachments` khi email được liên kết với Buyer/Opportunity.

### 2.3. Bảng lõi thuộc sở hữu của `02-opportunity` (`backend/app/modules/opportunity/`)

#### `opportunity_code_sequences` & PostgreSQL sequence `seq_opportunity_code`
- Bảo đảm sinh mã bất biến `VD-OP000001` tuần tự, duy nhất toàn hệ thống và không tái sử dụng (kèm bảng fallback cho SQLite test tương tự `buyer_code_sequences`).

#### `opportunities`
- `id UUID PK`
- `opportunity_code VARCHAR(32) UNIQUE NOT NULL` — bất biến (`VD-OP000001`)
- `opportunity_name VARCHAR(255) NOT NULL` — tự sinh khi tạo, cho phép chỉnh sửa
- `department_id UUID NOT NULL FK -> departments.id` — **khóa phân vùng logic bắt buộc** (luôn khớp với `buyer.department_id`)
- `buyer_id UUID NOT NULL` — tham chiếu logic tới `01-buyer` (không FK cứng xuyên module; xác thực qua `BuyerPublicService`)
- `primary_contact_id UUID NULL` — tham chiếu logic tới `buyer_contacts.id` (xác thực thuộc cùng Buyer qua `BuyerPublicService`)
- `owner_user_id UUID NULL FK -> users.id` — nhân viên phụ trách (`NULL` khi `assignment_status IN ('unassigned', 'pending_reassignment')`)
- `assignment_status VARCHAR(32) NOT NULL DEFAULT 'assigned'` (`assigned` | `unassigned` | `pending_reassignment`)
- **Trạng thái Pipeline & On Hold:**
  - `pipeline_stage VARCHAR(48) NOT NULL DEFAULT 'identified_need'` (`identified_need` | `inquiry_rfq_received` | `sourcing_costing` | `quotation_sent` | `negotiation` | `won` | `lost`)
  - `stage_entered_at TIMESTAMPTZ NOT NULL` — mốc vào giai đoạn hiện tại (phục vụ cảnh báo đình trệ)
  - `is_on_hold BOOLEAN NOT NULL DEFAULT FALSE`
  - `on_hold_reason TEXT NULL`, `on_hold_review_date DATE NULL`, `on_hold_since TIMESTAMPTZ NULL`
  - `won_type VARCHAR(32) NULL` (`full_deposit` | `director_override` | `NULL` — tách bạch trên mọi báo cáo)
  - `won_at TIMESTAMPTZ NULL`, `lost_at TIMESTAMPTZ NULL`, `lost_reason TEXT NULL`
  - `is_buyer_stopped_locked BOOLEAN NOT NULL DEFAULT FALSE` (cờ đánh dấu khi Buyer bị chuyển `stopped` tại phòng để khóa tạo mới và cảnh báo Trưởng phòng xem xét đóng Opportunity đang mở)
- **Ưu tiên & Độ đầy đủ dữ liệu:**
  - `priority VARCHAR(8) NULL` (`A` | `B` | `C` | `NULL`)
  - `data_completeness VARCHAR(32) NOT NULL DEFAULT 'incomplete'` (`incomplete` | `updating` | `basic_complete`)
- **Mô tả nhu cầu, Thị trường, Giao hàng & Điều kiện thương mại (Mục 8, 10):**
  - `buying_requirement TEXT NULL`
  - `expected_purchase_time VARCHAR(120) NULL` (VD: `Q2/2027`, `Tháng 6/2027` hoặc ngày dự kiến `expected_purchase_date DATE NULL`)
  - `destination_country_code CHAR(2) NULL FK -> countries.code`
  - `destination_port VARCHAR(150) NULL`
  - `incoterms VARCHAR(32) NULL` (`FOB`, `CIF`, `CFR`, `EXW`, `CNF`, `DDP`, `DAP`, `FCA`, `OTHER`)
  - `expected_delivery_time VARCHAR(120) NULL`
  - `final_destination VARCHAR(255) NULL`
  - `currency_code CHAR(3) NOT NULL DEFAULT 'USD'`
  - `payment_terms VARCHAR(64) NULL` (`TT`, `LC`, `DP`, `DA`, `CAD`, `MIXED`, `OTHER`)
  - `payment_details TEXT NULL`
  - `custom_exchange_rate NUMERIC(18, 6) NULL`, `custom_exchange_rate_approved_by UUID NULL`, `custom_exchange_rate_approved_at TIMESTAMPTZ NULL`
- **Tổng hợp Lợi nhuận dự kiến hiện hành (đồng bộ tự động trong transaction — cấm client nhập tay):**
  - `current_profit_version_no INT NOT NULL DEFAULT 0`
  - `estimated_revenue_usd NUMERIC(18, 4) NULL`
  - `estimated_purchasing_cost_usd NUMERIC(18, 4) NULL`
  - `estimated_export_cost_usd NUMERIC(18, 4) NOT NULL DEFAULT 0`
  - `allocated_export_cost_usd NUMERIC(18, 4) NOT NULL DEFAULT 0`
  - `estimated_profit_usd NUMERIC(18, 4) NULL`
  - `is_profit_calculable BOOLEAN NOT NULL DEFAULT FALSE`
  - `profit_confirmed_by_user_id UUID NULL`, `profit_confirmed_at TIMESTAMPTZ NULL`
- **Tổng hợp Chăm sóc & Next Action:**
  - `last_activity_at TIMESTAMPTZ NULL`
  - `last_substantive_activity_at TIMESTAMPTZ NULL`
  - `next_action_due_date DATE NULL`
  - `no_next_action_reason TEXT NULL` (Mục 26: chỉ dùng khi chưa thể xác định Next Action cụ thể)
- Cột audit chuẩn: `created_at`, `created_by_user_id`, `updated_at`, `updated_by_user_id`.
- **Chỉ mục chính:**
  - `ix_opportunities_dept_stage (department_id, pipeline_stage, is_on_hold)`
  - `ix_opportunities_dept_owner (department_id, owner_user_id)`
  - `ix_opportunities_buyer (department_id, buyer_id)`
  - `ix_opportunities_stage_entered (pipeline_stage, stage_entered_at)`

#### `opportunity_line_items` & `opportunity_line_item_history` (Mục 9)
- `opportunity_line_items`:
  - `id UUID PK`, `opportunity_id UUID NOT NULL FK -> opportunities.id`, `department_id UUID NOT NULL FK -> departments.id`
  - `line_no INT NOT NULL`
  - `product_group_id UUID NOT NULL FK -> product_groups.id`
  - `product_id UUID NULL FK -> products.id`
  - `product_name VARCHAR(200) NOT NULL`
  - `product_specification TEXT NULL`
  - `quantity NUMERIC(18, 6) NULL`, `unit VARCHAR(32) NULL`, `packaging VARCHAR(255) NULL`
  - `pricing_mode VARCHAR(16) NOT NULL DEFAULT 'unit_based'` (`unit_based` | `lump_sum`)
  - `currency_code CHAR(3) NOT NULL DEFAULT 'USD'`
  - `target_unit_price NUMERIC(18, 4) NULL`, `target_amount NUMERIC(18, 4) NULL`
  - `unit_selling_price NUMERIC(18, 4) NULL`, `unit_purchasing_price NUMERIC(18, 4) NULL`
  - `estimated_selling_amount NUMERIC(18, 4) NULL` (tự tính `quantity * unit_selling_price` nếu `unit_based`, hoặc nhập trực tiếp nếu `lump_sum`)
  - `estimated_purchasing_amount NUMERIC(18, 4) NULL` (tương tự)
  - `exchange_rate_to_usd NUMERIC(18, 6) NOT NULL DEFAULT 1`
  - `estimated_selling_usd NUMERIC(18, 4) NULL`
  - `estimated_purchasing_usd NUMERIC(18, 4) NULL`
  - `allocated_export_cost_usd NUMERIC(18, 4) NOT NULL DEFAULT 0`
  - `estimated_profit_usd NUMERIC(18, 4) NULL` (hệ thống tự tính `estimated_selling_usd - estimated_purchasing_usd - allocated_export_cost_usd` khi đủ cơ sở)
  - `is_calculable BOOLEAN NOT NULL DEFAULT FALSE`
  - `required_delivery_time VARCHAR(120) NULL`, `notes TEXT NULL`
  - `is_active BOOLEAN NOT NULL DEFAULT TRUE` (soft-remove khi loại bỏ dòng sản phẩm trong đàm phán — **cấm xóa vĩnh viễn**)
  - `removed_at TIMESTAMPTZ NULL`, `removed_by_user_id UUID NULL`, `removal_reason TEXT NULL`
  - Cột audit chuẩn.
- `opportunity_line_item_history`: lưu mọi thao tác `added` | `updated` | `removed` | `restored` kèm `before_data JSONB`, `after_data JSONB`, `reason`, `acted_by_user_id`, `acted_at`.

#### `opportunity_competitors` (Mục 10)
- `id UUID PK`, `opportunity_id UUID NOT NULL FK -> opportunities.id`, `department_id UUID NOT NULL`
- `competitor_name VARCHAR(200) NOT NULL`, `competitor_country_code CHAR(2) NULL FK -> countries.code`
- `competitor_price NUMERIC(18, 4) NULL`, `competitor_currency_code CHAR(3) NULL`, `competitor_price_unit VARCHAR(32) NULL`
- `competitor_advantages TEXT NULL`, `reason_buyer_chooses TEXT NULL`, `notes TEXT NULL`
- `is_active BOOLEAN NOT NULL DEFAULT TRUE`, cột audit chuẩn.

#### `opportunity_assignment_history`, `opportunity_priority_proposals`, `opportunity_priority_history`
- `opportunity_assignment_history`: tương tự `buyer_assignment_history` (`initial_create` | `assign` | `reassign` | `employee_offboarded` | `employee_transferred`).
- `opportunity_priority_proposals` & `opportunity_priority_history`: luồng nhân viên đề xuất Priority `A/B/C` → Trưởng phòng xác nhận hoặc điều chỉnh kèm lý do & lịch sử.

#### `opportunity_stage_requests` & `opportunity_stage_history` (Mục 12–17)
- `opportunity_stage_requests`: quản lý toàn bộ yêu cầu cần xác nhận:
  - `id UUID PK`, `opportunity_id UUID NOT NULL FK -> opportunities.id`, `department_id UUID NOT NULL`
  - `request_kind VARCHAR(32) NOT NULL` (`won_full_deposit` | `won_director_override` | `lost` | `restore_lost` | `on_hold` | `resume_from_hold`)
  - `from_stage VARCHAR(48) NOT NULL`, `target_stage VARCHAR(48) NULL`
  - `proposal_reason TEXT NOT NULL`
  - **Nhóm trường Deposit & Director Override (áp dụng cho `won_full_deposit` và `won_director_override`):**
    - `deposit_amount_due NUMERIC(18, 4) NULL`
    - `actual_deposit_received NUMERIC(18, 4) NULL`
    - `outstanding_deposit NUMERIC(18, 4) NULL` (tự tính `deposit_amount_due - actual_deposit_received`, luôn `>= 0`)
    - `deposit_currency_code CHAR(3) NULL`
    - `deposit_received_date DATE NULL`
    - `receiving_company_account_id UUID NULL FK -> company_bank_accounts.id`
    - `accounting_verification_note TEXT NULL` (ghi chú xác nhận từ Kế toán theo quy trình công ty)
    - `override_reason TEXT NULL` (bắt buộc khi `won_director_override`)
    - `override_conditions TEXT NULL` (điều kiện kèm theo của Giám đốc nếu có)
  - **Trường cho `on_hold`:** `on_hold_review_date DATE NULL`
  - **Phê duyệt:** `proposed_by_user_id UUID NOT NULL`, `proposed_at TIMESTAMPTZ NOT NULL`, `decision_status VARCHAR(32) NOT NULL DEFAULT 'pending'` (`pending` | `approved` | `rejected` | `cancelled`), `decided_by_user_id UUID NULL`, `decided_at TIMESTAMPTZ NULL`, `decision_note TEXT NULL`.
- `opportunity_stage_history`: lưu mọi dịch chuyển giai đoạn Pipeline, bật/tắt On Hold, khôi phục Lost (`from_stage`, `to_stage`, `event_type`, `won_type`, `reason`, `request_id`, `acted_by_user_id`, `acted_at`).

#### `opportunity_quotations`, `opportunity_quotation_items`, `opportunity_quotation_approvals` (Mục 18–19)
- `opportunity_quotations`:
  - `id UUID PK`, `opportunity_id UUID NOT NULL FK -> opportunities.id`, `department_id UUID NOT NULL`
  - `version_no INT NOT NULL`, `quotation_code VARCHAR(48) UNIQUE NOT NULL` (`VD-OP000001-Q01`)
  - `quotation_date DATE NOT NULL`
  - `currency_code CHAR(3) NOT NULL`, `exchange_rate_to_usd NUMERIC(18, 6) NOT NULL`
  - `incoterms VARCHAR(32) NULL`, `payment_terms VARCHAR(64) NULL`, `payment_details TEXT NULL`, `delivery_time VARCHAR(120) NULL`, `validity_date DATE NULL`, `commercial_terms_note TEXT NULL`
  - `total_selling_amount NUMERIC(18, 4) NOT NULL`, `total_selling_usd NUMERIC(18, 4) NOT NULL`
  - `linked_profit_version_id UUID NULL FK -> opportunity_profit_versions.id`
  - `estimated_profit_usd NUMERIC(18, 4) NULL`, `estimated_margin_pct NUMERIC(18, 6) NULL`
  - `file_attachment_id UUID NULL FK -> attachments.id` (file báo giá tải lên hoặc PDF xuất từ CRM)
  - `approval_status VARCHAR(32) NOT NULL DEFAULT 'draft'` (`draft` | `pending_dept_approval` | `pending_group_review` | `pending_director_approval` | `approved` | `revision_requested` | `rejected` | `sent` | `superseded`)
  - `requires_executive_approval BOOLEAN NOT NULL DEFAULT FALSE`, `escalation_trigger_reason TEXT NULL`
  - `prepared_by_user_id UUID NOT NULL`, `approved_by_user_id UUID NULL`, `approved_at TIMESTAMPTZ NULL`
  - `sent_at TIMESTAMPTZ NULL`, `sent_by_user_id UUID NULL`, `sent_channel VARCHAR(32) NULL` (`outlook_email` | `whatsapp` | `other`)
  - `supersedes_quotation_id UUID NULL FK -> opportunity_quotations.id`
  - Unique: `uq_opp_quotations_version (opportunity_id, version_no)`.
  - **Bất biến sau khi gửi/duyệt:** Cấm sửa đổi trực tiếp giá bán/giá vốn/số lượng/điều kiện thương mại trên phiên bản đã `approved`/`sent`; mọi chỉnh sửa tạo phiên bản `version_no + 1` ở trạng thái `draft` và phải phê duyệt lại từ đầu.
- `opportunity_quotation_items`: snapshot bất biến từng dòng sản phẩm của phiên bản báo giá (`line_item_id`, `product_group_id`, `product_name`, `product_specification`, `quantity`, `unit`, `packaging`, `unit_selling_price`, `total_selling_amount`, `notes`).
- `opportunity_quotation_approvals`: nhật ký từng bước duyệt (`step_role`: `dept_manager` | `group_manager` | `director`, `action`: `submitted` | `approved` | `forwarded_to_group` | `endorsed_to_director` | `revision_requested` | `rejected`, `actor_user_id`, `comment`, `acted_at`).

#### `opportunity_negotiation_notes`, `opportunity_activity_links`, `opportunity_next_actions` (Mục 20–26)
- `opportunity_negotiation_notes`: `id UUID PK`, `opportunity_id UUID NOT NULL`, `department_id UUID NOT NULL`, `topic VARCHAR(48) NOT NULL` (`selling_price` | `spec_quality` | `quantity` | `packaging_label` | `delivery_time` | `incoterms` | `payment_terms` | `special_agreements`), `summary TEXT NOT NULL`, `previous_terms TEXT NULL`, `agreed_or_proposed_terms TEXT NULL`, `occurred_at TIMESTAMPTZ NOT NULL`, `edit_history JSONB NOT NULL DEFAULT '[]'`, `created_by_user_id`, `created_at`, `updated_at`.
- `opportunity_activity_links`:
  - `id UUID PK`, `opportunity_id UUID NOT NULL FK -> opportunities.id`, `activity_id UUID NOT NULL` (tham chiếu logic sang `buyer_activities.id` qua `BuyerPublicService`), `department_id UUID NOT NULL`, `linked_by_user_id UUID NOT NULL`, `linked_at TIMESTAMPTZ NOT NULL`
  - Unique: `uq_opp_activity_links (opportunity_id, activity_id)` — cho phép 1 `activity_id` (đặc biệt 1 email Outlook) liên kết tới **nhiều Opportunity** khác nhau trong cùng phòng/Buyer mà chỉ lưu 1 bản ghi Activity gốc duy nhất.
- `opportunity_next_actions` (Mục 26):
  - `id UUID PK`, `opportunity_id UUID NOT NULL FK -> opportunities.id`, `department_id UUID NOT NULL`
  - `source_activity_id UUID NULL` (tham chiếu logic `buyer_activities.id`)
  - `action_description TEXT NOT NULL`, `responsible_user_id UUID NOT NULL FK -> users.id`
  - `due_date DATE NOT NULL`, `priority VARCHAR(8) NOT NULL DEFAULT 'B'` (`A` | `B` | `C`)
  - `status VARCHAR(32) NOT NULL DEFAULT 'not_started'` (`not_started` | `in_progress` | `completed` | `cancelled` — trạng thái hiển thị `overdue` tự tính khi `status IN ('not_started', 'in_progress') AND due_date < CURRENT_DATE`)
  - `result TEXT NULL`, `completed_at TIMESTAMPTZ NULL`
  - `reschedule_count INT NOT NULL DEFAULT 0`, `previous_due_date DATE NULL`, `last_reschedule_reason TEXT NULL`
  - Cột audit chuẩn.

#### `opportunity_export_cost_items`, `opportunity_export_cost_allocations`, `opportunity_fx_rate_requests`, `opportunity_profit_versions` (Mục 27–32)
- `opportunity_export_cost_items`:
  - `id UUID PK`, `opportunity_id UUID NOT NULL FK -> opportunities.id`, `department_id UUID NOT NULL`
  - `cost_category_code VARCHAR(64) NOT NULL FK -> export_cost_categories.code`
  - `cost_name VARCHAR(200) NOT NULL`
  - `original_currency_code CHAR(3) NOT NULL`, `original_amount NUMERIC(18, 4) NOT NULL` (`CHECK (original_amount >= 0)`)
  - `exchange_rate_to_usd NUMERIC(18, 6) NOT NULL`, `rate_effective_date DATE NOT NULL`, `amount_usd NUMERIC(18, 4) NOT NULL`
  - `service_provider VARCHAR(200) NULL`, `notes TEXT NULL`
  - `is_active BOOLEAN NOT NULL DEFAULT TRUE`, cột audit chuẩn.
- `opportunity_export_cost_allocations`:
  - `id UUID PK`, `opportunity_id UUID NOT NULL`, `line_item_id UUID NOT NULL FK -> opportunity_line_items.id`, `department_id UUID NOT NULL`
  - `allocated_amount_usd NUMERIC(18, 4) NOT NULL` (`CHECK (allocated_amount_usd >= 0)`)
  - `allocation_note TEXT NULL`, `updated_by_user_id UUID NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`
  - Mọi thay đổi lưu vào bảng lịch sử `opportunity_export_cost_allocation_history` (`before_allocations JSONB`, `after_allocations JSONB`, `reason`, `acted_by_user_id`, `acted_at`).
- `opportunity_fx_rate_requests` (Mục 30):
  - `id UUID PK`, `opportunity_id UUID NOT NULL`, `department_id UUID NOT NULL`
  - `from_currency CHAR(3) NOT NULL`, `to_currency CHAR(3) NOT NULL DEFAULT 'USD'`
  - `system_rate_snapshot NUMERIC(18, 6) NOT NULL`, `proposed_rate NUMERIC(18, 6) NOT NULL`, `deviation_pct NUMERIC(18, 6) NOT NULL`
  - `required_approver_role VARCHAR(32) NOT NULL` (`dept_manager` | `director`)
  - `reason TEXT NOT NULL`, `proposed_by_user_id UUID NOT NULL`, `proposed_at TIMESTAMPTZ NOT NULL`
  - `decision_status VARCHAR(32) NOT NULL DEFAULT 'pending'` (`pending` | `approved` | `rejected`), `decided_by_user_id UUID NULL`, `decided_at TIMESTAMPTZ NULL`, `decision_note TEXT NULL`.
- `opportunity_profit_versions` (Mục 31–32 — **bất biến**):
  - `id UUID PK`, `opportunity_id UUID NOT NULL FK -> opportunities.id`, `department_id UUID NOT NULL`
  - `version_no INT NOT NULL`
  - `estimated_revenue_usd NUMERIC(18, 4) NOT NULL`, `estimated_purchasing_cost_usd NUMERIC(18, 4) NOT NULL`, `estimated_export_cost_usd NUMERIC(18, 4) NOT NULL`, `estimated_profit_usd NUMERIC(18, 4) NOT NULL`
  - `unallocated_export_cost_usd NUMERIC(18, 4) NOT NULL DEFAULT 0`
  - `line_items_snapshot JSONB NOT NULL` (lưu chi tiết từng dòng: doanh thu, giá mua, phân bổ chi phí, lợi nhuận)
  - `export_costs_snapshot JSONB NOT NULL` (lưu chi tiết từng khoản chi phí xuất khẩu, tiền tệ gốc, số tiền gốc, tỷ giá cố định, ngày tỷ giá, số tiền USD)
  - `exchange_rates_snapshot JSONB NOT NULL` (khóa cứng toàn bộ tỷ giá đã dùng — không thay đổi khi hệ thống cập nhật tỷ giá mới)
  - `adjustment_reason TEXT NOT NULL`
  - `confirmation_status VARCHAR(32) NOT NULL DEFAULT 'draft'` (`draft` | `submitted` | `confirmed` | `adjustment_requested`)
  - `confirmed_by_user_id UUID NULL`, `confirmed_at TIMESTAMPTZ NULL`, `confirmation_note TEXT NULL`
  - `created_by_user_id UUID NOT NULL`, `created_at TIMESTAMPTZ NOT NULL`
  - Unique: `uq_opp_profit_versions (opportunity_id, version_no)`.

#### `opportunity_order_links` & `opportunity_order_link_history` (Mục 33–36)
- `opportunity_order_links` (quan hệ Many-to-Many giữa `02-opportunity` và `05-export-order`):
  - `id UUID PK`, `link_code VARCHAR(40) UNIQUE NOT NULL` (mã liên kết truy xuất nguồn gốc, VD: `LNK-000001`)
  - `department_id UUID NOT NULL FK -> departments.id`
  - `opportunity_id UUID NOT NULL FK -> opportunities.id`
  - `order_id UUID NOT NULL` — tham chiếu logic sang `export_orders.id` qua `ExportOrderPublicService` (kiểm tra bắt buộc cùng `department_id` và cùng `buyer_id` chuẩn hóa)
  - `allocated_profit_usd NUMERIC(18, 4) NOT NULL DEFAULT 0` (nhập thủ công khi 1 Order gắn nhiều Opportunity; tự gán 100% khi 1 Order chỉ gắn 1 Opportunity)
  - `allocation_note TEXT NULL`
  - `allocation_status VARCHAR(32) NOT NULL DEFAULT 'pending'` (`pending` | `balanced_confirmed`)
  - `is_active BOOLEAN NOT NULL DEFAULT TRUE` (cấm xóa cứng; hủy liên kết lưu lý do & cập nhật lại cân đối phân bổ)
  - Cột audit chuẩn.
  - Unique: `uq_opp_order_active_link (opportunity_id, order_id) WHERE is_active = TRUE`.
- `opportunity_order_link_history`: lưu lịch sử liên kết & điều chỉnh phân bổ `Actual Order Profit`.

#### `opportunity_alerts` & `opportunity_alert_history` (Mục 39)
- Cấu trúc tương đồng hoàn toàn `alerts` / `alert_history` của Module 1 (4 cấp chuyển cấp `sales_rep` → `dept_manager` → `group_manager` → `director`; 5 trạng thái `new`, `accepted`, `in_progress`, `completed`, `no_action_required` bắt buộc lý do), nhưng sở hữu độc lập trong `02-opportunity` để bảo toàn ranh giới Modular Monolith.
- 5 nhóm `alert_type`:
  1. `opp_no_substantive_activity` — không có hoạt động đáng kể quá ngưỡng
  2. `opp_next_action_due_soon` / `opp_next_action_overdue` — Next Action sắp đến hạn / quá hạn
  3. `opp_stage_stalled` — đình trệ quá lâu tại 1 giai đoạn Pipeline
  4. `opp_profit_dropped` — `Estimated Profit` giảm đáng kể so với phiên bản trước / phiên bản đã xác nhận
  5. `opp_approval_pending_overdue` — chờ phê duyệt `Won`, `Lost`, `On Hold` (hoặc báo giá) quá ngưỡng
  6. *(Phụ trợ đồng bộ M1)* `opp_pending_reassignment` (nhân sự nghỉ/chuyển phòng), `opp_buyer_stopped` (Buyer chuyển `stopped` tại phòng).

### 2.4. Bảng lõi tối thiểu tại `05-export-order` (`backend/app/modules/export_order/`)

Đặt đúng ranh giới module `05-export-order` ngay từ đầu để phục vụ Mục 17, 33–36, Tiêu chí 46E và kết nối `OrderHistoryReadPort` của Module 1 mà không cần di dời schema khi phát triển đầy đủ Module 5:

#### `export_orders`
- `id UUID PK`, `order_code VARCHAR(32) UNIQUE NOT NULL` (`VD-OR000001`, bất biến từ `seq_export_order_code`)
- `department_id UUID NOT NULL FK -> departments.id` — phân vùng phòng kinh doanh
- `buyer_id UUID NOT NULL` — tham chiếu logic tới `01-buyer` qua `BuyerPublicService`
- `owner_user_id UUID NOT NULL FK -> users.id` — nhân viên kinh doanh phụ trách đơn hàng
- `is_direct_buyer_order BOOLEAN NOT NULL DEFAULT FALSE` — `TRUE` nếu đơn phát sinh trực tiếp từ Buyer không cần Opportunity (Mục 33 & quy tắc M1 XV.3)
- `confirmation_date DATE NOT NULL`
- `primary_product_group_id UUID NOT NULL FK -> product_groups.id`
- `market_region_id UUID NOT NULL FK -> market_regions.id` (suy ra từ Buyer qua `BuyerPublicService`)
- `order_status VARCHAR(32) NOT NULL DEFAULT 'confirmed'` (`confirmed` | `modified` | `cancelled`)
- **Số liệu Actual Order Profit cơ bản (Mục 34–36 — không tích hợp kế toán/ngân hàng):**
  - `currency_code CHAR(3) NOT NULL DEFAULT 'USD'`
  - `exchange_rate_to_usd NUMERIC(18, 6) NOT NULL DEFAULT 1`, `rate_effective_date DATE NOT NULL`
  - `actual_export_revenue NUMERIC(18, 4) NOT NULL DEFAULT 0`
  - `actual_purchasing_cost NUMERIC(18, 4) NOT NULL DEFAULT 0`
  - `actual_export_cost NUMERIC(18, 4) NOT NULL DEFAULT 0`
  - `actual_order_profit NUMERIC(18, 4) NOT NULL DEFAULT 0` (tự tính `actual_export_revenue - actual_purchasing_cost - actual_export_cost`)
  - `actual_export_revenue_usd NUMERIC(18, 4) NOT NULL DEFAULT 0`
  - `actual_purchasing_cost_usd NUMERIC(18, 4) NOT NULL DEFAULT 0`
  - `actual_export_cost_usd NUMERIC(18, 4) NOT NULL DEFAULT 0`
  - `actual_order_profit_usd NUMERIC(18, 4) NOT NULL DEFAULT 0`
  - `profit_confirmation_status VARCHAR(32) NOT NULL DEFAULT 'draft'` (`draft` | `pending_confirmation` | `confirmed` | `adjustment_pending`)
  - `profit_proposed_by_user_id UUID NULL`, `profit_proposed_at TIMESTAMPTZ NULL`
  - `profit_confirmed_by_user_id UUID NULL`, `profit_confirmed_at TIMESTAMPTZ NULL`, `profit_confirmation_note TEXT NULL`
  - `notes TEXT NULL`, cột audit chuẩn.

#### `export_order_profit_adjustments` (Mục 36)
- `id UUID PK`, `order_id UUID NOT NULL FK -> export_orders.id`, `department_id UUID NOT NULL`
- `before_data JSONB NOT NULL` (doanh thu, giá mua, chi phí, lợi nhuận USD & nguyên tệ trước điều chỉnh)
- `proposed_data JSONB NOT NULL` (số liệu đề xuất điều chỉnh)
- `reason TEXT NOT NULL`
- `proposed_by_user_id UUID NOT NULL`, `proposed_at TIMESTAMPTZ NOT NULL`
- `decision_status VARCHAR(32) NOT NULL DEFAULT 'pending'` (`pending` | `approved` | `rejected`)
- `decided_by_user_id UUID NULL`, `decided_at TIMESTAMPTZ NULL`, `decision_note TEXT NULL`.

#### `export_order_post_won_events` (Mục 17)
- `id UUID PK`, `order_id UUID NOT NULL FK -> export_orders.id`, `department_id UUID NOT NULL`
- `event_type VARCHAR(32) NOT NULL` (`order_cancelled` | `quantity_changed` | `value_changed` | `other_post_won`)
- `event_date DATE NOT NULL`, `description TEXT NOT NULL`, `impact_details JSONB NULL`
- `recorded_by_user_id UUID NOT NULL`, `recorded_at TIMESTAMPTZ NOT NULL`.
- *Ràng buộc bất biến:* Ghi nhận sự kiện hậu Won trên bảng này **không bao giờ** tự động đảo trạng thái Opportunity `Won` về `Lost` hay quay lại Pipeline.

---

## 3. Phân quyền và cô lập dữ liệu (Mục 7, 32, 37–38, 43)

Tuân thủ [auth-rbac.md](../../shared/auth-rbac.md). Toàn bộ truy vấn API của `02-opportunity` và `05-export-order` chèn bộ lọc phạm vi từ `AccessContext` trực tiếp trong SQL. Giá bán, giá mua, chi phí xuất khẩu, tỷ giá riêng và lợi nhuận (`Estimated Profit` / `Actual Order Profit`) tuân thủ nghiêm ngặt cùng phạm vi quyền Opportunity.

### 3.1. Phạm vi đọc dữ liệu theo vai trò
1. **`sales_rep`:** `WHERE department_id = ctx.department_id AND owner_user_id = ctx.user_id`. Không thấy Opportunity/Order/Báo giá/Lợi nhuận của nhân viên khác hay phòng khác; trả `404` chung (không oracle) khi truy cập ID ngoài phạm vi.
2. **`dept_manager`:** `WHERE department_id = ctx.department_id`. Xem và quản lý toàn bộ Opportunity, Báo giá, Lợi nhuận, Order thuộc phòng mình; không thấy phòng khác.
3. **`group_manager`:** `WHERE department_id IN (ctx.group_department_ids)`. Xem & giám sát toàn bộ phòng thuộc nhóm; không thấy nhóm khác.
4. **`director`:** Toàn công ty.
5. **`director_assistant`:** Mặc định `none`; chỉ truy cập đúng phạm vi (`scope_type`/`scope_ids`), loại báo cáo và nhóm quyền mà **Giám đốc chủ động cấp** trong `delegation_grants` (**Giám đốc có thể cấp mọi quyền có thể của Giám đốc**, kể cả `Director Override` nếu chỉ định rõ).
6. **`it_admin`:** Quản trị kỹ thuật danh mục & hệ thống (`products`, `exchange_rates`, `export_cost_categories`, `company_bank_accounts`, `system_settings`, `department_alert_thresholds`, `users`, và toàn bộ `audit_logs`); **không có quyền cấp/sửa/thu hồi `delegation_grants`** (độc quyền Giám đốc) và **bị chặn hoàn toàn (`403`) khỏi mọi menu và API nghiệp vụ Opportunity/Báo giá/Lợi nhuận/Order/Nhập-Xuất**.

### 3.2. Ma trận quyền hành động (Module 2)

| Hành động nghiệp vụ | `sales_rep` | `dept_manager` | `group_manager` | `director` | `director_assistant` | `it_admin` |
|---|---|---|---|---|---|---|
| Tạo Opportunity | Từ Buyer được giao | Từ mọi Buyer trong phòng | **Không** (chỉ giám sát) | Toàn công ty (nếu cần) | Nếu `full_director_authority` | Không |
| Chỉnh sửa Opportunity, Line Item, Pipeline (1–5), Đàm phán, Next Action | Của mình | Trong phòng | **Không** (chỉ giám sát) | Xem / xử lý ngoại lệ | Nếu `full_director_authority` | Không |
| Phân công / Điều chuyển Opportunity trong phòng | Không | Có | **Cấm** gán NV phòng khác | Không tự ý điều chuyển nội bộ | Không | Không |
| Đề xuất / Duyệt Priority A/B/C | Đề xuất | Xác nhận / Điều chỉnh | Theo dõi | Theo dõi | Theo grant | Không |
| Đề xuất / Xác nhận `Won` (đủ Deposit) | Đề xuất | Kiểm tra & xác nhận sau đối chiếu Kế toán | Theo dõi | Theo dõi / Xác nhận ngoại lệ | Theo grant | Không |
| Phê duyệt **`Director Override` Won** (chưa đủ Deposit) | Đề xuất | Trình lên Giám đốc | Theo dõi / Chuyển tiếp | **Có quyền** | **Nếu Giám đốc chủ động cấp rõ trong `delegation_grants`** | Không |
| Đề xuất / Xác nhận `Lost`, Khôi phục `Lost`, `On Hold` | Đề xuất | Xác nhận | Theo dõi / Yêu cầu giải trình | Xử lý trường hợp đặc biệt | Nếu `full_director_authority` | Không |
| Lập & gửi phê duyệt Báo giá | Có (của mình) | Lập & phê duyệt trong thẩm quyền | Xem xét & chuyển tiếp báo giá vượt thẩm quyền | Phê duyệt báo giá vượt thẩm quyền | Nếu `full_director_authority` | Không |
| Ghi nhận & sửa Activity do mình tạo | Có (có lịch sử sửa; cấm xóa) | Có + yêu cầu NV điều chỉnh sai lệch | **Không** (chỉ xem) | Xem | Theo grant | Không |
| Nhập & cập nhật Estimated Profit / Export Cost | Có (của mình) | Kiểm tra, yêu cầu sửa & xác nhận | Theo dõi | Theo dõi / Đặc biệt | Theo grant | Không |
| Đề xuất / Phê duyệt Tỷ giá riêng | Đề xuất | Duyệt trong biên độ cấu hình | Theo dõi | Duyệt vượt biên độ | Nếu `full_director_authority` | Không |
| Tạo Order cơ bản & Đề xuất / Xác nhận Actual Order Profit | Nhập & đề xuất | Kiểm tra, xác nhận & duyệt yêu cầu điều chỉnh sau xác nhận | Theo dõi | Theo dõi / Đặc biệt | Theo grant | Không |
| Cấu hình ngưỡng cảnh báo (Mục 39) | Không | Chỉnh trong giới hạn `min–max` phòng mình | Theo dõi & đề xuất | Thiết lập `min–max` & ngưỡng từng phòng | Nếu `full_director_authority` | Cấu hình kỹ thuật theo yêu cầu Giám đốc (có log) |
| Xuất Excel/PDF Opportunity & Báo cáo | Theo `role_export_policies` (**mặc định tắt**) | Trong phòng (bật) | Trong nhóm (bật) | Toàn công ty (bật) | Theo `delegation_grants` | Không |
| Xóa vĩnh viễn Opportunity / Line Item / Quotation / Activity / Order | **Cấm** | **Cấm** | **Cấm** | **Cấm** | **Cấm** | **Cấm** |

---

## 4. Chi tiết các luồng nghiệp vụ

### 4.1. Tạo Opportunity, Line Items và Độ đầy đủ dữ liệu (Mục 4–11)
1. **Kiểm tra điều kiện & liên kết Buyer:** Gọi `BuyerPublicService.get_buyer_summary(buyer_id, ctx)` để xác thực Buyer tồn tại, chưa hợp nhất (tự ánh xạ sang hồ sơ chính nếu cần), thuộc đúng quyền của người tạo, và không ở trạng thái `stopped` / `inactive_business` (hoặc cảnh báo rõ nếu đang `paused`).
2. **Tạo nhanh với tối thiểu 2 trường bắt buộc:**
   - `buyer_id` (bắt buộc).
   - Ít nhất 1 dòng sản phẩm ban đầu gồm `product_group_id` (bắt buộc) và `product_id` (chọn từ danh mục `products`) hoặc `product_name` (nhập cụ thể).
   - `opportunity_name` tự sinh nếu người dùng không nhập; `quantity`, `expected_purchase_time`, `buying_requirement` không bắt buộc lúc tạo.
   - Không yêu cầu RFQ chính thức; một Buyer có thể có nhiều Opportunity đồng thời cho các nhu cầu/đợt mua độc lập.
3. **Tự động hóa khi tạo:**
   - Sinh `opportunity_code` bất biến (`VD-OP000001`).
   - Gán `department_id = buyer.department_id`; `owner_user_id` kế thừa `buyer.owner_user_id` (nếu Trưởng phòng tạo cho Buyer `unassigned` thì chọn nhân viên trong phòng hoặc tự phụ trách).
   - Gọi `BuyerPublicService.on_opportunity_created(buyer_id, opportunity_id, ctx)` trong cùng transaction để tự động chuyển Buyer sang trạng thái `has_opportunity` (nếu đang ở 3 trạng thái đầu).
   - Ghi `opportunity_stage_history` (`identified_need`), `opportunity_assignment_history` (`initial_create`), tính `data_completeness` và ghi `audit_logs`.
4. **Quản lý nhiều sản phẩm (`Opportunity Line Items`):**
   - Cho phép thêm, sửa, hoặc gỡ bỏ (`is_active = FALSE`, bắt buộc ghi lý do) từng dòng sản phẩm trong suốt quá trình đàm phán; mọi thay đổi ghi vào `opportunity_line_item_history`.
   - Khi `pricing_mode = 'unit_based'`: nếu có đủ `quantity` và `unit_selling_price`, hệ thống tự tính `estimated_selling_amount = quantity * unit_selling_price` (tương tự cho `estimated_purchasing_amount`). Khi `pricing_mode = 'lump_sum'`: người dùng nhập thẳng tổng doanh thu / giá mua dự kiến.
   - Tự động tính lại `data_completeness` (`incomplete` / `updating` / `basic_complete`) và tổng `Estimated Profit` của Opportunity.

### 4.2. Pipeline 7 giai đoạn, Won, Director Override, Lost, On Hold & Hậu Won (Mục 12–17)
1. **5 giai đoạn phát triển (`identified_need` → `inquiry_rfq_received` → `sourcing_costing` → `quotation_sent` → `negotiation`):**
   - Nhân viên phụ trách (hoặc Trưởng phòng) chủ động chuyển đổi linh hoạt giữa các giai đoạn 1–5 theo thực tế (cho phép tiến hoặc lùi bước khi đàm phán lại); ghi `opportunity_stage_history` (cập nhật `stage_entered_at`) và `audit_logs`.
   - Khi có ít nhất 1 phiên bản báo giá được đánh dấu `sent`, hệ thống gợi ý (hoặc hỗ trợ chuyển nhanh) sang `quotation_sent`.
   - Không được chuyển trực tiếp sang `won` hoặc `lost` qua API cập nhật giai đoạn thường — bắt buộc đi qua quy trình xác nhận bên dưới.
2. **Quy trình xác nhận `Won` đủ Deposit (Mục 13):**
   - Bước 1: Nhân viên tạo yêu cầu `won_full_deposit` kèm thông tin điều kiện thương mại, `deposit_amount_due`, `actual_deposit_received`, `deposit_currency_code`, `deposit_received_date`, `receiving_company_account_id`. Hệ thống tính `outstanding_deposit = deposit_amount_due - actual_deposit_received`; chặn `won_full_deposit` nếu `outstanding_deposit > 0` (hướng dẫn chuyển sang quy trình ngoại lệ `won_director_override`).
   - Bước 2: Trưởng phòng kiểm tra điều kiện thương mại, đối chiếu xác nhận nhận đủ Deposit với Kế toán theo quy trình hiện hành của công ty, nhập `accounting_verification_note` và xác nhận `approved`.
   - Bước 3: Hệ thống chuyển `pipeline_stage = 'won'`, `won_type = 'full_deposit'`, `won_at = now()`, lưu `opportunity_stage_history` & `audit_logs`, đồng thời cho phép khởi tạo/liên kết nhanh `Export Order` qua `ExportOrderPublicService`.
3. **Quy trình `Won` ngoại lệ — `Director Override` (Mục 13):**
   - Áp dụng khi chưa nhận đủ Deposit (`actual_deposit_received < deposit_amount_due` hoặc `actual_deposit_received = 0`).
   - Nhân viên hoặc Trưởng phòng tạo yêu cầu `won_director_override` kèm đủ: `deposit_amount_due`, `actual_deposit_received`, `outstanding_deposit`, `deposit_currency_code`, `override_reason` (bắt buộc), `override_conditions` (nếu có).
   - **Giám đốc (`director`)** — hoặc **`director_assistant`** nếu Giám đốc chủ động cấp rõ quyền này trong `delegation_grants` (ghi truy vết kép `actor_user_id` + `delegation_grant_id`) — phê duyệt/từ chối. Khi duyệt: `pipeline_stage = 'won'`, `won_type = 'director_override'`, lưu đủ thông tin phê duyệt để báo cáo tách riêng `Won đủ Deposit` và `Won ngoại lệ`.
4. **Quy trình `Lost` & Khôi phục `Lost` (Mục 14–15):**
   - Nhân viên tạo yêu cầu `lost` bắt buộc nhập lý do (`proposal_reason`) → Trưởng phòng xem xét & xác nhận (Giám đốc xử lý các trường hợp đặc biệt).
   - Xác nhận `Lost` **tuyệt đối không** đóng hoặc chuyển trạng thái Buyer sang `stopped`.
   - **Khôi phục `Lost`:** Khi Buyer quay lại với **đúng nhu cầu mua hàng cũ**, nhân viên tạo yêu cầu `restore_lost` (chọn giai đoạn quay lại trong nhóm 1–5 và lý do) → Trưởng phòng xác nhận. Hệ thống khôi phục `pipeline_stage`, **giữ nguyên 100% bản ghi `Lost` trước đó trong `opportunity_stage_history`**.
5. **Quy trình `On Hold` (Mục 16):**
   - Nhân viên đề xuất `on_hold` kèm lý do và **bắt buộc** nhập `on_hold_review_date` (hoặc đảm bảo đã có Next Action đang mở) → Trưởng phòng xác nhận.
   - Đặt `is_on_hold = TRUE` (giữ nguyên `pipeline_stage` cũ), tạm dừng cảnh báo đình trệ Pipeline và cảnh báo thiếu hoạt động cho đến `on_hold_review_date`. Khi Buyer tiếp tục giao dịch, Trưởng phòng/nhân viên đề xuất mở lại (`resume_from_hold`) quay về đúng giai đoạn Pipeline cũ.
6. **Bất biến sau `Won` (Mục 17):**
   - Một khi `pipeline_stage = 'won'`, **API cấm chuyển ngược lại `lost` hoặc giai đoạn 1–5**. Mọi biến cố sau Won (hủy đơn, giảm/tăng số lượng, điều chỉnh giá trị) phải ghi nhận trên `export_order_post_won_events` gắn với Order tại `05-export-order`.

### 4.3. Quản lý Báo giá & Phê duyệt Báo giá (Mục 18–19)
1. **Tạo phiên bản báo giá (`Draft`):** Khởi tạo `version_no = max + 1` từ dữ liệu hiện hành của Opportunity & Line Items (hoặc nhân bản từ phiên bản cũ), gắn kèm `linked_profit_version_id` gần nhất và file báo giá (upload PDF/Excel/Word hoặc sinh PDF từ CRM lưu vào `attachments`).
2. **Gửi phê duyệt & kiểm tra thẩm quyền tự động:**
   - Khi nhân viên gửi duyệt (`submit`): chuyển sang `pending_dept_approval`.
   - Hệ thống đánh giá tự động ngưỡng thẩm quyền Trưởng phòng từ `system_settings`:
     - `estimated_profit_usd < 0` (lợi nhuận dự kiến âm), HOẶC
     - `estimated_margin_pct < quotation.dept_mgr_min_margin_pct` (biên lợi nhuận thấp hơn ngưỡng tối thiểu), HOẶC
     - `total_selling_usd > quotation.dept_mgr_max_value_usd` (tổng giá trị vượt hạn mức Trưởng phòng).
   - Nếu **trong thẩm quyền Trưởng phòng**: Trưởng phòng phê duyệt → `approved`, hoặc yêu cầu chỉnh sửa (`revision_requested`), hoặc từ chối (`rejected`), hoặc **chủ động nhấn "Trình vượt cấp"** chuyển sang `pending_group_review`.
   - Nếu **vượt thẩm quyền** (tự động chạm ngưỡng hoặc Trưởng phòng trình vượt cấp): Trưởng phòng xác nhận đã kiểm tra và chuyển lên `pending_group_review` → **Trưởng nhóm** xem xét & chuyển tiếp (`endorsed_to_director`, kèm nhận xét) lên `pending_director_approval` → **Giám đốc** quyết định `approved` / `revision_requested` / `rejected`.
3. **Kiểm soát trước khi gửi Buyer & Vô hiệu hóa duyệt khi sửa đổi:**
   - API đánh dấu gửi báo giá (`POST /api/v1/quotations/{id}/mark-sent`) trả lỗi `409 QUOTATION_NOT_APPROVED` nếu `approval_status != 'approved'`.
   - Mọi thay đổi giá bán, giá vốn, số lượng hoặc điều kiện thương mại ảnh hưởng nội dung đã duyệt **cấm sửa đè phiên bản đã duyệt**; hệ thống tạo phiên bản mới (`version_no + 1`, `supersedes_quotation_id = old_id`), đánh dấu bản cũ `superseded` (nếu chưa gửi) hoặc giữ nguyên bản đã gửi trong lịch sử, và yêu cầu phê duyệt lại từ đầu.

### 4.4. Đàm phán, Activity, Outlook, WhatsApp, Timeline & Next Action (Mục 20–26)
1. **Ghi nhận đàm phán (`opportunity_negotiation_notes`):** Lưu ngắn gọn các điểm thương mại quan trọng theo 8 chủ đề (giá bán, quy cách/chất lượng, số lượng, đóng gói/nhãn mác, thời gian giao, Incoterms, thanh toán, thỏa thuận đặc biệt); không yêu cầu sao chép toàn bộ cuộc trò chuyện.
2. **Ghi nhận Activity 1 lần & chỉnh sửa có lịch sử:**
   - Khi nhân viên tạo Activity trên Opportunity (Email, WhatsApp, Phone Call, Online Meeting, Physical Meeting, Quotation Follow-up, Negotiation, Other — kèm kết quả, file/ảnh chụp WhatsApp và Next Action tùy chọn): `02-opportunity` gọi `BuyerPublicService.record_opportunity_activity(...)` tạo 1 bản ghi duy nhất tại `buyer_activities` và chèn liên kết vào `opportunity_activity_links`, đồng thời cập nhật `opportunities.last_activity_at` và `last_substantive_activity_at` (chỉ cập nhật khi `interaction_quality == 'substantive'`).
   - **Chỉnh sửa Activity (Mục 25):** Nhân viên được phép chỉnh sửa Activity do mình tạo (`PATCH /api/v1/buyer-activities/{id}`) kèm `edit_reason`; hệ thống ghi snapshot trước/sau vào `buyer_activity_edit_history` và `audit_logs`. **Không có endpoint xóa cứng Activity.** Trưởng phòng có quyền gửi cờ `request-adjustment` kèm ghi chú yêu cầu nhân viên điều chỉnh thông tin sai lệch.
3. **Tích hợp Microsoft 365 Outlook *(Lộ trình triển khai giai đoạn sau)*:**
   - Tích hợp tự động Microsoft 365 Outlook qua Microsoft Graph API sẽ được triển khai ở giai đoạn sau; giai đoạn hiện tại nhân viên chủ động ghi nhận các trao đổi Email và WhatsApp quan trọng kèm file/ảnh chụp đính kèm. Khi kích hoạt ở giai đoạn sau, 1 email có thể gắn với **1 hoặc nhiều Opportunity** qua bảng `opportunity_activity_links` (không nhân bản bản ghi email) và lưu file đính kèm trong `shared/attachments`.
4. **Activity Timeline thống nhất (Mục 24):** Endpoint `GET /api/v1/opportunities/{id}/timeline` hợp nhất theo thứ tự thời gian giảm dần (hỗ trợ lọc theo loại sự kiện): Activities (Email, WhatsApp, Call, Meeting...), Quotations (tạo/duyệt/gửi), Negotiation Notes, thay đổi Pipeline/On Hold, thay đổi điều kiện thương mại/Profit Version, và Next Actions + kết quả.
5. **Next Action trên Opportunity (Mục 26):**
   - Mọi Opportunity chưa ở `Won`/`Lost` và không ở `On Hold` phải có ít nhất 1 `opportunity_next_actions` ở trạng thái `not_started` hoặc `in_progress`, **hoặc** đã ghi rõ `no_next_action_reason` trên Opportunity.
   - Khi hoàn thành (`completed`) bắt buộc ghi `result`; khi dời ngày (`reschedule`) bắt buộc ghi `reason`. Trạng thái `overdue` tính động theo ngày hiện tại múi giờ **`Asia/Ho_Chi_Minh (UTC+7)`** và được Celery quét tạo cảnh báo nhắc trước hạn, đến hạn, quá hạn.

### 4.5. Estimated Profit, Chi phí xuất khẩu, Tỷ giá & Lịch sử phiên bản (Mục 27–32)
1. **Công thức thống nhất (`Decimal`):**
   - Từng dòng sản phẩm đang hoạt động (`is_active = TRUE`):
     $$\text{Line Estimated Profit}_{\text{USD}} = \text{Estimated Selling}_{\text{USD}} - \text{Estimated Purchasing}_{\text{USD}} - \text{Allocated Export Cost}_{\text{USD}}$$
   - Tổng Opportunity:
     $$\text{Opportunity Estimated Profit}_{\text{USD}} = \sum_{i \in \text{active lines}} \text{Line Estimated Profit}_{i,\text{USD}}$$
   - Nếu bất kỳ dòng hoạt động nào thiếu doanh thu dự kiến hoặc giá mua dự kiến (hoặc chưa có dòng nào) → đặt `is_profit_calculable = FALSE`, giao diện & API hiển thị rõ *"Chưa đủ cơ sở tính toán"*. **Cấm nhập tay tổng `Estimated Profit`.**
2. **Quản lý `Estimated Export Cost` & Phân bổ thủ công (Mục 28–29):**
   - Nhân viên thêm từng khoản chi phí theo 8 danh mục chuẩn (hoặc danh mục bổ sung), chọn đồng tiền gốc và nhập số tiền gốc → hệ thống tự lấy tỷ giá áp dụng (tỷ giá riêng đã duyệt nếu đồng tiền khoản chi phí trùng đồng tiền chính của Opportunity, ngược lại dùng tỷ giá hệ thống mới nhất) quy đổi sang USD và tự động cộng `estimated_export_cost_usd`.
   - Nhân viên phân bổ thủ công `allocated_amount_usd` cho từng dòng sản phẩm (không bắt buộc chia đều). Hệ thống tính `unallocated_export_cost_usd = estimated_export_cost_usd - sum(allocated_amount_usd)`:
     - Nếu `unallocated_export_cost_usd != 0` → trả cảnh báo rõ phần chưa phân bổ / vượt phân bổ trên UI & API (và chặn xác nhận phiên bản `Estimated Profit` hoàn tất cho đến khi cân khớp `0`).
     - Mọi thay đổi phân bổ ghi vào lịch sử điều chỉnh phân bổ.
3. **Quản trị Đồng tiền & Tỷ giá (Mục 30):**
   - Đồng tiền báo cáo chuẩn là `USD`. Mọi khoản ngoại tệ lưu đủ 5 thông tin: `original_currency_code`, `original_amount`, `exchange_rate_to_usd`, `rate_effective_date`, `amount_usd`.
   - Bảng `exchange_rates` chỉ Giám đốc (hoặc IT theo phê duyệt Giám đốc) cập nhật; nhân viên chỉ đọc.
   - **Đề xuất tỷ giá riêng cho Opportunity:** **Chỉ được đề xuất cho đúng đồng tiền chính (`opportunities.currency_code`) của Opportunity** (từ chối nếu đồng tiền chính là `USD` hoặc `from_currency != opp.currency_code`). Hệ thống tính `deviation_pct = abs(proposed_rate - system_rate) / system_rate * 100`: nếu `deviation_pct <= fx.dept_mgr_max_deviation_pct` (mặc định `3.00%`) → gửi **Trưởng phòng phê duyệt**; nếu vượt ngưỡng → gửi **Giám đốc phê duyệt**.
   - Khi lưu 1 phiên bản `Estimated Profit` (`opportunity_profit_versions`), toàn bộ tỷ giá đã sử dụng được **chụp cố định (immutable snapshot)** — việc cập nhật tỷ giá hệ thống trong tương lai **tuyệt đối không** tự tính lại các phiên bản đã lưu.
4. **Phiên bản `Estimated Profit` & Xác nhận của Trưởng phòng (Mục 31–32):**
   - Mỗi lần lưu phiên bản mới yêu cầu ghi `adjustment_reason`; hệ thống cung cấp màn hình/API so sánh biến động giữa bất kỳ 2 phiên bản nào (`version_a` vs `version_b`) và kiểm tra ngưỡng cảnh báo giảm lợi nhuận đáng kể.
   - Trưởng phòng kiểm tra, có thể `request_adjustment` (yêu cầu nhân viên rà soát) hoặc `confirm` phiên bản. **Xác nhận Estimated Profit hoàn toàn độc lập và KHÔNG thay thế phê duyệt báo giá.**

### 4.6. Liên kết Order & Actual Order Profit (Mục 33–36)
1. **Khởi tạo Order cơ bản qua `ExportOrderPublicService` (`05-export-order`):**
   - Hỗ trợ 2 nguồn khởi tạo: (a) Từ 1 hoặc nhiều Opportunity (thường sau khi `Won`), hoặc (b) **Trực tiếp từ hồ sơ Buyer** (`is_direct_buyer_order = TRUE`, không bắt buộc có Opportunity — đáp ứng Mục 33 và quy tắc M1 XV.3).
   - Xác thực Buyer & quyền phòng qua `BuyerPublicService`; sinh mã đơn bất biến `VD-OR000001`.
2. **Quan hệ Many-to-Many Opportunity – Order (`opportunity_order_links`):**
   - 1 Opportunity có thể gắn nhiều Order (VD: chia thành nhiều đơn thực hiện/nhiều lô xuất khẩu).
   - 1 Order có thể gắn nhiều Opportunity thuộc **cùng phòng kinh doanh & cùng Buyer** (hoặc Buyer đã hợp nhất trong phòng).
   - Sinh `link_code` duy nhất cho mỗi liên kết để truy xuất nguồn gốc giao dịch hai chiều.
3. **Tính toán & Xác nhận `Actual Order Profit` (Mục 34–35):**
   - Công thức:
     $$\text{Actual Order Profit} = \text{Actual Export Revenue} - \text{Actual Purchasing Cost} - \text{Actual Export Cost}$$
   - Nhân viên kinh doanh nhập số liệu thực tế theo đơn hàng (kèm đồng tiền gốc & quy đổi USD theo tỷ giá hiệu lực tại ngày xác nhận) và gửi đề xuất xác nhận `Actual Order Profit`.
   - **Trưởng phòng** kiểm tra và xác nhận (`profit_confirmation_status = 'confirmed'`). Trưởng nhóm và Giám đốc theo dõi. Không xây dựng nghiệp vụ kế toán hay kết nối ngân hàng.
4. **Phân bổ `Actual Order Profit` thủ công & Chống tính trùng lợi nhuận (Mục 34, 36):**
   - Khi 1 Order chỉ liên kết 1 Opportunity: mặc định phân bổ 100% `actual_order_profit_usd` cho Opportunity đó.
   - Khi 1 Order liên kết `k ≥ 2` Opportunity: nhân viên nhập thủ công `allocated_profit_usd` cho từng Opportunity theo thực tế.
   - **Ràng buộc khớp tổng tuyệt đối:** Hệ thống kiểm tra $\sum_{j=1}^{k} \text{allocated\_profit\_usd}_j == \text{order.actual\_order\_profit\_usd}$. Nếu chênh lệch (dù `0.0001` USD) → cảnh báo rõ số lệch và **chặn xác nhận hoàn tất phân bổ** (`422 PROFIT_ALLOCATION_MISMATCH`).
   - **Chống trùng lặp lợi nhuận trên báo cáo:** Báo cáo tổng hợp theo Phòng/Nhóm/Công ty (khi không lọc theo thuộc tính riêng của Opportunity) tính `Actual Order Profit` dựa trên tập `export_orders` duy nhất (mỗi Order tính đúng 1 lần theo số liệu đã xác nhận mới nhất, gồm cả đơn trực tiếp từ Buyer); báo cáo chi tiết theo Opportunity hoặc báo cáo `profit_comparison` **khi có lọc theo thuộc tính riêng của Opportunity** (`pipeline_stage`, `priority`, `outcome_status`, `estimated_profit_min/max`) sử dụng tổng **`allocated_profit_usd`** của các Opportunity khớp bộ lọc (đã cân khớp 100%, không cộng phần đơn trực tiếp hay Opportunity ngoài bộ lọc và cấm tính trùng).
5. **Khóa sửa & Yêu cầu điều chỉnh sau xác nhận (Mục 36):**
   - Sau khi `profit_confirmation_status == 'confirmed'`, API từ chối (`409 ACTUAL_PROFIT_LOCKED`) mọi thao tác sửa trực tiếp của nhân viên.
   - Nhân viên gửi yêu cầu điều chỉnh (`export_order_profit_adjustments`) kèm số liệu mới và lý do → Trưởng phòng phê duyệt hoặc từ chối. Khi duyệt: cập nhật `export_orders`, lưu nguyên vẹn `before_data`/`proposed_data`, đánh dấu lại các phân bổ liên kết cần cân đối lại nếu `actual_order_profit_usd` thay đổi, và báo cáo tự động dùng số liệu đã xác nhận mới nhất.

### 4.7. Xử lý đồng bộ biến động Buyer từ Module 1 (Mục 37)
- **Hợp nhất Buyer trong cùng phòng (`on_buyers_merged`):** Toàn bộ `opportunities` (và `export_orders`) mang `source_buyer_id` tự động cập nhật `buyer_id = target_buyer_id`, ghi `audit_logs`; không mất bất kỳ lịch sử báo giá, đàm phán hay lợi nhuận nào.
- **Nhân viên nghỉ việc / chuyển phòng (`on_employee_offboarded_or_transferred`):** Toàn bộ Opportunity đang mở của nhân viên đó tại **phòng cũ** giữ nguyên `department_id` cũ, chuyển `assignment_status = 'pending_reassignment'`, `owner_user_id = NULL`, chuyển `opportunity_next_actions` và `opportunity_alerts` đang mở cho Trưởng phòng cũ tiếp nhận, tạo cảnh báo `opp_pending_reassignment` để Trưởng phòng cũ phân công lại.
- **Buyer chuyển `stopped` tại phòng:** Không tạo mới Opportunity cho Buyer đã `stopped`; các Opportunity đang mở được cảnh báo để Trưởng phòng xem xét xác nhận đóng `Lost` (giữ nguyên 100% lịch sử; tuyệt đối không chuyển Buyer/Opportunity sang phòng khác).

### 4.8. Cảnh báo, Dashboard 4 vai trò & Báo cáo quản trị (Mục 39–43)
1. **5 nhóm cảnh báo (`opportunity_alerts`) & Cấu hình ngưỡng theo thẩm quyền (Mục 39):**
   - Celery Beat quét định kỳ 5 nhóm:
     1. *Không có hoạt động đáng kể:* Quá `opp.alert.no_substantive_activity_days` (mặc định `14` ngày, giới hạn GĐ `5–45` ngày) không có Activity được phân loại `substantive` (**không reset bộ đếm khi nhân viên chỉ sửa trường thông tin hình thức**).
     2. *Next Action sắp đến hạn / quá hạn:* Nhắc trước `1` ngày, nhắc đúng hạn, quá hạn chuyển cấp theo chuỗi Escalation 4 cấp giống M1.
     3. *Đình trệ tại 1 giai đoạn Pipeline:* Thời gian `now() - stage_entered_at` vượt `opp.alert.stage_stalled_days` (mặc định `21` ngày, giới hạn GĐ `7–90` ngày; bỏ qua Opportunity `Won`, `Lost`, `On Hold`).
     4. *Estimated Profit giảm đáng kể:* Khi lưu phiên bản mới có `estimated_profit_usd` giảm `≥ opp.alert.profit_drop_pct` (mặc định `15%`, giới hạn GĐ `5–50%`) hoặc giảm `≥ opp.alert.profit_drop_usd` (mặc định `1,000 USD`) so với phiên bản trước hoặc phiên bản đã xác nhận → cảnh báo tức thời tới Trưởng phòng.
     5. *Chờ phê duyệt quá hạn:* Yêu cầu `Won`, `Lost`, `On Hold` (hoặc báo giá) ở trạng thái `pending` quá `opp.alert.pending_approval_days` (mặc định `3` ngày, giới hạn GĐ `1–14` ngày).
   - Giám đốc (hoặc IT trong phạm vi Quản trị & Nhật ký) cấu hình giới hạn `min–max` trong `system_settings`; Trưởng phòng điều chỉnh ngưỡng riêng cho phòng mình trong bảng `department_alert_thresholds` tại menu **Quản trị & Nhật ký → Ngưỡng cảnh báo cấp phòng** (`/admin/dept-thresholds`) miễn nằm trong `[min, max]`; Trưởng nhóm xem cấu hình các phòng trong nhóm và gửi kiến nghị điều chỉnh.
2. **Dashboard 4 vai trò (Mục 40 — không dùng `Win Probability %`):**
   - *Tích hợp giao diện & API hợp nhất:* Dữ liệu dashboard của `02-opportunity` được cung cấp qua `OpportunityPublicService.get_dashboard_snapshot` và hợp nhất cùng `01-buyer` trong **1 API duy nhất `GET /api/v1/dashboard/unified`** (tuyệt đối không JOIN chéo bảng giữa các module). Trên Web UI, màn hình **Tổng quan** duy nhất (`/dashboard`, mục cấp 1 đầu tiên trên thanh điều hướng) chỉ hiển thị **đúng 1 góc nhìn cố định theo vai trò tài khoản đăng nhập** (thuần xem báo cáo & thống kê, không có nút chuyển vai trò hay nút tạo mới), gồm 3 tab **Tổng hợp toàn diện**, **Phân tích Khách hàng** (`/dashboard?tab=buyer`) và **Phân tích Cơ hội & Đơn hàng** (`/dashboard?tab=opportunity`).
   - *Nhân viên (`sales_rep`):* Opportunity đang phụ trách, phân bổ theo Pipeline Stage, danh sách Next Action, công việc quá hạn (`UTC+7`), báo giá chờ phê duyệt, tổng `Estimated Profit` và **KPI lợi nhuận thực tế cá nhân (`USD` & `% hoàn thành`)**.
   - *Trưởng phòng (`dept_manager`):* Tổng Opportunity của phòng, Pipeline theo giai đoạn, tổng `Estimated Profit`, thống kê `Won` (tách `đủ Deposit` vs `Director Override`) / `Lost`, tổng `Actual Order Profit` đã xác nhận, **KPI lợi nhuận phòng (`USD` & `% hoàn thành`) & bảng hiệu suất/KPI từng nhân viên trong phòng**, cảnh báo & công việc quá hạn.
   - *Trưởng nhóm (`group_manager`):* Tổng hợp Pipeline các phòng trong nhóm, so sánh `Estimated Profit`, so sánh `Won`/`Lost`, so sánh `Actual Order Profit` & **tiến độ KPI lợi nhuận các phòng / toàn văn phòng (`USD` & `%`)**, bảng hiệu quả giữa các phòng.
   - *Giám đốc (`director`):* Tổng quan toàn công ty, so sánh Văn phòng/Nhóm A và B, so sánh động toàn bộ các phòng đang hoạt động, tổng doanh thu dự kiến (`Estimated Revenue`), tổng `Estimated Profit`, tổng `Actual Order Profit` & **KPI lợi nhuận toàn công ty**, tỷ lệ chuyển đổi thực tế (tách rõ `Won đủ Deposit` vs `Won ngoại lệ`), xu hướng tăng trưởng theo tháng/quý.
3. **6 nhóm Chỉ số quản trị, Bộ lọc 12 tiêu chí & Xuất báo cáo (Mục 41–43):**
   - 6 nhóm chỉ số: (1) Số Opportunity mới, (2) Số Opportunity theo Pipeline Stage, (3) Tỷ lệ chuyển đổi thực tế (`Won / (Won + Lost)` và `Won / Tổng tạo mới`, tách rõ `full_deposit` vs `director_override`), (4) Giá trị doanh thu dự kiến (`Estimated Revenue`), (5) So sánh `Estimated Profit`, `Actual Order Profit` & **KPI lợi nhuận 3 tầng (USD)** *(lưu ý: khi lọc theo thuộc tính riêng của Opportunity như `pipeline_stage`, `priority`, `outcome_status`, `estimated_profit_min/max`, chỉ tiêu `Actual Order Profit` chỉ tính tổng `allocated_profit_usd` của các Opportunity khớp bộ lọc; khi không lọc thuộc tính Opportunity thì tính tổng từ tập `export_orders` duy nhất trong phạm vi quyền để không tính trùng)*, (6) Hiệu quả chăm sóc & tỷ lệ hoàn thành Next Action đúng hạn *(các chỉ số hoạt động chăm sóc chỉ phục vụ quản trị, không tự động gắn KPI tính thưởng; KPI tính thưởng tập trung vào lợi nhuận thực tế 3 tầng USD)*.
   - 12 tiêu chí lọc: khoảng thời gian chuẩn (`period`, `date_from`, `date_to`, `compare_previous`), `group_id`, `department_id`, `owner_user_id`, `buyer_id`, `country_code`, `product_group_id`, `pipeline_stage`, `priority`, `outcome_status` (`won_full_deposit` | `won_director_override` | `lost` | `on_hold` | `active`), khoảng `estimated_profit_min/max`, khoảng `actual_order_profit_min/max`.
   - Xuất **Excel (`.xlsx`) và PDF (`.pdf` có Unicode tiếng Việt)** bất đồng bộ qua Celery (`202 Accepted` → `GET /api/v1/jobs/{job_id}`), áp dụng `role_export_policies` & `AccessContext`, chống Excel Formula Injection, ghi đầy đủ `export_logs` và `audit_logs`.

---

## 5. Tổng quan REST API (`02-opportunity` & lõi `05-export-order`)

Tuân thủ [api-conventions.md](../../shared/api-conventions.md) (`snake_case`, mọi `Decimal` serialize dạng chuỗi thập phân, không mở `DELETE` xóa cứng):

| Nhóm | Endpoint tiêu biểu |
|---|---|
| Opportunity Core & Timeline | `GET/POST /api/v1/opportunities`, `GET/PATCH /api/v1/opportunities/{id}`, `POST /api/v1/opportunities/{id}/assign`, `POST /api/v1/opportunities/{id}/reassign`, `GET /api/v1/opportunities/{id}/timeline` |
| Line Items & Competitors | `GET/POST /api/v1/opportunities/{id}/line-items`, `PATCH /api/v1/opportunities/{id}/line-items/{lid}`, `POST /api/v1/opportunities/{id}/line-items/{lid}/remove`, `GET /api/v1/opportunities/{id}/line-items/history`, `GET/POST/PATCH /api/v1/opportunities/{id}/competitors` |
| Priority & Pipeline Workflows | `POST /api/v1/opportunities/{id}/priority-proposals`, `POST /api/v1/opportunity-priority-proposals/{pid}/decide`, `POST /api/v1/opportunities/{id}/stage`, `POST /api/v1/opportunities/{id}/stage-requests`, `GET /api/v1/opportunity-stage-requests`, `POST /api/v1/opportunity-stage-requests/{rid}/decide`, `GET /api/v1/opportunities/{id}/stage-history` |
| Quotations & Approvals | `GET/POST /api/v1/opportunities/{id}/quotations`, `GET/PATCH /api/v1/quotations/{qid}`, `POST /api/v1/quotations/{qid}/submit`, `POST /api/v1/quotations/{qid}/decide`, `POST /api/v1/quotations/{qid}/mark-sent`, `GET /api/v1/quotations/{qid}/pdf` |
| Negotiation, Activities & Next Actions | `GET/POST/PATCH /api/v1/opportunities/{id}/negotiation-notes`, `POST /api/v1/opportunities/{id}/activities`, `POST /api/v1/opportunities/{id}/activities/link`, `PATCH /api/v1/buyer-activities/{aid}`, `POST /api/v1/buyer-activities/{aid}/request-adjustment`, `GET/POST /api/v1/opportunities/{id}/next-actions`, `POST /api/v1/opportunity-next-actions/{nid}/complete`, `POST /api/v1/opportunity-next-actions/{nid}/reschedule` |
| Estimated Profit, Costs & FX | `GET/POST/PATCH /api/v1/opportunities/{id}/export-costs`, `POST /api/v1/opportunities/{id}/export-costs/{cid}/remove`, `PUT /api/v1/opportunities/{id}/export-cost-allocations`, `POST /api/v1/opportunities/{id}/fx-rate-requests`, `POST /api/v1/opportunity-fx-rate-requests/{rid}/decide`, `GET/POST /api/v1/opportunities/{id}/profit-versions`, `GET /api/v1/opportunities/{id}/profit-versions/compare`, `POST /api/v1/opportunity-profit-versions/{vid}/confirm` |
| Export Orders (lõi `05-export-order`) & Links | `GET/POST /api/v1/export-orders`, `GET/PATCH /api/v1/export-orders/{oid}`, `POST /api/v1/export-orders/{oid}/submit-profit`, `POST /api/v1/export-orders/{oid}/confirm-profit`, `POST /api/v1/export-orders/{oid}/profit-adjustments`, `POST /api/v1/export-order-profit-adjustments/{aid}/decide`, `POST /api/v1/export-orders/{oid}/post-won-events`, `GET/POST /api/v1/opportunities/{id}/order-links`, `PUT /api/v1/export-orders/{oid}/profit-allocations` |
| Alerts, Unified Dashboard & Reports | `GET /api/v1/opportunity-alerts`, `PATCH /api/v1/opportunity-alerts/{aid}/status`, `PUT /api/v1/department-alert-thresholds`, `GET /api/v1/dashboard/unified` *(qua `OpportunityPublicService`)*, `GET /api/v1/opportunity-reports/{metric_group}`, `POST /api/v1/opportunity-reports/{metric_group}/export`, `POST /api/v1/opportunities/export` |
| Shared Catalogs & Attachments | `GET/POST/PATCH /api/v1/admin/products`, `/admin/export-cost-categories`, `/admin/exchange-rates`, `/admin/company-bank-accounts`, `POST /api/v1/attachments`, `GET /api/v1/attachments/{aid}/download` |

---

## 6. Giao tiếp liên module (Public Services & Ports)

Tuân thủ tuyệt đối kiến trúc Modular Monolith (**cấm đọc/ghi/JOIN trực tiếp bảng của module khác**):

### 6.1. `02-opportunity` tiêu thụ từ `01-buyer` (`BuyerPublicService` mở rộng)
- Đã có ở Module 1: `get_buyer_summary`, `get_buyers_batch` *(trả kèm `buyer_master_id` & `master_buyer_code` chỉ cho cấp quản trị)*, `get_buyer_master_summary`, `get_primary_contact`, `verify_buyer_belongs_to_department`, `on_opportunity_created`, `record_opportunity_activity`.
- Mở rộng phục vụ M2:
  - `list_activities_by_ids(db, activity_ids, ctx) -> list[ActivitySummaryDTO]` — nạp chi tiết Activity/Email đã liên kết cho Opportunity Activity Timeline mà không JOIN trực tiếp `buyer_activities`.
  - `update_activity_with_history(db, activity_id, payload, edit_reason, ctx) -> ActivitySummaryDTO` — cho phép nhân viên sửa Activity do mình tạo có lưu `buyer_activity_edit_history`.
  - `request_activity_adjustment(db, activity_id, note, ctx) -> None` — Trưởng phòng yêu cầu chỉnh sửa Activity sai lệch.
  - `link_outlook_email_to_opportunities(db, email_or_activity_id, opportunity_ids, ctx) -> UUID` — liên kết 1 email Outlook với 1 hoặc nhiều Opportunity.

### 6.2. `02-opportunity` cung cấp cho `01-buyer` & `08-executive-report`
- **`OpportunityPublicService`** (`backend/app/modules/opportunity/public_service.py`):
  - Triển khai cụ thể **`OpportunityReadPort`** (`backend/app/modules/buyer/ports.py`) và đăng ký tại khởi động ứng dụng (`set_opportunity_read_port(...)`):
    - `get_buyer_opportunities(buyer_id, ctx)` → điền dữ liệu thật cho **Hồ sơ Buyer 360° (Tab 5 — Opportunities)** và đếm `active_opportunity_count` trên thanh tổng quan.
    - `get_pipeline_metrics(allowed_department_ids)` → điền dữ liệu Pipeline thật cho **Dashboard 4 vai trò của Module 1**.
  - Cung cấp các hook vòng đời Buyer (`OpportunityLifecyclePort`) cho `01-buyer` gọi khi xảy ra biến động:
    - `on_buyers_merged(db, target_buyer_id, source_buyer_ids, actor)`
    - `on_employee_offboarded_or_transferred(db, user_id, old_department_id, event_type, reason, actor)`
    - `on_buyer_stopped(db, buyer_id, reason, actor)`
  - Hỗ trợ `05-export-order` và `08-executive-report`: `get_opportunity_summary`, `get_opportunities_batch`, `get_order_profit_allocations(order_id)`.

### 6.3. Lõi `05-export-order` cung cấp cho `02-opportunity` & `01-buyer`
- **`ExportOrderPublicService`** (`backend/app/modules/export_order/public_service.py`):
  - `create_basic_order(...)`, `get_order_summary(order_id, ctx)`, `get_orders_batch(order_ids, ctx)`, `record_post_won_event(...)`, `verify_order_belongs_to_department_and_buyer(order_id, department_id, buyer_id)`.
- Triển khai cụ thể **`OrderHistoryReadPort`** (`backend/app/modules/buyer/ports.py`) và đăng ký tại khởi động ứng dụng (`set_order_history_read_port(...)`):
  - Tự động cung cấp dữ liệu thật cho **Hồ sơ Buyer 360° (Tab 6 — Order History)**, tự động tính **vòng đời Buyer** (`Buyer mới` 0 đơn / `Buyer đã giao dịch` ≥ 1 đơn / `Buyer tái giao dịch` ≥ 2 đơn), quét cảnh báo **nguy cơ mất giao dịch (`churn_risk`)**, và các báo cáo **`Customer Retention` / `Buyer Performance`** của Module 1.

---

## 7. Yêu cầu phi chức năng, bảo mật và vận hành

- **Responsive Web (Desktop & Mobile ≥ `360px`):** Bảng Pipeline hỗ trợ cả dạng **Kanban/List trên Desktop** và **thẻ gọn + thao tác nhanh trên điện thoại** (cập nhật giai đoạn, ghi nhận WhatsApp + chụp ảnh đính kèm, tạo/hoàn thành Next Action, duyệt nhanh báo giá/Won cho Trưởng phòng).
- **Độ chính xác tài chính tuyệt đối:** Toàn bộ giá bán, giá mua, chi phí xuất khẩu, tỷ giá, số lượng, `Estimated Profit`, `Actual Order Profit`, `Deposit` và phân bổ lợi nhuận dùng `Decimal` (Python) + `NUMERIC(18,4)` / `NUMERIC(18,6)` (PostgreSQL) + serialize dạng chuỗi thập phân qua JSON & Excel.
- **Bảo mật dữ liệu thương mại nhạy cảm:**
  - Phân vùng `department_id` và RBAC thực thi ở tầng Service & SQL; không lộ sự tồn tại bản ghi ngoài phạm vi (không oracle `403`/`404`).
  - File đính kèm (báo giá, ảnh WhatsApp, tệp email) kiểm tra định dạng cho phép (PDF, XLSX, DOCX, PNG, JPG, WEBP), giới hạn kích thước (mặc định tối đa `15 MB`/file), kiểm tra magic bytes, chống path traversal, và bắt buộc xác thực `AccessContext` khi tải về.
  - PostgreSQL Triggers chặn `DELETE` vĩnh viễn trên `opportunities`, `opportunity_line_items`, `opportunity_quotations`, `opportunity_profit_versions`, `export_orders`, `opportunity_order_links` và chặn `UPDATE`/`DELETE` trên bảng lịch sử bất biến.
- **Tác vụ nền (Celery + Redis):** Xuất Excel/PDF báo cáo & danh sách Opportunity, quét 5 nhóm cảnh báo định kỳ + chuyển cấp Escalation *(tích hợp đồng bộ Microsoft 365 Outlook sẽ kích hoạt ở giai đoạn triển khai sau)*.
- **Ngôn ngữ:** Mã kỹ thuật/enum/JSON dùng tiếng Anh (`snake_case`), tên hiển thị danh mục và 100% giao diện người dùng hiển thị bằng **tiếng Việt**.

---

## 8. Tiêu chí nghiệm thu (Acceptance Criteria — Mục 46)

### 8.1. Điều kiện triển khai song song & Cổng nghiệm thu trước vận hành chính thức
Mã nguồn **Module 2 (`02-opportunity`)** cùng lõi tối thiểu **`05-export-order`** được triển khai kỹ thuật **song song** với Module 1 (kết nối trực tiếp `OpportunityReadPort`/`OrderHistoryReadPort` và chuẩn hóa trên 2 migration `20261222_0001` & `20261222_0002`), đồng thời **bắt buộc hoàn tất ký Biên bản nghiệm thu nghiệp vụ cả Module 1 (Mục XXIV) và Module 2 (Mục 46)** có Giám đốc cùng đại diện các cấp quản lý kinh doanh xác nhận trước khi đưa vào vận hành chính thức (go-live).

### 8.2. Bảy nhóm tình huống kiểm thử nghiệm thu bắt buộc (Ánh xạ Mục 46 A–G)

1. **Nhóm A — Tạo Opportunity:**
   - Tạo được Opportunity ngay khi xác định nhu cầu cụ thể (không bắt buộc có RFQ chính thức).
   - Tạo thành công chỉ với `Buyer` + `Product` (không bắt buộc nhập đủ số lượng/ngày mua/giá ngay từ đầu); `Opportunity Name` và `Opportunity Code` (`VD-OP000001`, bất biến) tự sinh.
   - Một Buyer tạo được nhiều Opportunity; một Opportunity thêm/sửa/gỡ mềm được nhiều dòng sản phẩm (`Line Items`) có lưu lịch sử, cấm xóa vĩnh viễn; tự động chuyển trạng thái Buyer sang `has_opportunity`.
2. **Nhóm B — Pipeline:**
   - Hiển thị đủ 7 giai đoạn; linh hoạt chuyển giai đoạn 1–5 có lưu `opportunity_stage_history`.
   - Quy trình `Won` đủ Deposit hoạt động đúng (chặn xác nhận nếu chưa đủ Deposit); `Director Override` chỉ cho **Giám đốc** (hoặc **Trợ lý Giám đốc** khi được Giám đốc chủ động cấp rõ quyền này trong `delegation_grants`, ghi truy vết kép) phê duyệt và chặn mọi vai trò khác; báo cáo tách bạch `Won đủ Deposit` và `Won ngoại lệ`.
   - Quy trình `Lost` và `On Hold` (bắt buộc review date hoặc Next Action) yêu cầu xác nhận của Trưởng phòng; `Lost` không đóng Buyer; khôi phục `Lost` bảo toàn 100% lịch sử `Lost` cũ.
   - Sau khi `Won` không thể chuyển ngược về `Lost`/Pipeline; biến cố hậu Won ghi nhận riêng trên `export_order_post_won_events`.
3. **Nhóm C — Báo giá và Activity:**
   - Chặn đánh dấu/gửi báo giá chính thức (`sent`) khi chưa ở trạng thái `approved`; phê duyệt vượt thẩm quyền đi đúng luồng Trưởng phòng → Trưởng nhóm → Giám đốc; thay đổi giá/số lượng/điều kiện thương mại tạo phiên bản mới & yêu cầu duyệt lại, không ghi đè hay xóa bản cũ.
   - Activity Timeline hiển thị đầy đủ Email, WhatsApp, Call, Meeting, Quotation, Negotiation, thay đổi Pipeline, Next Action & kết quả.
   - Ghi nhận thủ công Email và WhatsApp quan trọng kèm ảnh/file đính kèm và liên kết được với 1 hoặc nhiều Opportunity không ghi trùng *(tích hợp tự động Microsoft 365 Outlook sẽ kiểm thử và nghiệm thu ở giai đoạn triển khai sau)*.
   - Nhân viên chỉnh sửa được Activity do mình tạo có lưu lịch sử cũ/mới; Trưởng phòng gửi được yêu cầu điều chỉnh; **không xóa vĩnh viễn được Activity**.
4. **Nhóm D — Estimated Profit & Tỷ giá:**
   - Tự tính đúng `Estimated Profit` theo từng dòng (`unit_based` và `lump_sum`) và tổng toàn Opportunity bằng `Decimal` (cấm nhập tay tổng lợi nhuận; thiếu dữ liệu báo *chưa đủ cơ sở tính toán*).
   - Quản lý từng khoản `Estimated Export Cost` theo danh mục; phân bổ chi phí thủ công theo từng dòng, cảnh báo nếu chưa phân bổ hết/lệch tổng, lưu lịch sử.
   - Quy đổi đúng sang `USD` theo tỷ giá công ty; nhân viên bị chặn sửa tỷ giá hệ thống; tỷ giá riêng **chỉ áp dụng theo đồng tiền chính của Opportunity** và đi đúng luồng phê duyệt (Trưởng phòng trong biên độ / Giám đốc vượt biên độ); cập nhật tỷ giá hệ thống mới **không làm thay đổi** các phiên bản `Estimated Profit` đã lưu.
   - So sánh được biến động lợi nhuận giữa các phiên bản; xác nhận `Estimated Profit` không thay thế phê duyệt báo giá.
5. **Nhóm E — Order và Actual Order Profit:**
   - Hỗ trợ đầy đủ 1 Opportunity – nhiều Order, 1 Order – nhiều Opportunity, và Order trực tiếp từ Buyer không cần Opportunity; cập nhật đồng bộ `Order History` & vòng đời trên Hồ sơ Buyer 360° (M1).
   - Phân bổ `Actual Order Profit` thủ công; hệ thống **chặn xác nhận hoàn tất phân bổ** nếu tổng phân bổ không khớp chính xác `Actual Order Profit`.
   - Trưởng phòng xác nhận được `Actual Order Profit`; sau xác nhận nhân viên không tự sửa được mà phải gửi yêu cầu điều chỉnh để Trưởng phòng phê duyệt kèm lưu trước/sau.
6. **Nhóm F — Phân quyền & Cô lập dữ liệu:**
   - `sales_rep` chỉ xem/sửa Opportunity & Order được giao; truy cập ID ngoài phạm vi trả `404` không rò rỉ dữ liệu.
   - `dept_manager` quản lý toàn bộ phòng mình, không xem phòng khác; `group_manager` xem/giám sát các phòng trong nhóm (**chỉ có thể tạo và chuyển giao Buyer cho Trưởng phòng — mặc định Trưởng phòng quản lý — không tự quản lý/chăm sóc Buyer, không tạo/sửa Opportunity hay Đơn hàng, bị chặn gán NV phòng khác**); `director` xem toàn công ty và là cấp duy nhất cấp/thu hồi `delegation_grants`; `director_assistant` hoạt động đúng mọi quyền và phạm vi do Giám đốc chủ động cấp trong `delegation_grants` (kể cả `Director Override` nếu Giám đốc cấp rõ, có truy vết kép); `it_admin` **bị chặn hoàn toàn (`403`) khỏi tất cả các trang và API nghiệp vụ kinh doanh (kể cả nhập/xuất)** và không có quyền cấp/thu hồi ủy quyền.
   - Xuất báo cáo/Excel tuân thủ `role_export_policies` & phạm vi quyền, không vượt quyền.
   - Đồng bộ đúng các sự kiện M1: hợp nhất trong phòng, offboard/chuyển phòng (giữ tại phòng cũ; không chuyển Opportunity giữa các phòng).
7. **Nhóm G — Dashboard KPI 3 tầng, Cảnh báo & Báo cáo:**
   - 4 Dashboard hiển thị đúng số liệu theo cấp quản lý & **KPI lợi nhuận 3 tầng (USD)** (Nhân viên → Phòng/Trưởng phòng → Văn phòng/Trưởng nhóm), không dùng `Win Probability (%)`.
   - Không tính trùng `Actual Order Profit` khi 1 Order liên kết nhiều Opportunity hoặc khi tổng hợp nhiều phòng.
   - Phân biệt rạch ròi `Estimated Profit` và `Actual Order Profit`, `Won đủ Deposit` và `Won ngoại lệ`.
   - 12 bộ lọc hoạt động chính xác (khi lọc `profit_comparison` theo thuộc tính riêng của Opportunity thì `Actual Order Profit` chỉ tính tổng `allocated_profit_usd` của các Opportunity khớp bộ lọc), so sánh kỳ trước đúng, xuất Excel & PDF thành công qua Celery và ghi đầy đủ `export_logs` + `audit_logs`.
   - 5 nhóm cảnh báo phát hiện đúng (kể cả cảnh báo không có tương tác thực chất và giảm lợi nhuận đột ngột); Trưởng phòng chỉ chỉnh được ngưỡng trong giới hạn `min–max` Giám đốc cấu hình.

---

## 9. Bảng truy vết nguồn (Source Traceability)

| Phần trong `spec.md` | Mục tương ứng trong Tài liệu nghiệp vụ M2 v1.1 (29/12/2026) | Tài liệu chuẩn dùng chung & liên kết |
|---|---|---|
| 1. Nguyên tắc, mục tiêu & phạm vi | Phần I (Mục 1–3), Phần IX, Kết luận | `AGENTS.md`, `raci-governance.md` |
| 2. Mô hình dữ liệu (20 nhóm dữ liệu) | Phần II–VII, Phần VIII (Mục 45) | `db-conventions.md`, `catalogs.md` |
| 3. Phân quyền & cô lập dữ liệu | Mục 7, 13, 19, 32, 37–38, 43 | `auth-rbac.md`, `raci-governance.md` |
| 4.1 Tạo Opportunity, Line Items & Độ đầy đủ | Phần II (Mục 4–11) | `catalogs.md` |
| 4.2 Pipeline 7 giai đoạn, Won, Override, Lost, On Hold, Hậu Won | Phần III (Mục 12–17) | `auth-rbac.md` |
| 4.3 Báo giá & Phê duyệt Báo giá | Phần IV (Mục 18–19) | `api-conventions.md` |
| 4.4 Đàm phán, Activity, Outlook, WhatsApp, Timeline, Next Action | Phần IV (Mục 20–26) | `01-buyer/spec.md` |
| 4.5 Estimated Profit, Export Cost, Tỷ giá & Phiên bản | Phần V (Mục 27–32) | `db-conventions.md` |
| 4.6 Liên kết Order & Actual Order Profit | Phần V (Mục 33–36) | `db-conventions.md` |
| 4.7 Đồng bộ biến động Buyer từ Module 1 | Mục 37 | `01-buyer/spec.md` |
| 4.8 Cảnh báo, Dashboard 4 vai trò & Báo cáo | Phần VII (Mục 39–43) | `api-conventions.md`, `raci-governance.md` |
| 6. Giao tiếp liên module | Mục 3, 22, 33, 37, 44 | `AGENTS.md`, `01-buyer/spec.md` |
| 7. Phi chức năng, bảo mật & vận hành | Mục 43–44 | `db-conventions.md`, `api-conventions.md` |
| 8. Tiêu chí nghiệm thu (A–G) | Mục 46 (A–G) | `01-buyer/spec.md` |
