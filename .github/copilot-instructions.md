# RetroBoard — Copilot Instructions

## Architecture Overview

Real-time retrospective board: React SPA ↔ WebSocket ↔ FastAPI + SQLite.

- **Backend** (`backend/app/`): FastAPI, async SQLAlchemy 2.0 with `aiosqlite`, Python 3.12+. Managed by `uv`.
- **Frontend** (`frontend/src/`): React 19, TypeScript, Vite, Zustand state, shadcn/ui components, Tailwind CSS v4.
- **Communication**: Almost all real-time state flows through a single WebSocket endpoint (`/ws/{slug}?token={user_token}`). REST is used only for board creation (`POST /api/boards`) and retrieval (`GET /api/boards/:slug`).

## Board Lifecycle & Phase Model

Boards progress through four phases: `WRITING → GROUPING → VOTING → ACTIONS`. Phase transitions are master-only (validated via `master_token` in WS messages). Each phase gates which WS message types are accepted — see the `if board.phase != Phase.X: continue` guards in `backend/app/routers/ws.py`.

- **WRITING**: Cards masked for non-authors (X/x pattern via `mask_text()`). Timer must be started before cards can be added.
- **GROUPING**: Cards revealed. Drag-to-merge with locking (`ConnectionManager._dragging`). Voting config is set here.
- **VOTING**: Timer auto-starts. Vote budget enforced server-side (`add_vote()` in `board_service.py`).
- **ACTIONS**: Cards sorted by votes. Action items are collaborative.

## Key Patterns

### WebSocket Message Protocol
All WS communication uses `{"type": "<msg_type>", "data": {...}}` JSON format. The full message dispatch is a single `while True` loop in `backend/app/routers/ws.py`. When adding a new message type:
1. Add the handler case to the `if/elif` chain in `ws.py`
2. Add any DB logic to `backend/app/services/board_service.py`
3. Handle the server response in `frontend/src/hooks/useWebSocket.ts` (`ws.onmessage` switch)
4. Update Zustand store actions in `frontend/src/store/boardStore.ts`

### State Management
- **Backend**: SQLite is the source of truth. The `ConnectionManager` (`backend/app/ws/manager.py`) is a singleton holding in-memory WS connections, display names, and drag locks — all keyed by board `slug`.
- **Frontend**: Zustand store (`boardStore.ts`) holds all board state. The `useWebSocket` hook receives WS messages and calls store actions. No React context providers — consume via `useBoardStore((s) => s.field)` selectors.

### Identity & Auth
- **Board participants**: No auth. Each browser gets a random UUID token stored in `localStorage` (`retroboard_user_token`). Board creator receives a `master_token` stored per-slug (`retroboard_master_{slug}`).
- **Admin panel** (`/admin/*`): Server-rendered Jinja2 templates, session-cookie auth with PBKDF2 password hashing. Completely separate from the board participant flow.

### Database Conventions
- All PKs are UUID strings (`String(36)`, generated via `uuid.uuid4()`).
- Board slugs are 8-char nanoid, created in `board_service._slug()`.
- Use SQLAlchemy 2.0 `Mapped[]` / `mapped_column()` style. Async sessions via `async_session()`.
- Schema migrations are ad-hoc `ALTER TABLE` in `main.py` lifespan (no Alembic).
- Schema output uses Pydantic v2 models in `schemas.py` with `model_config = {"from_attributes": True}`.

## Development Commands

```bash
make setup           # Install all deps (uv sync + npm install + copy .env)
make dev-backend     # uvicorn with --reload on :8000
make dev-frontend    # Vite dev server on :5173 (proxies /api/* and /ws/* to :8000)
make test            # pytest with --timeout=10 (backend only, async tests)
make lint            # ruff (backend) + eslint (frontend)
```

## Testing Patterns

Backend tests (`backend/tests/`) use `pytest-asyncio` + `httpx.AsyncClient` for REST and `starlette.testclient.TestClient` for synchronous WebSocket tests. Key fixture pattern:
- `conftest.py`: In-memory SQLite with `StaticPool`, dependency override for `get_db`, **and** patching `ws_module.async_session` so WS handlers use the test DB.
- `test_phases.py`: File-based SQLite (for WS compat), with helpers `_ws_init()`, `_drain_participants()`, `_advance_to_phase()` to manage the multi-step WS handshake.

## File Reference

| Purpose | Path |
|---|---|
| FastAPI app + lifespan | `backend/app/main.py` |
| ORM models (Board, Card, Vote, etc.) | `backend/app/models.py` |
| WS message dispatch (main logic) | `backend/app/routers/ws.py` |
| WS connection manager (singleton) | `backend/app/ws/manager.py` |
| Business logic & DB queries | `backend/app/services/board_service.py` |
| Pydantic response schemas | `backend/app/schemas.py` |
| Frontend entry + routing | `frontend/src/App.tsx` |
| Board UI (631-line main component) | `frontend/src/components/RetroBoard.tsx` |
| WebSocket hook | `frontend/src/hooks/useWebSocket.ts` |
| Zustand store | `frontend/src/store/boardStore.ts` |
| TypeScript types (mirrors backend schemas) | `frontend/src/types/index.ts` |
| localStorage helpers & identity | `frontend/src/utils/helpers.ts` |
| shadcn/ui primitives | `frontend/src/components/ui/` |
