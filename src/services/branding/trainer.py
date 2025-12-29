import os
import threading
import shutil
import glob
import re
from ultralytics import YOLO
from src.core.config import Config
from src.services.branding.utils import rebuild_feature_bank

# Global flag để chặn train song song
TRAINING_IN_PROGRESS = False

def start_background_training(data_yaml_path, competitor_dir):
    """
    Hàm khởi động thread train
    """
    global TRAINING_IN_PROGRESS
    if TRAINING_IN_PROGRESS:
        print("⚠️ [Trainer] Training is already running.")
        return False

    def background_job():
        global TRAINING_IN_PROGRESS
        TRAINING_IN_PROGRESS = True
        try:
            print("🚀 [Trainer] Starting background training...")
            
            # 1. Setup Paths
            MODEL_DIR = os.path.join(Config.ASSETS_PATH, "branding", "detection_model")
            os.makedirs(MODEL_DIR, exist_ok=True)
            
            # 2. Load latest model to resume/finetune
            files = glob.glob(f"{MODEL_DIR}/ver*.pt")
            if files:
                # Sort ver
                def get_ver(f): 
                    m = re.search(r"ver(\d+)\.pt$", f)
                    return int(m.group(1)) if m else 0
                latest_model = max(files, key=get_ver)
                model = YOLO(latest_model)
                current_ver = get_ver(latest_model)
            else:
                model = YOLO("yolov8n.pt") # Fallback
                current_ver = 0

            # 3. Train
            results = model.train(
                data=data_yaml_path,
                epochs=30,
                imgsz=640,
                project=MODEL_DIR,
                name="train_temp",
                exist_ok=True,
                device=0, # Dùng GPU 0 nếu có
                verbose=False
            )

            # 4. Save new version
            best_pt = os.path.join(results.save_dir, "weights", "best.pt")
            if os.path.exists(best_pt):
                new_ver_path = os.path.join(MODEL_DIR, f"ver{current_ver + 1}.pt")
                shutil.copy2(best_pt, new_ver_path)
                print(f"✅ [Trainer] New model saved: {new_ver_path}")
            
            # 5. Rebuild Feature Bank (Quan trọng)
            RESNET_PATH = os.path.join(Config.ASSETS_PATH, "branding", "logo_embedder_supcon_resnet50.pth")
            BANK_DIR = os.path.join(Config.ASSETS_PATH, "branding")
            rebuild_feature_bank(competitor_dir, RESNET_PATH, BANK_DIR)

        except Exception as e:
            print(f"❌ [Trainer] Error: {e}")
        finally:
            TRAINING_IN_PROGRESS = False
            print("🏁 [Trainer] Background job finished.")

    # Start Thread
    thread = threading.Thread(target=background_job, daemon=True)
    thread.start()
    return True