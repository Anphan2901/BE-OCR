from datetime import datetime
from src.database.session import db

class TrafficConfig(db.Model):
    __tablename__ = "traffic_config"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    time_minutes = db.Column(db.Integer, nullable=False)          # time (phút)
    traffic_count_min = db.Column(db.Integer, nullable=False)     # min
    traffic_count_max = db.Column(db.Integer, nullable=False)     # max
    type = db.Column(db.String(50), nullable=False)               # nhãn kết luận
    created_at = db.Column(db.DateTime, default=datetime.utcnow)