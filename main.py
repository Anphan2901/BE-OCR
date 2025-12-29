import os
from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from flasgger import Swagger
from flask_migrate import Migrate

from src.core.config import Config
from src.database.session import db, init_db

# Import Route theo cấu trúc chuẩn (folder/routes.py)
vehicle_bp = None
planonet_bp = None
branding_bp = None
extraction_bp = None
ocr_bp = None

try:
    from src.api.routes.vehicle.routes import vehicle_bp
except ImportError as e:
    print(f"⚠️ Vehicle Routes Import Error: {e}")

try:
    from src.api.routes.planonet.routes import planonet_bp
except ImportError as e:
    print(f"⚠️ Planonet Routes Import Error: {e}")

try:
    from src.api.routes.branding.routes import branding_bp
except ImportError as e:
    print(f"⚠️ Branding Routes Import Error: {e}")

try:
    from src.api.routes.extraction.routes import extraction_bp
except ImportError as e:
    print(f"⚠️ Extraction Routes Import Error: {e}")

try:
    from src.api.routes.ocr.routes import ocr_bp
except ImportError as e:
    print(f"⚠️ OCR Routes Import Error: {e}")

def create_app():
    """
    Application Factory Pattern
    """
    app = Flask(__name__)
    
    # 1. Load Config
    app.config.from_object(Config)
    
    # 2. Setup Infrastructure
    CORS(app, resources={r"/*": {"origins": Config.FRONTEND_URL}})
    
    # 3. Init Database
    init_db(app)
    migrate = Migrate(app, db) # Setup migration

    # 4. Setup Swagger (Documentation)
    Swagger(app, template={
        "swagger": "2.0",
        "info": {"title": "Traffic Counter & AI API (Refactored)", "version": "2.0"},
        "basePath": "/"
    })

    # 5. Health Check Route
    @app.route('/health', methods=['GET'])
    def health_check():
        return jsonify({
            "status": "active",
            "message": "Server is running (Refactored Structure)",
            "db_connection": app.config['SQLALCHEMY_DATABASE_URI'].split('@')[-1]
        })

    # 6. Pre-load AI Engines (Optional)
    with app.app_context():
        try:
            print("--- Checking AI Engines ---")
            from src.engines.vehicle.engine import vehicle_engine
            # vehicle_engine.initialize() 
            
            from src.engines.planonet.engine import planonet_engine
            # planonet_engine.initialize()
            
            from src.engines.branding.engine import branding_engine
            # branding_engine.initialize()
            
            from src.engines.ocr.engine import ocr_engine
            # ocr_engine.initialize()
            print("--- AI Engines Registered ---")
        except Exception as e:
            print(f"⚠️ Warning: Error registering AI Engines: {e}")

    # 7. Register Blueprints (Routes)
    if vehicle_bp:
        try:
            app.register_blueprint(vehicle_bp)
            print("✅ Vehicle Routes Registered")
        except Exception as e:
            print(f"❌ Error registering Vehicle Routes: {e}")

    if planonet_bp:
        try:
            app.register_blueprint(planonet_bp)
            print("✅ Planonet Routes Registered")
        except Exception as e:
            print(f"❌ Error registering Planonet Routes: {e}")

    if branding_bp:
        try:
            app.register_blueprint(branding_bp)
            print("✅ Branding Routes Registered")
        except Exception as e:
            print(f"❌ Error registering Branding Routes: {e}")

    if extraction_bp:
        try:
            app.register_blueprint(extraction_bp)
            print("✅ Extraction Routes Registered")
        except Exception as e:
            print(f"❌ Error registering Extraction Routes: {e}")

    if ocr_bp:
        try:
            app.register_blueprint(ocr_bp)
            print("✅ OCR Routes Registered")
        except Exception as e:
            print(f"❌ Error registering OCR Routes: {e}")

    # 8. Serve Static Files (Bucket)
    @app.route('/planonet_bucket/<path:filename>')
    def serve_planonet_bucket(filename):
        return send_from_directory(Config.PLANONET_BUCKET, filename)
    
    @app.route('/video_bucket/<path:filename>')
    def serve_video_bucket(filename):
        return send_from_directory(Config.VIDEO_BUCKET, filename)
    
    @app.route('/branding_bucket/<path:filename>')
    def serve_branding_bucket(filename):
        return send_from_directory(Config.BRANDING_BUCKET, filename)

    @app.route('/ocr_bucket/<path:filename>')
    def serve_ocr_bucket(filename):
        return send_from_directory(Config.OCR_BUCKET, filename)

    @app.route('/extraction_bucket/<path:filename>')
    def serve_extraction_bucket(filename):
        return send_from_directory(Config.EXTRACTION_BUCKET, filename)

    return app

app = create_app()

if __name__ == '__main__':
    # Tạo các folder bucket nếu chưa tồn tại
    for path in [Config.PLANONET_BUCKET, Config.BRANDING_BUCKET, Config.EXTRACTION_BUCKET, Config.VIDEO_BUCKET]:
        os.makedirs(path, exist_ok=True)

    print(f"🚀 Server starting on port {Config.PORT}...")
    app.run(host='0.0.0.0', port=Config.PORT, threaded=True, debug=True)