"""0021 — Add evidence file upload fields.

Revision ID: 0021
Revises: 0020
Create Date: 2026-08-14
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("evidence", sa.Column("file_path", sa.String(512), nullable=True))
    op.add_column("evidence", sa.Column("file_name", sa.String(255), nullable=True))
    op.add_column("evidence", sa.Column("file_size", sa.Integer(), nullable=True))
    op.add_column("evidence", sa.Column("content_type", sa.String(127), nullable=True))


def downgrade() -> None:
    # A later revision (0023) may already have removed some of these columns;
    # drop only what still exists so the chain stays reversible.
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("evidence")}
    for name in ("content_type", "file_size", "file_name", "file_path"):
        if name in existing:
            op.drop_column("evidence", name)
