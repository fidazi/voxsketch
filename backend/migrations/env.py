from alembic import context
from app.database.session import engine
from app.database.base import Base
from app.models import entities  # noqa: F401

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
