from app.routers.alerts import router as alerts_router
from app.routers.assets import router as assets_router
from app.routers.overview import router as overview_router
from app.routers.predictions import router as predictions_router
from app.routers.readings import router as readings_router

__all__ = [
    "alerts_router",
    "assets_router",
    "overview_router",
    "predictions_router",
    "readings_router",
]
