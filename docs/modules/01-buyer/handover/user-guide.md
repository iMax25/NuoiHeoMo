# Hướng dẫn sử dụng — Module 1: Quản lý Buyer (Viet Delta CRM)

- **Phiên bản tài liệu:** 2.0 (01/01/2027)
- **Phạm vi:** Module 1 (`01-buyer`) — Quản lý Khách hàng (Buyer Management)
- **Nền tảng:** Web Responsive (máy tính và điện thoại qua trình duyệt)
- **Đăng nhập:** Tài khoản email công ty Microsoft 365 (SSO qua Microsoft Entra ID; dự phòng đăng nhập nội bộ khi IT bật chế độ cứu hộ)

---

## 1. Nguyên tắc sử dụng chung

1. **Quản lý độc lập theo từng phòng kinh doanh:**
   - Dữ liệu khách hàng (`Buyer`, mã bất biến `VD-B000001`), **Người liên hệ (`Contacts`)**, nguồn tiếp cận, nhóm sản phẩm quan tâm, trạng thái, tiềm năng, lịch sử chăm sóc, Cơ hội (`Opportunity`) và Đơn hàng được cô lập tuyệt đối theo từng phòng kinh doanh (14 phòng thuộc Văn phòng/Nhóm A và B).
   - Ở tầng quản trị hậu trường, hệ thống duy trì lớp **Dữ liệu chủ doanh nghiệp (`Master Buyer`, mã bất biến `VD-BM000001`)** tự động đối khớp ngầm để Ban lãnh đạo quan sát khách hàng đa phòng và báo cáo không đếm trùng mà không ảnh hưởng đến hoạt động độc lập hay bảo mật danh bạ của các phòng.
2. **Không dùng chung tài khoản:** Mỗi nhân sự đăng nhập bằng tài khoản cá nhân công ty. Mọi thao tác đều lưu vào Nhật ký hệ thống (`Audit Logs`).
3. **Không xóa vĩnh viễn dữ liệu:** Mọi vai trò (kể cả Giám đốc và IT) đều không thể xóa cứng Buyer, Contact, Hoạt động chăm sóc hay Next Action. Khi ngừng theo đuổi, chuyển hồ sơ sang `Tạm ngưng theo đuổi` hoặc `Ngừng khai thác` (cần Trưởng phòng duyệt) để bảo toàn lịch sử.
4. **Thao tác trên điện thoại:** Thanh điều hướng tự động thu gọn thành menu ở góc trên bên trái; bảng dữ liệu tự cuộn ngang và thẻ thông tin xếp dọc để ghi nhận nhanh khi đi công tác hoặc hội chợ.

---

## 2. Hướng dẫn cho Nhân viên Kinh doanh (`sales_rep`)

### 2.1. Tạo mới & chỉnh sửa khách hàng của tôi
- Vào mục **Khách hàng (Buyer)** → bấm **+ Tạo khách hàng mới**.
- Nhập trực tiếp thông tin trong một biểu mẫu duy nhất:
  - Thông tin công ty: tối thiểu 1 trong 3 tên (`Tên pháp lý`, `Tên thương mại`, `Tên viết tắt`), **Quốc gia** (tự động quy đổi `Khu vực thị trường`), Website/địa chỉ, `Loại khách hàng` (tùy chọn; chọn `Khác` cần ghi rõ).
  - Thông tin khai thác phòng: **Nguồn khách hàng** (bắt buộc; chọn `Khác` cần ghi rõ), **Nhóm sản phẩm quan tâm** (chọn nhiều), và tùy chọn nhập ngay **Người liên hệ chính (`Primary Contact`)**.
- Hệ thống tự sinh `Buyer Code` (`VD-B000001`) bất biến cho hồ sơ.
- Nhân viên được chỉnh sửa thông tin các hồ sơ đang phân công cho mình; hệ thống chỉ chặn khi trùng tên miền, trùng `(tên chuẩn hóa + quốc gia)` hoặc trùng Email Contact với một hồ sơ khác **trong cùng phòng** (liên hệ Trưởng phòng để kiểm tra hoặc phân công).
- Nhân viên chỉ xem được hồ sơ đang phân công cho mình (mất quyền xem ngay khi bị điều chuyển) và không tự nhận Buyer đang chờ phân công.

### 2.2. Quản lý Contact & Hồ sơ Buyer 360°
Mở chi tiết một Buyer để theo dõi **Hồ sơ Buyer 360°** gồm 6 phần:
1. **Company Information:** Thông tin doanh nghiệp, thị trường, nguồn, sản phẩm quan tâm, trạng thái.
2. **Contacts:** Nhiều liên hệ (`Contact Name` bắt buộc + tối thiểu 1 kênh `Email`/`Phone`/`WhatsApp`); luôn có 1 **Primary Contact** (khi đổi Contact chính, Contact cũ và lịch sử thay đổi được giữ nguyên).
3. **Classification & Potential:** Trạng thái theo đuổi, mức tiềm năng `A/B/C`, phân loại đặc biệt (`Not Qualified` / `Inactive Business`).
4. **Activity History & Next Actions:** Lịch sử 8 loại tương tác, tệp đính kèm và lịch việc cần làm tiếp theo.
5. **Opportunities:** Danh sách Cơ hội kinh doanh đang mở và lịch sử (chỉ tạo khi có nhu cầu thương mại cụ thể).
6. **Order History:** Lịch sử đơn hàng xuất khẩu và vòng đời tự tính (`Buyer mới` / `Buyer giao dịch 1 lần` / `Buyer tái giao dịch`).

### 2.3. Trạng thái & Mức tiềm năng A / B / C
- Tự cập nhật 4 trạng thái đầu: `Mới ghi nhận`, `Đang tiếp cận`, `Đang phát triển quan hệ`, `Có cơ hội kinh doanh` (kèm lý do).
- Gửi **Đề xuất chờ Trưởng phòng duyệt** khi chuyển sang `Tạm ngưng theo đuổi`, `Ngừng khai thác`, đánh dấu `Not Qualified` / `Inactive Business`, **mở lại hồ sơ đang tạm ngưng/ngừng khai thác**, hoặc đề xuất **Mức tiềm năng A / B / C** (có thể tự hủy đề xuất khi đang chờ duyệt; nguồn Alibaba/Tradesparq đề xuất nhóm `A` bắt buộc có bằng chứng nhu cầu thực tế).

### 2.4. Ghi nhận hoạt động chăm sóc & Next Action
- Ghi nhận 1 lần theo chuẩn **8 loại tương tác** (`Email`, `WhatsApp`, `Phone Call`, `Online Meeting`, `Physical Meeting`, `Quotation Follow-up`, `Negotiation`, `Other`), phân biệt **Tương tác thông thường (`Ordinary`)** và **Tương tác thực chất (`Substantive`)** (thư/tin gửi đi một chiều chưa có phản hồi không tính là thực chất). Có thể đính kèm tệp/ảnh chụp và chỉnh sửa nội dung kèm lý do (lưu lịch sử cũ/mới).
- Các trao đổi quan trọng qua **Email** và **WhatsApp cá nhân** được ghi nhận trực tiếp trong tab hoạt động (đồng bộ tự động Microsoft 365 Outlook triển khai ở giai đoạn sau).
- **Next Action bắt buộc:** Mọi Buyer đang theo đuổi cần có ít nhất 1 Next Action và ngày dự kiến (miễn cho Buyer đã duyệt `Tạm ngưng theo đuổi`, `Ngừng khai thác`, `Not Qualified` hoặc `Inactive Business`). Hạn xử lý tính theo giờ Việt Nam (`UTC+7`); dời lịch bắt buộc nhập lý do.

### 2.5. Tổng quan (`/dashboard`) & Cảnh báo (`/alerts`)
- Màn hình **Tổng quan** hiển thị **KPI lợi nhuận cá nhân (USD & % hoàn thành)**, danh sách **Việc cần xử lý hôm nay & Quá hạn**, và phân tích Khách hàng / Cơ hội / Đơn hàng.
- Biểu tượng **Chuông** mở **Trung tâm Cảnh báo** để cập nhật trạng thái (`Accepted` → `In Progress` → `Completed`). Cảnh báo *"nguy cơ mất quyền ưu tiên khai thác"* chỉ nhằm nhắc việc nhân viên, hệ thống không tự động chuyển Buyer cho người khác.

---

## 3. Hướng dẫn cho Trưởng phòng Kinh doanh (`dept_manager`)

1. **Phân công & Điều chuyển trong phòng:**
   - Khi tạo Buyer, có thể tự chăm sóc, giao ngay cho nhân viên cùng phòng hoặc để chưa phân công. Buyer do Trưởng nhóm bàn giao mặc định thuộc Trưởng phòng quản lý trước khi phân công tiếp.
   - Chủ động điều chuyển Buyer giữa các nhân viên trong phòng (bắt buộc nhập lý do). Khi nhân viên nghỉ việc hoặc chuyển phòng, toàn bộ Buyer của nhân viên đó ở lại phòng cũ ở trạng thái **`Chờ phân công lại`** (`pending_reassignment`) để Trưởng phòng phân công người kế nhiệm.
2. **Phê duyệt (`Phê duyệt`):**
   - Duyệt hoặc từ chối (bắt buộc ghi lý do) đề xuất trạng thái, khôi phục, phân loại đặc biệt và mức tiềm năng `A/B/C`; có thể xác nhận/gán trực tiếp mức `A/B/C` (kể cả Buyer tự chăm sóc); điều chỉnh phân loại `Ordinary` ↔ `Substantive` khi cần.
3. **Xử lý trùng lặp nội bộ phòng (`/alerts` → tab `Trùng lặp`):**
   - Trùng rõ ràng trong cùng phòng bị chặn ngay khi tạo/sửa/nhập Excel; nghi trùng mờ (tên gần giống cùng quốc gia trong phòng) hiển thị để Trưởng phòng xác minh và **Hợp nhất thủ công** (chuyển toàn bộ Contact, Activity, Next Action sang hồ sơ chính và bảo toàn mã `VD-B...` cũ).
4. **Nhập Excel dữ liệu phòng (`/buyers/imports`):**
   - Tải mẫu chuẩn 18 cột, nạp tệp để hệ thống kiểm tra lỗi và quét trùng nội bộ phòng & trong chính tệp tải lên.
   - Xem trước và chọn hướng xử lý cho dòng nghi trùng (`Bỏ qua` hoặc `Bổ sung trường trống`, không tự ghi đè), sau đó bấm **Xác nhận nhập chính thức** để ghi dữ liệu vào phòng.
5. **Tổng quan phòng, Báo cáo & Xuất dữ liệu:**
   - Theo dõi **KPI lợi nhuận phòng & từng nhân viên (USD & %)** trên `/dashboard`, khai thác 6 nhóm báo cáo có so sánh kỳ trước, cấu hình ngưỡng cảnh báo cấp phòng và xuất báo cáo Excel/PDF trong phạm vi phòng.

---

## 4. Hướng dẫn cho Trưởng nhóm Kinh doanh (`group_manager`)

1. **Giám sát các phòng thuộc nhóm (Văn phòng A hoặc Văn phòng B):**
   - Theo dõi **Tổng quan (`/dashboard`)** gồm **KPI lợi nhuận 3 tầng (USD & %)**, số lượng **Master Buyer duy nhất & đa phòng** trong nhóm, so sánh hiệu quả giữa các phòng và nhận cảnh báo chuyển cấp từ Trưởng phòng.
2. **Tạo và bàn giao Buyer cho Trưởng phòng:**
   - Khi tạo Buyer, Trưởng nhóm chọn phòng thuộc nhóm và **chuyển giao trực tiếp cho Trưởng phòng phụ trách** (không trực tiếp chăm sóc, chỉnh sửa hay ghi tương tác trên Buyer/Opportunity/Đơn hàng).
3. **Quan sát Master Buyer đa phòng (`/buyers/masters`):**
   - Mục **Master Buyer (Dữ liệu chủ)** hiển thị tab **Quan sát Đa phòng & Master 360°** đối với các doanh nghiệp đang có `≥ 2` phòng trong nhóm cùng khai thác (tổng số phòng, cơ hội mở, đơn hàng, tổng lợi nhuận USD và liên kết xem chi tiết từng hồ sơ phòng thuộc nhóm).
   - Không có quyền sửa/xác minh/hợp nhất tầng Master, không chuyển phòng hoặc phân công lại nhân viên phòng khác. Tranh chấp giữa các phòng (nếu có) được giải quyết nội bộ ngoài hệ thống.

---

## 5. Hướng dẫn cho Giám đốc (`director`)

1. **Giám sát toàn công ty:**
   - Xem **Tổng quan (`/dashboard`)** tổng hợp xuyên suốt Khách hàng (kèm số **Master Buyer duy nhất** chống đếm trùng & số **Master đa phòng**), Cơ hội, Đơn hàng và **KPI lợi nhuận 3 tầng (USD)** so sánh Văn phòng A vs B và toàn bộ các phòng.
   - Khai thác 6 nhóm báo cáo quản trị, thiết lập chỉ tiêu KPI lợi nhuận 3 tầng (`/admin/kpi-targets`), cấu hình chính sách xuất dữ liệu (`role_export_policies`) và tra cứu `Audit Logs` / `Export Logs`.
2. **Quản trị Dữ liệu chủ Master Buyer (`/buyers/masters` — 2 Tab):**
   - **Tab 1 — Quan sát Đa phòng & Master 360°:** Quan sát toàn bộ doanh nghiệp có `≥ 2` phòng khai thác trên toàn công ty (kể cả liên Văn phòng A–B), tổng hợp cơ hội, đơn hàng, lợi nhuận USD và chi tiết từng phòng.
   - **Tab 2 — Danh mục, Trùng lặp & Hợp nhất Master:**
     - **Hàng đợi nghi trùng tầng Master:** Quét và rà soát các cặp Master tên gần giống cùng quốc gia; bấm **Nạp vào khung Hợp nhất** hoặc **Không phải trùng** (tự động đóng cảnh báo).
     - **Hợp nhất Master Buyer:** Chọn độc lập *Master chính* và *Master nguồn* qua 2 ô tìm kiếm bất đồng bộ trên toàn bộ danh mục, bảo toàn mã cũ & lịch sử mà **không ghi đè thông tin riêng của các phòng** (tự chặn nếu có phòng tồn tại đồng thời ở cả 2 Master để Trưởng phòng gộp nội bộ trước).
     - **Sửa Golden Record & Xác minh (`Verified`):** Chuẩn hóa thông tin định danh trên bảng Master (bắt buộc lý do, lưu lịch sử bất biến) mà không ghi đè hồ sơ phòng; bật/tắt `Đã xác minh` để khóa không cho đồng bộ 1 chiều từ phòng độc quyền làm lệch chuẩn.
3. **Ủy quyền Trợ lý Giám đốc (`/admin/delegations`):**
   - Giám đốc là cấp duy nhất có quyền cấp, điều chỉnh hoặc thu hồi ủy quyền có phạm vi và thời hạn cho Trợ lý Giám đốc (lưu ý: quyền sửa/xác minh/hợp nhất tầng Master yêu cầu ủy quyền `full_director_authority` phạm vi **toàn công ty**).

---

## 6. Hướng dẫn cho Trợ lý Giám đốc (`director_assistant`)

- **Mặc định không có quyền truy cập dữ liệu kinh doanh.**
- Chỉ truy cập và thao tác trong đúng phạm vi nhóm/phòng, loại báo cáo, tập quyền và thời hạn được Giám đốc cấp trong **Quyết định ủy quyền đang còn hiệu lực**:
  - Ủy quyền có phạm vi phòng/nhóm được quan sát đa phòng & Master 360° trong phạm vi đó.
  - Ủy quyền `full_director_authority` phạm vi **toàn công ty** được thao tác đầy đủ Tab 2 Quản trị & Hợp nhất Master như Giám đốc.
- Quyền tự động hết hiệu lực ngay khi quá hạn hoặc bị thu hồi; mọi thao tác lưu truy vết kép (`actor_user_id` + `delegation_grant_id`).
