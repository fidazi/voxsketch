"""Isolated mock server for browser tests; never touches backend/.env or its database."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

backend = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(backend))
os.chdir(backend)

if __name__ == "__main__":
    with TemporaryDirectory(prefix="voxsketch-browser-") as directory:
        os.environ.update({
            "DATABASE_URL": f"sqlite:///{Path(directory).as_posix()}/browser.db",
            "STORAGE_ROOT": str(Path(directory) / "storage"),
            "DEBUG": "false", "MOCK_MODE": "true",
            "ATTRIBUTE_EXTRACTOR": "auto",
            "CORS_ORIGINS": '["http://127.0.0.1:5174"]',
        })
        from alembic import command
        from alembic.config import Config
        import uvicorn
        command.upgrade(Config("alembic.ini"), "head")
        uvicorn.run("app.main:app", host="127.0.0.1", port=8001)
