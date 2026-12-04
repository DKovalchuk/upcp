#!/usr/bin/env python3
"""Schema integrity checker — TASK-0203 (DESIGN-0203).

Fails when the database has duplicate foreign keys or lacks the expected
ones. Reports NOT VALID constraints as warnings (data-dependent, cleaned by
TASK-0206) without failing the check.

Usage: DATABASE_URL=postgresql+psycopg://... python scripts/check_schema_integrity.py
"""

from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, text

EXPECTED_FKS = (
    ("notification", "user_id", "user_account", "id"),
    ("agent_inbox_event", "task_id", "task", "id"),
)

_DUPLICATES_SQL = text(
    """
    SELECT conrelid::regclass::text AS table_name,
           (
               SELECT string_agg(attname, ',' ORDER BY attname)
               FROM pg_attribute
               WHERE attrelid = conrelid AND attnum = ANY (conkey)
           ) AS columns,
           array_agg(conname ORDER BY conname) AS names
    FROM pg_constraint
    WHERE contype = 'f'
    GROUP BY conrelid, conkey, confrelid, confkey
    HAVING count(*) > 1
    ORDER BY table_name
    """
)

_EXPECTED_FK_SQL = text(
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
)

_NOT_VALID_SQL = text(
    """
    SELECT conname
    FROM pg_constraint
    WHERE contype = 'f' AND NOT convalidated
    ORDER BY conname
    """
)


def check(database_url: str) -> int:
    engine = create_engine(database_url)
    problems: list[str] = []
    warnings: list[str] = []

    with engine.connect() as conn:
        for row in conn.execute(_DUPLICATES_SQL).mappings():
            problems.append(
                f"duplicate_fk: {row['table_name']}({row['columns']}) "
                f"x{len(row['names'])} ({', '.join(row['names'])})"
            )
        for table, column, ref_table, ref_column in EXPECTED_FKS:
            found = conn.execute(_EXPECTED_FK_SQL, {"table": table, "column": column}).first()
            if found is None:
                problems.append(f"missing_fk: {table}.{column} -> {ref_table}.{ref_column}")
        for (name,) in conn.execute(_NOT_VALID_SQL):
            warnings.append(f"not_valid: {name}")

    for warning in warnings:
        print(warning)
    for problem in problems:
        print(problem)
    if problems:
        print(f"schema integrity: FAILED ({len(problems)} problem(s))")
        return 1
    print(f"schema integrity: OK ({len(warnings)} warning(s))")
    return 0


def main() -> int:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is required", file=sys.stderr)
        return 2
    return check(database_url)


if __name__ == "__main__":
    raise SystemExit(main())
