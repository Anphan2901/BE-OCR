from datetime import datetime
from src.database.session import db

class BrandingAddRecord(db.Model):
    __tablename__ = "branding_add_record"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    logo_name = db.Column(db.String(255), nullable=False)  # tên file logo thêm
    label_type = db.Column(db.String(50), nullable=False)  # "mybrand" hoặc "competitor"
    created_at = db.Column(db.DateTime, default=datetime.utcnow)