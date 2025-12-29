import os
import cv2
import json
import logging
import imageio
import numpy as np
import subprocess
import shutil
from collections import deque
from src.core.config import Config
from src.database.session import db
from src.database.models.vehicle.traffic_ai_record import ProcessHistory
from src.database.models.vehicle.traffic_config import TrafficConfig
from src.services.vehicle.utils import get_video_duration
from src.engines.vehicle.engine import vehicle_engine

logger = logging.getLogger(__name__)

# --- PHẦN 1: LOGIC DETECTOR (Mang từ detector.py sang) ---
COCO80 = {1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}

def detect_frame(frame, conf=0.4, iou=0.5, classes=None, device=None, half=False, imgsz=640):
    """
    Hàm detect dùng đúng model từ Engine nhưng giữ nguyên input/output format cũ
    """
    if classes is None:
        classes = Config.VEHICLE_CLASS_IDS

    # Lấy model Singleton đã load sẵn
    model = vehicle_engine.get_model()
    
    # Predict (Logic cũ của bạn dùng ultralytics predict)
    # Lưu ý: vehicle_engine.device đã được fix ở bước trước
    results = model.predict(
        source=frame,
        conf=conf,
        iou=iou,
        classes=list(classes),
        agnostic_nms=True,
        device=model.device, 
        imgsz=imgsz,
        verbose=False
    )

    dets = []
    # Parse kết quả y hệt logic cũ
    for r in results:
        if hasattr(r, "boxes") and r.boxes is not None:
            boxes = r.boxes.xyxy.cpu().numpy()
            clses = r.boxes.cls.cpu().numpy()
            confs = r.boxes.conf.cpu().numpy()
            
            for b, c, s in zip(boxes, clses, confs):
                x1, y1, x2, y2 = int(b[0]), int(b[1]), int(b[2]), int(b[3])
                cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
                dets.append({
                    "cls": int(c),
                    "bbox": (x1, y1, x2, y2),
                    "centroid": (cx, cy),
                    "conf": float(s)
                })
    return dets

# --- PHẦN 2: LOGIC COUNTER (Mang từ counter.py sang) ---
VEHICLE_SET = {1, 2, 3, 5, 7}

def iou_xyxy(a, b):
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    inter_x1 = max(ax1, bx1); inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2); inter_y2 = min(ay2, by2)
    iw = max(0, inter_x2 - inter_x1); ih = max(0, inter_y2 - inter_y1)
    inter = iw * ih
    if inter == 0: return 0.0
    area_a = max(0, (ax2-ax1)) * max(0, (ay2-ay1))
    area_b = max(0, (bx2-bx1)) * max(0, (by2-by1))
    union = area_a + area_b - inter
    if union <= 0: return 0.0
    return max(0.0, min(1.0, inter / union))

class MiniTracker:
    def __init__(self, max_dist=60, max_age=30, iou_weight=0.6, cls_bonus=10.0):
        self.next_id = 1
        self.tracks = {}
        self.max_dist2 = max_dist ** 2
        self.max_age = max_age
        self.iou_weight = iou_weight
        self.cls_bonus = cls_bonus

    def _d2(self, p, q):
        return (p[0]-q[0])**2 + (p[1]-q[1])**2

    def _cost(self, track, det):
        c = det["centroid"]; bbox = det["bbox"]; cls = det["cls"]
        last_c = track.get("centroid", c)
        pred_c = last_c 
        last_b = track.get("bbox", bbox)
        last_cls = track.get("cls", cls)

        d2 = self._d2(c, pred_c)
        dist_norm = min(1.0, d2 / max(1.0, self.max_dist2))
        iou = iou_xyxy(last_b, bbox)
        cost = (1.0 - iou) * self.iou_weight + dist_norm
        if cls == last_cls: cost -= (self.cls_bonus / 100.0)
        return cost

    def match(self, dets, frame_idx):
        for tid in list(self.tracks.keys()):
            if frame_idx - self.tracks[tid]["last_seen"] > self.max_age:
                del self.tracks[tid]

        assigned = {}
        used_det = set()

        for tid, t in self.tracks.items():
            best_k = None
            best_cost = 1e9
            for k, det in enumerate(dets):
                if k in used_det: continue
                cost = self._cost(t, det)
                if cost < 1.0: 
                    if cost < best_cost:
                        best_cost = cost
                        best_k = k
            
            if best_k is not None:
                d = dets[best_k]
                used_det.add(best_k)
                t["centroid"] = d["centroid"]
                t["bbox"] = d["bbox"]
                t["last_seen"] = frame_idx
                assigned[tid] = d

        for k, d in enumerate(dets):
            if k not in used_det:
                tid = self.next_id
                self.next_id += 1
                self.tracks[tid] = {
                    "centroid": d["centroid"],
                    "bbox": d["bbox"],
                    "cls": d["cls"],
                    "conf": d["conf"],
                    "last_seen": frame_idx,
                    "counted": False,
                    "pos": None, "side_in": None, "pos_before_M": None, 
                    "freeze_until": -1, "cooldown_until": -1, "prev_cx": None
                }
                assigned[tid] = d
        return assigned

class VehicleService:
    def ensure_streamable(self, path: str) -> bool:
        if not os.path.exists(path) or os.path.getsize(path) < 256: return False
        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin: return False

        tmp_path = f"{path}.faststart.tmp.mp4"
        try:
            cmd = [
                ffmpeg_bin, "-y", "-i", path, "-c:v", "libx264", "-preset", "fast", 
                "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", tmp_path
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            os.replace(tmp_path, path)
            return True
        except Exception:
            if os.path.exists(tmp_path): os.remove(tmp_path)
            return False

    def process_video_logic(self, in_path, out_path=None, conf=0.4, iou=0.5, frame_stride=1):
        reader = imageio.get_reader(in_path, 'ffmpeg')
        meta = reader.get_meta_data()
        w, h = int(meta['size'][0]), int(meta['size'][1])
        fps = meta.get('fps', 30.0)
        
        center_x = w // 2
        gate_offset = max(32, w // 20)
        line_in = center_x - gate_offset
        line_out = center_x + gate_offset
        
        writer = None
        if out_path:
            writer = cv2.VideoWriter(out_path, cv2.VideoWriter_fourcc(*'mp4v'), fps, (w, h))

        tracker = MiniTracker(max_dist=max(70, w // 18), max_age=int(max(15, fps // 2)))
        total_cross = 0
        per_minute = {}
        
        def zone_pos(x1, x2):
            if x2 < line_in: return "L"
            if x1 > line_out: return "R"
            return "M"

        max_fps = max(fps, 1.0)

        for i, frame_rgb in enumerate(reader):
            if i % frame_stride != 0: continue
            
            frame = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
            
            # Detect
            dets = detect_frame(frame, conf=conf, iou=iou, classes=list(VEHICLE_SET))
            
            # Track
            assign = tracker.match(dets, i)
            
            for tid, det in assign.items():
                t = tracker.tracks[tid]
                if det is None: continue
                
                x1, y1, x2, y2 = det["bbox"]
                
                # Logic đếm xe
                cur_pos = zone_pos(x1, x2)
                prev_pos = t["pos"]
                t["pos"] = cur_pos
                
                if not t["counted"]:
                    if (prev_pos == "L" and cur_pos == "R") or (prev_pos == "R" and cur_pos == "L") or \
                       (prev_pos=="M" and cur_pos in ["L", "R"] and t.get("pos_before_M") != cur_pos):
                        total_cross += 1
                        t["counted"] = True
                        m = int((i / max_fps) // 60)
                        per_minute[m] = per_minute.get(m, 0) + 1

                # Vẽ hình nếu cần render
                if writer:
                    label = COCO80.get(det["cls"], str(det["cls"]))
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                    cv2.putText(frame, f"ID:{tid} {label}", (x1, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

            # Vẽ Line & Info
            if writer:
                cv2.line(frame, (line_in, 0), (line_in, h), (255, 0, 0), 2)
                cv2.line(frame, (line_out, 0), (line_out, h), (0, 0, 255), 2)
                cv2.line(frame, (center_x, 0), (center_x, h), (0, 255, 0), 1)
                cv2.putText(frame, f"Count: {total_cross}", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)
                writer.write(frame)

        reader.close()
        if writer: writer.release()
        
        duration = (i + 1) / max_fps
        return {
            "total_cross": total_cross,
            "duration_sec": duration,
            "counts_per_minute": [{"minute": k, "count": v} for k, v in per_minute.items()],
            "fps": fps
        }

vehicle_service = VehicleService()