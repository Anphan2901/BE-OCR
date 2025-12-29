# Import all models here so Alembic can detect them
from .common.user import User
from .common.log import Log
from .common.app_config import AppConfig

from .vehicle.traffic_config import TrafficConfig
from .vehicle.traffic_ai_config import ModelConstraints
from .vehicle.traffic_ai_record import ProcessHistory

from .planonet.processed_image import ProcessedImage
from .planonet.planonet_config import PlanonetConfig
from .planonet.planonet_ai_config import PlanoNetAIConfig
from .planonet.planonet_ai_record import PlanoNetAIRecord

from .branding.branding_config import BrandingConfig
from .branding.branding_add_record import BrandingAddRecord
from .branding.branding_ai_config import BrandingAIConfig
from .branding.branding_ai_record import BrandingAIRecord