from flask import Blueprint, request, jsonify, g
from src.services.planonet.service import planonet_service
from src.database.models.planonet.planonet_config import PlanonetConfig
from src.database.models.planonet.planonet_ai_config import PlanoNetAIConfig
from src.database.models.planonet.planonet_ai_record import PlanoNetAIRecord
from flasgger import swag_from

planonet_bp = Blueprint('planonet', __name__, url_prefix='/planonet')

@planonet_bp.route('/process', methods=['POST'])
@swag_from({
    'tags': ['Planonet (Shelf Check)'],
    'summary': 'Kiểm tra trưng bày kệ hàng',
    'consumes': ['multipart/form-data'],
    'parameters': [
        {'name': 'file', 'in': 'formData', 'type': 'file', 'required': True, 'description': 'Ảnh chụp kệ hàng'},
        {'name': 'shelf_threshold', 'in': 'formData', 'type': 'number', 'default': 0.7, 'description': 'Ngưỡng bao phủ'},
        {'name': 'num_cols', 'in': 'formData', 'type': 'integer', 'description': 'Số cột kỳ vọng'},
        {'name': 'iou_threshold', 'in': 'formData', 'type': 'number', 'default': 0.7},
        {'name': 'conf_threshold', 'in': 'formData', 'type': 'number', 'default': 0.25}
    ],
    'responses': {
        '200': {'description': 'Kết quả kiểm tra'},
        '400': {'description': 'Lỗi input'}
    }
})
def process():
    if 'file' not in request.files:
        return jsonify({"message": "Chưa có ảnh được cung cấp"}), 400
        
    file = request.files['file']
    if not file.filename:
        return jsonify({"message": "Chưa chọn file"}), 400

    try:
        shelf_threshold = float(request.form.get('shelf_threshold', 0.7))
        num_cols = request.form.get('num_cols')
        num_cols = int(num_cols) if num_cols else None
        
        iou_threshold = float(request.form.get('iou_threshold', 0.7))
        conf_threshold = float(request.form.get('conf_threshold', 0.25))
    except (ValueError, TypeError):
        return jsonify({"message": "Tham số không hợp lệ"}), 400

    # Lấy user_id từ g (nếu có middleware auth)
    user_id = getattr(g, 'current_user_id', None)

    try:
        result = planonet_service.process_image(
            file, shelf_threshold, num_cols, iou_threshold, conf_threshold, user_id
        )
        
        status_code = 200 if result['success'] else 200 # Giữ 200 như code cũ dù logic fail
        
        # Format response giống code cũ
        response = result.get('data', {})
        response['message'] = result['message']
        
        return jsonify(response), status_code

    except Exception as e:
        print(f"Error processing Planonet: {e}")
        return jsonify({"message": f"Lỗi hệ thống: {str(e)}"}), 500

@planonet_bp.route('/config', methods=['GET'])
def get_configs():
    configs = PlanonetConfig.query.all()
    return jsonify([{
        "id": c.id,
        "shelf_name": c.shelf_name,
        "num_cols": c.num_cols,
        "num_samples_each_col": c.num_samples_each_col
    } for c in configs])

@planonet_bp.route('/ai_record', methods=['GET'])
def get_records():
    records = PlanoNetAIRecord.query.all()
    return jsonify([{
        "id": r.id,
        "file": r.file_name,
        "created_at": r.created_at,
        "config_id": r.config_id
    } for r in records])

@planonet_bp.route('/ai_config', methods=['GET'])
def get_ai_configs():
    configs = PlanoNetAIConfig.query.all()
    return jsonify([{
        "id": c.id,
        "iou": c.iou,
        "confidence": c.confidence,
        "is_activate": c.is_activate,
        "created_at": c.created_at.isoformat() if c.created_at else None
    } for c in configs])