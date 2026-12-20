# Mô hình quản trị và Ma trận RACI — Bộ phận Kinh doanh Trực tiếp (`docs/shared/raci-governance.md`)

Tài liệu quy định chuẩn mô hình quản trị, phân định trách nhiệm theo 4 cấp quản lý và **Ma trận phân công trách nhiệm RACI (74 hạng mục A–J)** áp dụng thống nhất cho toàn bộ **Bộ phận Kinh Doanh Trực Tiếp – Việt Delta**. Đây là **bản chuẩn chính thức** làm căn cứ đối chiếu xuyên suốt khi thiết kế, đặc tả và triển khai các module từ `01-buyer` đến `08-executive-report`.

> **Phạm vi áp dụng:** Ma trận RACI áp dụng cho 4 cấp trong **Bộ phận Kinh Doanh Trực Tiếp** (Nhân viên Ngoại Thương & Nhân viên Huy Động, Trưởng Phòng Kinh Doanh, Trưởng Nhóm Kinh Doanh, Giám Đốc). Các vai trò hỗ trợ và phối hợp ngoài khối kinh doanh trực tiếp trên CRM (`director_assistant`, `it_admin`, Kế toán, Giao Nhận) được quản trị theo [auth-rbac.md](auth-rbac.md) và đặc tả nghiệp vụ từng module.

---

## 1. Quy ước trách nhiệm RACI

| Ký hiệu | Ý nghĩa | Trách nhiệm |
|:---:|---|---|
| **A** | **Accountable** | Chịu trách nhiệm cuối cùng về kết quả công việc; có quyền quyết định trong phạm vi được giao. |
| **R** | **Responsible** | Trực tiếp thực hiện công việc và chịu trách nhiệm về chất lượng thực hiện. |
| **C** | **Consulted** | Được tham vấn trước khi quyết định hoặc triển khai công việc. |
| **I** | **Informed** | Được thông báo về tình hình, tiến độ và kết quả công việc. |

**Nguyên tắc bắt buộc:**
- Mỗi công việc có **duy nhất 01 vị trí `A`** để bảo đảm rõ người chịu trách nhiệm cuối cùng.
- Mỗi công việc có **tối thiểu 01 vị trí `R`** trực tiếp thực hiện.
- Đối với các tác vụ phê duyệt, quyết định, phân công, đánh giá nhân sự và chủ trì họp đánh giá: cấp có thẩm quyền trực tiếp thực hiện giữ vai trò **`A / R`** (không gán `R` xuống cấp dưới).

---

## 2. Cơ cấu tổ chức, vai trò CRM và mô hình 3 tầng kết quả

### 2.1. Cơ cấu tổ chức và ánh xạ vai trò CRM

Bộ phận Kinh Doanh Trực Tiếp vận hành theo mô hình **02 Văn phòng (`Văn phòng A` = `Nhóm A`, `Văn phòng B` = `Nhóm B`) – 14 Phòng kinh doanh (07 phòng/văn phòng)**, được quản trị động trong cơ sở dữ liệu CRM để dễ dàng mở rộng.

| Cấp quản lý | Mã vai trò CRM (`auth-rbac.md`) | Phạm vi quản lý | Trọng tâm điều hành |
|---|---|---|---|
| **Giám Đốc** | `director` | **02 Văn phòng – 14 Phòng kinh doanh** | Chiến lược, tổng lợi nhuận, chính sách, nhân sự quản lý và các quyết định vượt thẩm quyền |
| **Trưởng Nhóm KD A** | `group_manager` | **07 Phòng kinh doanh Văn phòng A (`Nhóm A`)** | Tổng lợi nhuận, KPI 7 phòng và hiệu quả điều hành Văn phòng A |
| **Trưởng Nhóm KD B** | `group_manager` | **07 Phòng kinh doanh Văn phòng B (`Nhóm B`)** | Tổng lợi nhuận, KPI 7 phòng và hiệu quả điều hành Văn phòng B |
| **Trưởng Phòng KD** | `dept_manager` | **01 Phòng kinh doanh** | Lợi nhuận, KPI phòng, khách hàng, nguồn hàng, hợp đồng, đơn hàng, công nợ và nhân sự phòng |
| **Nhân viên (Ngoại Thương & Huy Động)** | `sales_rep` *(mở rộng tách nhóm chức danh khi triển khai `03-supplier` → `06-order-fulfillment`)* | Công việc và đơn hàng được phân công trong phòng | Chất lượng thực hiện công việc, tiến độ, hiệu quả đơn hàng và lợi nhuận cá nhân |

### 2.2. Hai nhóm chức danh Nhân viên trong mỗi phòng kinh doanh

Mỗi phòng kinh doanh tách vai trò Nhân viên thành hai nhóm chuyên môn phối hợp chặt chẽ và cùng chịu trách nhiệm về hiệu quả đơn hàng:

1. **Nhân viên Ngoại Thương (`NV Ngoại Thương`):** Phụ trách phát triển khách hàng nhập khẩu (Buyer), tiếp nhận & xử lý RFQ, lập bảng tính lợi nhuận dự kiến, đàm phán bán hàng, soạn thảo & gửi báo giá / Proforma Invoice / Sales Contract, phối hợp bộ phận Giao Nhận về chứng từ & lịch xuất khẩu, theo dõi thanh toán & thu hồi công nợ khách hàng, tiếp nhận và đề xuất xử lý khiếu nại khách hàng.
2. **Nhân viên Huy Động (`NV Huy Động`):** Phụ trách tìm kiếm và phát triển cơ sở dữ liệu nhà cung cấp trong nước, khảo sát giá mua & năng lực sản xuất, đánh giá & đàm phán điều kiện mua hàng, soạn thảo hợp đồng mua hàng (Purchase Contract), theo dõi tiến độ chuẩn bị hàng hóa và kiểm soát chất lượng, số lượng, quy cách từ nhà cung cấp.

### 2.3. Hệ thống quản trị theo 3 tầng kết quả

1. **Tầng 1 – Cá nhân:** Nhân viên chịu trách nhiệm về chất lượng công việc, tiến độ và lợi nhuận cá nhân trên các khách hàng/đơn hàng được giao.
2. **Tầng 2 – Phòng kinh doanh:** Trưởng Phòng chịu trách nhiệm trực tiếp về tổng lợi nhuận, KPI, hiệu suất nhân sự, chất lượng đơn hàng và công nợ của phòng.
3. **Tầng 3 – Văn phòng (07 phòng):** Trưởng Nhóm chịu trách nhiệm về tổng lợi nhuận, mức độ hoàn thành KPI của 07 phòng và năng lực đội ngũ Trưởng Phòng.
4. **Cấp toàn hệ thống:** Giám Đốc chịu trách nhiệm cuối cùng về kết quả của cả hai văn phòng và định hướng phát triển dài hạn.

> **Hệ thống KPI lợi nhuận (USD) 3 tầng trên CRM:** Mô hình quản trị 3 tầng là nền tảng liên kết trực tiếp **Cơ cấu tổ chức – Ma trận RACI – Hệ thống KPI lợi nhuận**:
> - **Tầng 1 – Cá nhân (Nhân viên):** Chỉ tiêu KPI lợi nhuận theo kỳ (USD) cho từng nhân viên → đo lợi nhuận thực tế đạt được (`Actual Order Profit` đã xác nhận, USD) so với chỉ tiêu.
> - **Tầng 2 – Phòng kinh doanh (Trưởng Phòng):** Chỉ tiêu KPI lợi nhuận phòng (USD) tổng hợp từ kết quả của các nhân viên trong phòng → ảnh hưởng trực tiếp kết quả hoàn thành KPI của Trưởng Phòng.
> - **Tầng 3 – Văn phòng 07 phòng (Trưởng Nhóm):** Chỉ tiêu KPI lợi nhuận văn phòng (USD) tổng hợp từ kết quả của 07 phòng trực thuộc → ảnh hưởng trực tiếp kết quả hoàn thành KPI của Trưởng Nhóm và báo cáo lên Giám Đốc.
> - *Phân tách nguyên tắc:* Hệ thống áp dụng **KPI kết quả lợi nhuận thực tế (USD) theo 3 tầng** ngay từ giai đoạn hiện tại, nhưng **không tự động biến mọi chỉ số hoạt động chăm sóc/tương tác đơn lẻ** (số email, số cuộc gọi, số Buyer nhập) thành KPI tính thưởng.

---

## 3. Phân định trách nhiệm cốt lõi theo từng vị trí

| Vị trí | Phạm vi chịu trách nhiệm | Kết quả cuối cùng phải chịu trách nhiệm |
|---|---|---|
| **Nhân viên Ngoại Thương** | Phát triển khách hàng nhập khẩu (Buyer), xử lý RFQ, lập báo giá & tính lợi nhuận dự kiến, đàm phán bán hàng, soạn thảo Sales Contract, phối hợp Giao Nhận, theo dõi thanh toán, thu hồi công nợ và tiếp nhận/xử lý khiếu nại khách hàng. | Chất lượng chăm sóc khách hàng, hiệu quả đơn hàng được giao, lợi nhuận cá nhân và tiến độ thu hồi công nợ theo phân công. |
| **Nhân viên Huy Động** | Tìm kiếm & phát triển cơ sở dữ liệu nhà cung cấp trong nước, khảo sát giá mua & năng lực sản xuất, đánh giá & đàm phán với NCC, soạn thảo hợp đồng mua hàng, theo dõi tiến độ chuẩn bị và chất lượng/quy cách hàng hóa từ NCC. | Chất lượng nguồn hàng, giá mua cạnh tranh, đúng tiến độ/quy cách chuẩn bị hàng từ NCC và hiệu quả đơn hàng được giao. |
| **Trưởng Phòng Kinh Doanh** | Điều hành toàn bộ hoạt động của một phòng; quản lý nhân viên Ngoại Thương và Huy Động; phân công công việc, kiểm soát khách hàng, nhà cung cấp, hợp đồng, đơn hàng, công nợ và xác nhận lợi nhuận phòng. | Tổng lợi nhuận phòng, KPI phòng, hiệu suất nhân viên, chất lượng đơn hàng và công nợ của phòng. |
| **Trưởng Nhóm Kinh Doanh** | Điều hành 07 phòng kinh doanh thuộc văn phòng; quản lý và phát triển Trưởng Phòng; phân bổ nguồn lực & KPI 07 phòng; giám sát kết quả, rủi ro và hiệu quả kinh doanh toàn văn phòng (không làm thay nghiệp vụ thường ngày của Trưởng Phòng). | Tổng lợi nhuận văn phòng, mức độ hoàn thành KPI của 07 phòng, năng lực đội ngũ Trưởng Phòng và hiệu quả vận hành văn phòng. |
| **Giám Đốc** | Quản trị toàn bộ Bộ phận Kinh Doanh Trực Tiếp; xây dựng chiến lược, chính sách, mục tiêu lợi nhuận; quản lý Trưởng Nhóm; quyết định các vấn đề vượt thẩm quyền. | Tổng lợi nhuận của toàn bộ Bộ phận Kinh Doanh Trực Tiếp, hiệu quả của hai văn phòng, chất lượng đội ngũ quản lý và sự phát triển dài hạn của hoạt động kinh doanh. |

---

## 4. Sáu nguyên tắc quản trị bắt buộc

1. **Không bỏ qua cấp quản lý trực tiếp:** Chuỗi báo cáo, phê duyệt và chuyển cấp (Escalation) đi đúng tuyến **Nhân viên → Trưởng Phòng → Trưởng Nhóm → Giám Đốc**. Ngoại lệ báo thẳng chỉ áp dụng cho các trường hợp khẩn cấp, gian lận, vi phạm nghiêm trọng hoặc rủi ro có khả năng gây thiệt hại lớn cho công ty.
2. **Trưởng Phòng chịu trách nhiệm toàn diện về kết quả phòng mình:** Trưởng Phòng chịu trách nhiệm trực tiếp về lợi nhuận, nhân sự, khách hàng, nhà cung cấp, hợp đồng, đơn hàng và công nợ của phòng; không đẩy trách nhiệm kết quả kinh doanh cho Nhân viên hoặc Trưởng Nhóm.
3. **Trưởng Nhóm không làm thay công việc thường ngày của Trưởng Phòng:** Trưởng Nhóm quản lý thông qua hệ thống 07 Trưởng Phòng, **không trực tiếp chăm sóc Buyer, Opportunity, Supplier hay Đơn hàng thường ngày của từng phòng**. Trưởng Nhóm chỉ trực tiếp can thiệp trong đúng **05 trường hợp ngoại lệ**:
   - Phòng kinh doanh không đạt KPI kéo dài;
   - Trưởng Phòng không đủ năng lực điều hành;
   - Có **tranh chấp khách hàng hoặc nhà cung cấp** giữa các phòng;
   - Có **đơn hàng rủi ro lớn**;
   - Có **vấn đề vượt thẩm quyền của Trưởng Phòng**.
4. **Giám Đốc quản lý thông qua hai Trưởng Nhóm:** Giám Đốc tập trung vào chiến lược, kết quả tổng thể, chính sách, nhân sự quản lý và các quyết định vượt thẩm quyền; không trực tiếp điều hành nghiệp vụ hằng ngày của 14 phòng kinh doanh trừ trường hợp đặc biệt.
5. **Quyền quyết định phải đi kèm trách nhiệm kết quả:** Người chịu trách nhiệm `A` phải được trao quyền hạn tương ứng để giải quyết công việc (đánh giá, đề xuất điều chuyển nhân sự, yêu cầu kế hoạch khắc phục, điều phối nguồn lực) trong phạm vi được Giám Đốc phê duyệt.
6. **Phân biệt trách nhiệm `A` (quản trị nội bộ) và quyền phê duyệt pháp lý:** Vai trò `A` trong ma trận RACI và trên CRM là trách nhiệm quản trị nội bộ về kết quả công việc, **không tự động đồng nghĩa** quyền ký hợp đồng pháp lý, phê duyệt thanh toán hoặc đại diện pháp luật của công ty. Mọi hạn mức phê duyệt hợp đồng, giá bán, giá mua, biên lợi nhuận và xử lý công nợ phải đối chiếu quy chế phân quyền, hạn mức phê duyệt và ủy quyền chính thức của Việt Delta.

---

## 5. Ma trận phân công trách nhiệm RACI chuẩn (74 hạng mục A–J)

| STT | Phân đoạn công việc | NV Ngoại Thương | NV Huy Động | Trưởng Phòng KD | Trưởng Nhóm KD | Giám Đốc |
|---:|---|:---:|:---:|:---:|:---:|:---:|
| **A** | **CHIẾN LƯỢC VÀ ĐỊNH HƯỚNG KINH DOANH** | | | | | |
| 1 | Xây dựng chiến lược kinh doanh tổng thể của công ty | I | I | C | C | A / R |
| 2 | Xây dựng mục tiêu lợi nhuận cho toàn bộ Bộ phận Kinh Doanh Trực Tiếp | I | I | C | C | A / R |
| 3 | Phân bổ KPI lợi nhuận cho từng văn phòng | I | I | C | C | A / R |
| 4 | Phân bổ KPI cho từng phòng kinh doanh | I | I | C | A / R | I |
| 5 | Xây dựng kế hoạch kinh doanh hàng tháng của văn phòng | I | I | C | A / R | I |
| 6 | Xây dựng kế hoạch kinh doanh hàng tháng của phòng | I | I | A / R | C | I |
| **B** | **PHÁT TRIỂN KHÁCH HÀNG VÀ THỊ TRƯỜNG** | | | | | |
| 7 | Tìm kiếm và phát triển khách hàng nhập khẩu | R | I | A | I | I |
| 8 | Tiếp nhận và xử lý yêu cầu báo giá từ khách hàng | R | C | A | I | I |
| 9 | Đánh giá mức độ uy tín và năng lực thanh toán của khách hàng | R | I | A | C | I |
| 10 | Đàm phán giá bán, điều kiện thương mại và phương thức thanh toán | R | I | A | C | I |
| 11 | Phê duyệt các giao dịch có điều kiện thương mại hoặc rủi ro vượt thẩm quyền | I | I | C | C | A / R |
| 12 | Quản lý, duy trì và phát triển quan hệ khách hàng | R | I | A | I | I |
| 13 | Xây dựng kế hoạch phát triển thị trường, quốc gia và nhóm khách hàng mới | C | I | R | A | I |
| **C** | **TÌM KIẾM NHÀ CUNG CẤP VÀ PHÁT TRIỂN NGUỒN HÀNG** | | | | | |
| 14 | Tìm kiếm nhà cung cấp trong nước | I | R | A | I | I |
| 15 | Khảo sát giá mua, năng lực sản xuất và điều kiện cung ứng | C | R | A | I | I |
| 16 | Đánh giá chất lượng, năng lực và độ uy tín của nhà cung cấp | I | R | A | C | I |
| 17 | Đàm phán giá mua, điều kiện thanh toán và giao hàng với nhà cung cấp | I | R | A | C | I |
| 18 | Xây dựng và phát triển cơ sở dữ liệu nhà cung cấp | I | R | A | C | I |
| 19 | Phát triển chiến lược nguồn hàng và nhà cung cấp trọng điểm cho văn phòng | I | C | R | A | I |
| **D** | **BÁO GIÁ, TÍNH LỢI NHUẬN VÀ KÝ KẾT HỢP ĐỒNG** | | | | | |
| 20 | Thu thập thông tin giá bán, giá mua và chi phí xuất khẩu | R | R | A | I | I |
| 21 | Lập bảng tính giá thành và lợi nhuận dự kiến của đơn hàng | R | C | A | C | I |
| 22 | Kiểm tra biên lợi nhuận và hiệu quả thương mại của đơn hàng | C | C | A / R | C | I |
| 23 | Phê duyệt giá bán, giá mua và biên lợi nhuận trong phạm vi được giao | I | I | A / R | C | I |
| 24 | Phê duyệt giao dịch có biên lợi nhuận thấp hoặc ngoại lệ vượt thẩm quyền | I | I | C | C | A / R |
| 25 | Soạn thảo và gửi Proforma Invoice/Quotation cho khách hàng *(chỉ gửi sau khi duyệt)* | R | I | A | I | I |
| 26 | Soạn thảo và ký kết Sales Contract với khách hàng *(ký pháp lý theo Nguyên tắc 6)* | R | C | A | C | I |
| 27 | Soạn thảo và ký kết hợp đồng mua hàng với nhà cung cấp *(ký pháp lý theo Nguyên tắc 6)* | C | R | A | C | I |
| 28 | Kiểm tra sự thống nhất giữa hợp đồng bán và hợp đồng mua | R | R | A | C | I |
| 29 | Phê duyệt các hợp đồng có điều khoản đặc biệt hoặc rủi ro lớn | I | I | C | C | A / R |
| **E** | **TRIỂN KHAI VÀ QUẢN LÝ ĐƠN HÀNG** | | | | | |
| 30 | Lập kế hoạch thực hiện đơn hàng sau khi ký hợp đồng | R | R | A | I | I |
| 31 | Theo dõi tiến độ chuẩn bị hàng hóa từ nhà cung cấp | I | R | A | I | I |
| 32 | Theo dõi chất lượng, số lượng và quy cách hàng hóa | C | R | A | C | I |
| 33 | Phối hợp với bộ phận Giao Nhận về chứng từ, vận chuyển và lịch xuất hàng | R | C | A | I | I |
| 34 | Xử lý các vấn đề phát sinh trong quá trình thực hiện đơn hàng | R | R | A | C | I |
| 35 | Giám sát tiến độ và rủi ro của các đơn hàng trong văn phòng | I | I | R | A | I |
| 36 | Quyết định hướng xử lý các vấn đề vượt thẩm quyền của Trưởng Nhóm | I | I | C | C | A / R |
| **F** | **GIAO HÀNG, THANH TOÁN VÀ THU HỒI CÔNG NỢ** | | | | | |
| 37 | Theo dõi lịch giao hàng và tình trạng vận chuyển | R | C | A | I | I |
| 38 | Theo dõi việc phát hành và hoàn thiện bộ chứng từ xuất khẩu | R | I | A | I | I |
| 39 | Theo dõi thanh toán của khách hàng theo hợp đồng | R | I | A | I | I |
| 40 | Chủ động đôn đốc và thu hồi công nợ khách hàng | R | I | A | C | I |
| 41 | Giám sát tình trạng công nợ của toàn bộ văn phòng | I | I | R | A | I |
| 42 | Xử lý công nợ quá hạn và đề xuất phương án thu hồi | R | I | A | C | I |
| 43 | Phê duyệt phương án xử lý công nợ có rủi ro lớn | I | I | C | C | A / R |
| **G** | **KHIẾU NẠI, RỦI RO VÀ KIỂM SOÁT CHẤT LƯỢNG** | | | | | |
| 44 | Tiếp nhận phản hồi và khiếu nại từ khách hàng | R | I | A | I | I |
| 45 | Thu thập thông tin, bằng chứng và lập báo cáo sự việc | R | R | A | C | I |
| 46 | Đề xuất phương án giải quyết khiếu nại | R | C | A | C | I |
| 47 | Phê duyệt phương án bồi thường hoặc xử lý thiệt hại trong phạm vi thẩm quyền | I | I | A / R | C | I |
| 48 | Phê duyệt phương án bồi thường hoặc xử lý vượt thẩm quyền | I | I | C | C | A / R |
| 49 | Kiểm soát việc tuân thủ quy trình kinh doanh của các phòng | I | I | R | A | I |
| 50 | Kiểm tra và đánh giá rủi ro kinh doanh của toàn bộ văn phòng | I | I | C | A / R | I |
| **H** | **QUẢN LÝ LỢI NHUẬN VÀ HIỆU QUẢ KINH DOANH** | | | | | |
| 51 | Theo dõi doanh thu, chi phí và lợi nhuận từng đơn hàng | R | C | A | I | I |
| 52 | Kiểm tra và xác nhận lợi nhuận thực tế của từng phòng | C | C | A / R | C | I |
| 53 | Tổng hợp lợi nhuận toàn bộ phòng kinh doanh trong văn phòng | I | I | C | A / R | I |
| 54 | Theo dõi kết quả thực hiện KPI hàng tháng của từng phòng | I | I | R | A | I |
| 55 | Tổng hợp và đánh giá kết quả kinh doanh toàn công ty | I | I | C | R | A |
| 56 | Đề xuất giải pháp cải thiện lợi nhuận và hiệu quả kinh doanh | R | R | A | C | I |
| 57 | Quyết định giải pháp cải thiện hiệu quả kinh doanh ở cấp văn phòng | I | I | C | A / R | I |
| 58 | Quyết định điều chỉnh chiến lược kinh doanh toàn công ty | I | I | C | C | A / R |
| **I** | **QUẢN LÝ NHÂN SỰ VÀ PHÁT TRIỂN ĐỘI NGŨ** | | | | | |
| 59 | Phân công công việc cho nhân viên trong phòng | I | I | A / R | I | I |
| 60 | Theo dõi, đánh giá năng lực và hiệu suất nhân viên | I | I | A / R | C | I |
| 61 | Đào tạo và hướng dẫn nhân viên mới | C | C | A / R | C | I |
| 62 | Đánh giá năng lực và hiệu quả quản lý của các Trưởng Phòng | I | I | I | A / R | C |
| 63 | Xây dựng kế hoạch phát triển đội ngũ và nhân sự kế thừa trong văn phòng | I | I | C | A / R | I |
| 64 | Đề xuất tuyển dụng, điều chuyển hoặc thay thế Trưởng Phòng | I | I | I | R | A |
| 65 | Phê duyệt bổ nhiệm, miễn nhiệm Trưởng Phòng | I | I | I | C | A / R |
| 66 | Quyết định bổ nhiệm, thay đổi hoặc chấm dứt nhiệm vụ Trưởng Nhóm | I | I | I | I | A / R |
| 67 | Xây dựng chính sách lương thưởng và KPI toàn bộ Bộ phận Kinh Doanh Trực Tiếp | I | I | C | C | A / R |
| **J** | **BÁO CÁO VÀ QUẢN TRỊ ĐIỀU HÀNH** | | | | | |
| 68 | Báo cáo kết quả kinh doanh và công việc cá nhân | R | R | A | I | I |
| 69 | Báo cáo kết quả kinh doanh của phòng | C | C | A / R | I | I |
| 70 | Báo cáo kết quả kinh doanh tổng thể của văn phòng | I | I | C | A / R | I |
| 71 | Báo cáo kết quả kinh doanh của toàn bộ Bộ phận Kinh Doanh Trực Tiếp | I | I | C | R | A |
| 72 | Tổ chức họp đánh giá kết quả kinh doanh cấp phòng | C | C | A / R | I | I |
| 73 | Tổ chức họp đánh giá kết quả kinh doanh cấp văn phòng | I | I | C | A / R | I |
| 74 | Tổ chức họp đánh giá kết quả kinh doanh toàn bộ Bộ phận Kinh Doanh Trực Tiếp | I | I | C | R | A |

---

## 6. Ánh xạ mảng nghiệp vụ RACI sang kiến trúc CRM

| Mảng RACI | STT | Module CRM tương ứng | Lưu ý thiết kế phân quyền & hạn mức |
|---|---:|---|---|
| **A. Chiến lược & Định hướng kinh doanh** | 1–6 | `08-executive-report` | Triển khai chỉ tiêu KPI lợi nhuận 3 tầng theo lộ trình báo cáo quản trị |
| **B. Phát triển khách hàng & Thị trường** | 7–13 | `01-buyer`, `02-opportunity` | Danh mục Buyer Master dùng chung thông tin định danh toàn công ty (chống data rác); hồ sơ khai thác, Contact & Opportunity phân vùng độc lập theo phòng; `NV Ngoại Thương` là đầu mối chính |
| **C. Tìm kiếm NCC & Phát triển nguồn hàng** | 14–19 | `03-supplier`, `02-opportunity` (`Sourcing & Costing`) | `NV Huy Động` là đầu mối chính; áp dụng cơ chế giám sát tranh chấp NCC giữa các phòng (Nguyên tắc 3) |
| **D. Báo giá, Tính lợi nhuận & Ký kết hợp đồng** | 20–29 | `02-opportunity`, `04-purchase-contract`, `05-export-order` | Tách biệt lập bảng tính (NV) với kiểm tra/phê duyệt (Trưởng Phòng / vượt thẩm quyền qua Trưởng Nhóm → Giám Đốc); tách trách nhiệm `A` nội bộ và quyền ký pháp lý |
| **E. Triển khai & Quản lý đơn hàng** | 30–36 | `05-export-order`, `06-order-fulfillment` | Phối hợp song song `NV Ngoại Thương` – `NV Huy Động` – bộ phận Giao Nhận |
| **F. Giao hàng, Thanh toán & Thu hồi công nợ** | 37–43 | `06-order-fulfillment`, `07-profit-cost` | Trưởng Phòng chịu trách nhiệm trực tiếp về công nợ quá hạn của phòng; phương án công nợ rủi ro lớn do Giám Đốc phê duyệt |
| **G. Khiếu nại, Rủi ro & Kiểm soát chất lượng** | 44–50 | `06-order-fulfillment`, `07-profit-cost`, `08-executive-report` | Bồi thường/xử lý thiệt hại tuân thủ hạn mức từng cấp (Trưởng Phòng trong thẩm quyền, Giám Đốc vượt thẩm quyền) |
| **H. Quản lý lợi nhuận & Hiệu quả kinh doanh** | 51–58 | `05-export-order`, `07-profit-cost`, `08-executive-report` | Trưởng Phòng trực tiếp kiểm tra & xác nhận lợi nhuận thực tế phòng; Trưởng Nhóm tổng hợp cấp văn phòng |
| **I. Quản lý nhân sự & Phát triển đội ngũ** | 59–67 | `shared-auth`, `08-executive-report` | Phân công công việc trong phòng thuộc độc quyền Trưởng Phòng (`A / R`); nghiệp vụ lương thưởng/tuyển dụng ngoài lõi CRM chỉ liên kết ở mức hiệu suất |
| **J. Báo cáo & Quản trị điều hành** | 68–74 | `01-buyer`, `02-opportunity`, `08-executive-report` | Báo cáo 4 cấp tuân thủ đúng phạm vi dữ liệu và chuỗi quản lý trực tiếp |
