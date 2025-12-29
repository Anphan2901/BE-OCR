from datetime import datetime
from src.database.session import db

class PlanoNetAIConfig(db.Model):
    __tablename__ = "planonet_ai_config"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    iou = db.Column(db.Float, nullable=True)                
    confidence = db.Column(db.Float, nullable=True)            
    max_workers = db.Column(db.Integer, nullable=True)        
    file_size_limit = db.Column(db.Integer, nullable=True)      
    is_activate = db.Column(db.Boolean, default=True)            
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Quan hệ ngược
    records = db.relationship(
        "PlanoNetAIRecord",
        back_populates="config",
        cascade="all, delete-orphan"
    )