# Hướng dẫn sử dụng — Module 1: Quản lý Buyer (Viet Delta CRM)

- **Phiên bản áp dụng:** Module 1 (`01-buyer`) theo đặc tả v1.1 (10/12/2026)
- **Nền tảng:** Web Responsive (hỗ trợ đầy đủ máy tính và điện thoại qua trình duyệt)
- **Đăng nhập:** Tài khoản email công ty Microsoft 365 (SSO qua Microsoft Entra ID; dự phòng đăng nhập mật khẩu nội bộ khi IT bật chế độ cứu hộ/dev)

---

## 1. Nguyên tắc sử dụng chung

1. **Một hệ thống thống nhất, dữ liệu phân vùng theo phòng:** Mỗi phòng kinh doanh (14 phòng thuộc Nhóm A và Nhóm B) quản lý hồ sơ Buyer độc lập. Nhiều phòng được phép tạo và khai thác cùng một Buyer với `Buyer Code` riêng (VD: `VD-B000001`).
2. **Không dùng chung tài khoản:** Mỗi nhân sự chỉ đăng nhập bằng tài khoản cá nhân công ty. Mọi thao tác đều ghi nhận vào Nhật ký hệ thống (`Audit Logs`).
3. **Không xóa vĩnh viễn Buyer:** Mọi vai trò (kể cả Giám đốc và IT) đều không thể xóa cứng Buyer. Khi không còn theo đuổi, chuyển sang `Tạm ngưng theo đuổi` hoặc `Ngừng khai thác` (cần Trưởng phòng duyệt) để bảo toàn lịch sử.
4. **Sử dụng trên điện thoại:** Thanh điều hướng tự động gập thành nút menu ở góc trên bên trái; bảng dữ liệu tự cuộn ngang và thẻ thông tin xếp dọc để thao tác nhanh khi đi công tác/hội chợ.

---

## 2. Hướng dẫn cho Nhân viên Kinh doanh (`sales_rep`)

### 2.1. Tạo mới & quản lý Buyer của tôi
- Vào mục **Buyer** → bấm **+ Tạo Buyer**.
- Các trường bắt buộc:
  - **Tên công ty:** nhập tối thiểu 1 trong 3 trường (`Legal Name`, `Trading Name`, `Abbreviated Name`).
  - **Quốc gia (`Country`):** hệ thống tự động quy đổi **Thị trường / Khu vực (`Market/Region`)**.
  - **Nguồn Buyer (`Buyer Source`):** nếu chọn `Other`, bắt buộc nhập ghi chú chi tiết.
- Các trường tùy chọn khi tạo: `Buyer Type` (chọn `Other` phải ghi rõ), chọn nhiều **Nhóm sản phẩm quan tâm** (`Frozen Food`, `Coconut Products`, `Sea Moss`, `Canned Food`), Website, ghi chú.
- `Buyer Code` được CRM tự sinh, cố định và không thể sửa.
- Nhân viên **chỉ nhìn thấy Buyer do mình tạo hoặc được Trưởng phòng phân công**; không tự nhận Buyer đang chờ phân công lại.

### 2.2. Quản lý Contact & Hồ sơ Buyer 360°
- Mở chi tiết một Buyer để xem **Hồ sơ Buyer 360°** gồm 6 phần:
  1. **Company Information** (thông tin chung, quốc gia/khu vực, nguồn, sản phẩm quan tâm, trạng thái).
  2. **Contacts** (nhiều liên hệ gồm `Contact Name`, `Job Title`, `Email`, `Phone`, `WhatsApp`; luôn có tối đa 1 **Primary Contact** tại một thời điểm — khi đổi Contact chính, Contact cũ và lịch sử thay đổi được giữ nguyên).
  3. **Classification & Potential** (trạng thái theo đuổi, mức tiềm năng A/B/C, trạng thái đặc biệt `Not Qualified` / `Inactive Business`).
  4. **Activity History** (lịch sử tương tác, email Outlook đồng bộ, lịch Next Action).
  5. **Opportunities** *(đọc dữ liệu thực từ Phân hệ 2 — chỉ tạo cơ hội khi có nhu cầu thương mại cụ thể)*.
  6. **Order History** *(đọc dữ liệu thực từ lõi Phân hệ 5 — vòng đời tự tính: `Buyer mới` / `Buyer đã giao dịch` / `Buyer tái giao dịch`)*.

### 2.3. Đề xuất trạng thái & Mức tiềm năng (A / B / C)
- Có thể tự chuyển giữa 4 trạng thái vận hành đầu: `Mới ghi nhận` → `Đang tiếp cận` → `Đang phát triển quan hệ` → `Có cơ hội kinh doanh`.
- Khi cần chuyển sang **`Tạm ngưng theo đuổi`**, **`Ngừng khai thác`**, đánh dấu **`Not Qualified` / `Inactive Business`**, hoặc đề xuất **Mức tiềm năng A / B / C**:
  - Nhập lý do rõ ràng và gửi **Đề xuất chờ Trưởng phòng duyệt**.
  - Lưu ý: Buyer mới từ Alibaba/Tradesparq không tự động xếp nhóm A khi chưa có bằng chứng thực tế.

### 2.4. Ghi nhận hoạt động, WhatsApp & Next Action
- Trong tab **Hoạt động & Next Action**:
  - Chọn đúng cấp độ: **Buyer-level Activity** hoặc **Opportunity-level Activity** (ghi 1 lần, không nhập trùng).
  - Phân biệt **Tương tác thông thường (`Ordinary`)** và **Tương tác thực chất (`Substantive`)**. Email gửi đi một chiều chưa có phản hồi không được tính là thực chất.
  - Các trao đổi quan trọng qua **WhatsApp cá nhân** cần được nhân viên chủ động ghi lại vào nhật ký hoạt động kèm tóm tắt nội dung.
- **Next Action bắt buộc:** Mọi Buyer đang theo đuổi phải có ít nhất 1 Next Action và ngày dự kiến (miễn cho Buyer đã duyệt `Tạm ngưng theo đuổi` / `Ngừng khai thác`). Khi dời lịch, bắt buộc nhập lý do.

### 2.5. Đồng bộ Microsoft 365 Outlook
- Vào mục **Outlook Sync**:
  - Kết nối tài khoản Microsoft 365 công ty và bấm **Đồng bộ ngay** (hoặc chờ hệ thống tự chạy nền).
  - Email gửi/nhận khớp với địa chỉ Contact được tự động gắn vào Buyer tương ứng (chống ghi trùng theo `internet_message_id`).
  - Email có địa chỉ chưa xác định rõ Buyer sẽ xuất hiện trong hàng đợi **Chờ gán thủ công** để nhân viên xác nhận gắn đúng Buyer hoặc bỏ qua.
  - Có thể thêm tên miền/địa chỉ cá nhân vào danh sách loại trừ để hệ thống tuyệt đối không thu thập email cá nhân.

### 2.6. Theo dõi Tổng quan (`/dashboard`) & Cảnh báo của tôi
- Vào mục **Tổng quan** ở đầu thanh điều hướng (`/dashboard`) để xem bức tranh hợp nhất giữa Khách hàng, Cơ hội và Đơn hàng trên 3 tab (**Tổng hợp toàn diện**, **Phân tích Khách hàng**, **Phân tích Cơ hội & Đơn hàng**), kèm lịch **Việc cần xử lý hôm nay & Quá hạn** gộp cả Khách hàng lẫn Cơ hội.
- Vào **Cảnh báo & Chuyển cấp** (hoặc **Cảnh báo Cơ hội**) để cập nhật trạng thái xử lý (`Accepted` → `In Progress` → `Completed`, hoặc `No Action Required` kèm **lý do bắt buộc**).

---

## 3. Hướng dẫn cho Trưởng phòng Kinh doanh (`dept_manager`)

Trưởng phòng có toàn quyền quản lý trong phạm vi phòng mình (và không xem được dữ liệu chi tiết phòng khác):

1. **Phân công & Điều chuyển trong phòng:**
   - Khi tạo Buyer, có thể **tự chăm sóc** hoặc **chuyển giao ngay cho nhân viên kinh doanh cùng phòng** (hoặc để chưa phân công trong phòng).
   - Điều chuyển Buyer giữa các nhân viên trong phòng hoặc thu hồi quyền ưu tiên khai thác (bắt buộc nhập lý do).
   - Khi nhân sự nghỉ việc hoặc chuyển sang phòng khác, toàn bộ Buyer của người đó vẫn ở lại phòng cũ ở trạng thái **`Chờ phân công lại`** — Trưởng phòng vào danh sách lọc `pending_reassignment` để giao cho nhân viên mới. Nhân viên mới tiếp quản sẽ đọc được đầy đủ lịch sử chăm sóc cũ.
2. **Hàng đợi phê duyệt (`Phê duyệt`):**
   - Duyệt hoặc từ chối đề xuất `Tạm ngưng theo đuổi`, `Ngừng khai thác`, `Not Qualified` / `Inactive Business` và mức tiềm năng A/B/C.
   - Kiểm tra và điều chỉnh phân loại `Ordinary` ↔ `Substantive` trên hoạt động của nhân viên khi cần.
3. **Xử lý Buyer trùng trong phòng (`Trùng & Tranh chấp`):**
   - Xem cảnh báo *Trùng rõ ràng* và *Có khả năng trùng* trong phòng mình.
   - Chọn **Hồ sơ chính (Primary)** và **Hồ sơ gộp (Secondary)** để hợp nhất sau khi xác minh: toàn bộ Contact, Activity, Next Action chuyển sang hồ sơ chính và bảo toàn lịch sử `Buyer Code` cũ.
4. **Nhập Excel dữ liệu phòng (`Import Excel`):**
   - Tải tệp mẫu chuẩn Viet Delta, nhập dữ liệu của phòng, xem trước (Preview) các dòng lỗi hoặc nghi trùng trong phòng.
   - Hệ thống **không tự ghi đè** dữ liệu sẵn có; chỉ sau khi Trưởng phòng bấm **Xác nhận nhập chính thức (Confirm & Commit)** thì hồ sơ mới được tạo và ghi nhật ký nhập.
5. **Tổng quan phòng (`/dashboard`), 6 nhóm Báo cáo & Xuất Excel/PDF:**
   - Dùng màn hình **Tổng quan** (hiển thị cố định đúng góc nhìn *Cấp Phòng* trên cả 3 tab) để theo dõi hiệu quả từng nhân viên trong phòng, các cảnh báo quá hạn đã chuyển cấp, so sánh kỳ trước và xuất báo cáo Excel/PDF trong phạm vi phòng. Có thể cấu hình ngưỡng cảnh báo cấp phòng tại **Quản trị & Nhật ký → Ngưỡng cảnh báo cấp phòng**.

---

## 4. Hướng dẫn cho Trưởng nhóm Kinh doanh (`group_manager`)

1. **Giám sát toàn bộ các phòng thuộc nhóm** (Nhóm A: `A1–A7`; Nhóm B: `B1–B7`):
   - Xem màn hình **Tổng quan** (`/dashboard`, hiển thị cố định đúng góc nhìn *Cấp Nhóm*) so sánh hiệu quả giữa các phòng trong nhóm trên cả Khách hàng và Cơ hội, lọc báo cáo theo từng phòng và xuất Excel/PDF.
   - Nhận cảnh báo chuyển cấp khi Trưởng phòng chưa xử lý kịp hoặc vấn đề vượt thẩm quyền phòng.
2. **Tạo và chuyển giao Buyer cho Trưởng phòng cùng nhóm:**
   - Trưởng nhóm có thể tự tạo hồ sơ Buyer nhưng **chỉ được chuyển giao trực tiếp cho Trưởng phòng thuộc các phòng trong nhóm**, **không thể tự chăm sóc Buyer** (không tự phụ trách, không chỉnh sửa hay ghi tương tác trực tiếp trên Buyer/Opportunity).
3. **Giám sát trùng liên phòng & Tranh chấp trong nhóm:**
   - Vào **Trùng & Tranh chấp** để thấy các cụm Buyer có mặt ở nhiều phòng trong cùng nhóm.
   - Ghi nhận biên bản giải quyết tranh chấp dựa trên **bằng chứng thực tế** (email phản hồi, WhatsApp đã ghi nhận, RFQ, báo giá, đàm phán, xác nhận đơn hàng — không căn cứ đơn thuần vào thời điểm tạo hồ sơ).
4. **Giới hạn thẩm quyền bắt buộc:**
   - Không thể tự ý điều chuyển Buyer giữa các phòng, không tự ý phân công lại nhân viên phòng khác, không tự động gộp hay tước quyền khai thác của phòng.

---

## 5. Hướng dẫn cho Giám đốc (`director`)

1. **Giám sát toàn công ty:**
   - Xem màn hình **Tổng quan** (`/dashboard`, hiển thị cố định đúng góc nhìn *Toàn công ty*) tổng hợp xuyên suốt Khách hàng → Cơ hội → Đơn hàng & Lợi nhuận thực tế (USD), so sánh **Nhóm A vs Nhóm B** và toàn bộ các phòng kinh doanh.
   - Xem 6 nhóm báo cáo quản trị (`Buyer Database`, `Buyer Development`, `Buyer Ownership`, `Buyer Potential`, `Customer Retention`, `Buyer Performance`), so sánh kỳ trước và xuất Excel/PDF.
2. **Giám sát trùng liên phòng & Giải quyết tranh chấp giữa Nhóm A và Nhóm B:**
   - Xem toàn bộ cụm trùng liên phòng toàn công ty và chốt quyết định tranh chấp kèm bằng chứng thực tế; hồ sơ của phòng không được giao quyền khai thác sẽ tự chuyển sang `Ngừng khai thác` có dẫn chiếu mã biên bản tranh chấp trong khi vẫn bảo toàn nguyên vẹn lịch sử riêng của phòng đó.
3. **Quản trị chính sách & Ủy quyền Trợ lý Giám đốc (`Quản trị hệ thống`):**
   - Bật/tắt quyền xuất Excel dữ liệu Buyer theo từng vai trò (`role_export_policies`).
   - Cấp, sửa hoặc thu hồi **Ủy quyền có thời hạn** cho Trợ lý Giám đốc (từ chỉ xem báo cáo cụ thể đến toàn quyền Giám đốc trong khoảng thời gian xác định).
   - Tra cứu toàn bộ `Audit Logs` và nhật ký xuất dữ liệu (`Export Logs`).

---

## 6. Hướng dẫn cho Trợ lý Giám đốc (`director_assistant`)

- **Mặc định không có quyền truy cập dữ liệu kinh doanh.**
- Chỉ truy cập được các màn hình, phạm vi nhóm/phòng, loại báo cáo và mức quyền (`read_only`, `read_and_export`, hoặc `full_director_authority`) đúng theo **Ủy quyền đang còn hiệu lực** do Giám đốc cấp.
- Khi hết thời hạn ủy quyền hoặc khi Giám đốc thu hồi, quyền truy cập tự động dừng ngay lập tức. Mọi thao tác trong thời gian ủy quyền đều lưu kèm mã ủy quyền (`delegation_grant_id`) vào Nhật ký hệ thống.
