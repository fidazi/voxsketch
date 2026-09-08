"""Frozen Phase A schema. Existing Phase A databases may stamp this revision."""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None


def upgrade():
    uid = sa.Uuid
    def primary():
        return sa.Column("id", uid(), primary_key=True)
    def created():
        return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False)
    def session():
        return sa.Column("session_id", uid(), sa.ForeignKey("sessions.id"), nullable=False, index=True)
    op.create_table("users", primary(), sa.Column("name", sa.String(120), nullable=False),
                    sa.Column("email", sa.String(255), nullable=False, unique=True, index=True),
                    sa.Column("password_hash", sa.String(255), nullable=False),
                    sa.Column("role", sa.Enum("USER", "ADMIN", name="userrole"), nullable=False), created())
    op.create_table("sessions", primary(), sa.Column("user_id", uid(), sa.ForeignKey("users.id"), index=True),
                    sa.Column("status", sa.Enum("CREATED", "TRANSCRIBING", "ATTRIBUTES_REVIEW", "GENERATING", "REFINING", "APPROVED", "COMPLETED", name="sessionstatus"), nullable=False, index=True),
                    created(), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
                    sa.Column("approved_version_id", uid()))
    op.create_table("recordings", primary(), session(), sa.Column("audio_path", sa.String(500), nullable=False),
                    sa.Column("recording_type", sa.String(40), nullable=False), created())
    op.create_table("transcripts", primary(), session(), sa.Column("recording_id", uid(), sa.ForeignKey("recordings.id")),
                    sa.Column("raw_text", sa.Text(), nullable=False), sa.Column("corrected_text", sa.Text()),
                    sa.Column("transcript_type", sa.String(40), nullable=False), created())
    op.create_table("facial_attributes", primary(), session(), sa.Column("version_number", sa.Integer(), nullable=False),
                    sa.Column("attributes_json", sa.JSON(), nullable=False), created())
    op.create_table("image_versions", primary(), session(), sa.Column("version_number", sa.Integer(), nullable=False),
                    sa.Column("parent_version_id", uid(), sa.ForeignKey("image_versions.id")),
                    sa.Column("image_path", sa.String(500), nullable=False), sa.Column("prompt", sa.Text(), nullable=False),
                    sa.Column("negative_prompt", sa.Text(), nullable=False), sa.Column("seed", sa.Integer(), nullable=False),
                    sa.Column("edit_command", sa.Text()), sa.Column("target_feature", sa.String(80)),
                    sa.Column("identity_similarity", sa.Float()), sa.Column("approved", sa.Boolean(), nullable=False), created())
    with op.batch_alter_table("sessions") as batch:
        batch.create_foreign_key("fk_sessions_approved_version", "image_versions", ["approved_version_id"], ["id"])
    op.create_table("sketches", primary(), session(),
                    sa.Column("source_image_version_id", uid(), sa.ForeignKey("image_versions.id"), nullable=False),
                    sa.Column("sketch_path", sa.String(500), nullable=False), created())
    op.create_table("audit_logs", primary(), sa.Column("user_id", uid(), sa.ForeignKey("users.id"), index=True),
                    sa.Column("session_id", uid(), sa.ForeignKey("sessions.id"), index=True),
                    sa.Column("action", sa.String(100), nullable=False, index=True), sa.Column("metadata", sa.JSON(), nullable=False),
                    sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    raise RuntimeError("Destructive downgrade is intentionally unsupported; restore a database backup.")
