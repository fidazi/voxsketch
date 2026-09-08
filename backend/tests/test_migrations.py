from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def config():
    return Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))


def test_empty_database_upgrade(tmp_path, monkeypatch):
    import app.database.session as database
    engine = create_engine(f"sqlite:///{(tmp_path / 'migration.db').as_posix()}")
    monkeypatch.setattr(database, "engine", engine)
    command.upgrade(config(), "head")
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0002"
    assert {column["name"] for column in inspect(engine).get_columns("transcripts")} >= {"raw_text", "confirmed"}
    engine.dispose()


def test_foundation_upgrade_preserves_data(tmp_path, monkeypatch):
    import app.database.session as database
    engine = create_engine(f"sqlite:///{(tmp_path / 'existing.db').as_posix()}")
    monkeypatch.setattr(database, "engine", engine)
    command.upgrade(config(), "0001")
    sid = "12345678123456781234567812345678"
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO sessions (id, status, created_at, updated_at) VALUES (:id, 'CREATED', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"), {"id": sid})
        connection.execute(text("INSERT INTO facial_attributes (id, session_id, version_number, attributes_json, created_at) VALUES (:id, :id, 0, '{}', CURRENT_TIMESTAMP)"), {"id": sid})
        connection.execute(text("INSERT INTO transcripts (id, session_id, raw_text, transcript_type, created_at) VALUES (:id, :id, 'Original witness description', 'initial_description', CURRENT_TIMESTAMP)"), {"id": sid})
        connection.execute(text("DROP TABLE alembic_version"))
    # This reproduces an existing Phase A database adopting migrations.
    command.stamp(config(), "0001")
    command.upgrade(config(), "head")
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT raw_text FROM transcripts")) == "Original witness description"
        assert connection.scalar(text("SELECT confirmed FROM transcripts")) == 0
        assert connection.scalar(text("SELECT attributes_json FROM facial_attributes")) == "{}"
        assert connection.scalar(text("SELECT conflicts FROM facial_attributes")) == "[]"
    engine.dispose()
