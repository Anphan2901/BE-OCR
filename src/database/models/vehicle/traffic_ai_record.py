from datetime import datetime
import json
from src.database.session import db

class ProcessHistory(db.Model):
    __tablename__ = "traffic_ai_record"

    id = db.Column(db.Integer, primary_key=True)

    # map tới column DB 'id_config'
    config_id = db.Column("id_config", db.Integer, db.ForeignKey("traffic_ai_config.id"), nullable=True)

    # map tới column DB 'file'
    filename = db.Column("file", db.String(255), nullable=True)

    # user giữ nguyên
    user = db.Column(db.String(255), nullable=True)

    duration_sec = db.Column(db.Float, nullable=True)
    fps = db.Column(db.Float, nullable=True)
    total_count = db.Column(db.Integer, nullable=True)
    counts_per_minute = db.Column(db.Text, nullable=True)  # JSON string
    result_type = db.Column(db.String(50), nullable=True)

    # map tới column DB 'date_time'
    created_at = db.Column("date_time", db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self) -> str:
        return f"<ProcessHistory id={self.id} file={self.filename} config_id={self.config_id}>"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user": self.user,
            "file": self.filename,
            "id_config": self.config_id,
            "date_time": self.created_at.isoformat() if self.created_at else None,
            "duration_sec": float(self.duration_sec) if self.duration_sec is not None else None,
            "fps": float(self.fps) if self.fps is not None else None,
            "total_count": int(self.total_count) if self.total_count is not None else None,
            "counts_per_minute": self._parse_counts(self.counts_per_minute),
            "result_type": self.result_type,
        }

    @staticmethod
    def _parse_counts(s):
        if not s:
            return None
        try:
            return json.loads(s)
        except Exception:
            return s