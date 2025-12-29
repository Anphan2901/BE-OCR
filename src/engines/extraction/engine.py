import os
import torch
from ultralytics import YOLO
from transformers import DetrFeatureExtractor, TableTransformerForObjectDetection
from rapidocr_onnxruntime import RapidOCR
from src.core.config import Config

class ExtractionEngine:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ExtractionEngine, cls).__new__(cls)
            cls._instance.device = "cuda" if torch.cuda.is_available() else "cpu"
            cls._instance.table_model = None
            cls._instance.tsr_model = None
            cls._instance.tsr_processor = None
            cls._instance.ocr_reader = None
        return cls._instance

    def initialize(self):
        print(f"📄 [ExtractionEngine] Initializing on {self.device}...")
        self._load_table_yolo()
        self._load_tsr_model()
        self._load_ocr()

    def _load_table_yolo(self):
        if self.table_model: return
        try:
            # Ưu tiên load từ local assets
            model_path = os.path.join(Config.ASSETS_PATH, "extraction", "table_model", "best.pt")
            if os.path.exists(model_path):
                print(f"📦 [Extraction] Loading Table YOLO: {model_path}")
                self.table_model = YOLO(model_path)
            else:
                # Nếu không có local, thử download từ HuggingFace (foduucom) hoặc fallback
                print(f"⚠️ Table YOLO not found at {model_path}. Using fallback yolov8n.pt.")
                self.table_model = YOLO("yolov8n.pt") 
        except Exception as e:
            print(f"❌ Failed to load Table YOLO: {e}")

    def _load_tsr_model(self):
        if self.tsr_model: return
        try:
            print("📦 [Extraction] Loading TSR Model (Microsoft)...")
            model_name = "microsoft/table-transformer-structure-recognition"
            self.tsr_processor = DetrFeatureExtractor.from_pretrained(model_name)
            self.tsr_model = TableTransformerForObjectDetection.from_pretrained(model_name)
            if self.device == "cuda": self.tsr_model.to("cuda")
            print("✅ TSR Model Loaded")
        except Exception as e:
            print(f"❌ Failed to load TSR: {e}")

    def _load_ocr(self):
        if self.ocr_reader: return
        try:
            print("👁️ [Extraction] Loading RapidOCR...")
            self.ocr_reader = RapidOCR(det_limit_side_len=2000)
            print("✅ RapidOCR Loaded")
        except Exception as e:
            print(f"❌ Failed to load OCR: {e}")

extraction_engine = ExtractionEngine()