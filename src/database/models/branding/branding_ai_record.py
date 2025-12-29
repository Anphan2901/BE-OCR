from datetime import datetime
from src.database.session import db

class BrandingAIRecord(db.Model):
    __tablename__ = "branding_ai_records"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    
    # Nếu có User
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    
    file_name = db.Column(db.String(255), nullable=False)            
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Khóa ngoại liên kết tới config
    config_id = db.Column(db.Integer, db.ForeignKey("branding_ai_config.id"), nullable=False)

    # Quan hệ ngược: nhiều Record thuộc 1 Config
    config = db.relationship("BrandingAIConfig", back_populates="records")