import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["STORAGE_ROOT"] = ".test-storage"
os.environ["MOCK_MODE"] = "true"
os.environ["ATTRIBUTE_EXTRACTOR"] = "auto"
os.environ["DEBUG"] = "false"

import pytest
from fastapi.testclient import TestClient
from app.database.base import Base
from app.database.session import engine
from app.main import app


@pytest.fixture(autouse=True)
def clean_database(tmp_path, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "storage_root", str(tmp_path))
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
