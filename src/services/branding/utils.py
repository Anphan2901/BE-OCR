import os
import cv2
import numpy as np
import random
import uuid
import yaml
import torch
import pickle
import re
from PIL import Image
from pathlib import Path
from torchvision import transforms
from torch.utils.data import Dataset, DataLoader
from src.engines.branding.engine import LogoSupConNet  # Import class mạng ResNet

# --- 1. Synthesize Dataset (Tạo dữ liệu giả lập) ---
def synthesize_temp_dataset(logo_path, background_dir, temp_dir, num_variants=10, train_ratio=0.8):
    train_images_dir = os.path.join(temp_dir, "train", "images")
    train_labels_dir = os.path.join(temp_dir, "train", "labels")
    val_images_dir = os.path.join(temp_dir, "valid", "images")
    val_labels_dir = os.path.join(temp_dir, "valid", "labels")
    
    for d in [train_images_dir, train_labels_dir, val_images_dir, val_labels_dir]:
        os.makedirs(d, exist_ok=True)

    logo_img = cv2.imread(logo_path, cv2.IMREAD_UNCHANGED)
    if logo_img is None: raise ValueError(f"Không thể đọc logo: {logo_path}")

    # Xử lý Alpha channel
    if logo_img.shape[2] == 4:
        alpha = logo_img[:, :, 3] / 255.0
        logo_rgb = logo_img[:, :, :3]
    else:
        alpha = None
        logo_rgb = logo_img

    bg_files = [f for f in os.listdir(background_dir) if f.lower().endswith(('.jpg', '.png'))]
    count = 0

    for bg_file in bg_files:
        bg_img = cv2.imread(os.path.join(background_dir, bg_file))
        if bg_img is None: continue
        
        h_bg, w_bg = bg_img.shape[:2]
        h_logo, w_logo = logo_rgb.shape[:2]

        for _ in range(num_variants):
            scale = random.uniform(0.1, 0.3)
            new_w = int(w_bg * scale)
            new_h = int(h_logo * new_w / w_logo)
            logo_resized = cv2.resize(logo_rgb, (new_w, new_h))
            mask_resized = cv2.resize(alpha, (new_w, new_h)) if alpha is not None else None

            x_off = random.randint(0, w_bg - new_w)
            y_off = random.randint(0, h_bg - new_h)

            bg_copy = bg_img.copy()
            if mask_resized is not None:
                for c in range(3):
                    bg_copy[y_off:y_off+new_h, x_off:x_off+new_w, c] = (
                        bg_copy[y_off:y_off+new_h, x_off:x_off+new_w, c] * (1 - mask_resized) +
                        logo_resized[:, :, c] * mask_resized
                    )
            else:
                bg_copy[y_off:y_off+new_h, x_off:x_off+new_w] = logo_resized

            # Tạo label YOLO: class x_center y_center w h
            x_center = (x_off + new_w / 2) / w_bg
            y_center = (y_off + new_h / 2) / h_bg
            w_box = new_w / w_bg
            h_box = new_h / h_bg
            label_str = f"0 {x_center:.6f} {y_center:.6f} {w_box:.6f} {h_box:.6f}\n"

            # Lưu file
            is_train = random.random() < train_ratio
            img_dir, lbl_dir = (train_images_dir, train_labels_dir) if is_train else (val_images_dir, val_labels_dir)
            
            out_name = f"{uuid.uuid4().hex}.jpg"
            cv2.imwrite(os.path.join(img_dir, out_name), bg_copy)
            with open(os.path.join(lbl_dir, out_name.replace(".jpg", ".txt")), "w") as f:
                f.write(label_str)
            count += 1

    # Tạo data.yaml
    data_yaml = {
        "train": Path(train_images_dir).absolute().as_posix(),
        "val": Path(val_images_dir).absolute().as_posix(),
        "nc": 1,
        "names": ["logo"]
    }
    yaml_path = os.path.join(temp_dir, "data.yaml")
    with open(yaml_path, "w", encoding="utf-8") as f:
        yaml.dump(data_yaml, f)

    return count, yaml_path

# --- 2. Add Temp to Dataset (Chuyển ảnh temp vào dataset chính) ---
def add_temp_to_dataset(temp_dir, dataset_dir, logo_type, target_size=640):
    target_folder = ""
    if logo_type == "competitor":
        # Logic tìm folder competitor_X tiếp theo
        existing = [d for d in os.listdir(dataset_dir) if d.startswith("competitor_")]
        max_x = 0
        for d in existing:
            try: max_x = max(max_x, int(d.replace("competitor_", "")))
            except: continue
        target_folder = os.path.join(dataset_dir, f"competitor_{max_x + 1}")
    elif logo_type == "mybrand":
        target_folder = os.path.join(dataset_dir, "mybrand")
    
    os.makedirs(target_folder, exist_ok=True)

    # Duyệt qua ảnh temp để crop và lưu
    for split in ["train", "valid"]:
        img_dir = os.path.join(temp_dir, split, "images")
        lbl_dir = os.path.join(temp_dir, split, "labels")
        if not os.path.exists(img_dir): continue

        for lbl_file in os.listdir(lbl_dir):
            img_path = os.path.join(img_dir, lbl_file.replace(".txt", ".jpg"))
            lbl_path = os.path.join(lbl_dir, lbl_file)
            if not os.path.exists(img_path): continue

            img = cv2.imread(img_path)
            if img is None: continue
            h, w = img.shape[:2]

            with open(lbl_path) as f:
                lines = f.readlines()
            
            for i, line in enumerate(lines):
                # Parse YOLO box để crop
                _, xc, yc, wb, hb = map(float, line.split())
                x1 = int((xc - wb/2) * w)
                y1 = int((yc - hb/2) * h)
                x2 = int((xc + wb/2) * w)
                y2 = int((yc + hb/2) * h)
                
                # Crop & Resize
                roi = img[max(0,y1):min(h,y2), max(0,x1):min(w,x2)]
                if roi.size == 0: continue
                
                # Resize về vuông 640x640 có padding
                h_roi, w_roi = roi.shape[:2]
                scale = target_size / max(h_roi, w_roi)
                nw, nh = int(w_roi * scale), int(h_roi * scale)
                resized = cv2.resize(roi, (nw, nh))
                
                canvas = np.zeros((target_size, target_size, 3), dtype=np.uint8)
                y_off, x_off = (target_size - nh)//2, (target_size - nw)//2
                canvas[y_off:y_off+nh, x_off:x_off+nw] = resized
                
                out_name = f"{os.path.splitext(lbl_file)[0]}_{i}.jpg"
                cv2.imwrite(os.path.join(target_folder, out_name), canvas)
    
    return target_folder

# --- 3. Rebuild Feature Bank (Tạo lại vector đặc trưng) ---
class LogoDataset(Dataset):
    def __init__(self, root_dir, transform=None):
        self.samples = []
        self.transform = transform
        self.classes = [d for d in os.listdir(root_dir) if os.path.isdir(os.path.join(root_dir, d))]
        for cls in self.classes:
            cls_dir = os.path.join(root_dir, cls)
            for f in os.listdir(cls_dir):
                if f.lower().endswith(('.jpg', '.png')):
                    self.samples.append((os.path.join(cls_dir, f), cls))
    def __len__(self): return len(self.samples)
    def __getitem__(self, idx):
        path, label = self.samples[idx]
        img = Image.open(path).convert("RGB")
        if self.transform: img = self.transform(img)
        return img, label, path

def rebuild_feature_bank(dataset_dir, model_path, output_dir):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"🔄 [FeatureBank] Rebuilding on {device}...")
    
    transform = transforms.Compose([
        transforms.Resize((640, 640)), transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
    ])
    
    dataset = LogoDataset(dataset_dir, transform)
    if len(dataset) == 0: return False
    
    dataloader = DataLoader(dataset, batch_size=32, shuffle=False)
    
    model = LogoSupConNet(embed_dim=128).to(device)
    model.load_state_dict(torch.load(model_path, map_location=device))
    model.eval()
    
    features, labels, paths = [], [], []
    with torch.no_grad():
        for imgs, lbls, pths in dataloader:
            imgs = imgs.to(device)
            emb = model(imgs).cpu()
            features.append(emb)
            labels.extend(lbls)
            paths.extend(pths)
            
    feature_bank = {
        "features": torch.cat(features, dim=0).numpy(),
        "labels": labels,
        "paths": paths
    }
    
    # Save version mới
    pattern = re.compile(r"logo_feature_bank_ver(\d+)\.pkl$")
    existing = [int(pattern.match(f).group(1)) for f in os.listdir(output_dir) if pattern.match(f)]
    next_ver = max(existing) + 1 if existing else 1
    
    out_path = os.path.join(output_dir, f"logo_feature_bank_ver{next_ver}.pkl")
    with open(out_path, "wb") as f:
        pickle.dump(feature_bank, f)
        
    print(f"✅ [FeatureBank] Saved to {out_path}")
    return True