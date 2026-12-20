# Quy ước Xác thực và Phân quyền (`docs/shared/auth-rbac.md`)

Tài liệu quy định cơ chế đăng nhập, quản lý định danh nhân sự, phân quyền theo vai trò (RBAC), phân vùng phòng kinh doanh và cơ chế ủy quyền của Giám đốc áp dụng trên toàn hệ thống **NuoiHeoMo**.

## 1. Cơ chế xác thực (Authentication)

### 1.1. Xác thực chính: Microsoft Entra ID (Azure AD) SSO
- Mặc định cho toàn bộ người dùng Viet Delta: đăng nhập qua **Microsoft Entra ID (OIDC / OAuth 2.0 Authorization Code + PKCE)** bằng tài khoản Microsoft 365 công ty (VD: `sales1@vietdelta.com.vn`).
- Lợi ích: người dùng trên máy tính công ty đã liên kết Outlook có thể đăng nhập một chạm, đồng thời liên kết trực tiếp với quyền **Microsoft Graph API** để đồng bộ email Outlook.
- Backend xác minh ID token từ Microsoft Entra ID, đối chiếu người dùng nội bộ trong DB và phát hành phiên CRM (HTTP-only Secure Cookie / JWT ngắn hạn + Refresh Token có theo dõi `token_version` trong Redis/DB để thu hồi tức thời).

### 1.2. Xác thực dự phòng: Tài khoản nội bộ (Local JWT)
- Chỉ bật cho:
  1. Tài khoản cứu hộ `it_admin` (phòng trường hợp cấu hình Entra ID gặp sự cố).
  2. Môi trường `dev` / `staging` / kiểm thử tự động khi chưa cấu hình Azure App Registration.
- Mật khẩu lưu băm bằng `Argon2id`. Môi trường `production` tắt đăng nhập mật khẩu đối với tài khoản kinh doanh thông thường (trừ tài khoản cứu hộ được IT cấu hình tường minh).

### 1.3. Tách biệt định danh nhân sự (`user_id`) khi tái cấp email chức danh
- Vì công ty có thể sử dụng email theo chức danh (VD: `sales1@vietdelta.com.vn`) và bàn giao máy tính + hộp thư cho nhân viên mới khi nhân viên cũ nghỉ việc:
  - Khóa định danh duy nhất của nhân sự trong hệ thống là **`user_id` (UUID)** — **không dùng địa chỉ `email` làm khóa chính**.
  - Ràng buộc duy nhất của `email` và `microsoft_oid` là **partial unique index chỉ áp dụng với tài khoản đang hoạt động (`WHERE is_active = TRUE`)**.
  - Khi nhân sự cũ (A) nghỉ việc:
    1. Khóa `user_id` của A (`is_active = FALSE`, `locked_at = now()`, tăng `token_version` để hủy mọi phiên đang mở).
    2. Toàn bộ dữ liệu và lịch sử tương tác/email của A **giữ nguyên gắn với hồ sơ Buyer** (thuộc phòng kinh doanh). Buyer của A chuyển trạng thái **Chờ phân công lại**.
    3. Khi nhân sự mới (B) tiếp nhận hộp thư `sales1@vietdelta.com.vn`, IT tạo một `user_id` mới cho B (gắn `email` đang hoạt động và `mailbox_assigned_at`).
    4. Khi Trưởng phòng phân công Buyer cũ cho B, **B xem được toàn bộ lịch sử chăm sóc/email trước đó trên Hồ sơ Buyer 360°** để tiếp tục làm việc liền mạch; còn Audit Log phân biệt rõ tác giả trước bàn giao là **A** và sau bàn giao là **B** (chống ghi trùng email cũ nhờ `internet_message_id`).
- **Cấm dùng chung tài khoản nhân viên:** Một `user_id` đang hoạt động tương ứng đúng một cá nhân thực tế.

## 2. Sáu vai trò hệ thống

| Mã vai trò (`role`) | Tên nghiệp vụ | Phạm vi dữ liệu mặc định | Ghi chú đặc thù |
|---|---|---|---|
| `sales_rep` | Nhân viên Kinh doanh | Chỉ Buyer do mình tạo hoặc được phân công trong phòng mình | Không xem Buyer của nhân viên khác, không xem phòng khác, không tự nhận Buyer chưa phân công. |
| `dept_manager` | Trưởng phòng | Toàn bộ Buyer thuộc **1 phòng kinh doanh** được gán | Có thể tự tạo Buyer và tự chăm sóc hoặc chuyển giao cho sales cùng phòng; quản lý, phân công, điều chuyển, thu hồi quyền ưu tiên, xử lý trùng trong phòng; không xem chi tiết phòng khác, không tự ý chuyển phòng. |
| `group_manager` | Trưởng nhóm | Toàn bộ Buyer thuộc **các phòng trong 1 nhóm** (VD: Nhóm A hoặc Nhóm B) | Có thể tạo Buyer nhưng **chỉ được chuyển giao trực tiếp cho Trưởng phòng thuộc nhóm**, **không thể tự chăm sóc Buyer** (không tự phụ trách, không chỉnh sửa/ghi tương tác Buyer, không tạo/sửa Opportunity hay Đơn hàng); giám sát trùng & tranh chấp trong nhóm, duyệt báo giá vượt cấp; **cấm** tự ý chuyển Buyer giữa các phòng, phân công lại nhân viên phòng khác, tự động hợp nhất hay tước quyền khai thác. |
| `director` | Giám đốc | Toàn bộ công ty (mọi Nhóm và Phòng) | Quyết định chính sách, giám sát trùng & tranh chấp liên nhóm (theo nguyên tắc bằng chứng thực tế, không phân bổ chủ quan), cấp/thu hồi quyền ủy quyền. |
| `director_assistant` | Trợ lý Giám đốc | **Không có quyền mặc định** (`none`) | Chỉ truy cập và thao tác trong phạm vi, mức quyền và thời hạn được Giám đốc cấp qua `delegation_grants`. |
| `it_admin` | Bộ phận IT | Toàn quyền trong khu vực **Quản trị & Nhật ký** (tương đương Giám đốc); không truy cập các menu/dữ liệu nghiệp vụ kinh doanh | **Toàn quyền tương đương Giám đốc tại khu vực Quản trị & Nhật ký** (Nhóm/Phòng, Quốc gia & Thị trường, Danh mục KH/SP/Tỷ giá/TK nhận Deposit, Tài khoản & Nhân sự kể cả các vai trò đặc quyền — trừ tự khóa chính mình & khóa Giám đốc cuối cùng, Ngưỡng hệ thống & Chính sách xuất dữ liệu, Ngưỡng cảnh báo cấp phòng, Ủy quyền Trợ lý Giám đốc, và tra cứu toàn bộ Nhật ký hệ thống `audit_logs`). **Vẫn bị chặn hoàn toàn (`403`) và ẩn khỏi mọi menu/API nghiệp vụ kinh doanh** (`01-buyer`, `02-opportunity`, `05-export-order`, xuất dữ liệu kinh doanh, phê duyệt/tranh chấp). Mọi thao tác quản trị đều ghi audit log. |

## 3. Ma trận quyền dữ liệu tổng quát (Module 1)

| Nhóm hành động | `sales_rep` | `dept_manager` | `group_manager` | `director` | `director_assistant` | `it_admin` |
|---|---|---|---|---|---|---|
| Xem chi tiết Buyer | Của mình | Trong phòng | Trong nhóm | Toàn công ty | Theo `delegation_grant` | Không mặc định (chỉ hỗ trợ kỹ thuật có log) |
| Tạo Buyer | Trong phòng (tự phụ trách) | Trong phòng (tự chăm sóc hoặc giao sales cùng phòng) | Trong nhóm (**chỉ chuyển giao cho Trưởng phòng cùng nhóm**, không tự chăm sóc) | Toàn công ty (nếu cần) | Nếu được cấp toàn quyền | Không |
| Chỉnh sửa hồ sơ Buyer / Contact / Tương tác | Của mình | Trong phòng | **Không** (chỉ giám sát, không trực tiếp chăm sóc) | Toàn công ty | Nếu được cấp toàn quyền | Không |
| Phân công / Điều chuyển trong phòng | Không | Có | Không (không vượt cấp gán nhân viên phòng) | Không tự ý điều chuyển nội bộ phòng | Nếu được cấp | Không |
| Chuyển Buyer giữa các phòng | Không | Không | **Cấm tự ý** | Không phân bổ chủ quan (chỉ xử lý qua quy trình tranh chấp) | Không | **Cấm** |
| Xử lý / Hợp nhất Buyer trùng trong phòng | Không | Có (hoặc người được chỉ định trong phòng) | Giám sát | Giám sát | Nếu được cấp | Hỗ trợ kỹ thuật theo quyết định |
| Nhận biết Buyer trùng giữa các phòng | **Không** | **Không** | Trong nhóm | Toàn công ty | Theo `delegation_grant` | Không tự xử lý |
| Phê duyệt Tạm ngưng / Ngừng khai thác / Khôi phục từ Tạm ngưng·Ngừng khai thác / Not Qualified / Inactive Business / Tiềm năng A-B-C | Đề xuất | Phê duyệt / Điều chỉnh | Xem / Giám sát | Xem / Giám sát | Theo `delegation_grant` | Không |
| Giám sát & ghi nhận giải quyết tranh chấp liên phòng | Không | Cung cấp bằng chứng | Trong nhóm | Liên nhóm (A–B) | Nếu được cấp toàn quyền | Không |
| Xuất báo cáo / Buyer Data (Excel/PDF) | Mặc định tắt (cấu hình theo vai trò) | Trong phòng | Trong nhóm | Toàn công ty | Theo `delegation_grant` | Không (bị chặn khỏi menu nghiệp vụ) |
| Quản trị danh mục, tài khoản, chính sách xuất, ngưỡng, ủy quyền & Nhật ký hệ thống | Không | Chỉ Ngưỡng cảnh báo phòng mình | Chỉ xem Ngưỡng cảnh báo nhóm | Toàn quyền | Theo `delegation_grant` (trừ tạo/khóa TK đặc quyền & cấp ủy quyền) | **Toàn quyền tương đương Giám đốc** (ghi audit log) |
| Xóa vĩnh viễn Buyer | **Cấm** | **Cấm** | **Cấm** | **Cấm** | **Cấm** | **Cấm** |

## 4. Cơ chế ủy quyền của Giám đốc (`delegation_grants`)

Đáp ứng mục IV.5 và quyết định nghiệp vụ đã chốt:
- **Trợ lý Giám đốc (`director_assistant`)** mặc định không thấy bất kỳ dữ liệu Buyer hay báo cáo nào.
- Giám đốc (hoặc Bộ phận IT trong khu vực Quản trị & Nhật ký) tạo và thu hồi bản ghi `delegation_grants` với các thuộc tính bắt buộc:
  - `grantee_user_id`: người được cấp quyền (chủ yếu là Trợ lý Giám đốc; thiết kế mở để sau này Giám đốc có thể cấp quyền xem đối chiếu tạm thời giữa các bộ phận nếu cần).
  - `granted_by_user_id`: Giám đốc cấp quyền.
  - `access_level`:
    - `read_only`: chỉ xem dữ liệu và báo cáo trong phạm vi.
    - `read_and_export`: xem và xuất Excel/PDF trong phạm vi.
    - `full_director_authority`: **toàn quyền tương đương Giám đốc** trong phạm vi và thời hạn được cấp (bao gồm xem toàn công ty, xuất dữ liệu, duyệt chính sách/danh mục, giám sát và ghi nhận giải quyết tranh chấp).
  - `scope_type`: `company` | `groups` | `departments` kèm danh sách `scope_ids`.
  - `allowed_report_types`: danh sách nhóm báo cáo được phép (hoặc `ALL`).
  - `purpose`: lý do/mục đích công việc (bắt buộc).
  - `starts_at`, `expires_at` (`TIMESTAMPTZ` UTC — bắt buộc có ngày hết hạn).
  - `status`: `active` | `expired` | `revoked`, kèm `revoked_at`, `revoked_by_user_id`, `revoke_reason`.
- **Quy ước đặc biệt Module 2 (`Director Override`):** Quyền phê duyệt xác nhận `Won` ngoại lệ khi chưa nhận đủ Deposit (`won_director_override`) chỉ dành duy nhất cho tài khoản `director`, **không được ủy quyền** cho `director_assistant` kể cả khi có `full_director_authority`.
- **Tự động hết hạn:** Kiểm tra `now() BETWEEN starts_at AND expires_at AND status = 'active'` tại mọi request (không chỉ chờ job nền); Celery đồng bộ cập nhật trạng thái `expired` định kỳ.
- **Truy vết kép:** Mọi lần cấp, sửa, thu hồi quyền đều ghi `audit_logs`. Mọi hành động do Trợ lý Giám đốc thực hiện dưới quyền ủy quyền đều lưu cả `actor_user_id` lẫn `delegation_grant_id` trong `audit_logs`.

## 5. Chính sách cấu hình quyền xuất Excel

- Quyền xuất danh sách Buyer (`can_export_buyer_excel`), danh sách Opportunity (`can_export_opportunity_excel` — bổ sung cho Module 2) và xuất báo cáo Excel/PDF (`can_export_reports`) được quản lý tập trung trong bảng chính sách vai trò (`role_export_policies`) do Giám đốc hoặc Bộ phận IT cấu hình trong mục Quản trị & Nhật ký.
- **Mặc định khởi tạo:**
  - `director`: bật toàn bộ (toàn công ty)
  - `group_manager`: bật toàn bộ (phạm vi nhóm)
  - `dept_manager`: bật toàn bộ (phạm vi phòng)
  - `sales_rep`: tắt (Giám đốc có thể bật nếu cho phép nhân viên xuất Buyer/Opportunity do chính mình phụ trách; mặc định tắt để bảo vệ dữ liệu khách hàng, giá vốn và lợi nhuận)
  - `director_assistant`: theo `delegation_grant`
- Mọi lượt xuất Excel/PDF (báo cáo hoặc danh sách Buyer/Opportunity) bắt buộc thực thi bộ lọc phạm vi trên server và ghi nhận vào bảng nhật ký xuất (`export_logs`) + `audit_logs`.

## 6. Khóa tài khoản & thu hồi quyền tức thời khi biến động nhân sự

Khi có thông báo nhân viên nghỉ việc hoặc chuyển phòng:
1. IT (hoặc luồng được ủy quyền) gọi API khóa tài khoản / chuyển phòng kèm lý do chính thức.
2. Hệ thống trong cùng transaction:
   - Tăng `token_version` và xóa refresh token trong Redis → chấm dứt ngay mọi phiên đang đăng nhập (ngăn xem và xuất dữ liệu lập tức).
   - Đặt `is_active = FALSE` (nếu nghỉ việc) hoặc cập nhật `department_id` mới (nếu chuyển phòng).
   - Kích hoạt dịch vụ `01-buyer` chuyển toàn bộ Buyer đang do nhân viên đó phụ trách tại **phòng cũ** sang trạng thái **Chờ phân công lại** (`assignment_status = 'pending_reassignment'`, `owner_user_id = NULL`, giữ nguyên `department_id` cũ và 100% lịch sử).
   - Tạo thông báo ưu tiên gửi Trưởng phòng cũ.
   - Ghi `audit_logs`.
