from datetime import datetime
from src.database.session import db

class AppConfig(db.Model):
    __tablename__ = 'app_config'

    id                = db.Column(db.Integer, primary_key=True, default=1)
    threshold_shelf   = db.Column(db.Float,   nullable=False, default=0.7)
    threshold_sample  = db.Column(db.Float,   nullable=False, default=0.5)
    threshold_catalog = db.Column(db.Float,   nullable=False, default=0.5)
    sample_capacity   = db.Column(db.Integer, nullable=False, default=13)
    catalog_capacity  = db.Column(db.Integer, nullable=False, default=3)
    top_rows          = db.Column(db.Integer, nullable=False, default=4)
    depth_delta       = db.Column(db.Integer, nullable=False, default=20)
    min_block_percent = db.Column(db.Float,   nullable=False, default=0.02)
    max_workers       = db.Column(db.Integer, nullable=False, default=4)
    updated_at        = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow,
        onupdate=datetime.utcnow
    )