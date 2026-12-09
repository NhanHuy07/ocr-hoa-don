import csv
import hashlib
import io

from PIL import Image, ImageOps, UnidentifiedImageError
import pytesseract
import streamlit as st

from receipt import read_receipt


st.set_page_config(page_title="Đọc hóa đơn tiếng Việt")
st.title("Đọc hóa đơn tiếng Việt")
upload = st.file_uploader("Chọn ảnh hóa đơn", type=["jpg", "jpeg", "png"])
if upload is None:
    st.stop()

payload = upload.getvalue()
image_id = hashlib.sha256(payload).hexdigest()
try:
    with Image.open(io.BytesIO(payload)) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
except (UnidentifiedImageError, OSError):
    st.error("Không mở được tệp ảnh. Hãy chọn một ảnh JPG hoặc PNG mở được trên máy.")
    st.stop()

try:
    if st.session_state.get("receipt_image_id") != image_id:
        with st.spinner("Đang đọc hóa đơn…"):
            st.session_state["receipt"] = read_receipt(image)
            st.session_state["receipt_image_id"] = image_id
except (OSError, pytesseract.TesseractError) as error:
    st.error(f"Đã mở được ảnh, nhưng Tesseract không xử lý được. Chi tiết: {error}")
    st.stop()

lines, fields = st.session_state["receipt"]
labels = {"seller": "Cửa hàng", "date": "Ngày mua", "total_vnd": "Tổng thanh toán (VND)"}
left, right = st.columns(2)
left.image(image, caption="Ảnh gốc")
with right:
    for key, label in labels.items():
        value, _ = fields[key]
        st.metric(label, value if value is not None else "Cần kiểm tra")
    if fields["total_vnd"][0] is None:
        st.info("Đã đọc ảnh, chưa xác định được tổng thanh toán. Bạn có thể kiểm tra trong mục Văn bản OCR.")
    selected = st.selectbox("Đối chiếu dòng trên ảnh", list(labels), format_func=labels.get)
    _, line = fields[selected]
    if line is not None:
        st.image(image.crop(line.box), caption=line.text)

with st.expander("Văn bản OCR"):
    st.text("\n".join(line.text for line in lines))

buffer = io.StringIO()
writer = csv.DictWriter(buffer, fieldnames=list(labels))
writer.writeheader()
writer.writerow({key: value for key, (value, _) in fields.items()})
st.download_button("Tải CSV", buffer.getvalue().encode("utf-8-sig"), "hoa-don.csv", "text/csv")
