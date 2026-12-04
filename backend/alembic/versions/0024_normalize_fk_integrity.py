"""0024 — Normalize FK integrity.

Collapses the duplicated foreign keys created by 0019 (it dropped
``fk_<table>_<col>_<ref>`` while Postgres named the original
``<table>_<col>_fkey``, so a second FK was added), adds the two missing FKs
and keeps the migration chain reversible.

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Same set as 0019; migrations are immutable snapshots, so the list is
# intentionally repeated instead of imported.
FK_LIST: tuple[tuple[str, str, str, str, str], ...] = (
    ("feature", "project_id", "project", "id", "CASCADE"),
    ("feature", "component_id", "component", "id", "SET NULL"),
    ("task", "feature_id", "feature", "id", "CASCADE"),
    ("task", "component_id", "component", "id", "SET NULL"),
    ("task", "module_id", "module", "id", "SET NULL"),
    ("subtask", "task_id", "task", "id", "CASCADE"),
    ("clarification_request", "task_id", "task", "id", "CASCADE"),
    ("task_dependency", "task_id", "task", "id", "CASCADE"),
    ("task_dependency", "blocked_by_task_id", "task", "id", "CASCADE"),
    ("task_claim", "task_id", "task", "id", "CASCADE"),
    ("heartbeat", "claim_id", "task_claim", "id", "CASCADE"),
    ("component", "project_id", "project", "id", "CASCADE"),
    ("module", "component_id", "component", "id", "CASCADE"),
    ("acceptance_criterion", "task_id", "task", "id", "CASCADE"),
    ("dod_item", "task_id", "task", "id", "CASCADE"),
    ("evidence", "task_id", "task", "id", "CASCADE"),
    ("evidence", "dod_item_id", "dod_item", "id", "SET NULL"),
    ("review_round", "task_id", "task", "id", "CASCADE"),
    ("review_finding", "review_round_id", "review_round", "id", "CASCADE"),
    ("review_finding", "evidence_id", "evidence", "id", "SET NULL"),
    ("review_finding", "dod_item_id", "dod_item", "id", "SET NULL"),
    ("report", "project_id", "project", "id", "CASCADE"),
    ("git_provider", "project_id", "project", "id", "CASCADE"),
    ("git_branch", "provider_id", "git_provider", "id", "CASCADE"),
    ("git_commit", "provider_id", "git_provider", "id", "CASCADE"),
    ("git_pull_request", "provider_id", "git_provider", "id", "CASCADE"),
)

NOTIFICATION_FK = "fk_notification_user_id_user_account"
INBOX_FK = "fk_agent_inbox_event_task_id_task"
INBOX_INDEX = "ix_agent_inbox_event_task_id"


def _column_has_fk(conn: sa.Connection, table: str, column: str) -> bool:
    row = conn.execute(
        sa.text(
            """
            SELECT 1
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage k
              ON k.constraint_name = tc.constraint_name
             AND k.table_schema = tc.table_schema
             AND k.table_name = tc.table_name
            WHERE tc.constraint_type = 'FOREIGN KEY'
              AND tc.table_name = :table
              AND k.column_name = :column
            LIMIT 1
            """
        ),
        {"table": table, "column": column},
    ).first()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()

    for table, column, ref_table, ref_column, ondelete in FK_LIST:
        default_name = f"{table}_{column}_fkey"
        named = f"fk_{table}_{column}_{ref_table}"
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {default_name}")
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {named}")
        op.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT {named} "
            f"FOREIGN KEY ({column}) REFERENCES {ref_table}({ref_column}) "
            f"ON DELETE {ondelete}"
        )

    too_long = conn.execute(
        sa.text("SELECT count(*) FROM notification WHERE length(user_id) > 36")
    ).scalar_one()
    if too_long:
        raise RuntimeError(
            f"notification.user_id has {too_long} value(s) longer than 36; "
            "cannot narrow the column to match user_account.id"
        )
    op.execute(
        "ALTER TABLE notification ALTER COLUMN user_id TYPE varchar(36) USING user_id::varchar(36)"
    )
    op.execute(
        f"ALTER TABLE notification ADD CONSTRAINT {NOTIFICATION_FK} "
        "FOREIGN KEY (user_id) REFERENCES user_account(id) ON DELETE CASCADE "
        "NOT VALID"
    )
    orphans = conn.execute(
        sa.text(
            "SELECT count(*) FROM notification n "
            "LEFT JOIN user_account u ON u.id = n.user_id "
            "WHERE u.id IS NULL"
        )
    ).scalar_one()
    if orphans == 0:
        op.execute(f"ALTER TABLE notification VALIDATE CONSTRAINT {NOTIFICATION_FK}")
        print("0024: notification FK validated (no orphan rows)")
    else:
        print(
            f"0024: notification FK left NOT VALID ({orphans} orphan row(s)); "
            "cleanup is tracked by TASK-0206"
        )

    op.execute(
        f"ALTER TABLE agent_inbox_event ADD CONSTRAINT {INBOX_FK} "
        "FOREIGN KEY (task_id) REFERENCES task(id) ON DELETE SET NULL"
    )
    op.create_index(INBOX_INDEX, "agent_inbox_event", ["task_id"], if_not_exists=True)


def downgrade() -> None:
    conn = op.get_bind()

    op.execute(f"ALTER TABLE notification DROP CONSTRAINT IF EXISTS {NOTIFICATION_FK}")
    op.execute(f"ALTER TABLE agent_inbox_event DROP CONSTRAINT IF EXISTS {INBOX_FK}")
    op.drop_index(INBOX_INDEX, table_name="agent_inbox_event", if_exists=True)
    op.execute("ALTER TABLE notification ALTER COLUMN user_id TYPE varchar(255)")

    for table, column, ref_table, ref_column, _ondelete in FK_LIST:
        named = f"fk_{table}_{column}_{ref_table}"
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {named}")
        if not _column_has_fk(conn, table, column):
            default_name = f"{table}_{column}_fkey"
            op.execute(
                f"ALTER TABLE {table} ADD CONSTRAINT {default_name} "
                f"FOREIGN KEY ({column}) REFERENCES {ref_table}({ref_column})"
            )
