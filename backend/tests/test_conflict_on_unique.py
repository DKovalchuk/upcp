"""``conflict_on_unique`` is the single predicate the write paths share.

Eight services rely on it (TASK-0290), so its two rules are pinned here once:
a unique violation is a ``Conflict`` and the session is rolled back first; any
other ``IntegrityError`` keeps its own meaning and is re-raised.
"""

from __future__ import annotations

from unittest.mock import Mock

import pytest
from app.shared.errors import Conflict
from app.shared.integrity import conflict_on_unique
from sqlalchemy.exc import IntegrityError


def _integrity_error(message: str) -> IntegrityError:
    return IntegrityError("INSERT INTO ...", {}, Exception(message))


def test_unique_violation_becomes_a_conflict_and_rolls_back() -> None:
    session = Mock()

    with (
        pytest.raises(Conflict) as caught,
        conflict_on_unique(session, "slug 'taken' already exists"),
    ):
        raise _integrity_error("UNIQUE constraint failed: project.slug")

    assert caught.value.status_code == 409
    assert caught.value.detail == "slug 'taken' already exists"
    session.rollback.assert_called_once()


def test_postgres_duplicate_key_message_is_recognised() -> None:
    """Postgres words it differently; both drivers must map to the same 409."""
    session = Mock()

    with pytest.raises(Conflict), conflict_on_unique(session, "slug 'taken' already exists"):
        raise _integrity_error(
            'duplicate key value violates unique constraint "uq_feature_project_slug"'
        )

    session.rollback.assert_called_once()


def test_foreign_key_violation_keeps_its_own_meaning() -> None:
    """A feature pointing at a missing project is not "slug already exists"."""
    session = Mock()

    with pytest.raises(IntegrityError), conflict_on_unique(session, "slug 'taken' already exists"):
        raise _integrity_error("FOREIGN KEY constraint failed")

    session.rollback.assert_called_once()


def test_success_path_does_not_touch_the_session() -> None:
    session = Mock()

    with conflict_on_unique(session, "unused"):
        pass

    session.rollback.assert_not_called()


def test_other_exceptions_pass_through_untouched() -> None:
    session = Mock()

    with pytest.raises(ValueError), conflict_on_unique(session, "unused"):
        raise ValueError("boom")

    session.rollback.assert_not_called()
