import os
import cv2
import numpy as np
from src.core.config import Config

class OCREngine:
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(OCREngine, cls).__new__(cls)
            cls._instance.initialized = False
            cls._instance.reader = None
        return cls._instance

    def initialize(self):
        if self.initialized:
            return
        
        print("👁️ [OCREngine] Initializing EasyOCR for Vietnamese...")
        
        try:
            import easyocr
            
            self.reader = easyocr.Reader(['vi'], gpu=False)
            print("✅ [OCREngine] EasyOCR loaded successfully")
            
            self.initialized = True
            print("✅ [OCREngine] Ready!")
            
        except Exception as e:
            import traceback
            print(f"❌ [OCREngine] Failed to initialize: {e}")
            print(f"❌ [OCREngine] Traceback:")
            traceback.print_exc()
            self.initialized = False

    def detect_text(self, image):
        if not self.initialized:
            return ["OCR Engine chưa được khởi tạo"]
        
        try:
            # EasyOCR readtext returns [(bbox, text, confidence), ...]
            results = self.reader.readtext(image)
            
            # Extract only text from results
            texts = [text for (bbox, text, conf) in results]
            
            if not texts:
                return ["Không tìm thấy text trong ảnh"]
            
            return texts
            
        except Exception as e:
            import traceback
            print(f"❌ [OCREngine] Error during OCR: {e}")
            traceback.print_exc()
            return [f"Lỗi OCR: {str(e)}"]

ocr_engine = OCREngine()
