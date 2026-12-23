from fastapi import APIRouter
from app.api.v1 import admin_auth, admin_portal, analytics, auth, business, devices, fleet, hardware, hospitality, pos, recognition

api_v1_router = APIRouter()
api_v1_router.include_router(auth.router)
api_v1_router.include_router(admin_auth.router)
api_v1_router.include_router(admin_portal.router)
api_v1_router.include_router(business.router)
api_v1_router.include_router(devices.router)
api_v1_router.include_router(fleet.router)
api_v1_router.include_router(hardware.router)
api_v1_router.include_router(hospitality.router)
api_v1_router.include_router(pos.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(recognition.router)
