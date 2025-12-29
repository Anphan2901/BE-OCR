import os
from ultralytics import YOLO
from src.core.config import Config

class PlanonetEngine:
    _instance = None
    _model = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(PlanonetEngine, cls).__new__(cls)
        return cls._instance

    def initialize(self):
        if self._model is None:
            # Đường dẫn cũ: ./assets/planonet/best.pt
            model_path = os.path.join(Config.ASSETS_PATH, "planonet", "best.pt")
            print(f"📦 [PlanonetEngine] Loading model from: {model_path}")
            
            if os.path.exists(model_path):
                self._model = YOLO(model_path)
                # self._model.fuse()
                print("✅ [PlanonetEngine] Model loaded!")
            else:
                print(f"❌ [PlanonetEngine] Model file not found: {model_path}")
                # Có thể raise exception hoặc set None tùy logic xử lý lỗi

    def predict(self, image, conf=0.25, iou=0.7):
        if self._model is None:
            self.initialize()
        if self._model:
            return self._model(image, conf=conf, iou=iou)
        return []

# Singleton Instance
planonet_engine = PlanonetEngine()