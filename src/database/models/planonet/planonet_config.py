from src.database.session import db
from sqlalchemy import JSON

class PlanonetConfig(db.Model):
    __tablename__ = "shelf_config"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    shelf_name = db.Column(db.String(255), nullable=False)
    num_cols = db.Column(db.Integer)
    num_samples_each_col = db.Column(JSON, nullable=False)