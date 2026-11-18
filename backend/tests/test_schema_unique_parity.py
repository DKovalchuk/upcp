"""The models must declare the slug uniqueness the database already enforces.

Migration ``0011`` created three composite unique constraints
(``uq_feature_project_slug``, ``uq_component_project_slug``,
``uq_module_component_slug``) but ``Base.metadata`` never learned about them.
Hermetic tests build their schema from the models, so a duplicate slug passed
there while Postgres rejected it — which is why the TASK-0227 race probe had to
fake ``IntegrityError`` by replacing ``Session.flush``.

The migration file is the single source of truth: the parity test parses it
instead of restating the constraint list, so drift in either direction fails.
"""

from __future__ import annotations

import re
from pathlib import Path

import app.delivery.models  # noqa: F401  register Feature metadata
import app.projects.models  # noqa: F401
import app.structure.models  # noqa: F401
import pytest
from app.delivery.models import Feature
from app.projects.models import Project
from app.shared.database import Base
from app.structure.models import Component, Module
from sqlalchemy import UniqueConstraint
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "0011_add_slug_unique_constraints.py"
)
CREATE_RE = re.compile(
    r'create_unique_constraint\(\s*"(?P<name>\w+)",\s*"(?P<table>\w+)",\s*\[(?P<cols>[^\]]+)\]'
)
SLUG_TABLES = ("feature", "component", "module")


def _migration_constraints() -> dict[str, tuple[str, frozenset[str]]]:
    """``{name: (table, columns)}`` straight from the migration's upgrade()."""
    found: dict[str, tuple[str, frozenset[str]]] = {}
    for match in CREATE_RE.finditer(MIGRATION.read_text(encoding="utf-8")):
        columns = frozenset(
            part.strip().strip("\"'") for part in match.group("cols").split(",") if part.strip()
        )
        found[match.group("name")] = (match.group("table"), columns)
    assert found, "0011 declares no unique constraints — parser or migration moved"
    return found


def _model_constraints(table: str) -> dict[str, frozenset[str]]:
    """Named unique constraints of a metadata table (unnamed unique=True skipped)."""
    return {
        str(constraint.name): frozenset(column.name for column in constraint.columns)
        for constraint in Base.metadata.tables[table].constraints
        if isinstance(constraint, UniqueConstraint) and constraint.name is not None
    }


def test_models_declare_migration_unique_constraints() -> None:
    """AC1: every constraint migration 0011 created exists in the models too."""
    missing: list[str] = []
    for name, (table, expected) in _migration_constraints().items():
        declared = _model_constraints(table).get(name)
        if declared is None:
            missing.append(f"{table}.{name} is enforced by the DB but not declared in the model")
        elif declared != expected:
            missing.append(
                f"{table}.{name}: model {sorted(declared)} != migration {sorted(expected)}"
            )
    assert not missing, "\n".join(missing)


def test_models_declare_no_extra_unique_constraints() -> None:
    """AC3: the drift is caught in the other direction as well."""
    known = {(table, name) for name, (table, _cols) in _migration_constraints().items()}
    extra: list[str] = []
    for table in SLUG_TABLES:
        for name in _model_constraints(table):
            if (table, name) not in known:
                extra.append(f"{table}.{name} is declared in the model but no migration created it")
    assert not extra, "\n".join(extra)


def test_feature_slug_is_unique_per_project(db_session: Session) -> None:
    """AC2: duplicate (project_id, slug) is rejected; another project may reuse it."""
    first = Project(name="First", slug="first")
    second = Project(name="Second", slug="second")
    db_session.add_all([first, second])
    db_session.flush()

    db_session.add(Feature(project_id=first.id, name="One", slug="shared-slug"))
    db_session.add(Feature(project_id=second.id, name="Two", slug="shared-slug"))
    db_session.flush()  # the same slug under a different project is fine

    # A savepoint keeps the parents alive after the expected violation, which
    # also proves the session survives it (as TASK-0227's 409 path relies on).
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(Feature(project_id=first.id, name="Three", slug="shared-slug"))
        db_session.flush()

    db_session.add(Feature(project_id=first.id, name="Four", slug="fresh-slug"))
    db_session.flush()


def test_component_and_module_slug_are_unique_per_parent(db_session: Session) -> None:
    """AC2: the composite key holds for component (project) and module (component)."""
    project = Project(name="P", slug="p")
    other_project = Project(name="Q", slug="q")
    db_session.add_all([project, other_project])
    db_session.flush()

    component = Component(project_id=project.id, name="C", slug="core")
    other_component = Component(project_id=other_project.id, name="C2", slug="core")
    db_session.add_all([component, other_component])
    db_session.flush()  # same slug, different project

    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(Component(project_id=project.id, name="C3", slug="core"))
        db_session.flush()

    module = Module(component_id=component.id, name="M", slug="api")
    db_session.add(module)
    db_session.flush()

    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(Module(component_id=component.id, name="M2", slug="api"))
        db_session.flush()

    db_session.add(Module(component_id=other_component.id, name="M3", slug="api"))
    db_session.flush()  # same slug under a different component is fine
