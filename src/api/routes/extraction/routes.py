import os
import time
from flask import Blueprint, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
from flasgger import swag_from
from src.core.config import Config
from src.services.extraction.service import extraction_service

extraction_bp = Blueprint('extraction', __name__, url_prefix='/api/extraction')

@extraction_bp.route('/process-pdf', methods=['POST'])
@swag_from({
    'tags': ['Extraction'],
    'summary': 'Trích xuất dữ liệu hóa đơn (OCR, Table, Metadata)',
    'consumes': ['multipart/form-data'],
    'parameters': [
        {'name': 'file', 'in': 'formData', 'type': 'file', 'required': True, 'description': 'File PDF hóa đơn'}
    ],
    'responses': {
        '200': {
            'description': 'JSON kết quả trích xuất',
            'schema': {
                'properties': {
                    'status': {'type': 'string'},
                    'data': {'type': 'object'}
                }
            }
        }
    }
})
def process_pdf():
    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    
    file = request.files['file']
    if not file.filename.lower().endswith('.pdf'):
        return jsonify({"error": "File must be PDF"}), 400

    try:
        filename = secure_filename(file.filename)
        temp_path = os.path.join(Config.EXTRACTION_BUCKET, f"{int(time.time())}_{filename}")
        file.save(temp_path)

        result = extraction_service.process_pdf(temp_path)
        
        # Cleanup
        try: os.remove(temp_path)
        except: pass

        return jsonify({"status": "success", "data": result}), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@extraction_bp.route('/visualize/<path:filename>')
def serve_visualize(filename):
    return send_from_directory(Config.EXTRACTION_BUCKET, filename)