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
| `sales_rep` | Nhân viên Kinh doanh | Chỉ Buyer **đang được phân công** cho mình trong phòng mình (mất quyền xem ngay khi bị điều chuyển hoặc thu hồi quyền ưu tiên) | Không xem Buyer của nhân viên khác, không xem phòng khác, không tự nhận Buyer chưa phân công. |
| `dept_manager` | Trưởng phòng | Toàn bộ Buyer thuộc **1 phòng kinh doanh** được gán | Có thể tự tạo Buyer và tự chăm sóc hoặc chuyển giao cho sales cùng phòng; nhận mặc định Buyer do Trưởng nhóm bàn giao; quản lý, phân công, điều chuyển, xử lý trùng trong phòng; không xem chi tiết phòng khác, không tự ý chuyển phòng. |
| `group_manager` | Trưởng nhóm | Toàn bộ Buyer thuộc **các phòng trong 1 nhóm** (VD: Nhóm A hoặc Nhóm B) | Có thể tạo Buyer nhưng **chỉ được chuyển giao trực tiếp cho Trưởng phòng thuộc nhóm** (mặc định Trưởng phòng quản lý), **không thể tự chăm sóc Buyer** (không tự phụ trách, không chỉnh sửa/ghi tương tác Buyer, không tạo/sửa Opportunity hay Đơn hàng); quan sát có hệ thống Buyer trùng giữa các phòng trong nhóm (tranh chấp xử lý nội bộ offline), duyệt báo giá vượt cấp; **cấm** tự ý chuyển Buyer giữa các phòng, phân công lại nhân viên phòng khác, tự động hợp nhất hay tước quyền khai thác. |
| `director` | Giám đốc | Toàn bộ công ty (mọi Nhóm và Phòng) | Quyết định chính sách, quan sát có hệ thống Buyer trùng liên phòng/liên nhóm (tranh chấp xử lý nội bộ offline), và là **cấp duy nhất có quyền cấp/sửa/thu hồi ủy quyền** cho Trợ lý Giám đốc (`delegation_grants`). |
| `director_assistant` | Trợ lý Giám đốc | **Không có quyền mặc định** (`none`) | Chỉ truy cập và thao tác đúng phạm vi, nhóm quyền và thời hạn được Giám đốc cấp qua `delegation_grants` (**Giám đốc có thể cấp mọi quyền có thể của Giám đốc** nếu chỉ định rõ trong quyết định ủy quyền). |
| `it_admin` | Bộ phận IT | Quản trị kỹ thuật hệ thống & Nhật ký kỹ thuật; **bị chặn hoàn toàn (`403`) khỏi toàn bộ UI và API nghiệp vụ kinh doanh** và **không có quyền cấp/thu hồi ủy quyền Trợ lý Giám đốc** | Quản trị hạ tầng kỹ thuật, tài khoản & nhân sự, Nhóm/Phòng, Quốc gia & Thị trường, danh mục dùng chung, tham số ngưỡng kỹ thuật, sao lưu/phục hồi và **chỉ tra cứu Nhật ký kỹ thuật/quản trị hệ thống** (`shared-auth`, `shared-catalogs`, `system`, chặn `403` khỏi log kinh doanh và `delegation_grant`/`role_export_policy`); bảo toàn ràng buộc không tự khóa chính mình và không khóa Giám đốc hoạt động cuối cùng. **Bị chặn hoàn toàn (`403`) và ẩn khỏi mọi trang giao diện & API nghiệp vụ kinh doanh** (`01-buyer` kể cả danh mục `buyer_masters`, `02-opportunity`, `05-export-order`, **kể cả nhập/xuất Excel dữ liệu Buyer/Opportunity/Báo cáo**, phê duyệt). **Không có quyền tạo/sửa/thu hồi `delegation_grants`** (độc quyền của Giám đốc). Mọi thao tác quản trị đều ghi audit log. |

## 3. Ma trận quyền dữ liệu tổng quát (Module 1 — Kiến trúc 2 tầng Master Buyer ẩn)

| Nhóm hành động | `sales_rep` | `dept_manager` | `group_manager` | `director` | `director_assistant` | `it_admin` |
|---|---|---|---|---|---|---|
| Truy cập danh mục & quản trị Golden Record Buyer Master (`/buyer-masters/*`) | **Không** (`403`, ẩn hoàn toàn) | **Không** (`403`, ẩn hoàn toàn) | Chỉ xem Quan sát Đa phòng & Master 360° trong phạm vi nhóm (**không** tìm toàn công ty/sửa/xác minh/gộp) | Toàn quyền tìm danh mục Master, sửa Golden Record, xác minh `verified`, xử lý nghi trùng `master_level` & hợp nhất Master | Xem đa phòng theo phạm vi grant; quản trị sửa/xác minh/hợp nhất Master **chỉ khi có `full_director_authority` phạm vi `company`** | **Không** (`403`) |
| Xem chi tiết hồ sơ phòng & Contact riêng phòng (`buyers`, `buyer_contacts`) | Đang được phân công | Trong phòng | Trong nhóm | Toàn công ty | Theo `delegation_grant` | **Không** (bị chặn `403` khỏi mọi trang & API nghiệp vụ) |
| Tạo & chỉnh sửa thông tin hồ sơ Buyer của phòng (`buyers`) | Tự do tạo & sửa hồ sơ đang phụ trách (backend tự đối khớp ngầm Master) | Tự do tạo & sửa mọi hồ sơ trong phòng (backend tự đối khớp ngầm Master) | Tạo & **chỉ chuyển giao cho Trưởng phòng cùng nhóm** (không tự chăm sóc/sửa) | Toàn công ty | Theo `delegation_grant` | **Không** |
| Chỉnh sửa Contact / Tương tác / Next Action của phòng | Đang được phân công | Trong phòng | **Không** (chỉ giám sát, không trực tiếp chăm sóc) | Toàn công ty | Theo `delegation_grant` | **Không** |
| Phân công / Điều chuyển trong phòng | Không | Có | Không (không vượt cấp gán nhân viên phòng) | Không tự ý điều chuyển nội bộ phòng | Theo `delegation_grant` | **Không** |
| Chuyển hồ sơ Buyer giữa các phòng | **Cấm** | **Cấm** | **Cấm** | **Cấm** (nhiều phòng cùng gắn ngầm 1 Master với hồ sơ độc lập; tranh chấp xử lý nội bộ offline) | **Cấm** | **Cấm** |
| Xử lý / Hợp nhất Buyer trùng trong phòng | Không | Có (chặn cứng trùng rõ ràng trong phòng; xác minh & hợp nhất nghi trùng trong phòng) | Giám sát | Giám sát | Theo `delegation_grant` | **Không** (bị chặn `403` khỏi các trang & API nghiệp vụ) |
| Quan sát đa phòng trên cùng Master Buyer & Tổng quan Master Buyer 360° | **Không** (`403`) | **Không** (`403`) | Trong nhóm (chỉ tổng hợp các phòng thuộc nhóm) | Toàn công ty (kèm rà soát nghi trùng & hợp nhất tầng Master) | Theo `delegation_grant` | **Không** (`403`) |
| Phê duyệt Tạm ngưng / Ngừng khai thác / Khôi phục (`restore_status`) / Not Qualified / Inactive Business / Tiềm năng A-B-C | Đề xuất | Phê duyệt / Điều chỉnh trực tiếp (kể cả Buyer tự chăm sóc) | Xem / Giám sát | Xem / Giám sát | Theo `delegation_grant` | **Không** |
| Nhập dữ liệu Buyer từ Excel | Không | Upload, xem trước (ẩn Master/phòng khác) & xác nhận nhập cho phòng mình | Xem lịch sử nhập trong nhóm | Toàn công ty | Theo `delegation_grant` | **Không** (bị chặn `403` khỏi mọi UI & API nghiệp vụ) |
| Xuất báo cáo / Buyer Data (Excel/PDF) | Mặc định tắt (cấu hình động qua `role_export_policies`) | Trong phòng | Trong nhóm | Toàn công ty | Theo `delegation_grant` | **Không** (bị chặn `403` khỏi mọi UI & API nghiệp vụ) |
| Cấp / Sửa / Thu hồi Ủy quyền Trợ lý Giám đốc (`delegation_grants`) | Không | Không | Không | **Duy nhất có quyền** | Nếu Giám đốc chủ động cấp rõ trong `delegation_grant` | **Không** (độc quyền Giám đốc) |
| Quản trị danh mục, tài khoản, chính sách xuất, ngưỡng & Nhật ký hệ thống | Không | Chỉ Ngưỡng cảnh báo phòng mình | Chỉ xem Ngưỡng cảnh báo nhóm | Toàn quyền | Theo `delegation_grant` (mọi quyền Giám đốc chủ động cấp) | Quản trị kỹ thuật & Nhật ký kỹ thuật (trừ `delegation_grants`, chính sách xuất, KPI & mọi nghiệp vụ) |
| Xóa vĩnh viễn Buyer Master / Buyer / Contact / Activity / Next Action / Lịch sử | **Cấm** | **Cấm** | **Cấm** | **Cấm** | **Cấm** | **Cấm** |

## 4. Cơ chế ủy quyền của Giám đốc (`delegation_grants`)

- **Trợ lý Giám đốc (`director_assistant`)** mặc định **không có quyền** (`none`), không thấy bất kỳ dữ liệu Buyer, Opportunity hay báo cáo nào khi chưa được cấp ủy quyền hợp lệ.
- **Chỉ duy nhất Giám đốc (`director`)** có quyền tạo, sửa và thu hồi bản ghi `delegation_grants` (**Bộ phận IT không có quyền cấp/sửa/thu hồi ủy quyền**).
- Giám đốc có thể **linh hoạt cấp mọi quyền có thể của Giám đốc** cho Trợ lý Giám đốc theo nhu cầu điều hành thực tế (từ chỉ xem, xem + xuất, đến toàn quyền tương đương Giám đốc — kể cả quản trị tài khoản đặc quyền, `Director Override`, duyệt vượt thẩm quyền, cấu hình chính sách/KPI — khi Giám đốc chỉ định rõ trong quyết định ủy quyền).
- Các thuộc tính bắt buộc của `delegation_grants`:
  - `grantee_user_id`: tài khoản người được ủy quyền (mặc định chọn `director_assistant`; thiết kế mở cho phép mở rộng nếu cần).
  - `granted_by_user_id`: Giám đốc cấp quyền.
  - `access_level`:
    - `read_only`: chỉ xem dữ liệu và báo cáo trong phạm vi.
    - `read_and_export`: xem và xuất Excel/PDF trong phạm vi.
    - `full_director_authority`: **toàn quyền tương đương Giám đốc** trong phạm vi và thời hạn được cấp (hoặc cấu hình chi tiết tập quyền cụ thể `granted_permissions` theo quyết định của Giám đốc — **không giới hạn cứng quyền nào mà Giám đốc muốn ủy quyền**).
  - `scope_type`: `company` | `groups` | `departments` kèm danh sách `scope_ids`.
  - `allowed_report_types`: danh sách nhóm báo cáo được phép (hoặc `ALL`).
  - `purpose`: lý do/mục đích công việc (bắt buộc).
  - `starts_at`, `expires_at` (`TIMESTAMPTZ` UTC — bắt buộc có thời hạn rõ ràng).
  - `status`: `active` | `expired` | `revoked`, kèm `revoked_at`, `revoked_by_user_id`, `revoke_reason`.
- **Tự động hết hạn:** Kiểm tra `now() BETWEEN starts_at AND expires_at AND status = 'active'` tại mọi request (không chỉ chờ job nền); Celery đồng bộ cập nhật trạng thái `expired` định kỳ.
- **Truy vết kép:** Mọi lần cấp, sửa, thu hồi quyền đều ghi `audit_logs`. Mọi hành động do Trợ lý Giám đốc thực hiện dưới quyền ủy quyền đều lưu đồng thời `actor_user_id` lẫn `delegation_grant_id` trong `audit_logs` để bảo đảm minh bạch trách nhiệm tuyệt đối.

## 5. Chính sách cấu hình quyền xuất Excel

- Quyền xuất danh sách Buyer (`can_export_buyer_excel`), danh sách Opportunity (`can_export_opportunity_excel`) và xuất báo cáo Excel/PDF (`can_export_reports`) được quản lý tập trung trong bảng chính sách vai trò (`role_export_policies`) do Giám đốc cấu hình.
- **Mặc định khởi tạo:**
  - `director`: bật toàn bộ (toàn công ty)
  - `group_manager`: bật toàn bộ (phạm vi nhóm)
  - `dept_manager`: bật toàn bộ (phạm vi phòng)
  - `sales_rep`: tắt (Giám đốc có thể bật nếu cho phép nhân viên xuất Buyer/Opportunity do chính mình phụ trách; mặc định tắt để bảo vệ dữ liệu khách hàng, giá vốn và lợi nhuận)
  - `director_assistant`: theo `delegation_grant`
- Mọi lượt xuất Excel/PDF (báo cáo hoặc danh sách Buyer/Opportunity) bắt buộc thực thi bộ lọc phạm vi trên server và ghi nhận vào bảng nhật ký xuất (`export_logs`) + `audit_logs`.

## 6. Khóa tài khoản, bàn giao cấp quản lý & thu hồi quyền tức thời khi biến động nhân sự

### 6.1. Khi Nhân viên Kinh doanh nghỉ việc hoặc chuyển phòng
1. IT (hoặc Giám đốc) gọi API khóa tài khoản / chuyển phòng theo thông báo chính thức kèm lý do.
2. Hệ thống trong cùng transaction:
   - Tăng `token_version` và xóa refresh token trong Redis → chấm dứt ngay mọi phiên đang đăng nhập (force logout tức thời, chặn xem và tải kết quả xuất dữ liệu đang chạy).
   - Đặt `is_active = FALSE` (nếu nghỉ việc) hoặc cập nhật `department_id` mới (nếu chuyển phòng).
   - Kích hoạt dịch vụ `01-buyer` (và hook `02-opportunity`) chuyển toàn bộ Buyer/Opportunity đang do nhân viên đó phụ trách tại **phòng cũ** sang trạng thái **Chờ phân công lại** (`assignment_status = 'pending_reassignment'`, `owner_user_id = NULL`, giữ nguyên `department_id` cũ và 100% lịch sử).
   - Tạo thông báo ưu tiên gửi Trưởng phòng cũ.
   - Ghi `audit_logs`.

### 6.2. Khi Trưởng phòng hoặc Trưởng nhóm nghỉ việc / chuyển vị trí
1. **Bắt buộc bàn giao trước khi khóa tài khoản:** Trước thời điểm nghỉ việc/chuyển vị trí, Trưởng phòng phải hoàn tất bàn giao toàn bộ hồ sơ Buyer/Opportunity đang trực tiếp phụ trách cho Trưởng phòng kế nhiệm hoặc nhân viên trong phòng; Trưởng nhóm bàn giao trách nhiệm giám sát 07 phòng cho Trưởng nhóm kế nhiệm (hoặc Giám đốc tạm tiếp quản).
2. **Trường hợp đột xuất chưa kịp bàn giao:** Hệ thống tự động đưa toàn bộ Buyer/Opportunity đang do Trưởng phòng đó tự phụ trách về trạng thái `pending_reassignment` tại đúng phòng cũ, định tuyến các Next Action/Cảnh báo mở lên cấp quản lý kế tiếp (**Trưởng phòng → Trưởng nhóm → Giám đốc**), và yêu cầu Giám đốc/Trưởng nhóm chỉ định Trưởng phòng mới (hoặc quyền Trưởng phòng) để không tắc nghẽn hàng đợi phê duyệt.
3. **Không dùng chung tài khoản:** Thực thi bằng tài khoản M365 cá nhân riêng biệt gắn `user_id` + Audit Log; vẫn cho phép 1 cá nhân đăng nhập đồng thời trên máy tính và điện thoại để tác nghiệp.
