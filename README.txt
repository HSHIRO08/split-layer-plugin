TÁCH LỚP THEO THUỘC TÍNH
=========================

Yêu cầu: QGIS 3.28 trở lên, dùng PyQGIS và PyQt đi kèm QGIS.

Cấu trúc chính
-------------
__init__.py                              Điểm khởi tạo plugin QGIS
metadata.txt                             Thông tin và phiên bản tối thiểu
icon.png                                 Biểu tượng trên thanh công cụ
split_layer_by_attribute.py              Đăng ký plugin và xử lý tách/xuất
split_layer_by_attribute_dialog.py       Khởi tạo giao diện, cập nhật xem trước
split_layer_by_attribute_dialog_base.ui  Giao diện XML mở được bằng Qt Designer
test/test_split_layer_by_attribute_dialog.py  Kiểm thử tích hợp PyQGIS

Giao diện
---------
Tệp .ui đã có sẵn bố cục co giãn: groupInput chứa mMapLayerComboBox,
mFieldComboBox, lblPreview; groupOutput chứa mQgsFileWidget, cmbFormat,
chkLoadResult, chkGroupLayers; bên dưới là progressBar và button_box.
Các widget QGIS được khai báo trong customwidgets. Bộ lọc vector, chế độ
GetDirectory và signal được thiết lập trong file Python. Mở .ui bằng
Qt Designer đi kèm QGIS để sửa giao diện; không cần biên dịch lại file .ui.

Chạy thử
--------
1. Thư mục này đã nằm trong profiles/default/python/plugins. Mở QGIS bằng
   profile default, vào Plugins > Manage and Install Plugins và bật plugin
   “Tách lớp theo thuộc tính”.
2. Khi sửa mã, cài/bật Plugin Reloader trong trình quản lý plugin và chọn
   Reload plugin “Tách lớp theo thuộc tính”. Nếu vừa sửa metadata hoặc có
   lỗi nạp, khởi động lại QGIS.
3. Mở một lớp vector, bấm biểu tượng hoặc Plugins > Tách lớp theo thuộc tính.
   Chọn lớp, trường, thư mục đã tồn tại và định dạng. Kiểm tra xem trước.
4. Chọn hiển thị và gom nhóm nếu muốn; bấm OK. Trên 30 giá trị phải xác nhận.
   Chờ thông báo tổng kết, xem chi tiết lỗi nếu có. Có thể chạy lại với
   thiết lập khác hoặc bấm Cancel để đóng.
5. Đối chiếu tổng số đối tượng của các lớp con với lớp gốc. Mở Attribute
   Table từng lớp: trường đã chọn phải chỉ có đúng giá trị tương ứng, kể cả
   NULL; kiểm tra các trường còn lại, ký tự tiếng Việt và CRS.
6. Thử trường có đúng 30 và 31 giá trị, giá trị NULL, tên chứa / hoặc ?, hai
   giá trị làm sạch thành cùng tên, và xuất hai lần vào cùng thư mục.

Lưu ý
-----
- Mỗi giá trị tạo một tệp; tên dựa trên lớp, trường và giá trị, làm sạch ký
  tự không hợp lệ và thêm _2, _3... nếu trùng. Tệp đã có không bị ghi đè.
- Lớp đang chọn vẫn được xuất toàn bộ, không chỉ đối tượng được chọn. Lựa
  chọn của lớp gốc được xóa sau khi hoàn tất. Các thay đổi chưa lưu được
  chụp vào một lớp tạm trong bộ nhớ để tính giá trị và xuất.
- Kết quả dùng CRS của lớp gốc và UTF-8. GeoPackage được khuyến nghị:
  Shapefile/DBF có giới hạn tên trường, kiểu dữ liệu, độ dài và độ chính xác,
  nên không thể bảo đảm giữ nguyên mọi bảng thuộc tính. Hãy kiểm tra bảng.
- Tiến trình cập nhật giữa các tệp; một lần lọc hoặc ghi tệp lớn vẫn có thể
  làm giao diện chậm. Không thể hủy giữa chừng; nút Cancel đóng hộp thoại
  trước hoặc sau khi xuất. Lớp tạm có thể cần nhiều RAM.
- Nếu lỗi ghi xảy ra, tệp chưa hoàn chỉnh có thể còn trong thư mục: kiểm tra
  trước khi xóa hoặc chạy lại. Nếu nạp bản đồ thất bại nhưng ghi thành công,
  thông báo sẽ phân biệt lỗi nạp với số tệp đã xuất.
- Bảng xem trước đọc lại dữ liệu khi thay lớp, trường hoặc thay đổi dữ liệu;
  với lớp lớn hoặc đang chỉnh sửa, việc tính giá trị có thể mất thời gian.

Kiểm thử tự động
----------------
Mở OSGeo4W Shell/QGIS Python đã cấu hình PyQGIS (không dùng Python hệ thống),
chuyển vào thư mục cha của split_layer_by_attribute rồi chạy:

  python -m unittest split_layer_by_attribute.test.test_split_layer_by_attribute_dialog

Kiểm thử tạo project và tệp tạm trong tiến trình riêng. Không chạy bộ kiểm thử
này trong phiên QGIS đang mở dữ liệu làm việc.
