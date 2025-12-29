import os
import uuid
import cv2
import pickle
import torch
import numpy as np
import re
from PIL import Image
from flask import g
import torch.nn.functional as F
from torchvision import transforms as T

from src.core.config import Config
from src.database.session import db
from src.database.models.branding.branding_ai_config import BrandingAIConfig
from src.database.models.branding.branding_config import BrandingConfig
from src.database.models.branding.branding_ai_record import BrandingAIRecord
from src.database.models.branding.branding_add_record import BrandingAddRecord

from src.engines.branding.engine import branding_engine
from src.services.branding.utils import synthesize_temp_dataset, add_temp_to_dataset
from src.services.branding.trainer import start_background_training

# Transform cho ResNet
transform_resnet = T.Compose([
    T.Resize((640, 640)), T.ToTensor(),
    T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
])

class BrandingService:
    def detect_logo(self, file_storage, iou_thresh, conf_thresh):
        # 1. Init & Paths
        ASSET_DIR = os.path.join(Config.ASSETS_PATH, "branding")
        BUCKET_DIR = Config.BRANDING_BUCKET
        
        # 2. Read Image
        img_bytes = file_storage.read()
        img = cv2.imdecode(np.frombuffer(img_bytes, np.uint8), cv2.IMREAD_COLOR)
        
        # 3. Load Feature Bank (Tìm file pkl mới nhất)
        pattern = re.compile(r"logo_feature_bank_ver(\d+)\.pkl$")
        bank_files = [f for f in os.listdir(ASSET_DIR) if pattern.match(f)]
        if not bank_files: return {"error": "Feature bank not found"}
        
        latest_bank = max(bank_files, key=lambda f: int(pattern.match(f).group(1)))
        with open(os.path.join(ASSET_DIR, latest_bank), "rb") as f:
            bank = pickle.load(f)
            features_db = torch.tensor(bank["features"])
            labels_db = np.array(bank["labels"])

        # 4. Engine Inference
        branding_engine.initialize()
        yolo = branding_engine.yolo_model
        resnet = branding_engine.resnet_model
        device = branding_engine.device

        # 5. Detect & Identify
        results = yolo(img, conf=conf_thresh, iou=iou_thresh)
        detected_labels = []
        
        for r in results:
            for box in r.boxes.xyxy:
                x1, y1, x2, y2 = map(int, box)
                
                # Crop & Embed
                logo_crop = img[y1:y2, x1:x2]
                if logo_crop.size == 0: continue
                
                logo_pil = Image.fromarray(cv2.cvtColor(logo_crop, cv2.COLOR_BGR2RGB))
                logo_tensor = transform_resnet(logo_pil).unsqueeze(0).to(device)
                
                with torch.no_grad():
                    embedding = resnet(logo_tensor).cpu().squeeze(0)
                
                # Compare
                sims = F.cosine_similarity(embedding.unsqueeze(0), features_db, dim=1)
                best_idx = torch.argmax(sims).item()
                best_score = sims[best_idx].item()
                label = labels_db[best_idx] if best_score >= 0.6 else "unknown"
                
                detected_labels.append(label)
                
                # Annotate
                color = (0, 255, 0) if label != "unknown" else (0, 0, 255)
                cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
                cv2.putText(img, f"{label} {best_score:.2f}", (x1, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

        # 6. Save & DB
        filename = f"{uuid.uuid4().hex}.jpg"
        cv2.imwrite(os.path.join(BUCKET_DIR, filename), img)
        file_url = f"/branding_bucket/{filename}"

        # Save DB records (Simplified)
        try:
            ai_cfg = BrandingAIConfig(iou=iou_thresh, confidence=conf_thresh, is_activate=True)
            db.session.add(ai_cfg)
            db.session.flush()
            
            record = BrandingAIRecord(file_name=filename, config_id=ai_cfg.id)
            db.session.add(record)
            db.session.commit()
        except:
            db.session.rollback()

        return {
            "file": file_url,
            "labels": detected_labels,
            "message": "Xử lý thành công"
        }

    def add_logo(self, file_storage, logo_type):
        # 1. Setup Paths
        ASSET_DIR = os.path.join(Config.ASSETS_PATH, "branding")
        TEMP_ROOT = os.path.join(ASSET_DIR, "temps")
        BG_DIR = os.path.join(ASSET_DIR, "backgrounds")
        COMPETITOR_DIR = os.path.join(ASSET_DIR, "dataset_competitor")
        
        # 2. Save Input Logo
        filename = file_storage.filename
        logo_name_raw = os.path.splitext(filename)[0]
        TEMP_DIR = os.path.join(TEMP_ROOT, logo_name_raw)
        os.makedirs(TEMP_DIR, exist_ok=True)
        
        logo_path = os.path.join(TEMP_DIR, filename)
        file_storage.save(logo_path)

        # 3. Synthesize Data (Utils)
        count, yaml_path = synthesize_temp_dataset(logo_path, BG_DIR, TEMP_DIR)

        # 4. Add to Main Dataset (Utils)
        add_temp_to_dataset(TEMP_DIR, COMPETITOR_DIR, logo_type)

        # 5. Save DB
        rec = BrandingAddRecord(logo_name=filename, label_type=logo_type)
        db.session.add(rec)
        db.session.commit()

        # 6. Start Background Training
        is_started = start_background_training(yaml_path, COMPETITOR_DIR)

        return {
            "message": f"Sinh {count} ảnh mẫu. {'Đang train nền...' if is_started else 'Hàng đợi train đang bận.'}",
            "record_id": rec.id
        }

branding_service = BrandingService()