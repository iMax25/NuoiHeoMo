# Quy ước API và tác vụ nền (`docs/shared/api-conventions.md`)

Tài liệu quy định chuẩn thiết kế REST API (FastAPI), định dạng dữ liệu trao đổi với Frontend (React/TypeScript) và quy ước tác vụ bất đồng bộ (Celery + Redis) cho toàn hệ thống **NuoiHeoMo**.

## 1. Quy ước URL, phiên bản và HTTP Method

- Đường dẫn gốc: `/api/v1/<resource>` (số nhiều, `kebab-case`, VD: `/api/v1/buyer-masters`, `/api/v1/buyers`, `/api/v1/buyer-imports`, `/api/v1/delegation-grants`).
- Hành động nghiệp vụ có quy trình rõ ràng (không chỉ CRUD đơn thuần) dùng sub-resource động từ rõ nghĩa:
  - `POST /api/v1/buyer-masters/{master_id}/verify`
  - `POST /api/v1/buyer-masters/merge`
  - `POST /api/v1/buyers/{buyer_id}/status-requests`
  - `POST /api/v1/buyers/{buyer_id}/reassign`
  - `POST /api/v1/buyers/merge`
  - `POST /api/v1/opportunities/{opportunity_id}/stage-requests`
- Quy ước phương thức:
  - `GET`: truy vấn, không thay đổi trạng thái.
  - `POST`: tạo mới hoặc thực thi hành động nghiệp vụ / khởi tạo job bất đồng bộ.
  - `PATCH`: cập nhật một phần các trường cho phép sửa.
  - `PUT`: thay thế toàn bộ cấu hình / danh mục.
  - **Không mở endpoint `DELETE` xóa cứng** đối với Buyer, Contact, Activity và các bản ghi nghiệp vụ cần bảo toàn lịch sử.

## 2. Định dạng JSON và kiểu dữ liệu

- Toàn bộ tên khóa JSON dùng **`snake_case`** thống nhất giữa FastAPI Pydantic schemas và TypeScript types.
- **Tiền tệ, lợi nhuận, tỷ giá, khối lượng (`Decimal`):**
  - Serialize thành **chuỗi thập phân (`string`)** trong JSON (VD: `"12500.5000"`), kèm `"currency_code": "USD"`.
  - Tuyệt đối không chuyển sang `number`/`float` khi truyền qua API, lưu state tính toán trên frontend hoặc xuất Excel để tránh sai số nhị phân.
- **Thời gian:**
  - `TIMESTAMPTZ`: chuỗi ISO 8601 UTC có hậu tố `Z` (VD: `"2026-12-14T09:30:00Z"`).
  - `DATE`: chuỗi ISO `YYYY-MM-DD` (VD: `"2026-12-20"`).
- **UUID:** chuỗi chuẩn RFC 4122 chữ thường.

## 3. Khuôn dạng phản hồi chuẩn

### 3.1. Phản hồi đơn lẻ
Trả trực tiếp object tài nguyên với HTTP `200 OK` hoặc `201 Created`:
```json
{
  "id": "01945a2b-...",
  "buyer_code": "VD-B000001",
  "department_id": "...",
  "created_at": "2026-12-14T09:30:00Z"
}
```

### 3.2. Phản hồi danh sách có phân trang
Tham số query chuẩn: `page` (mặc định `1`, tối thiểu `1`), `page_size` (mặc định `20`, tối đa `100`), `sort_by`, `sort_order` (`asc` | `desc`).
```json
{
  "items": [],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_items": 142,
    "total_pages": 8
  }
}
```

### 3.3. Phản hồi lỗi chuẩn
Mọi lỗi HTTP `4xx` / `5xx` trả về cấu trúc thống nhất kèm `request_id` (lấy từ header `X-Request-ID` hoặc tự sinh):
```json
{
  "error": {
    "code": "FORBIDDEN_CROSS_DEPARTMENT_ACCESS",
    "message": "Bạn không có quyền truy cập dữ liệu của phòng kinh doanh khác.",
    "details": {},
    "request_id": "req_01945a..."
  }
}
```

### 3.4. Quy ước mã trạng thái HTTP, bảo mật thông tin & kiểm soát xung đột
- `401 Unauthorized`: chưa đăng nhập, token hết hạn hoặc tài khoản đã bị khóa/thu hồi phiên (`token_version` thay đổi → force logout tức thời, chặn mọi request đọc/ghi/tải file export).
- `403 Forbidden`: đã đăng nhập nhưng vượt thẩm quyền hành động của vai trò (VD: `it_admin` gọi bất kỳ API nghiệp vụ nào, `sales_rep` cố phân công Buyer hoặc chọn `No Action Required`, `group_manager` cố sửa thông tin Buyer).
- `404 Not Found`: tài nguyên không tồn tại **hoặc nằm ngoài phạm vi phòng/người phụ trách được phép xem**.
  - **Quy tắc chuẩn chống IDOR / lộ thông tin liên phòng:** Khi Nhân viên, Trưởng phòng hoặc Trưởng nhóm truy cập trực tiếp `id` của Buyer/Master/Contact/Opportunity/Order ngoài phạm vi phòng/nhóm của mình, API **thống nhất trả `404 Not Found`** với thông báo chung — **tuyệt đối không phân biệt `403` vs `404` và không trả về tên công ty, mã Buyer/Master, trạng thái hay tên phòng đang nắm giữ**. Toàn bộ nhánh `/api/v1/buyer-masters/*` chặn cứng `403` đối với `sales_rep`, `dept_manager` và `it_admin`.
- `409 Conflict`: xung đột trạng thái nghiệp vụ, bao gồm:
  - `DUPLICATE_BUYER_INTRA_DEPARTMENT`: trùng rõ ràng Buyer trong cùng phòng (cùng `buyer_master_id`, cùng `normalized_domain`, cùng `(normalized_company_name, country_code)` hoặc trùng `email_normalized` của Contact);
  - `DUPLICATE_BUYER_MASTER`: Giám đốc sửa Golden Record trùng `normalized_domain` hoặc `(normalized_company_name, country_code)` với 1 bản ghi Master khác;
  - `MASTER_MERGE_INTRA_DEPT_CONFLICT`: không thể hợp nhất 2 Master khi tồn tại phòng đồng thời có hồ sơ ở cả 2 Master (yêu cầu hợp nhất nội bộ phòng trước);
  - duyệt yêu cầu đã được xử lý, trùng mã cấu hình, hoặc **xung đột chỉnh sửa đồng thời — Optimistic Locking** khi 2 người cùng cập nhật 1 bản ghi với `updated_at`/`version` đã cũ.
- `422 Unprocessable Entity`: lỗi kiểm tra dữ liệu đầu vào (thiếu trường bắt buộc, sai định dạng URL/Email/Phone, ngày tương tác ở tương lai, thiếu ghi chú khi chọn `Other`, thiếu lý do khi từ chối đề xuất hoặc chọn `No Action Required`, file import vượt `10 MB` / `5.000 dòng` hoặc không an toàn Zip Bomb/XXE).

### 3.5. Bảo mật tệp Nhập / Xuất Excel
- Giới hạn tệp nhập Excel (`.xlsx`): dung lượng tối đa **`10 MB`**, tối đa **`5.000 dòng`/lần nhập**, kiểm tra định dạng ZIP/XML an toàn (chống Zip Bomb, XXE/DTD).
- Mọi ô văn bản khi xuất Excel (`.xlsx`) bắt buộc trung hòa **Excel Formula Injection** (chèn dấu nháy đơn `'` trước các ký tự kích hoạt công thức `=`, `+`, `-`, `@`, `TAB`, `CR`, `LF`).

## 4. Kiểm soát phân quyền ở tầng API và Service

- Mọi endpoint nghiệp vụ bắt buộc đi qua dependency xác thực `get_current_access_context` (FastAPI `Depends`):
  - Xác minh token hợp lệ và kiểm tra trạng thái hoạt động (`is_active`, `token_version` trong DB/Redis) để bảo đảm khóa tài khoản có hiệu lực tức thời.
  - Nạp danh sách `allowed_department_ids`, `role`, và mọi `active_delegation_grants` còn hạn của người dùng.
- Tầng Service kiểm tra quyền hành động (`can(action, target)`) **trước** khi đọc/ghi dữ liệu; tầng Repository áp dụng điều kiện lọc phạm vi trực tiếp trong SQL.
- Không chấp nhận `department_id` hoặc `owner_user_id` do client gửi lên nếu trái với vai trò hiện tại (VD: Nhân viên tạo Buyer luôn bị ép gán `department_id` và `owner_user_id` từ `AccessContext` phía server).

## 5. Quy ước tác vụ nền (Celery + Redis)

Các tác vụ nặng hoặc cần đồng bộ định kỳ bắt buộc chạy trên Celery Worker:
1. **Nhập dữ liệu Buyer từ Excel** (parse, validate, quét trùng trong phòng, tạo bản xem trước, thực thi nhập chính thức).
2. **Xuất báo cáo & dữ liệu ra Excel / PDF** (kèm ghi audit log xuất dữ liệu).
3. **Đồng bộ email Microsoft 365 Outlook qua Microsoft Graph API** *(lộ trình triển khai giai đoạn sau — không bắt buộc cho go-live giai đoạn đầu; khi kích hoạt sẽ chạy định kỳ theo tài khoản công ty đang hoạt động)*.
4. **Quét định kỳ cảnh báo & Escalation** (quá hạn Next Action, Buyer bị bỏ quên, nguy cơ mất giao dịch, hết hạn ủy quyền Trợ lý Giám đốc).

### Contract API cho tác vụ bất đồng bộ
- Khởi tạo job trả về `202 Accepted`:
```json
{
  "job_id": "01945a2b-...",
  "job_type": "report_export_excel",
  "status": "queued",
  "created_at": "2026-12-14T09:30:00Z"
}
```
- Trạng thái job chuẩn: `queued` → `processing` → `completed` | `failed` | `expired`.
- Tra cứu trạng thái qua `GET /api/v1/jobs/{job_id}` (chỉ người tạo job hoặc Giám đốc/IT trong phạm vi quyền được phép xem/tải). File tải về phục vụ qua endpoint có xác thực quyền (không dùng URL công khai không kiểm tra quyền).

## 6. Bộ lọc thời gian chuẩn cho Báo cáo & Dashboard

Các endpoint báo cáo dùng chung tham số:
- `period`: `today` | `this_week` | `this_month` | `this_quarter` | `this_year` | `custom`
- `date_from`, `date_to` (`YYYY-MM-DD`, bắt buộc khi `period=custom`)
- `compare_previous`: `true` | `false` (mặc định `true` — tự động tính kỳ liền trước tương ứng và % biến động)
- `timezone`: mặc định **`Asia/Ho_Chi_Minh` (`UTC+7`)** — áp dụng thống nhất cho toàn bộ mốc ngày nghiệp vụ (*Hôm nay*, *Đến hạn*, *Quá hạn* Next Action, *Nguy cơ mất giao dịch* và khoảng lọc báo cáo; ngày đầu tuần là **Thứ Hai**). Khi chọn `period=custom` kéo dài `N` ngày, *"kỳ trước tương ứng"* tự động là `N` ngày liền kề ngay trước `date_from`. Mọi truy vấn DB quy đổi sang khoảng `TIMESTAMPTZ` UTC.
