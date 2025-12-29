import os
import torch
from ultralytics import YOLO
from src.core.config import Config

class VehicleEngine:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(VehicleEngine, cls).__new__(cls)
            cls._instance._model = None
            # [MỚI] Định nghĩa thiết bị (CPU/GPU)
            cls._instance.device = "cuda" if torch.cuda.is_available() else "cpu"
        return cls._instance

    def initialize(self):
        """Load model nếu chưa load"""
        if self._model is None:
            weights_path = os.path.join(Config.ASSETS_PATH, Config.YOLO_WEIGHTS)
            print(f"🚗 [VehicleEngine] Loading YOLO model from: {weights_path}")
            
            if not os.path.exists(weights_path):
                print(f"⚠️ [VehicleEngine] Weight not found at {weights_path}, downloading yolov8n.pt...")
                weights_path = "yolov8n.pt" 

            # Load model
            self._model = YOLO(weights_path)
            
            # Chuyển model sang device thích hợp
            self._model.to(self.device)
            
            print(f"✅ [VehicleEngine] Model loaded successfully on {self.device}!")

    def get_model(self):
        if self._model is None:
            self.initialize()
        return self._model

# Singleton Instance
vehicle_engine = VehicleEngine()