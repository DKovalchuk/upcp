---
source: self-hosted, version-pinned (SPEC-0034 D3)
last_verified: 2026-11-11
---

# Library notes

Local, version-pinned notes for the UPCP stack. `scripts/kb_sync_docs.py
--check` fails when a dependency is bumped without refreshing the pin
below. Sources are official documentation URLs.

| library | pinned | source |
|---|---|---|
| fastapi | >=0.115,<1.0 | https://fastapi.tiangolo.com/ |
| sqlalchemy | >=2.0,<3.0 | https://docs.sqlalchemy.org/ |
| alembic | >=1.13,<2.0 | https://alembic.sqlalchemy.org/ |
| pydantic | >=2.8,<3.0 | https://docs.pydantic.dev/ |
| httpx | >=0.27,<1.0 | https://www.python-httpx.org/ |
| react | ^19.2.7 | https://react.dev/ |
| vite | ^8.1.1 | https://vite.dev/ |
| tailwindcss | ^4.3.3 | https://tailwindcss.com/ |

## fastapi

- Dependency injection: `Depends(...)`; route dependencies run before the
  handler and can be dependencies of dependencies.
- `include_router(prefix=...)` keeps the prefix once; app-level routes
  (`/health`, `/openapi.json`) are declared directly on the app.
- OpenAPI comes from the router definitions; `app.openapi()` is the
  authoritative inventory (exported by `docs/contracts/openapi.json`).

## sqlalchemy

- 2.x style: `DeclarativeBase` subclass, `Mapped[]`/`mapped_column`.
- Lazy loading is the default; per-request sessions are the pattern here.
- Constraints/naming follow metadata, not SQL text — migrations must be
  explicit (`alembic`), because autogenerate never runs in production.

## alembic

- `env.py` sets `script_location` and may import a subset of models — in
  UPCP it imports only identity, so `Base.metadata` must be loaded from
  `app.main` for full schema views (`docs/contracts/db-schema.md`).
- Offline SQL: `alembic upgrade head --sql` works without a database.
- One linear chain: check `alembic heads` for a single head.

## pydantic

- v2: `model_config`, `field_validator`, `TypeAdapter`.
- Validation errors surface as 422 with a structured `detail` payload.

## httpx

- Async client: `AsyncClient`; timeouts should be explicit.
- Test client in FastAPI: `TestClient` wraps httpx under the hood.

## react

- Hooks must be called unconditionally at the top level of a component.
- Lifting state and prop drilling beat context for component-local data;
  context is for cross-cutting auth/theme.

## vite

- Env vars must be prefixed `VITE_` to reach the client; anything else is
  never exposed.
- Code splitting: dynamic `import()` for lazily rendered routes.

## tailwindcss

- 4.x: CSS-first configuration (`@theme` in CSS), not `tailwind.config.js`.
- Design tokens of the project win over arbitrary utilities.
