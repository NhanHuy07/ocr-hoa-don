# OCR hóa đơn bán lẻ tiếng Việt

Demo nhận ảnh hóa đơn, trích xuất **tên cửa hàng, ngày mua và tổng thanh toán**, rồi xuất CSV để tổng hợp chi tiêu hoặc nhập liệu. Giao diện Streamlit hiển thị ảnh gốc và cho phép chọn một trường để đối chiếu với dòng OCR tương ứng.

## Cách xử lý

1. Pillow mở ảnh JPG hoặc PNG, áp dụng hướng ảnh từ EXIF nếu có.
2. Tesseract (`vie+eng`) nhận dạng chữ và tọa độ các dòng.
3. Bộ trích xuất ưu tiên các nhãn thanh toán, bỏ qua dòng chiết khấu, tiền khách đưa và tiền trả lại. Khi nhãn và số tiền nằm ở hai vùng riêng, hệ thống dùng vị trí để ghép chúng và đọc lại vùng số khi cần.
4. Nếu chưa xác định được giá trị, giao diện hiển thị **Cần kiểm tra**. Người dùng có thể xem văn bản OCR và đối chiếu với ảnh.

## Chạy trên Windows

Cần Python 3.12 và Tesseract 5. Cài các gói ngôn ngữ `vie` và `eng`, rồi thêm thư mục chứa `tesseract.exe` vào `PATH`. Có thể đặt cả hai tệp `vie.traineddata` và `eng.traineddata` trong thư mục `tessdata/` của dự án. Nếu dùng `TESSDATA_PREFIX`, đặt biến này trỏ tới thư mục chứa hai tệp. [Cài Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html#windows) · [Gói ngôn ngữ](https://github.com/tesseract-ocr/tessdata_fast)

```powershell
git clone https://github.com/NhanHuy07/ocr-hoa-don.git
cd ocr-hoa-don
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Trong demo, tải [ảnh hóa đơn giả lập](mau-gia-lap.png). Tổng thanh toán in trên ảnh là **85.000 đ**. Để thấy dòng làm căn cứ cho kết quả, chọn **Tổng thanh toán (VND)** trong mục **Đối chiếu dòng trên ảnh**.

## Đánh giá

`evaluate.py` dùng cùng quy trình đọc ảnh với demo và so sánh cách chọn tổng tiền theo nhãn với cách lấy số lớn nhất. Mỗi giá trị được tính là đúng khi khớp với nhãn đã chuẩn hóa. Với tổng thanh toán, giá trị phải khớp đến đồng.

```powershell
.\.venv\Scripts\python.exe evaluate.py labels.example.csv --split dev
```

[Bảng nhãn mẫu](labels.example.csv) chỉ dùng để xác nhận cài đặt. Để đánh giá bằng ảnh riêng, tạo `labels.csv` theo cùng cấu trúc, điền đường dẫn ảnh và số tiền đọc trực tiếp trên hóa đơn. Dùng `dev` cho các ảnh dùng để chỉnh quy tắc và `test` cho tập giữ riêng. Kết quả từng trường được ghi vào `results_dev.csv` hoặc `results_test.csv`.

Bản hiện tại đọc đúng tổng thanh toán trên **6/6 ảnh hóa đơn thật dùng trong quá trình phát triển**. Số liệu này mô tả tập phát triển. Ảnh hóa đơn thật được lưu cục bộ.

## Tệp chính

| Tệp | Nội dung |
| --- | --- |
| `app.py` | Giao diện tải ảnh, đối chiếu và xuất CSV |
| `receipt.py` | OCR và trích xuất trường thông tin |
| `evaluate.py` | Đánh giá theo bảng nhãn |
