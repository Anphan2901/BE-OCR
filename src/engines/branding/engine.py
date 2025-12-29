import os
import glob
import re
import torch
import torch.nn as nn
import torch.nn.functional as F
from torchvision import models
from ultralytics import YOLO
from src.core.config import Config

# --- 1. Định nghĩa mạng ResNet (Di chuyển từ app.py cũ) ---
class LogoSupConNet(nn.Module):
    def __init__(self, embed_dim=128):
        super().__init__()
        # KHÔNG load weights ImageNet mặc định để tránh lỗi SSL/Network khi server offline
        base = models.resnet50(weights=None) 
        base.fc = nn.Identity()
        self.encoder = base
        self.projection = nn.Sequential(
            nn.Linear(2048, 512),
            nn.ReLU(inplace=True),
            nn.Linear(512, embed_dim)
        )

    def forward(self, x):
        feat = self.encoder(x)
        emb = self.projection(feat)
        emb = F.normalize(emb, dim=1)
        return emb

# --- 2. Class quản lý Engine ---
class BrandingEngine:
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(BrandingEngine, cls).__new__(cls)
            cls._instance.resnet_model = None
            cls._instance.yolo_model = None
            cls._instance.device = "cuda" if torch.cuda.is_available() else "cpu"
        return cls._instance

    def initialize(self):
        """Load cả 2 model: ResNet (Embedding) và YOLO (Detection)"""
        print(f"🎨 [BrandingEngine] Initializing on {self.device}...")
        self._load_resnet()
        self._load_latest_yolo()

    def _load_resnet(self):
        if self.resnet_model is not None: return

        model_path = os.path.join(Config.ASSETS_PATH, "branding", "logo_embedder_supcon_resnet50.pth")
        if not os.path.exists(model_path):
            print(f"⚠️ [BrandingEngine] ResNet weights not found at {model_path}")
            return

        try:
            model = LogoSupConNet(embed_dim=128).to(self.device)
            # Load weights an toàn
            state_dict = torch.load(model_path, map_location=self.device)
            model.load_state_dict(state_dict)
            model.eval()
            self.resnet_model = model
            print("✅ [BrandingEngine] ResNet loaded.")
        except Exception as e:
            print(f"❌ [BrandingEngine] Failed to load ResNet: {e}")

    def _load_latest_yolo(self):
        """Logic tìm file ver*.pt mới nhất giống helper cũ"""
        if self.yolo_model is not None: return

        model_dir = os.path.join(Config.ASSETS_PATH, "branding", "detection_model")
        if not os.path.exists(model_dir):
            print(f"⚠️ [BrandingEngine] YOLO directory not found: {model_dir}")
            return

        # Tìm file ver*.pt
        files = glob.glob(f"{model_dir}/ver*.pt")
        if not files:
            print(f"⚠️ [BrandingEngine] No YOLO version found in {model_dir}")
            return

        # Sort theo version
        def extract_ver(f):
            m = re.search(r"ver(\d+)\.pt$", f)
            return int(m.group(1)) if m else -1

        files.sort(key=extract_ver, reverse=True)
        latest_path = files[0]
        
        try:
            print(f"🎨 [BrandingEngine] Loading YOLO: {latest_path}")
            self.yolo_model = YOLO(latest_path)
            print("✅ [BrandingEngine] YOLO loaded.")
        except Exception as e:
            print(f"❌ [BrandingEngine] Failed to load YOLO: {e}")

# Singleton Instance
branding_engine = BrandingEngine()