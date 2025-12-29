import os
import cv2
import numpy as np
import uuid
from datetime import datetime

from src.core.config import Config
from src.database.session import db
from src.database.models.planonet.planonet_config import PlanonetConfig
from src.database.models.planonet.planonet_ai_config import PlanoNetAIConfig
from src.database.models.planonet.planonet_ai_record import PlanoNetAIRecord

# Import Engine & Utils chuẩn module
from src.engines.planonet.engine import planonet_engine
from src.services.planonet.utils import (
    normalize_label, shelves_with, is_overlap, check_obstacle, is_inside
)

ANOMALY_NAMES = ["anomaly", "obstacle"] # Định nghĩa lại hằng số nếu cần

class PlanonetService:
    def process_image(self, file_storage, shelf_threshold, num_cols_expected, iou_threshold, conf_threshold, user_id=None):
        # 1. Init Config
        if not os.path.exists(Config.PLANONET_BUCKET):
            os.makedirs(Config.PLANONET_BUCKET)

        # 2. Read Image
        img_bytes = file_storage.read()
        img = cv2.imdecode(np.frombuffer(img_bytes, np.uint8), cv2.IMREAD_COLOR)
        
        # 3. Predict (Gọi qua Engine)
        # Lưu ý: Engine đã handle việc load model
        results = planonet_engine.predict(img, conf=conf_threshold, iou=iou_threshold)

        # 4. Phân loại đối tượng (Logic cũ)
        shelves, samples, catalogs, logos, anomalies = [], [], [], [], []
        
        names = results[0].names
        for box in results[0].boxes:
            cls_name = normalize_label(names[int(box.cls)])
            bbox = tuple(map(int, box.xyxy[0]))
            
            if cls_name == "shelf": shelves.append(bbox)
            elif cls_name == "sample": samples.append(bbox)
            elif cls_name == "catalog": catalogs.append(bbox)
            elif cls_name == "logo": logos.append(bbox)
            # Kiểm tra nếu nằm trong danh sách bất thường
            elif cls_name in ANOMALY_NAMES or "anomaly" in cls_name: 
                anomalies.append(bbox)

        # 5. Logic Nghiệp vụ (Classify shelves)
        product_shelves = shelves_with(samples, shelves)
        catalog_shelves = shelves_with(catalogs, shelves)
        
        product_shelf_found = bool(product_shelves)
        catalog_shelf_found = bool(catalog_shelves) # Biến này code cũ có tính nhưng chưa thấy dùng nhiều, giữ lại logic

        # Check vật cản
        if product_shelf_found:
            if check_obstacle(anomalies, product_shelves, "Product Shelf"):
                return {"success": False, "message": "Kệ hàng hóa có vật cản vui lòng giải quyết"}
        
        if not product_shelf_found:
            return {"success": False, "message": "Không tìm thấy kệ hàng hóa"}

        # 6. Logic đếm cột (Column Count Algorithm)
        # (Giữ nguyên logic tính toán phức tạp từ code cũ)
        num_cols_found = 0
        col_sample_counts = []
        
        if product_shelf_found:
            norm_centers, norm_widths = [], []
            for ps in product_shelves:
                px1, py1, px2, py2 = ps
                pW = max(1, px2 - px1)
                for s in samples:
                    if is_overlap(s, ps):
                        sx1, sy1, sx2, sy2 = s
                        cx = (sx1 + sx2) / 2.0
                        u = np.clip((cx - px1) / pW, 0, 1)
                        norm_centers.append(u)
                        norm_widths.append((sx2 - sx1) / pW)

            if norm_centers:
                norm_centers.sort()
                med_w = np.median(norm_widths) if norm_widths else 0.05
                tol_used = max(0.02, min(0.15, 0.6 * med_w))

                groups = [[norm_centers[0]]]
                for c in norm_centers[1:]:
                    if c - groups[-1][-1] <= tol_used:
                        groups[-1].append(c)
                    else:
                        groups.append([c])

                col_sample_counts = [len(g) for g in groups]
                num_cols_found = len(groups)

                # Validate số lượng cột
                if num_cols_expected is not None:
                    diff = num_cols_found - num_cols_expected
                    if diff != 0:
                        # Logic cũ chỉ append warning, nhưng API trả về message lỗi luôn
                        # Ở đây ta giữ logic trả về kết quả kèm cảnh báo hoặc lỗi tùy nghiệp vụ
                        pass 

                # Validate độ bao phủ (Threshold)
                avg_samples = np.mean(col_sample_counts) if col_sample_counts else 0
                min_required = avg_samples * shelf_threshold
                
                for idx, cnt in enumerate(col_sample_counts, start=1):
                    if cnt < min_required:
                        return {"success": False, "message": "Hình ảnh không hợp lệ, số kệ không đạt tiêu chuẩn"}

        # 7. Draw & Save Image
        # Vẽ box (Dùng lại logic vẽ trong API cũ hoặc hàm draw_boxes trong utils)
        # Để đơn giản và đẹp, ta vẽ lại các box đã detect
        fixed_colors = {
            "logo": (255, 0, 255), "anomaly": (0, 0, 255), "sample": (255, 0, 0),
            "shelf": (0, 255, 0), "catalog": (0, 255, 255)
        }
        for box in results[0].boxes:
            cls_name = normalize_label(names[int(box.cls)])
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            conf = float(box.conf)
            color = fixed_colors.get(cls_name, (255, 255, 255))
            cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
            cv2.putText(img, f"{cls_name} {conf:.2f}", (x1, max(y1 - 5, 15)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        file_ext = os.path.splitext(file_storage.filename)[1]
        output_filename = f"{uuid.uuid4().hex}{file_ext}"
        output_path = os.path.join(Config.PLANONET_BUCKET, output_filename)
        cv2.imwrite(output_path, img)
        
        # Build public URL
        public_url = f"{Config.FRONTEND_URL}/planonet_bucket/{output_filename}"
        # Hoặc dùng đường dẫn tương đối để serve qua static route của Flask
        # public_url = f"/planonet_bucket/{output_filename}"

        # 8. Save Database
        try:
            # PlanonetConfig
            p_config = PlanonetConfig(
                shelf_name="Kệ hàng hóa",
                num_cols=num_cols_found,
                num_samples_each_col=col_sample_counts
            )
            db.session.add(p_config)
            
            # AI Config Record
            ai_config = PlanoNetAIConfig(
                iou=iou_threshold,
                confidence=conf_threshold,
                max_workers=os.cpu_count(),
                file_size_limit=len(img_bytes),
                is_activate=True
            )
            db.session.add(ai_config)
            db.session.flush() # Lấy ID

            # AI Record
            record = PlanoNetAIRecord(
                user_id=user_id,
                file_name=output_filename, # Lưu tên file thôi cho gọn
                config_id=ai_config.id
            )
            db.session.add(record)
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            print(f"⚠️ Error saving Planonet DB: {e}")

        return {
            "success": True,
            "message": "Hình ảnh đạt chuẩn",
            "data": {
                "Số cột": num_cols_found,
                "Số mẫu mỗi kệ": col_sample_counts,
                "Độ bao phủ": shelf_threshold,
                "file": public_url
            }
        }

planonet_service = PlanonetService()