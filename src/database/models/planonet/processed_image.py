from datetime import datetime
from src.database.session import db

class ProcessedImage(db.Model):
    __tablename__ = 'processed_image'

    id                = db.Column(db.Integer, primary_key=True)
    user_id           = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    filename          = db.Column(db.String(256), nullable=False)
    annotated_b64     = db.Column(db.Text,       nullable=False)
    depth_b64         = db.Column(db.Text,       nullable=False)
    outline_b64       = db.Column(db.Text,       nullable=False)
    response_code     = db.Column(db.Integer,    nullable=False)
    response_detail   = db.Column(db.String(512),nullable=False)
    data_json         = db.Column(db.JSON,       nullable=False)
    blocked_shelves   = db.Column(db.JSON,       nullable=False)
    processed_at      = db.Column(db.DateTime,   default=datetime.utcnow)

    # Quan hệ ngược lại User
    user = db.relationship('User', back_populates='images')