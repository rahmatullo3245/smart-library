"""scope conversation history by feature

Revision ID: e81a20bc9310
Revises: d941e67b0c25
Create Date: 2026-12-15
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "e81a20bc9310"
down_revision: Union[str, None] = "d941e67b0c25"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "chat_sessions",
        sa.Column("feature", sa.String(length=30), server_default="chat", nullable=False),
    )
    op.add_column(
        "chat_sessions",
        sa.Column("context_session_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_chat_sessions_context_session_id",
        "chat_sessions",
        "chat_sessions",
        ["context_session_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_chat_sessions_user_feature_updated",
        "chat_sessions",
        ["user_id", "feature", "updated_at"],
    )
    op.add_column(
        "chat_messages",
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("chat_messages", "payload")
    op.drop_index("ix_chat_sessions_user_feature_updated", table_name="chat_sessions")
    op.drop_constraint("fk_chat_sessions_context_session_id", "chat_sessions", type_="foreignkey")
    op.drop_column("chat_sessions", "context_session_id")
    op.drop_column("chat_sessions", "feature")
