"""Add review provenance and confirmation without changing existing records."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"


def upgrade():
    op.add_column("transcripts", sa.Column("confirmed", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("facial_attributes") as batch:
        batch.add_column(sa.Column("transcript_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_attributes_transcript", "transcripts", ["transcript_id"], ["id"])
        batch.add_column(sa.Column("confirmed", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("conflicts", sa.JSON(), nullable=False, server_default="[]"))
        batch.add_column(sa.Column("warnings", sa.JSON(), nullable=False, server_default="[]"))
    with op.batch_alter_table("image_versions") as batch:
        batch.add_column(sa.Column("attribute_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key("fk_image_attributes", "facial_attributes", ["attribute_id"], ["id"])
        batch.add_column(sa.Column("generation_metadata", sa.JSON(), nullable=False, server_default="{}"))


def downgrade():
    raise RuntimeError("Destructive downgrade is intentionally unsupported; restore a database backup.")
