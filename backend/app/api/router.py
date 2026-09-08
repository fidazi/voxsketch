from fastapi import APIRouter

from app.api.routes.sessions import router as sessions_router
from app.api.routes.workflow import router as workflow_router

api_router = APIRouter()
api_router.include_router(sessions_router, prefix="/sessions", tags=["sessions"])
api_router.include_router(workflow_router, tags=["initial workflow"])
