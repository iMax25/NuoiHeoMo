# Quy ước API và tác vụ nền (`docs/shared/api-conventions.md`)

Tài liệu quy định chuẩn thiết kế REST API (FastAPI), định dạng dữ liệu trao đổi với Frontend (React/TypeScript) và quy ước tác vụ bất đồng bộ (Celery + Redis) cho toàn hệ thống **NuoiHeoMo**.

## 1. Quy ước URL, phiên bản và HTTP Method

- Đường dẫn gốc: `/api/v1/<resource>` (số nhiều, `kebab-case`, VD: `/api/v1/buyers`, `/api/v1/buyer-imports`, `/api/v1/delegation-grants`).
- Hành động nghiệp vụ có quy trình rõ ràng (không chỉ CRUD đơn thuần) dùng sub-resource động từ rõ nghĩa:
  - `POST /api/v1/buyers/{buyer_id}/status-requests`
  - `POST /api/v1/buyers/{buyer_id}/reassign`
  - `POST /api/v1/buyers/merge`
  - `POST /api/v1/disputes/{dispute_id}/resolve`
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

### 3.4. Quy ước mã trạng thái HTTP & bảo mật thông tin
- `401 Unauthorized`: chưa đăng nhập, token hết hạn hoặc tài khoản đã bị khóa/thu hồi phiên.
- `403 Forbidden`: đã đăng nhập nhưng vượt phạm vi vai trò hoặc phòng kinh doanh.
  - **Quy tắc chống lộ thông tin liên phòng:** Khi Nhân viên hoặc Trưởng phòng truy cập trực tiếp `buyer_id` thuộc phòng khác, API trả `403` hoặc `404` với thông báo chung, **tuyệt đối không trả về tên công ty, mã Buyer, trạng thái hay tên phòng đang nắm giữ**.
- `404 Not Found`: tài nguyên không tồn tại trong phạm vi nhìn thấy.
- `409 Conflict`: xung đột trạng thái nghiệp vụ (VD: duyệt yêu cầu đã được xử lý, trùng mã cấu hình).
- `422 Unprocessable Entity`: lỗi kiểm tra dữ liệu đầu vào (thiếu trường bắt buộc, thiếu ghi chú khi chọn `Other`, thiếu lý do khi chọn `No Action Required`).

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
3. **Đồng bộ email Microsoft 365 Outlook qua Microsoft Graph API** (định kỳ theo từng tài khoản công ty đang hoạt động).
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
- `timezone`: mặc định `Asia/Ho_Chi_Minh` dùng để quy đổi mốc ngày bắt đầu/kết thúc kỳ sang khoảng `TIMESTAMPTZ` UTC khi truy vấn DB.
