"""Version contract: app, pyproject and frontend must advertise one version.

Guard test against silent drift between the packaged version, the version
advertised by the running app (OpenAPI /docs, client SDK generation, metrics)
and the frontend package. The `app_info` metric literal in
`backend/app/main.py` is a separate copy and is tracked as a follow-up.
"""

import json
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PYPROJECT = ROOT / "pyproject.toml"
PACKAGE_JSON = ROOT / "frontend" / "package.json"


def _read_pyproject_version(path: Path) -> str:
    with path.open("rb") as fh:
        data = tomllib.load(fh)
    version = data["project"]["version"]
    assert isinstance(version, str) and version, f"bad [project].version: {version!r}"
    return version


def _package_version(path: Path = PACKAGE_JSON) -> str:
    data = json.loads(path.read_text(encoding="utf-8"))
    version = data["version"]
    assert isinstance(version, str) and version, f"bad package.json version: {version!r}"
    return version


def test_fastapi_version_matches_pyproject() -> None:
    from app.main import app  # production wiring — import after path resolution

    expected = _read_pyproject_version(PYPROJECT)
    actual = app.version

    if actual != expected:
        pytest.fail(
            f"app.version={actual!r} != pyproject version {expected!r}; "
            "bump both (and app_info metric) in the same commit",
            pytrace=False,
        )


def test_frontend_version_matches_pyproject() -> None:
    """AGENTS.md §8: pyproject.toml and frontend/package.json must match."""
    assert _package_version() == _read_pyproject_version(PYPROJECT)


def test_parser_rejects_a_pyproject_without_version(tmp_path: Path) -> None:
    broken = tmp_path / "pyproject.toml"
    broken.write_text('[project]\nname = "x"\n', encoding="utf-8")
    with pytest.raises(KeyError):
        _read_pyproject_version(broken)
