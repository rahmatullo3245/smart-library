"""add content hash to books

Revision ID: c77d20e86a31
Revises: ab13c4d5e6f7
Create Date: 2026-12-09
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c77d20e86a31"
down_revision: Union[str, None] = "ab13c4d5e6f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("books", sa.Column("content_hash", sa.String(length=64), nullable=True))
    op.create_index("ix_books_content_hash", "books", ["content_hash"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_books_content_hash", table_name="books")
    op.drop_column("books", "content_hash")
