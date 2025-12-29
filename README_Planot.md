# Pipeline của nhận diện kệ hàng

- Lưu ý rằng kệ hàng được huấn luyện của kệ có cột đứng không phải kệ cột ngang.
<h2>Các label sẽ nhận diện là:</h2>
<ul>
    <li>Shelf: Là các cột kệ</li>
    <li>Anomly: Các vật thể ngoại lai không liên quan</li>
    <li>Sample: Là mấy cái phần đồ bên trong cái Shelf</li>
    <li>Catalog: Mấy cuốn catalog trong Shelf</li>
</ul>
Đầu vào nó sẽ load cái model để nhận diện 4 cái label trên thì lúc này sẽ có các trường hợp:

- Đầu vào sẽ là iou threshold, confidence threshold, shelf threshold (Tức tỷ lệ bao phủ của mấy cái Sample trong cái Shelf, cái này tính bằng cách tính diện tích tổng của cái shelf rồi tính diện tích tổng của mấy cái Sample lấy % thỏa mãn thì ok), sau đó là num_cols (số lượng cột có trong kệ này tự khai báo)

Trường hợp 1: Kích thước ảnh vượt quá 1024KB, trả về thông báo “Ảnh vượt quá kích thước”.

Trường hợp 2: Nếu phần nhận diện tọa độ của Anomly (Các vật thể không xác định) giao nhau với phần tọa độ của kệ. Trả về thôn báo “Kệ có vật cản”

Trường hợp 3: Ảnh chụp không phát hiện được kệ hàng hóa, trả về kết quả: “Không tìm thấy kệ hàng hóa”

Trưởng hợp 4: Nếu số lượng cột sau khi xử lý ảnh, ít hơn số lượng cột khai báo sẽ thông báo “Kệ hàng hóa bị thiếu cột”, nhiều hơn thì sẽ thông báo “Cột bị dư”.

Trường hợp 5: Số cột trong kệ, Số lượng Sample ở mỗi cột, độ bao phủ của kệ là bao nhiêu, đường dẫn đến nơi ảnh đã được lưu trữ.

Và khi tất cả đều thông qua tức không vi phạm một điều kiện nào nó sẽ: Lưu trữ

```
PlanonetConfig(
    shelf_name="Kệ hàng hóa",
    num_cols=num_cols_found,
    num_samples_each_col=col_sample_counts
)

PlanoNetAIConfig(
    iou=iou_threshold,
    confidence=conf_threshold,
    max_workers=os.cpu_count(),
    file_size_limit=len(img_bytes),
    is_activate=True
)
PlanoNetAIRecord(
    user_id=user_id,
    file_name=output_filename, # Lưu tên file thôi cho gọn
    config_id=ai_config.id
)
```

Vào cơ sở dữ liệu và cái ảnh đã xử lý xác định các object sẽ đưa vào planonet_bucket

# Pipeline branding
- Lưu ý trong assets/branding có dataset_detection cái này là data gốc để train base model.
Phần này sẽ hoạt động theo dạng thế này:
- Thêm vào một ảnh logo, tốt nhất không có nền và nó sẽ lấy dữ liệu background từ branding/assets/backgrounds để kết hợp với cái ảnh logo đó tạo thành tổ hợp ảnh và dùng model ```logo_embedder_supcon_resnet50.pth``` để trích đặc trưng của cái ảnh logo mới và lưu vào trong assets dưới cái tên ```logo_feature_bank_verx.pkl``` mục đích để lưu cái đặc trưng logo. Model trích đặc trưng này được train từ assets/dataset_competitor (Khoảng thêm 10 logo sẽ train lại model 1 lân)
- Tùy vào loại logo mà mình chọn ở lúc đầu là competitor hay mybrand sẽ tiến hành tạo ra folder có tên competitor_x (x là tự động tạo x mới nhất trong assets/branding/dataset_competitor) và cũng tạo ra bộ dataset trong temps (model base sẽ được huấn luyện)
- Sau khi đã thực hiện xong đống này nó sẽ tư tạo thread đễ train model và lưu lại tự động trong ```assets/branding/detection_model``` với version_x (x sẽ tự gán).
- Còn lại khúc AIConfig cũng tương tự như trên.
- Và từ đó có thể dùng model này để detect các logo mới mà ta đã chọn.
- <b>Còn thiếu</b>: Tự detect model mới nhất để load vì hiện tại nó chỉ load model detect branding mới nhất khi khởi tạo server thôi.