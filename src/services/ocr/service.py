import os
import sys
import uuid
import cv2
import numpy as np
from src.core.config import Config
from src.services.ocr.utils import spell_check_vietnamese

class OCRService:
    def __init__(self):
        self._engine = None
    
    def _get_engine(self):
        if self._engine is None:
            from src.engines.ocr.engine import ocr_engine
            self._engine = ocr_engine
        return self._engine
    
    def detect_text(self, file_storage):
        try:
            img_bytes = file_storage.read()
            img_array = np.frombuffer(img_bytes, np.uint8)
            img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
            
            if img is None:
                return {"error": "Không thể đọc ảnh"}
            
            engine = self._get_engine()
            engine.initialize()
            detected_texts = engine.detect_text(img)
            full_text = " ".join(detected_texts) if detected_texts else ""
            
            spell_check_result = spell_check_vietnamese(full_text)
            
            bucket_dir = Config.OCR_BUCKET
            os.makedirs(bucket_dir, exist_ok=True)
            
            filename = f"{uuid.uuid4().hex}.jpg"
            output_path = os.path.join(bucket_dir, filename)
            cv2.imwrite(output_path, img)
            
            return {
                "success": True,
                "original_text": spell_check_result["original_text"],
                "corrected_text": spell_check_result["corrected_text"],
                "errors": spell_check_result["errors"],
                "error_count": spell_check_result["error_count"],
                "image_url": f"/ocr_bucket/{filename}"
            }
            
        except Exception as e:
            print(f"❌ [OCRService] Error: {e}")
            return {"error": str(e)}

ocr_service = OCRService()
