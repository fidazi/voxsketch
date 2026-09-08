"""Back up and adopt the original Phase A PostgreSQL schema without discarding data.

Run from backend: python scripts/upgrade_phase_a.py
Requires pg_dump on PATH or PostgreSQL 18's default Windows installation.
"""
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from app.database.base import Base
from app.database.session import engine
from app.models import entities  # noqa: F401


def upgrade() -> None:
    if engine.dialect.name != "postgresql":
        raise RuntimeError("This adoption helper requires PostgreSQL")
    inspector = inspect(engine)
    existing = set(inspector.get_table_names())
    if "alembic_version" in existing:
        raise RuntimeError("Database already has migrations; use alembic current/upgrade head")
    additions = {
        "transcripts": {"confirmed"},
        "facial_attributes": {"transcript_id", "confirmed", "conflicts", "warnings"},
        "image_versions": {"attribute_id", "generation_metadata"},
    }
    if existing != set(Base.metadata.tables):
        raise RuntimeError("Table names differ from the original Phase A schema; inspect manually")
    for name, table in Base.metadata.tables.items():
        expected = set(table.columns.keys()) - additions.get(name, set())
        if {column["name"] for column in inspector.get_columns(name)} != expected:
            raise RuntimeError(f"Columns in {name} differ from Phase A; inspect manually")
    def counts():
        with engine.connect() as connection:
            return {name: connection.scalar(text(f'SELECT COUNT(*) FROM "{name}"')) for name in Base.metadata.tables}
    before = counts()
    pg_dump = shutil.which("pg_dump") or "C:/Program Files/PostgreSQL/18/bin/pg_dump.exe"
    if not Path(pg_dump).is_file():
        raise RuntimeError("pg_dump is required for a backup before migration")
    folder = Path(".backups")
    folder.mkdir(exist_ok=True)
    backup = folder / ("phase-a-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".dump")
    url = engine.url
    environment = dict(os.environ)
    environment["PGPASSWORD"] = url.password or ""
    result = subprocess.run([
        pg_dump, "--format=custom", "--file", str(backup), "--host", url.host or "localhost",
        "--port", str(url.port or 5432), "--username", url.username or "", "--dbname", url.database or "",
    ], env=environment, capture_output=True, text=True)
    if result.returncode or not backup.is_file() or not backup.stat().st_size:
        raise RuntimeError("Database backup failed; no migration was attempted")
    print(f"Backup created: {backup}")
    config = Config("alembic.ini")
    command.stamp(config, "0001")
    command.upgrade(config, "head")
    if counts() != before:
        raise RuntimeError("Unexpected row-count change; inspect database and backup")
    print("Upgraded to 0002; all eight table row counts preserved.")


if __name__ == "__main__":
    try:
        upgrade()
    except Exception as error:
        # Do not print SQLAlchemy connection URLs or subprocess credentials.
        print(f"Migration stopped ({type(error).__name__})." + (f" {error}" if isinstance(error, RuntimeError) else " Inspect configuration and database availability."))
        sys.exit(1)
