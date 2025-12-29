from flask import Blueprint, request, jsonify
from src.services.branding.service import branding_service
from flasgger import swag_from

branding_bp = Blueprint('branding', __name__, url_prefix='/branding')

@branding_bp.route('/detect', methods=['POST'])
@swag_from({
    'tags': ['Branding Detection'],
    'summary': 'Nhận diện Logo thương hiệu',
    'consumes': ['multipart/form-data'],
    'parameters': [
        {'name': 'file', 'in': 'formData', 'type': 'file', 'required': True},
        {'name': 'iou_threshold', 'in': 'formData', 'type': 'number', 'default': 0.7},
        {'name': 'conf_threshold', 'in': 'formData', 'type': 'number', 'default': 0.25}
    ],
    'responses': { 200: {'description': 'Danh sách logo detected'} }
})
def detect():
    if 'file' not in request.files: return jsonify({"message": "Thiếu file"}), 400
    file = request.files['file']
    
    try:
        iou = float(request.form.get('iou_threshold', 0.7))
        conf = float(request.form.get('conf_threshold', 0.25))
    except:
        return jsonify({"message": "Tham số sai"}), 400

    result = branding_service.detect_logo(file, iou, conf)
    if "error" in result: return jsonify(result), 500
    return jsonify(result), 200

@branding_bp.route('/add', methods=['POST'])
@swag_from({
    'tags': ['Branding Detection'],
    'summary': 'Thêm logo mới vào dataset (Train nền)',
    'consumes': ['multipart/form-data'],
    'parameters': [
        {'name': 'file', 'in': 'formData', 'type': 'file', 'required': True},
        {'name': 'logo_type', 'in': 'formData', 'type': 'string', 'enum': ['mybrand', 'competitor'], 'required': True}
    ],
    'responses': { 200: {'description': 'Trạng thái train'} }
})
def add_logo():
    if 'file' not in request.files: return jsonify({"message": "Thiếu file"}), 400
    logo_type = request.form.get('logo_type')
    if logo_type not in ['mybrand', 'competitor']:
        return jsonify({"message": "logo_type không hợp lệ"}), 400
    
    try:
        result = branding_service.add_logo(request.files['file'], logo_type)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({"message": str(e)}), 500