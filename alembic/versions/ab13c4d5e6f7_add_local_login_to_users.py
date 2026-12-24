"""add local login fields to users

Revision ID: ab13c4d5e6f7
Revises: 2f1ecf625da8
Create Date: 2026-12-08

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "ab13c4d5e6f7"
down_revision: Union[str, None] = "2f1ecf625da8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Existing users received IDs from Laravel explicitly. Move the local
    # sequence past those IDs before enabling locally-created accounts.
    op.execute(
        """
        DO $$
        DECLARE user_seq text;
        BEGIN
            user_seq := pg_get_serial_sequence('users', 'id');
            IF user_seq IS NULL THEN
                CREATE SEQUENCE users_id_seq;
                ALTER SEQUENCE users_id_seq OWNED BY users.id;
                ALTER TABLE users ALTER COLUMN id SET DEFAULT nextval('users_id_seq');
                user_seq := 'users_id_seq';
            END IF;
            EXECUTE format(
                'SELECT setval(%L::regclass, GREATEST(COALESCE((SELECT MAX(id) FROM users), 0), 1), EXISTS (SELECT 1 FROM users))',
                user_seq
            );
        END $$;
        """
    )
    op.add_column("users", sa.Column("username", sa.String(length=100), nullable=True))
    op.add_column("users", sa.Column("password_hash", sa.String(length=255), nullable=True))
    op.create_index("ix_users_username", "users", ["username"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_username", table_name="users")
    op.drop_column("users", "password_hash")
    op.drop_column("users", "username")
