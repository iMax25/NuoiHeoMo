# Hệ thống Thiết kế Giao diện & Trải nghiệm Người dùng (`docs/shared/ui-design-system.md`)

Tài liệu quy định chuẩn ngôn ngữ thiết kế, hệ màu thương hiệu, bộ công cụ Frontend và các mẫu màn hình bắt buộc áp dụng thống nhất trên toàn bộ 8 phân hệ (`01-buyer` → `08-executive-report`) của **NuoiHeoMo — Viet Delta CRM**.

---

## 1. Ngôn ngữ Thiết kế & Nguyên tắc Cốt lõi

Hệ thống áp dụng mô hình lai giữa **Bento Grid (cho màn hình Tổng quan / Điều hành)** và **Modern Enterprise SaaS / Dense Clean UI + Progressive Disclosure (cho màn hình Danh sách & Chi tiết tác nghiệp)**:

1. **Tổng quan (Dashboard) — Bento Grid & Soft UI:**
   - Sắp xếp theo lưới thẻ bo góc mềm (`rounded-2xl`), tách biệt trên nền xám xanh rất nhạt (`#F4F7FE`), giảm nặng viền và dùng bóng đổ cực nhẹ (`shadow-bento`).
   - Có **1 thẻ KPI điểm nhấn (Hero Card)** nền xanh Viet Delta (`from-brand-600 to-brand-700`) kèm sparkline trắng để neo điểm nhìn vào chỉ số quan trọng nhất (VD: *Lợi nhuận thực đơn hàng (USD)*).
2. **Danh sách & Tác nghiệp (Lists, Pipelines, Workspaces) — Dense Clean UI & Progressive Disclosure:**
   - Tối ưu mật độ thông tin rõ ràng cho nghiệp vụ xuất khẩu (nhiều mã định danh, tiền tệ, điều khoản Incoterms, chứng từ, hạn Next Action) nhưng **không làm quá tải thông tin**: dùng **Saved Views**, **Side Drawer xem nhanh**, **Tabs theo nghiệp vụ** và **Cột phải Contextual Summary**.
3. **Responsive bắt buộc (`≥ 360px`):**
   - Mọi màn hình phải vận hành mượt trên cả máy tính (`desktop`/`laptop`) và điện thoại (`mobile`): bảng dữ liệu tự chuyển sang chế độ thẻ (mobile card) dưới mốc `md`, vùng chạm trên mobile tối thiểu `44px`, ngăn kéo điều hướng trượt gọn.

---

## 2. Nhận diện Thương hiệu, Màu sắc & Typography

### 2.1. Bảng màu chuẩn (`frontend/tailwind.config.ts`)
- **Sidebar trái (Cố định thương hiệu Viet Delta):** Giữ nền **xanh Navy đậm** (`bg-brand-950` / `#0c1a4d`), hỗ trợ thu gọn (`72px` ↔ `286px`), tự động mở nhóm đang hoạt động, gắn badge đếm số lượng phê duyệt & cảnh báo mở.
- **Màu nhấn chính (Viet Delta Corporate Blue):** Thang `brand-50` → `brand-950` (chủ đạo `brand-600: #3366f0`, `brand-700: #234dd8`, `brand-500: #4f83fe`).
- **Bề mặt (Surfaces):**
  - `surface.canvas`: `#F4F7FE` (nền vùng nội dung chính & Topbar).
  - `surface.card`: `#FFFFFF` (nền thẻ `.bento-card` với `border-slate-200/75` và `shadow-bento`).
  - `surface.subtle`: `#F8FAFF` (nền ô gọi thông tin phụ, dòng bảng chẵn và vùng tìm kiếm).
- **Badge / Pill trạng thái (Pastel):** Dùng màu pastel dịu mắt phân biệt trạng thái (`emerald` cho Thành công / Tích cực / Tiềm năng A, `amber` cho Chờ duyệt / Tạm hoãn / Cảnh báo, `red` cho Quá hạn / Rủi ro / Thất bại, `sky`/`indigo`/`violet` cho các bước trung gian Pipeline).

### 2.2. Typography & Chuẩn hiển thị số (`Decimal`)
- **Font chữ chuẩn:** **`Inter`** (tự đóng gói qua `@fontsource/inter` tại `frontend/src/main.tsx` — hỗ trợ đầy đủ dấu tiếng Việt và hoạt động ổn định cả môi trường Docker nội bộ không cần CDN ngoài).
- **`tabular-nums` bắt buộc:** Áp dụng mặc định trên toàn bộ `table th, table td` trong `frontend/src/index.css` và trên mọi thẻ KPI, biểu đồ, lịch biểu để các cột số liệu (USD, EUR, VND, MT, CBM, tỷ lệ %) thẳng hàng tăm tắp.
- **Quy tắc chống sai số nhị phân (`Decimal`):**
  - Mọi số liệu tiền tệ, tỷ giá, khối lượng, lợi nhuận truyền từ API dưới dạng chuỗi (`string`).
  - Frontend **chỉ** định dạng hiển thị bằng `formatNumberVi(...)` và cộng dồn hiển thị bằng `sumDecimalStrings(...)` tại `frontend/src/shared/utils/format.ts`; tuyệt đối không thực hiện phép tính tài chính qua `float` (`Number`) hay tự nhân tỷ giá ở phía trình duyệt.

---

## 3. Bộ Công cụ UI & Thư viện Chuẩn (Standard Stack cho M1–M8)

Tất cả các phân hệ mới (`03-supplier` → `08-executive-report`) bắt buộc tái sử dụng đồng bộ các thư viện và thành phần dùng chung đã thiết lập tại `frontend/src/shared/`:

| Thành phần | Thư viện / Đường dẫn chuẩn | Mục đích & Quy ước sử dụng |
|---|---|---|
| **Style & Class Merge** | `tailwindcss` + `clsx` + `tailwind-merge` + `class-variance-authority` (`frontend/src/shared/lib/cn.ts`) | Gộp class an toàn qua `cn(...)`; định nghĩa biến thể bằng CVA. |
| **UI Primitives (Shadcn/Radix)** | `frontend/src/shared/components/ui/` (`Button.tsx`, `Badge.tsx`, `Sheet.tsx`, `Dialog.tsx` dùng `@radix-ui/react-dialog`) | Chuẩn hóa nút bấm, huy hiệu, hộp thoại (Modal) và ngăn kéo trượt phải (Side Drawer) đảm bảo Accessibility (Escape, focus trap, ARIA). |
| **Bảng dữ liệu (Data Table)** | `@tanstack/react-table` v8 qua `frontend/src/shared/components/DataTable.tsx` | **Bắt buộc cho mọi bảng danh sách từ M1–M8.** Hỗ trợ mặc định **Sticky Left Column** (`.crm-sticky-first`), bật/tắt ẩn-hiện cột (`enableColumnVisibility` — đặc biệt quan trọng cho bảng 12–20 cột ở M5–M6), chọn dòng mở Side Drawer, phân trang server-side theo `ui.default_page_size = 20` (`PaginationBar.tsx`) và `mobileCardRender`. |
| **Biểu đồ (Charts)** | `recharts` v3 qua `frontend/src/shared/components/Charts.tsx` | Cung cấp 6 biểu đồ đồng bộ thẩm mỹ Bento: `DonutChart`, `HorizontalBarChart`, `TrendAreaChart` (đường cong mượt `monotone`), `GroupedBarChart`, `SemiCircleGauge` (bán nguyệt), và `MiniSparkline` (dùng trong KPI card). |
| **Tìm kiếm nhanh (`Ctrl + K`)** | `frontend/src/shared/components/CommandPalette.tsx` | Gắn trên Topbar của `AppShell.tsx`. Khi thêm module mới (M3–M8), bổ sung nguồn tìm kiếm vào Command Palette đi qua API đã ép `AccessContext` trên backend; **tuyệt đối không gọi API nghiệp vụ cho `it_admin`** hoặc `director_assistant` chưa có ủy quyền. |
| **Lọc nhanh & Saved Views** | `frontend/src/shared/components/SavedViewsBar.tsx` | Đặt phía trên thanh lọc của mọi trang danh sách; kết hợp preset theo vai trò + tab lọc cá nhân lưu trong `localStorage` phân tách theo `user_id` & `scopeKey`. |
| **Xem trước PDF / Ảnh tại chỗ** | `frontend/src/shared/components/FilePreviewModal.tsx` | Dùng cho Báo giá PDF (M2), ảnh chụp WhatsApp/Outlook, và toàn bộ chứng từ tương lai (Hợp đồng mua M4, PI/CI/Packing List/B/L/C/O ở M5–M6). Luôn tải blob qua `apiDownloadBlob` có Bearer token và thu hồi `URL.revokeObjectURL` khi đóng. |
| **Tiện ích thực chiến Xuất khẩu** | `BuyerTimezoneClock.tsx` (`countryTimezone.ts`) & `QuickCopyButton.tsx` | Hiển thị đồng hồ múi giờ địa phương của đối tác (kèm chỉ báo *Giờ làm việc / Ngoài giờ / Đêm khuya*) và nút sao chép 1 chạm mã định danh, email, WhatsApp, địa chỉ, mã HS/Container (khi M5–M6 triển khai). |

---

## 4. Mẫu Kiến trúc Màn hình Chuẩn cho Các Phân hệ (M1–M8)

### 4.1. Khung Ứng dụng (`AppShell.tsx`) & Trung tâm Cảnh báo hợp nhất (`/alerts`)
- **Sidebar trái (Navy `bg-brand-950`):** Nhóm theo đúng ranh giới Modular Monolith đang hoạt động (`Tổng quan`, `Khách hàng`, `Cơ hội kinh doanh`, `Đơn hàng xuất khẩu`, các phân hệ M3–M8 **chỉ thêm vào menu sau khi chốt `spec.md` và triển khai thực tế**, và `Quản trị & Nhật ký`). **Không tạo mục menu Cảnh báo hoặc Trùng lặp & Tranh chấp riêng ở Sidebar cho từng phân hệ.**
- **Topbar gọn (`54px`, Desktop) & Mobile Header:** Hiển thị tên trang hiện tại, thẻ phạm vi phòng/nhóm, nút kích hoạt **Command Palette (`Ctrl K`)**, nút làm mới dữ liệu, **nút Chuông Trung tâm Cảnh báo (`/alerts`) kèm badge tổng số cảnh báo đang mở chính xác 1-1 (`Khách hàng + Cơ hội`)** (trên cả Desktop Topbar lẫn Mobile Top Header) và avatar nhân sự.
- **Trung tâm Cảnh báo hợp nhất (`UnifiedAlertsPage.tsx` tại `/alerts`):** Gom toàn bộ cảnh báo & chuyển cấp 4 tầng của mọi phân hệ vào 1 màn hình duy nhất (tab *Tất cả cảnh báo* + tab từng phân hệ + tab **Trùng lặp & Tranh chấp** chỉ hiển thị cho cấp quản lý, ẩn hoàn toàn với `sales_rep`, kèm quét đồng bộ & cập nhật trạng thái có lý do bắt buộc cho `no_action_required`). Khi triển khai các phân hệ mới (M3–M8), mọi nguồn cảnh báo mới đều tích hợp thêm vào `/alerts` và cộng dồn vào badge nút Chuông.

### 4.2. Trang Danh sách (List / Pipeline Page)
1. **Tiêu đề + Nút hành động chính** (chỉ hiển thị nút Tạo / Xuất Excel khi đúng quyền & `role_export_policies`).
2. **`SavedViewsBar`** (Preset theo vai trò + Tab lọc tự lưu).
3. **Filter Toolbar** đồng bộ toàn bộ trạng thái lọc & `page` lên URL (`useSearchParams`, debounce tìm kiếm `300ms`) để mở hồ sơ chi tiết rồi quay lại **không bao giờ mất bộ lọc**.
4. **`<DataTable>` (TanStack Table v8)** có Sticky Left Column, click dòng mở **Quick-View `Sheet` Side Drawer (~45% màn hình)**, kết hợp chế độ Kanban (nếu phân hệ có luồng giai đoạn như M2).

### 4.3. Trang Chi tiết Hồ sơ (Single Contextual Workspace)
Áp dụng cấu trúc **Sticky Header + Nội dung Tab chính (`xl:col-span-9`) + Cột phải Contextual Summary (`xl:col-span-3`)**:
- **Compact Sticky Header (`sticky top-0 z-10`):** Giữ cố định mã định danh (+ `QuickCopyButton`), tên hồ sơ, badge trạng thái, 1–2 chỉ số tài chính/nghiệp vụ cốt lõi và nút thao tác nhanh. Thanh tiến trình ngang (Progress Stepper — VD 7 bước Pipeline ở M2 hoặc tiến trình thực hiện lô hàng ở M6) đặt gọn ngay dưới Sticky Header để không chiếm chiều cao khi cuộn.
- **Vùng chính (`xl:col-span-9`):** Chuyển đổi các phân khu bằng `TabBar` (`primary` underline).
- **Cột phải Contextual Summary (`xl:col-span-3`, `xl:sticky xl:top-28`):** Luôn hiển thị thông tin tra cứu nhanh không phụ thuộc tab đang mở: Đồng hồ múi giờ đối tác (`BuyerTimezoneClock`), Liên hệ chính + Quick Copy, Tín hiệu rủi ro/Cảnh báo đỏ-vàng, và Tóm tắt thương mại. Trên màn hình nhỏ (`< xl`), cột phải tự xếp gọn xuống dưới hoặc thu gọn thành pill trên header.

---

## 5. Quy tắc Cấm & Ràng buộc Nghiệp vụ UI/UX (Bắt buộc tuân thủ)

1. **Cấm Inline Editing (bấm đúp sửa tự do trên ô bảng) đối với trường có quản trị/phê duyệt/tài chính:**
   - Không cho phép bấm đúp đổi trực tiếp trạng thái `paused`/`stopped`/khôi phục, Tiềm năng/Ưu tiên A-B-C, giai đoạn `Won` (Deposit / `Director Override`) / `Lost` / `On Hold`, Báo giá, `Actual Order Profit`, hợp đồng đã duyệt hay mã định danh bất biến.
   - Mọi thao tác cập nhật có kiểm soát bắt buộc đi qua Modal/Drawer/Form có đủ trường lý do, kiểm tra phân quyền trên server và ghi `audit_logs`.
2. **Bảo mật phân quyền ở cả tầng API và UI:**
   - Tuyệt đối không chỉ ẩn nút trên giao diện; mọi nguồn dữ liệu của Command Palette, Side Drawer, Inline File Preview và Export đều phải đi qua API đã ép `AccessContext`.
   - `it_admin` bị chặn hoàn toàn (`403`) và ẩn khỏi mọi màn hình/tìm kiếm nghiệp vụ; `director_assistant` chỉ hiển thị đúng phạm vi `delegation_grants` đang hiệu lực; không hiển thị `Director Override` cho bất kỳ vai trò nào ngoài `director`.
3. **Không bổ sung chỉ số hoặc menu ngoài đặc tả nghiệp vụ:**
   - Không đưa `Win Probability (%)` hay chức năng kế toán/ngân hàng vào Module 2.
   - Không tạo menu ảo hay cột dữ liệu giả định cho các module đang ở trạng thái *Chờ tài liệu* (`03-supplier`, `04-purchase-contract`, `06-order-fulfillment`, `07-profit-cost`, `08-executive-report`).

---

## 6. Checklist Kiểm tra UI/UX Trước khi Nghiệm thu Mỗi Module Mới (M3–M8)

- [ ] Dùng font `Inter`, nền `#F4F7FE`, thẻ `.bento-card`, badge pastel chuẩn và `tabular-nums` trên toàn bộ cột số liệu.
- [ ] Mọi bảng danh sách dùng `<DataTable>` (TanStack Table v8) có Sticky Left Column, `useSearchParams` URL-sync, `SavedViewsBar`, Side Drawer xem nhanh và `mobileCardRender` (hiển thị chuẩn từ `360px`).
- [ ] Mọi biểu đồ dùng bộ component Recharts tại `Charts.tsx`; số liệu tiền tệ/lợi nhuận định dạng qua `formatNumberVi` từ chuỗi `Decimal`.
- [ ] Màn hình chi tiết áp dụng bố cục **Compact Sticky Header + TabBar (`xl:col-span-9`) + Contextual Summary (`xl:col-span-3`)**.
- [ ] Mọi tệp PDF/ảnh chứng từ hỗ trợ xem trước trực tiếp qua `FilePreviewModal`.
- [ ] Đã tích hợp tìm kiếm nhanh vào `CommandPalette` (`Ctrl+K`) đúng phạm vi `AccessContext` và chặn `it_admin`.
- [ ] Đã kiểm tra không có inline editing trái quy trình phê duyệt/audit và chạy sạch `npm run typecheck` + `npm run build`.
