# Hướng dẫn Khởi chạy & Sử dụng HK MTR Pathfinder (UI/UX Pro Max)

Chào mừng bạn đến với **Hong Kong MTR Pathfinder** - Ứng dụng trực quan hóa mạng lưới tàu điện ngầm MTR Hong Kong và so sánh các thuật toán tìm đường (BFS, UCS, Greedy, A*) với hiệu năng cao và giao diện đẳng cấp.

Ứng dụng được thiết kế và tối ưu hóa theo quy chuẩn thiết kế chuyên nghiệp **UI/UX Pro Max** với các hiệu ứng chuyển động dòng chảy sinh động, công tắc đổi màu nền thông minh (Dark/Light mode) và hệ thống tương tác khoá đoạn bảo trì trực quan trực tiếp trên bản đồ.

---

## 🛠️ Yêu cầu Hệ thống

* Hệ điều hành hỗ trợ: **Windows (WSL - Windows Subsystem for Linux)** hoặc **Linux/macOS**.
* Trình dịch: **Python 3.10+**.
* Thư viện bản đồ: Chạy trực tuyến trên trình duyệt qua Leaflet (không cần cài đặt).

---

## 🚀 Hướng dẫn Cài đặt & Khởi chạy nhanh

### Bước 1: Khởi động WSL (nếu chạy trên Windows)
Mở PowerShell hoặc Command Prompt trên Windows của bạn và chạy lệnh sau để vào WSL:
```powershell
wsl
```

### Bước 2: Kích hoạt Virtual Environment (Môi trường ảo)
Tại cửa sổ lệnh WSL, di chuyển đến thư mục của dự án và kích hoạt môi trường ảo:
```bash
cd /mnt/d/hongkong_mtr_map
source venv/bin/activate
```

### Bước 3: Khởi động FastAPI Backend Server
Khởi động uvicorn server chạy ngầm ở cổng 8000:
```bash
python backend/main.py
```
*Bạn sẽ thấy log ghi nhận Uvicorn đang chạy trên `http://0.0.0.0:8000`.*

### Bước 4: Mở Giao diện người dùng (Frontend)
* **Cách 1 (Khuyên dùng)**: Mở trình duyệt web của bạn và truy cập thẳng vào:
  ```
  http://localhost:8000
  ```
  *(FastAPI tự động ánh xạ và trả về trang giao diện `index.html` của chúng ta tại địa chỉ gốc `/`)*.
* **Cách 2**: Bạn có thể kích đúp trực tiếp vào tệp tin `frontend/index.html` trên máy Windows để chạy ngoại tuyến.

---

## 🎮 Hướng dẫn Sử dụng các Chức năng Nổi bật

### 1. Route Planner (Tìm & So sánh đường đi)
* **Tìm kiếm thông minh**: Nhập tên ga xuất phát (Departure) và ga đích (Destination) tại hộp tìm kiếm hoặc **click trực tiếp vào biểu tượng ga trên bản đồ** rồi chọn *"Set as Departure"* / *"Set as Destination"*.
* **Chế độ Single Algo (Thuật toán đơn lẻ)**:
  * Chọn thuật toán bất kỳ (BFS, UCS, GBS, A*) rồi nhấn **"Calculate Route"**.
  * Bản đồ sẽ vẽ lộ trình đi qua kèm theo hoạt ảnh chạy nét đứt động (neon flow pulse) biểu thị hướng đi thực tế.
  * Danh sách lộ trình chi tiết bên dưới hiển thị rõ từng chặng trung chuyển kèm độ dài của từng chặng.
* **Chế độ Compare All (So sánh đồng thời)**:
  * Nhấn vào *"Compare All"* và bấm **"Calculate Route"**.
  * Bảng so sánh chỉ số của cả 4 thuật toán sẽ được hiển thị song song gồm: *Khoảng cách (km)*, *Số ga dừng*, *Số ga đã duyệt (explored)* và *Thời gian thực thi (ms)*.
  * Bạn có thể **click vào hàng của thuật toán bất kỳ** trong bảng so sánh để bản đồ tự động vẽ và cập nhật đường đi của riêng thuật toán đó giúp việc đối chiếu trở nên vô cùng dễ dàng!

### 2. Maintenance Mode (Mô phỏng Khoá đoạn đường / Sự cố hệ thống)
* **Khoá trực tiếp từ Bản đồ**: Click vào đường nối (cạnh) bất kỳ giữa 2 ga trên bản đồ, một popup xuất hiện hỏi bạn có muốn khoá đoạn đường này không. Hãy nhấn **"Block Section"**.
* **Hiệu ứng trực quan**: Đường nối bị khoá lập tức chuyển sang dạng nét đứt màu đỏ nhấp nháy báo nguy hiểm.
* **Tự động lập lịch lại**: Nếu có một đường đi đang vẽ trên bản đồ đi qua đoạn vừa bị khoá, hệ thống sẽ **tự động gọi lại API tìm kiếm** để tính toán lại lộ trình vòng tránh sự cố lập tức mà không cần bạn bấm lại nút Tìm kiếm!
* **Xem & Quản lý danh sách bảo trì**: Chuyển sang Tab **"Maintenance"** trên Sidebar để xem tất cả các đoạn đang bị lỗi, click **"Unblock"** để khôi phục nhanh hoặc nhấn **"Reset Graph"** để khôi phục toàn bộ đồ thị mạng lưới MTR về trạng thái gốc.

### 3. Lines Explorer (Mạng lưới Tuyến MTR)
* Chuyển sang Tab **"Lines"** ở sidebar để xem danh sách 10 tuyến tàu điện ngầm MTR của Hong Kong kèm mã màu chuẩn xác và số ga.
* Khi bạn **nhấp chuột vào tên một tuyến**, toàn bộ tuyến đường đó sẽ phát sáng rực rỡ và nhấp nháy trên bản đồ để định vị nhanh vị trí thực địa của tuyến tàu, các tuyến khác sẽ tự động mờ đi.

### 4. Giao diện Dark/Light mode chuyên nghiệp
* Nhấn vào nút hình Mặt trăng/Mặt trời ở góc trên bên phải màn hình để thay đổi chủ đề giao diện.
* Khi đổi chủ đề, bản đồ nền sẽ tự động chuyển từ **CartoDB Dark Matter** sang **CartoDB Positron** sạch sẽ, thanh lịch và đạt chuẩn khả năng tiếp cận tương phản văn bản WCAG AA.

---

## 🧪 Hệ thống Kiểm thử Tự động

Dự án đi kèm bộ kiểm thử chất lượng nghiêm ngặt (107 tests) kiểm chứng độ chính xác thuật toán và độ ổn định API.

**Để chạy bộ kiểm thử (Yêu cầu server đang chạy)**:
Mở cửa sổ lệnh WSL mới và gõ lệnh:
```bash
python backend/test_api.py
```
*Kết quả sẽ hiển thị báo cáo chi tiết 107 test cases vượt qua thành công!*