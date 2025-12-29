from flask import Blueprint, request, jsonify
from flasgger import swag_from
from src.services.ocr.service import ocr_service

ocr_bp = Blueprint('ocr', __name__, url_prefix='/ocr')

@ocr_bp.route('/detect', methods=['POST'])
@swag_from({
    'tags': ['OCR'],
    'summary': 'Nhận diện text từ ảnh',
    'description': 'Upload ảnh để trích xuất text bằng OCR và kiểm tra chính tả',
    'consumes': ['multipart/form-data'],
    'parameters': [
        {
            'name': 'file',
            'in': 'formData',
            'type': 'file',
            'required': True,
            'description': 'File ảnh (JPG, PNG)'
        }
    ],
    'responses': {
        '200': {
            'description': 'Text được nhận diện thành công',
            'schema': {
                'type': 'object',
                'properties': {
                    'success': {'type': 'boolean'},
                    'original_text': {'type': 'string', 'description': 'Text gốc từ OCR'},
                    'corrected_text': {'type': 'string', 'description': 'Text đã sửa chính tả'},
                    'errors': {
                        'type': 'array',
                        'items': {
                            'type': 'object',
                            'properties': {
                                'word': {'type': 'string'},
                                'corrected': {'type': 'string'},
                                'position': {'type': 'integer'}
                            }
                        }
                    },
                    'error_count': {'type': 'integer', 'description': 'Số lỗi tìm thấy'},
                    'image_url': {'type': 'string', 'description': 'URL ảnh đã xử lý'}
                }
            }
        },
        '400': {'description': 'Thiếu file hoặc file không hợp lệ'},
        '500': {'description': 'Lỗi xử lý'}
    }
})
def detect():
    if 'file' not in request.files:
        return jsonify({"success": False, "message": "Thiếu file"}), 400
    
    file = request.files['file']
    if not file.filename:
        return jsonify({"success": False, "message": "File không hợp lệ"}), 400
    
    allowed_extensions = {'png', 'jpg', 'jpeg'}
    file_ext = file.filename.rsplit('.', 1)[-1].lower()
    if file_ext not in allowed_extensions:
        return jsonify({
            "success": False,
            "message": f"Định dạng file không được hỗ trợ. Chỉ chấp nhận: {', '.join(allowed_extensions)}"
        }), 400
    
    try:
        result = ocr_service.detect_text(file)
        
        if "error" in result:
            return jsonify({"success": False, "message": result["error"]}), 500
        
        return jsonify(result), 200
        
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500
