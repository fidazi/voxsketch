from contextlib import asynccontextmanager
import importlib.util
import shutil
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.router import api_router
from app.core.config import get_settings
from app.core.audio_errors import AudioProcessingError

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title=settings.app_name, debug=settings.debug, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router, prefix=settings.api_prefix)


@app.exception_handler(AudioProcessingError)
async def audio_error(request, exc: AudioProcessingError):
    return JSONResponse(status_code=exc.status_code, content={"success": False, "error": exc.code, "message": exc.message})


@app.exception_handler(SQLAlchemyError)
async def database_error(request, exc):
    return JSONResponse(status_code=503, content={"detail": "Database operation failed. Check database availability and run migrations."})


@app.exception_handler(OSError)
async def storage_error(request, exc):
    return JSONResponse(status_code=503, content={"detail": "File storage is unavailable. Check storage permissions and free space."})


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.environment}


@app.get("/health/audio", tags=["system"])
def audio_health(load_model: bool = False) -> dict[str, Any]:
    """Development diagnostic; model loading remains opt-in to avoid surprise downloads."""
    result: dict[str, Any] = {
        "backend": "ok",
        "ffmpeg_available": shutil.which(settings.ffmpeg_binary) is not None,
        "speech_backend": "transformers-whisper",
        "whisper_installed": importlib.util.find_spec("transformers") is not None,
        "model": settings.whisper_model,
        "device": settings.whisper_device,
        "mock_mode": settings.mock_mode,
        "model_loaded": False,
    }
    if load_model and settings.mock_mode:
        result["model_check"] = "skipped because MOCK_MODE is enabled"
    elif load_model:
        try:
            from app.ml.speech import get_speech_service
            service = get_speech_service()
            service.load_model()
            result["model_loaded"] = True
        except Exception:
            result["model_error"] = "Model could not be loaded; see server logs."
    return result
