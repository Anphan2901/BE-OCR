from datetime import datetime
from src.database.session import db

class Log(db.Model):
    __tablename__ = 'logs'

    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    event_type = db.Column(db.String(64), nullable=False)
    message    = db.Column(db.Text,       nullable=False)
    created_at = db.Column(db.DateTime,   default=datetime.utcnow)

    user = db.relationship('User', back_populates='logs')