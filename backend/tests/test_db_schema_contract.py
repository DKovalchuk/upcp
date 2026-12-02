"""The schema dashboard must show unique constraints (TASK-0292).

A unique key that exists in the database but is invisible in
``docs/contracts/db-schema.md`` is exactly the drift TASK-0291 chased: the
dashboard read as a complete schema while three slug uniques were missing
from the models. The generator therefore has to render uniqueness, not only
columns, foreign keys and indexes.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

from app.shared.database import Base
from sqlalchemy import UniqueConstraint

REPO_ROOT = Path(__file__).resolve().parents[2]


def _gen_contracts() -> ModuleType:
    path = REPO_ROOT / "scripts" / "gen_contracts.py"
    spec = importlib.util.spec_from_file_location("gen_contracts_under_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _section(rendered: str, table: str) -> str:
    head = f"## {table}\n"
    rest = rendered[rendered.index(head) + len(head) :]
    end = rest.find("\n## ")
    return rest if end == -1 else rest[:end]


def test_every_named_unique_constraint_is_rendered() -> None:
    rendered = _gen_contracts().render_schema()
    missing: list[str] = []
    for table in Base.metadata.sorted_tables:
        section = _section(rendered, table.name)
        for constraint in table.constraints:
            if not isinstance(constraint, UniqueConstraint) or not constraint.name:
                continue
            columns = ", ".join(column.name for column in constraint.columns)
            if f"`{constraint.name}` ({columns})" not in section:
                missing.append(f"{table.name}.{constraint.name}")
    assert not missing, f"unique constraints invisible in db-schema.md: {missing}"


def test_anonymous_single_column_uniqueness_is_rendered() -> None:
    section = _section(_gen_contracts().render_schema(), "project")
    assert "Unique:" in section, "project.slug is unique in the DB but not in the dashboard"
    assert "`slug`" in section


def test_the_three_slug_uniques_are_visible() -> None:
    """The exact set TASK-0291 had to add to the models."""
    rendered = _gen_contracts().render_schema()
    for name in (
        "uq_feature_project_slug",
        "uq_component_project_slug",
        "uq_module_component_slug",
    ):
        assert name in rendered
