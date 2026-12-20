# Danh mục dùng chung và Cấu hình động (`docs/shared/catalogs.md`)

Tài liệu quy định các danh mục chuẩn và tham số cấu hình dùng chung giữa các module trong **NuoiHeoMo**. Toàn bộ danh mục tổ chức, thị trường và ngưỡng cảnh báo được **quản trị động trong PostgreSQL** để doanh nghiệp dễ dàng mở rộng trong tương lai mà không cần sửa mã nguồn.

> **Quy ước ngôn ngữ:** Trong CSDL và API, cột mã định danh (`code`) và các giá trị enum kỹ thuật sử dụng **tiếng Anh**; cột tên hiển thị (`name`) sử dụng **tiếng Việt**. Trên giao diện người dùng (UI) bắt buộc hiển thị hoàn toàn bằng **tiếng Việt**.

## 1. Cơ cấu tổ chức (Nhóm & Phòng kinh doanh)

Quản lý bằng 2 bảng động trong `shared`:
- **`sales_groups`**: `id (UUID)`, `code` (VD: `GROUP_A`, `GROUP_B`), `name` (`Nhóm A`, `Nhóm B`), `manager_user_id`, `is_active`, `created_at`, `updated_at`.
- **`departments`**: `id (UUID)`, `group_id (FK -> sales_groups)`, `code` (VD: `A1`..`A7`, `B1`..`B7`), `name`, `manager_user_id`, `is_active`, `created_at`, `updated_at`.

### Dữ liệu khởi tạo mẫu (Seed)
- 2 nhóm: **Nhóm A** (`GROUP_A`), **Nhóm B** (`GROUP_B`).
- 14 phòng kinh doanh: `A1`, `A2`, `A3`, `A4`, `A5`, `A6`, `A7` (thuộc Nhóm A) và `B1`, `B2`, `B3`, `B4`, `B5`, `B6`, `B7` (thuộc Nhóm B).
- **Khả năng mở rộng:** Giám đốc (hoặc IT theo phê duyệt Giám đốc) có thể tạo thêm Nhóm mới, tạo thêm Phòng mới thuộc Nhóm, đổi tên hiển thị hoặc ngừng kích hoạt phòng cũ (không xóa cứng để bảo toàn lịch sử Buyer và báo cáo lịch sử).

## 2. Bảng quy đổi Quốc gia → Khu vực thị trường (`countries` & `market_regions`)

- **`market_regions`**: `id (UUID)`, `code`, `name`, `display_order`, `is_active`.
- **`countries`**: `code CHAR(2) PK` (chuẩn ISO 3166-1 alpha-2, VD: `DE`, `US`, `JP`, `AE`), `name`, `market_region_id (FK -> market_regions)`, `is_active`.
- **Quy tắc tự động quy đổi:** Khi tạo hoặc cập nhật `country_code` của Buyer, hệ thống tự động suy ra `market_region_id` từ bảng `countries`. Khi quản trị chỉnh sửa ánh xạ `Country → Market/Region` trong bảng danh mục, các Buyer đã tạo trước đó **giữ nguyên `market_region_id` lịch sử (snapshot)** trừ khi có tác vụ đồng bộ lại được quản trị kích hoạt tường minh.
- **Seed mặc định:** Danh sách quốc gia chuẩn ISO 3166-1 ánh xạ vào 7 khu vực thương mại quốc tế chuẩn (`NORTH_AMERICA` → `Bắc Mỹ`, `EUROPE` → `Châu Âu`, `MIDDLE_EAST` → `Trung Đông`, `ASIA_PACIFIC` → `Châu Á – Thái Bình Dương`, `AFRICA` → `Châu Phi`, `LATIN_AMERICA` → `Mỹ La-tinh`, `OCEANIA` → `Châu Đại Dương`); có thể chỉnh sửa phân nhóm trên trang quản trị theo chiến lược thị trường của Viet Delta.

## 3. Danh mục nghiệp vụ Buyer chuẩn

### 3.1. `buyer_source` (Bắt buộc khi tạo hồ sơ khai thác phòng — Tầng 2, riêng theo từng phòng)
| Mã chuẩn (`code` — tiếng Anh) | Tên hiển thị (`name` — tiếng Việt) | Ghi chú |
|---|---|---|
| `alibaba` | Sàn Alibaba | Không tự động xếp tiềm năng A khi mới tạo |
| `tradesparq` | Dữ liệu Tradesparq | Không tự động xếp tiềm năng A khi mới tạo |
| `google_search` | Tìm kiếm trực tuyến | |
| `importer_website` | Trang web nhà nhập khẩu | |
| `company_importer_list` | Danh sách nhà nhập khẩu công ty | |
| `referral_relationship` | Giới thiệu / Quan hệ | |
| `trade_fair_exhibition` | Hội chợ / Triển lãm | |
| `other` | Nguồn khác (ghi rõ) | **Bắt buộc nhập `buyer_source_other_detail`** |

### 3.2. `buyer_type` (Không bắt buộc — lưu độc lập trên hồ sơ phòng `buyers` và chuẩn hóa Golden Record trên `buyer_masters`)
| Mã chuẩn (`code` — tiếng Anh) | Tên hiển thị (`name` — tiếng Việt) | Ghi chú |
|---|---|---|
| `importer` | Nhà nhập khẩu | |
| `distributor` | Nhà phân phối | |
| `wholesaler` | Đơn vị bán buôn | |
| `manufacturer` | Nhà sản xuất | |
| `trading_company` | Công ty thương mại | |
| `agent_broker` | Đại lý / Môi giới | |
| `retailer` | Đơn vị bán lẻ | |
| `other` | Loại khác (ghi rõ) | **Bắt buộc nhập `buyer_type_other_detail`** |

### 3.3. `product_groups` (Quan hệ nhiều-nhiều với Buyer; quản trị động trong DB)
Seed mặc định 4 nhóm sản phẩm cốt lõi của Viet Delta:
- `frozen_food` — Thực phẩm đông lạnh
- `coconut_products` — Sản phẩm từ dừa
- `sea_moss` — Rong biển / Tảo biển
- `canned_food` — Thực phẩm đóng hộp

*(Cho phép Giám đốc bổ sung nhóm sản phẩm mới trong tương lai mà không cần sửa code.)*

### 3.4. `buyer_status` (6 trạng thái chuẩn)
| Mã chuẩn | Tên tiếng Việt | Quyền cập nhật | Miễn Next Action |
|---|---|---|---|
| `newly_recorded` | Mới ghi nhận | Nhân viên / Trưởng phòng *(nếu đang ở `paused`/`stopped`, nhân viên bắt buộc gửi đề xuất `restore_status` để Trưởng phòng duyệt)* | Không |
| `approaching` | Đang tiếp cận | Nhân viên / Trưởng phòng *(nếu đang ở `paused`/`stopped`, nhân viên bắt buộc gửi đề xuất `restore_status` để Trưởng phòng duyệt)* | Không |
| `developing_relationship` | Đang phát triển quan hệ | Nhân viên / Trưởng phòng *(nếu đang ở `paused`/`stopped`, nhân viên bắt buộc gửi đề xuất `restore_status` để Trưởng phòng duyệt)* | Không |
| `has_opportunity` | Có cơ hội kinh doanh | Nhân viên / Trưởng phòng / Tự động khi có Opportunity (M2) *(nếu đang ở `paused`/`stopped`, nhân viên bắt buộc gửi đề xuất `restore_status` để Trưởng phòng duyệt)* | Không |
| `paused` | Tạm ngưng theo đuổi | Nhân viên đề xuất lý do → **Trưởng phòng phê duyệt** *(mở lại cần `restore_status` được Trưởng phòng duyệt)* | **Có** |
| `stopped` | Ngừng khai thác | Nhân viên đề xuất lý do → **Trưởng phòng phê duyệt** *(mở lại cần `restore_status` được Trưởng phòng duyệt)* | **Có** |

### 3.5. Trường hợp phân loại đặc biệt (`special_classification`)
Quản lý tách biệt (chạy song song) với 6 trạng thái chính, nhân viên đề xuất → Trưởng phòng xác nhận (hoặc Trưởng phòng xác nhận trực tiếp), lưu lịch sử, **được miễn yêu cầu Next Action** tương tự `paused`/`stopped`, và cho phép khôi phục:
- `not_qualified` — **Not Qualified** (Buyer không phù hợp với định hướng/chiến lược hiện tại)
- `inactive_business` — **Inactive Business** (Doanh nghiệp đã đóng cửa, giải thể hoặc ngừng hoạt động)

### 3.6. Mức tiềm năng (`potential_level`)
- Buyer mới tạo có mức tiềm năng mặc định là `NULL` (*Chưa phân loại*).
- `A` — Tiềm năng cao
- `B` — Tiềm năng trung bình
- `C` — Tiềm năng thấp
- Nhân viên đề xuất kèm đánh giá tiêu chí (với nguồn `alibaba`/`tradesparq` bắt buộc có bằng chứng nhu cầu thực tế); Trưởng phòng xác nhận, điều chỉnh hoặc gán trực tiếp mức `A/B/C` (bắt buộc nhập lý do & lưu lịch sử).

### 3.7. Vòng đời Buyer (`lifecycle_stage` — tự động tính từ lịch sử đơn hàng thành công chưa bị hủy)
- **Đơn hàng thành công:** Đơn hàng đã xác nhận và chưa bị hủy (`order_status != 'cancelled'`); nếu đơn bị hủy sau đó thì số đơn và vòng đời được tính lại theo thực tế.
- **Số đơn hàng tái giao dịch:** `max(0, Tổng đơn hàng thành công - 1)` (tính từ đơn thứ 2 trở đi).
- Phân nhóm loại trừ nhau trên biểu đồ Retention:
  - `new_buyer`: `0` đơn hàng thành công
  - `transacted_buyer`: `= 1` đơn hàng thành công *(lưu ý: khi tính tổng nhóm "Buyer đã từng giao dịch" cho tỷ lệ chuyển đổi là `≥ 1` đơn, gồm cả `transacted_buyer` và `repeat_buyer`)*
  - `repeat_buyer`: `≥ 2` đơn hàng thành công

### 3.8. Loại tương tác (`interaction_type`) & Phân loại thực chất (`interaction_quality`)
- Loại tương tác chuẩn thống nhất gồm 8 loại:
  - `email` (Email), `whatsapp` (WhatsApp), `phone_call` (Điện thoại), `online_meeting` (Họp trực tuyến), `physical_meeting` (Gặp trực tiếp), `quotation_follow_up` (Theo dõi báo giá), `negotiation` (Đàm phán), `other` (Khác).
- Phân loại chất lượng: `ordinary` (tương tác thông thường) | `substantive` (tương tác thực chất).
- Cấp hoạt động (`activity_scope`): `buyer_level` | `opportunity_level`.

### 3.9. Trạng thái xử lý cảnh báo (`alert_status`)
- `new`, `accepted`, `in_progress`, `completed`, `no_action_required` (chỉ từ cấp Trưởng phòng trở lên, bắt buộc nhập `resolution_reason`).

## 4. Danh mục dùng chung cho Opportunity (`02-opportunity`) & Đơn hàng xuất khẩu (`05-export-order`)

- **`products`** (quản trị động, gắn `product_group_id`): lưu danh mục sản phẩm cụ thể theo từng nhóm sản phẩm (VD: `Frozen Mango`, `Frozen Pineapple` thuộc `frozen_food`); vẫn cho phép nhập tên sản phẩm cụ thể trên Opportunity Line Item khi sản phẩm chưa có sẵn trong danh mục.
- **`export_cost_categories`** (quản trị động): khởi tạo 8 khoản chi phí xuất khẩu chuẩn (`inland_transportation`, `customs_documentation`, `inspection_certification`, `phytosanitary_health_cert`, `co_cost`, `forwarding_handling`, `bank_charges`, `other_export_costs`).
- **`exchange_rates`** (quản trị động bởi Giám đốc / IT theo phê duyệt): tỷ giá quy đổi các đồng tiền giao dịch (`VND`, `EUR`, `JPY`, `CNY`, `GBP`, ...) sang `USD` theo ngày hiệu lực; tỷ giá đã áp dụng trên phiên bản tính toán được chụp cố định (snapshot).
- **`company_bank_accounts`** (quản trị động): danh mục tham chiếu tài khoản ngân hàng công ty dùng ghi nhận khi xác nhận `Won` đủ Deposit (không kết nối ngân hàng).
- **Danh mục thương mại chuẩn (enum / cấu hình):**
  - `incoterms`: `FOB`, `CIF`, `CFR`, `EXW`, `CNF`, `DDP`, `DAP`, `FCA`, `OTHER`.
  - `payment_terms`: `TT`, `LC`, `DP`, `DA`, `CAD`, `MIXED`, `OTHER`.
  - `units`: `MT`, `KG`, `CARTON`, `CONTAINER_20FT`, `CONTAINER_40FT`, `PCS`, `OTHER`.
  - `opportunity_pipeline_stage` (7 giai đoạn): `identified_need`, `inquiry_rfq_received`, `sourcing_costing`, `quotation_sent`, `negotiation`, `won`, `lost` (kèm cờ tách biệt `is_on_hold`).
  - `opportunity_priority`: `A` (Cao), `B` (Trung bình), `C` (Thấp).
  - `opportunity_next_action_status`: `not_started`, `in_progress`, `completed` (trạng thái `overdue` tự tính theo ngày hạn).

## 5. Cấu hình hệ thống động (`system_settings`)

Lưu trong bảng `system_settings` (`key`, `value_json`, `description`, `updated_by_user_id`, `updated_at`), Giám đốc có quyền điều chỉnh và mọi thay đổi ghi `audit_logs`:

| Khóa cấu hình | Giá trị khởi tạo mẫu | Ý nghĩa |
|---|---|---|
| `reporting.default_currency` | `"USD"` | Đồng tiền hiển thị mặc định cho lợi nhuận đơn hàng xuất khẩu & báo cáo |
| `buyer_master.code_prefix` | `"VD-BM"` | Tiền tố mã Buyer Master toàn công ty tự sinh (`VD-BM000001`, đệm tối thiểu 6 chữ số) |
| `buyer.code_prefix` | `"VD-B"` | Tiền tố mã hồ sơ khai thác Buyer theo phòng tự sinh (`VD-B000001`, đệm tối thiểu 6 chữ số) |
| `alert.next_action_remind_before_days` | `1` | Nhắc nhân viên trước ngày đến hạn Next Action (ngày) |
| `alert.next_action_escalate_dept_mgr_days` | `2` | Quá hạn Next Action bao nhiêu ngày thì cảnh báo lên Trưởng phòng |
| `alert.dept_mgr_escalate_group_mgr_days` | `5` | Trưởng phòng chưa xử lý cảnh báo bao nhiêu ngày thì chuyển cấp lên Trưởng nhóm |
| `alert.group_mgr_escalate_director_days` | `7` | Vấn đề chưa xử lý ở cấp Trưởng nhóm bao nhiêu ngày thì báo lên Giám đốc |
| `alert.unattended_buyer_days` | `7` | Buyer mới tạo/phân công chưa có hoạt động chăm sóc |
| `alert.priority_risk_no_substantive_days` | `30` | Số ngày không có tương tác thực chất → cảnh báo nhắc việc nguy cơ mất quyền ưu tiên khai thác *(chỉ nhắc việc, không tự động chuyển Buyer cho người khác)* |
| `alert.churn_risk_no_order_days` | `180` | Số ngày kể từ đơn hàng thành công gần nhất chưa có đơn mới → cảnh báo nguy cơ mất giao dịch |
| `duplicate.fuzzy_name_threshold` | `0.75` | Ngưỡng tương đồng tên công ty (`pg_trgm`) để đánh dấu *có khả năng trùng* |
| `outlook.sync_interval_minutes` | `10` | Chu kỳ Celery đồng bộ email Microsoft 365 Outlook |
| `ui.default_page_size` | `20` | Số bản ghi hiển thị mặc định trên mỗi trang danh sách bảng (`5–100`, đồng bộ với `page_size` mặc định `20` tại `api-conventions.md`) |
| `opportunity.code_prefix` | `"VD-OP"` | Tiền tố mã Opportunity tự sinh (`VD-OP000001`, đệm 6 chữ số) |
| `export_order.code_prefix` | `"VD-OR"` | Tiền tố mã Order cơ bản tự sinh (`VD-OR000001`, đệm 6 chữ số) |
| `quotation.dept_mgr_min_margin_pct` | `"5.00"` | Biên lợi nhuận dự kiến tối thiểu thuộc thẩm quyền duyệt của Trưởng phòng (%) — thấp hơn tự động trình vượt cấp |
| `quotation.dept_mgr_max_value_usd` | `"200000.0000"` | Hạn mức tổng giá trị báo giá (USD) thuộc thẩm quyền Trưởng phòng — vượt quá trình Trưởng nhóm → Giám đốc |
| `fx.dept_mgr_max_deviation_pct` | `"3.00"` | Biên độ lệch tối đa (%) so với tỷ giá hệ thống mà Trưởng phòng được duyệt tỷ giá riêng (**chỉ áp dụng theo đồng tiền chính của Opportunity**; vượt biên độ trình Giám đốc) |
| `opp.alert.no_substantive_activity_days` | `14` *(min `5`, max `45`)* | Số ngày Opportunity không có tương tác thực chất (Trưởng phòng tùy chỉnh trong khoảng min–max) |
| `opp.alert.stage_stalled_days` | `21` *(min `7`, max `90`)* | Số ngày Opportunity đình trệ tại 1 giai đoạn Pipeline |
| `opp.alert.profit_drop_pct` | `"15.00"` *(min `5`, max `50`)* | Tỷ lệ (%) sụt giảm `Estimated Profit` so với phiên bản trước kích hoạt cảnh báo lên Trưởng phòng |
| `opp.alert.profit_drop_usd` | `"1000.0000"` | Mức giảm tuyệt đối (USD) của `Estimated Profit` kích hoạt cảnh báo lên Trưởng phòng |
| `opp.alert.pending_approval_days` | `3` *(min `1`, max `14`)* | Số ngày yêu cầu phê duyệt Won/Lost/On Hold/Báo giá chờ xử lý quá hạn |
