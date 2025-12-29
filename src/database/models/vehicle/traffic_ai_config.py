from datetime import datetime
from src.database.session import db

class ModelConstraints(db.Model):
    __tablename__ = "traffic_ai_config"

    id = db.Column(db.Integer, primary_key=True)
    name_config = db.Column(db.String(128), nullable=False, unique=True, index=True)
    iou = db.Column(db.Float, nullable=False, default=0.5)
    conf = db.Column(db.Float, nullable=False, default=0.4)
    tripe = db.Column(db.Float, nullable=True, default=0.0)

    # 2 field cho phép user custom size & duration
    max_video_size_mb = db.Column(db.Float, nullable=True)   # NULL => không ràng buộc kích thước
    max_duration_sec = db.Column(db.Integer, nullable=True)  # NULL => không ràng buộc thời lượng

    is_active = db.Column(db.Boolean, nullable=False, default=False)
    is_custom = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "name_config": self.name_config,
            "iou": float(self.iou) if self.iou is not None else None,
            "conf": float(self.conf) if self.conf is not None else None,
            "tripe": float(self.tripe) if self.tripe is not None else None,
            "max_video_size_mb": float(self.max_video_size_mb) if self.max_video_size_mb is not None else None,
            "max_duration_sec": int(self.max_duration_sec) if self.max_duration_sec is not None else None,
            "is_active": bool(self.is_active),
            "is_custom": bool(self.is_custom),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }