from src.database.session import db

class BrandingConfig(db.Model):
    __tablename__ = "branding_config"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    isBrand = db.Column(db.Boolean, default=False, nullable=False)