import os
from dotenv import load_dotenv

# Load biến môi trường từ file .env nếu có
load_dotenv()

class Config:
    # Lấy đường dẫn gốc của project (thư mục BE)
    # src/core/config.py -> src/core -> src -> BE
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))

    # Database Configuration
    DB_DRIVER = os.getenv('DB_DRIVER', 'mysql+pymysql')
    DB_USER = os.getenv('DB_USER', 'root')
    DB_PASS = os.getenv('DB_PASS', '')
    DB_HOST = os.getenv('DB_HOST', '127.0.0.1')
    DB_PORT = os.getenv('DB_PORT', '3306')
    DB_NAME = os.getenv('DB_NAME', 'flask_db')

    SQLALCHEMY_DATABASE_URI = (
        f"{DB_DRIVER}://{DB_USER}:{DB_PASS}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Application Configuration
    FRONTEND_URL = os.getenv('FRONTEND_URL', 'http://localhost:52001')
    PORT = int(os.getenv('PORT', 52002))
    
    # AI Assets & Buckets Paths (Absolute paths)
    ASSETS_PATH = os.getenv('ASSETS_PATH', os.path.join(BASE_DIR, 'assets'))
    
    # Bucket paths (sẽ dùng để serve static files)
    PLANONET_BUCKET = os.path.join(BASE_DIR, 'planonet_bucket')
    BRANDING_BUCKET = os.path.join(BASE_DIR, 'branding_bucket')
    EXTRACTION_BUCKET = os.path.join(BASE_DIR, 'extraction_bucket')
    VIDEO_BUCKET = os.path.join(BASE_DIR, 'video_bucket')
    OCR_BUCKET = os.path.join(BASE_DIR, 'ocr_bucket')

    # Vehicle Logic Configs
    YOLO_WEIGHTS = os.getenv('YOLO_WEIGHTS', 'yolov8n.pt')
    VEHICLE_CLASS_IDS = [1, 2, 3, 5, 7]
    DEFAULT_CONF = float(os.getenv('DEFAULT_CONF', 0.4))

    @staticmethod
    def init_app(app):
        pass