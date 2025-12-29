import os
import time
import json
import shutil
import subprocess
from flask import Blueprint, request, jsonify, url_for, send_file
from werkzeug.utils import secure_filename
from flasgger import swag_from
from sqlalchemy.exc import IntegrityError

from src.core.config import Config
from src.database.session import db
from src.database.models.vehicle.traffic_ai_config import ModelConstraints as TrafficModelConfig
from src.database.models.vehicle.traffic_config import TrafficConfig
from src.database.models.vehicle.traffic_ai_record import ProcessHistory
from src.services.vehicle.service import vehicle_service
from src.services.vehicle.utils import get_video_duration

vehicle_bp = Blueprint('vehicle', __name__, url_prefix='/vehicle')

# --- HELPER FUNCTIONS ---
def _get_request_config():
    """Lấy config model từ param config_id hoặc mặc định"""
    cid = request.args.get("config_id")
    if cid:
        return TrafficModelConfig.query.get(cid)
    # Lấy config active, nếu không có thì lấy cái đầu tiên
    return TrafficModelConfig.query.filter_by(is_active=True).first() or TrafficModelConfig.query.first()

def _pick_config_by_rate(total_cross, duration):
    """Đánh giá kết quả dựa trên số lượng xe/phút"""
    minutes = max(1, int(duration / 60)) if duration else 1
    rate = total_cross / minutes
    for cfg in TrafficConfig.query.all():
        if cfg.traffic_count_min <= rate <= cfg.traffic_count_max:
            return cfg.type
    return "Unknown"

# ================= 7 API CHÍNH =================

# 1. API TẠO CẤU HÌNH NGHIỆP VỤ
@vehicle_bp.route("/configs", methods=["POST"])
@swag_from({
    'tags': ['1. Vehicle Business Config'],
    'summary': 'Tạo bộ quy tắc nghiệp vụ (Vd: Giờ cao điểm)',
    'description': 'Tạo các quy tắc để đánh giá kết quả đếm xe (đạt/không đạt, cao điểm/thấp điểm)',
    'parameters': [
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'title': {'type': 'string', 'example': 'Giờ cao điểm sáng'},
                    'time_minutes': {'type': 'integer', 'example': 60},
                    'traffic_count_min': {'type': 'integer', 'example': 100},
                    'traffic_count_max': {'type': 'integer', 'example': 500},
                    'type': {'type': 'string', 'example': 'High Traffic'}
                },
                'required': ['title', 'time_minutes', 'traffic_count_min', 'traffic_count_max', 'type']
            }
        }
    ],
    'responses': {
        '201': {'description': 'Tạo thành công', 'schema': {'properties': {'id': {'type': 'integer'}}}}
    }
})
def create_config():
    d = request.json
    try:
        c = TrafficConfig(
            title=d['title'], time_minutes=d['time_minutes'],
            traffic_count_min=d['traffic_count_min'], traffic_count_max=d['traffic_count_max'],
            type=d['type']
        )
        db.session.add(c)
        db.session.commit()
        return jsonify({"id": c.id}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 400

# 2. API LẤY DANH SÁCH CẤU HÌNH MODEL AI
@vehicle_bp.route("/model_configs", methods=["GET"])
@swag_from({
    'tags': ['2. Vehicle AI Model Config'],
    'summary': 'Xem danh sách các bộ tham số AI (IOU, Conf)',
    'responses': {
        '200': {
            'description': 'Danh sách config AI',
            'schema': {
                'type': 'object',
                'properties': {
                    'model_configs': {
                        'type': 'array',
                        'items': {
                            'type': 'object',
                            'properties': {
                                'id': {'type': 'integer'},
                                'name_config': {'type': 'string'},
                                'iou': {'type': 'number'},
                                'conf': {'type': 'number'},
                                'is_active': {'type': 'boolean'}
                            }
                        }
                    }
                }
            }
        }
    }
})
def list_model_configs():
    rows = TrafficModelConfig.query.all()
    return jsonify({"model_configs": [r.to_dict() for r in rows]})

# 3. API PHÂN TÍCH VÀ RENDER VIDEO (CHẬM)
@vehicle_bp.route("/analyze_video_render", methods=["POST"])
@swag_from({
    'tags': ['3. Vehicle Analysis'],
    'summary': 'Phân tích & Render Video (Có vẽ vạch đếm)',
    'description': 'Upload video, server sẽ đếm xe và trả về link video đã vẽ bounding box. Quá trình này tốn thời gian.',
    'consumes': ['multipart/form-data'],
    'parameters': [
        {
            'name': 'video',
            'in': 'formData',
            'type': 'file',
            'required': True,
            'description': 'File video (mp4, avi)'
        },
        {
            'name': 'config_id',
            'in': 'query',
            'type': 'integer',
            'required': False,
            'description': 'ID của cấu hình AI muốn sử dụng (nếu không nhập sẽ lấy config đang Active)'
        }
    ],
    'responses': {
        '200': {
            'description': 'Kết quả phân tích',
            'schema': {
                'properties': {
                    'count': {'type': 'integer'},
                    'time': {'type': 'number'},
                    'vendor': {'type': 'string'},
                    'link': {'type': 'string', 'description': 'URL xem video kết quả'}
                }
            }
        }
    }
})
def analyze_video_render():
    if 'video' not in request.files: return jsonify({"error": "No file"}), 400
    file = request.files['video']
    
    filename = secure_filename(file.filename)
    uniq_name = f"{int(time.time())}_{filename}"
    in_path = os.path.join(Config.VIDEO_BUCKET, f"in_{uniq_name}")
    out_path = os.path.join(Config.VIDEO_BUCKET, f"out_{uniq_name}")
    file.save(in_path)

    cfg = _get_request_config()
    conf = cfg.conf if cfg else 0.4
    iou = cfg.iou if cfg else 0.5
    stride = int(cfg.tripe) if (cfg and cfg.tripe) else 1

    # Gọi Service có out_path -> Render Video
    stats = vehicle_service.process_video_logic(in_path, out_path=out_path, conf=conf, iou=iou, frame_stride=stride)
    
    # Convert Web-friendly
    vehicle_service.ensure_streamable(out_path)
    
    vendor = _pick_config_by_rate(stats['total_cross'], stats['duration_sec'])
    
    rec = ProcessHistory(
        config_id=cfg.id if cfg else None, 
        filename=os.path.basename(out_path), 
        duration_sec=stats['duration_sec'], 
        total_count=stats['total_cross'],
        result_type=vendor, 
        counts_per_minute=json.dumps(stats['counts_per_minute'])
    )
    db.session.add(rec)
    db.session.commit()

    return jsonify({
        "count": stats['total_cross'],
        "time": stats['duration_sec'],
        "vendor": vendor,
        "link": url_for('vehicle.serve_video_bucket', fname=os.path.basename(out_path), _external=True)
    })

# 4. API TẠO CẤU HÌNH MODEL AI MỚI
@vehicle_bp.route("/model_configs", methods=["POST"])
@swag_from({
    'tags': ['2. Vehicle AI Model Config'],
    'summary': 'Tạo cấu hình AI mới',
    'parameters': [
        {
            'name': 'body',
            'in': 'body',
            'required': True,
            'schema': {
                'type': 'object',
                'properties': {
                    'name_config': {'type': 'string', 'example': 'Config nhạy cao'},
                    'iou': {'type': 'number', 'example': 0.6},
                    'conf': {'type': 'number', 'example': 0.3},
                    'tripe': {'type': 'integer', 'example': 1},
                    'is_active': {'type': 'boolean', 'example': False}
                },
                'required': ['name_config']
            }
        }
    ]
})
def create_model_config():
    d = request.json
    try:
        if d.get('is_active'):
            db.session.query(TrafficModelConfig).update({TrafficModelConfig.is_active: False})
            
        c = TrafficModelConfig(
            name_config=d['name_config'], iou=d.get('iou', 0.5), conf=d.get('conf', 0.4), 
            tripe=d.get('tripe', 1), is_active=d.get('is_active', False), is_custom=True
        )
        db.session.add(c)
        db.session.commit()
        return jsonify(c.to_dict()), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 400

# 5. API LẤY DANH SÁCH CẤU HÌNH NGHIỆP VỤ
@vehicle_bp.route("/configs", methods=["GET"])
@swag_from({
    'tags': ['1. Vehicle Business Config'],
    'summary': 'Xem danh sách cấu hình nghiệp vụ',
    'responses': {
        '200': {
            'description': 'Danh sách',
            'schema': {
                'properties': {
                    'configs': {
                        'type': 'array',
                        'items': {
                            'properties': {'id': {'type': 'integer'}, 'title': {'type': 'string'}}
                        }
                    }
                }
            }
        }
    }
})
def list_business_configs():
    rows = TrafficConfig.query.all()
    return jsonify({"configs": [{
        "id": r.id, "title": r.title, "time_minutes": r.time_minutes,
        "min": r.traffic_count_min, "max": r.traffic_count_max, "type": r.type
    } for r in rows]})

# 6. API CẬP NHẬT CẤU HÌNH MODEL AI
@vehicle_bp.route("/model_configs/<int:cfg_id>", methods=["PUT"])
@swag_from({
    'tags': ['2. Vehicle AI Model Config'],
    'summary': 'Cập nhật/Kích hoạt cấu hình AI',
    'parameters': [
        {'name': 'cfg_id', 'in': 'path', 'type': 'integer', 'required': True},
        {
            'name': 'body',
            'in': 'body',
            'schema': {
                'type': 'object',
                'properties': {
                    'iou': {'type': 'number'},
                    'conf': {'type': 'number'},
                    'is_active': {'type': 'boolean', 'description': 'Set true để kích hoạt config này'}
                }
            }
        }
    ]
})
def update_model_config(cfg_id):
    c = TrafficModelConfig.query.get(cfg_id)
    if not c: return jsonify({"error": "Config not found"}), 404
    
    d = request.json
    if 'iou' in d: c.iou = d['iou']
    if 'conf' in d: c.conf = d['conf']
    if 'is_active' in d:
        if d['is_active']:
            db.session.query(TrafficModelConfig).update({TrafficModelConfig.is_active: False})
        c.is_active = d['is_active']
        
    db.session.commit()
    return jsonify(c.to_dict())

# 7. API PHÂN TÍCH NHANH (KHÔNG RENDER)
@vehicle_bp.route("/analyze_video", methods=["POST"])
@swag_from({
    'tags': ['3. Vehicle Analysis'],
    'summary': 'Phân tích nhanh (JSON only - Không vẽ video)',
    'description': 'Chỉ chạy thuật toán đếm và trả về số liệu. Video gốc được trả về trong link.',
    'consumes': ['multipart/form-data'],
    'parameters': [
        {
            'name': 'video',
            'in': 'formData',
            'type': 'file',
            'required': True
        },
        {
            'name': 'config_id',  # <--- ĐÃ THÊM LẠI CONFIG_ID CHO BẠN
            'in': 'query',
            'type': 'integer',
            'required': False,
            'description': 'ID cấu hình AI'
        }
    ],
    'responses': {
        '200': {'description': 'Kết quả JSON'}
    }
})
def analyze_video():
    if 'video' not in request.files: return jsonify({"error": "No file"}), 400
    file = request.files['video']
    
    filename = secure_filename(file.filename)
    uniq_name = f"raw_{int(time.time())}_{filename}"
    in_path = os.path.join(Config.VIDEO_BUCKET, uniq_name)
    file.save(in_path)
    
    cfg = _get_request_config()
    conf = cfg.conf if cfg else 0.4
    iou = cfg.iou if cfg else 0.5
    stride = int(cfg.tripe) if (cfg and cfg.tripe) else 1
    
    # Gọi Service với out_path=None -> Không render video -> Chạy nhanh
    stats = vehicle_service.process_video_logic(in_path, out_path=None, conf=conf, iou=iou, frame_stride=stride)
    
    vendor = _pick_config_by_rate(stats['total_cross'], stats['duration_sec'])
    
    rec = ProcessHistory(
        config_id=cfg.id if cfg else None,
        filename=uniq_name, # Lưu tên video gốc
        duration_sec=stats['duration_sec'],
        total_count=stats['total_cross'],
        counts_per_minute=json.dumps(stats['counts_per_minute']),
        result_type=vendor
    )
    db.session.add(rec)
    db.session.commit()
    
    return jsonify({
        "count": stats['total_cross'],
        "time": stats['duration_sec'],
        "vendor": vendor,
        "link": url_for('vehicle.serve_video_bucket', fname=uniq_name, _external=True)
    })

# --- Helper APIs ---
@vehicle_bp.route("/video_bucket/<path:fname>", methods=["GET"])
def serve_video_bucket(fname):
    return send_file(os.path.join(Config.VIDEO_BUCKET, fname), conditional=True)

@vehicle_bp.route("/ai_records", methods=["GET"])
@swag_from({'tags': ['4. Records']})
def list_ai_records():
    rows = ProcessHistory.query.order_by(ProcessHistory.id.desc()).all()
    return jsonify({"records": [r.to_dict() for r in rows]})

@vehicle_bp.route("/ai_records/<int:rec_id>", methods=["GET"])
@swag_from({'tags': ['4. Records']})
def get_ai_record(rec_id):
    r = ProcessHistory.query.get_or_404(rec_id)
    return jsonify(r.to_dict())