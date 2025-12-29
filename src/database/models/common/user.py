from src.database.session import db

class User(db.Model):
    __tablename__ = 'users'

    id    = db.Column(db.Integer,  primary_key=True)
    name  = db.Column(db.String(64), unique=True, nullable=False)
    token = db.Column(db.String(128), unique=True, nullable=False)

    # Quan hệ (Relationship) - Dùng string reference để tránh circular import
    images = db.relationship('ProcessedImage', back_populates='user', lazy=True)
    logs   = db.relationship('Log',            back_populates='user', lazy=True)
    
    # Branding relationship (Thêm nếu model cũ có, hoặc thêm sau)
    # branding_records = db.relationship("BrandingAIRecord", backref="user")