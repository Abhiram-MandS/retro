# RetroBoard

Real-time, multi-user online retrospective board with a Kanban-style UI.

## Features

### Board Creation
- **10 retro format templates** — Pre-configured templates including 4Ls, Mad/Sad/Glad, Start/Stop/Continue, Sailboat, Starfish, Rose/Thorn/Bud, KALM, DAKI, Lean Coffee, and Went Well/To Improve/Action Items
- Default board name auto-populated as `DD/MM/YYYY - Retro`
- Customisable columns — add, remove, or rename after selecting a template
- **Recent boards** — past sessions saved in localStorage for quick re-access

### Participants & Identity
- **Display name prompt** on join — prepopulated from localStorage
- **Live participant indicators** in header with avatar initials
- Tooltips on avatars showing display names; tooltip on 👥 icon lists all participants
- No authentication required — boards accessed via unique shareable links
- Each browser generates a random UUID token stored in localStorage

### Phase 1: Writing
- Cards added to any column via a **5-line textarea** input
- Card text masked/blurred for other users (X/x character pattern preserving shape)
- **Timer-gated** — card writing disabled until board master starts the timer
- **Editable cards** — click your own card to edit inline (Enter to save, Escape to cancel)
- Own cards highlighted with a subtle border (writing phase only)
- Timer countdown visible to all participants
- Timer expiry does **not** auto-transition — board master controls phase advancement
- "Start Grouping" button disabled until timer has been started

### Phase 2: Grouping
- All cards revealed with uniform styling (no ownership highlighting)
- Drag cards onto each other to merge — destination card stays locked in place
- Merged card text shown with centered `───` separator between entries
- **Voting configuration** prompted during grouping: votes per user, multi-vote toggle, self-vote toggle, and voting timer (default 60s)
- No timer in this phase

### Phase 3: Voting
- Voting timer auto-starts when entering the phase
- Each user sees vote count badge and remaining votes
- Private voting — users only see their own votes
- Vote indicator shows `✓ voted (N)` when multi-vote enabled
- **Clear votes button** — available when multi-vote enabled, resets all user's votes
- Simplified controls — only "Finish Voting" button and running timer shown (no timer config)

### Phase 4: Actions
- Cards sorted by vote count with 👍 badge
- Collaborative action items section
- **Markdown export** — downloads `.md` file with:
  - Participants list
  - Board table (columns as headers, cards sorted by votes)
  - Action items as bullet list

### General UX
- **Copy link button** with "✓ Link Copied!" feedback
- **New Board button** with confirmation dialog before leaving current session
- Real-time WebSocket sync — phase, timer, cards, votes all update live
- Disconnection indicator badge
- Timer cancellation on phase transitions

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│  Caddy (Reverse Proxy)                                  │
│  ┌─────────────────────┐  ┌───────────────────────────┐ │
│  │ retro.example.com   │  │ api.retro.example.com     │ │
│  │ (Static SPA files)  │  │ (Proxy → uvicorn:8000)    │ │
│  └─────────────────────┘  └───────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
                                    │
                         ┌──────────┴──────────┐
                         │  FastAPI + Uvicorn  │
                         │  WebSocket + REST   │
                         │  SQLite (aiosqlite) │
                         └─────────────────────┘
```

| Layer    | Technology                                              |
| -------- | ------------------------------------------------------- |
| Frontend | React 19, TypeScript, Vite, react-kanban-kit, shadcn/ui, Zustand |
| Backend  | Python 3.12, FastAPI, SQLAlchemy (async), aiosqlite     |
| Realtime | WebSockets (native FastAPI)                             |
| Database | SQLite (WAL mode)                                       |
| Proxy    | Caddy (auto-TLS, static files, API reverse proxy)       |
| DevOps   | Docker Compose, Makefile, uv (Python), npm (Node)       |

## Quick Start

### Prerequisites

- Python 3.12+ with [uv](https://docs.astral.sh/uv/)
- Node.js 18+
- Docker & Docker Compose (for production)

## Set up for local development

### 1. Clone and install dependencies

```bash
git clone <your-repo-url>
cd retroboard

# Install everything (backend + frontend + creates .env from example)
make setup
```

This runs `uv sync` in the backend, `npm install` in the frontend, and copies `.env.example` → `.env` if not already present.

### 2. Configure environment variables

The default `.env` works out of the box for local development — no changes needed. If you want to customise anything, edit `.env`:

```bash
# Backend
DATABASE_URL=sqlite+aiosqlite:///./retroboard.db   # SQLite file in backend/
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
SECRET_KEY=change-me-to-a-random-string

# Frontend (only needed for production builds — dev uses Vite proxy)
VITE_API_URL=
VITE_WS_URL=
```

### 3. Start the backend

```bash
make dev-backend
```

This starts the FastAPI server on **http://localhost:8000** with hot reload via uvicorn. The SQLite database file (`retroboard.db`) is created automatically in the `backend/` directory on first run.

### 4. Start the frontend

Open a second terminal:

```bash
make dev-frontend
```

This starts the Vite dev server on **http://localhost:5173** with hot module replacement. The Vite dev server automatically proxies `/api/*` and `/ws/*` requests to the backend at `localhost:8000`, so no CORS configuration is needed during development.

### 5. Open the app

Visit **http://localhost:5173** in your browser.

1. Choose a retro template (defaults to 4Ls) and customise columns if needed
2. Click **Create Board** — you'll be redirected to the board with a unique URL
3. Enter your display name to join
4. Share the URL with others — they can join without authentication
5. As the board creator, you'll see the **Phase Controls** toolbar to manage the ceremony

### Running tests

```bash
# Backend integration tests (pytest)
make test

# Lint backend + frontend
make lint
```

### Useful make targets

```
make help          # Show all targets
make setup         # Install all dependencies
make dev-backend   # Start backend dev server (port 8000)
make dev-frontend  # Start frontend dev server (port 5173)
make test          # Run backend tests (pytest)
make lint          # Lint backend (ruff) + frontend (eslint)
make build         # Build everything for production
make docker-build  # Build Docker images
make docker-up     # Start production stack (Caddy + backend)
make docker-down   # Stop production stack
make clean         # Remove build artifacts and node_modules
```

### Project layout for development

```
retroboard/
├── backend/           ← Python/FastAPI (managed by uv)
│   ├── app/           ← Application source
│   │   ├── main.py    ← FastAPI app entry point
│   │   ├── models.py  ← SQLAlchemy ORM models
│   │   ├── routers/   ← REST + WebSocket endpoints
│   │   ├── ws/        ← WebSocket connection manager
│   │   └── services/  ← Business logic
│   └── tests/         ← pytest integration tests
├── frontend/          ← React/TypeScript (Vite + shadcn/ui)
│   ├── src/
│   │   ├── components/    ← App components + shadcn ui/
│   │   ├── hooks/         ← useWebSocket
│   │   ├── store/         ← Zustand state management
│   │   ├── types/         ← TypeScript interfaces
│   │   ├── utils/         ← Helpers (localStorage, display names, sessions)
│   │   └── lib/utils.ts   ← shadcn cn() utility
│   └── vite.config.ts     ← Dev proxy config
├── Makefile           ← All dev/build/deploy commands
├── docker-compose.yml ← Production deployment
└── Caddyfile          ← Reverse proxy config
```

### Tech stack reference

| Area       | Tool             | Why                                      |
| ---------- | ---------------- | ---------------------------------------- |
| Backend    | FastAPI + uvicorn| Async Python, native WebSocket support   |
| Database   | SQLite + aiosqlite| Zero-config, single-file, async          |
| Pkg mgmt  | uv               | Fast Python package management           |
| Frontend   | React + Vite     | Fast HMR, TypeScript, optimised builds   |
| Styling    | shadcn/ui + Tailwind CSS | Accessible components, utility CSS |
| Kanban     | react-kanban-kit | Drag-and-drop board with custom rendering|
| State      | Zustand          | Lightweight React state management       |
| Realtime   | WebSockets       | Native FastAPI WS for live updates       |

### Production (Docker)

```bash
# Configure
cp .env.example .env
# Edit .env with your domain and secrets

# Build and run
make docker-build
make docker-up
```

## API Reference

### REST

| Method | Endpoint           | Description                    |
| ------ | ------------------ | ------------------------------ |
| POST   | `/api/boards`      | Create board (returns slug + master_token) |
| GET    | `/api/boards/:slug`| Get board state                |
| GET    | `/api/health`      | Health check                   |

### WebSocket

Connect: `ws://host/ws/{slug}?token={user_token}`

**Client → Server:**
- `add_card` — Add card to column (WRITING phase, requires active timer)
- `update_card` — Edit own card text (WRITING phase)
- `typing` — Typing indicator
- `merge_cards` — Merge two cards (GROUPING phase)
- `vote` / `unvote` — Cast/remove vote (VOTING phase)
- `clear_votes` — Remove all user's votes (VOTING phase)
- `add_action` / `update_action` — Manage action items (ACTIONS phase)
- `change_phase` — Transition phase (master only)
- `start_timer` / `stop_timer` — Timer control (master only)
- `set_display_name` — Set user's display name
- `configure_voting` — Set voting rules (master only, GROUPING phase)

**Server → Client:**
- `board_state` — Full board snapshot
- `card_added` / `card_updated` — Card changes (masked in WRITING)
- `cards_merged` — Merge result
- `phase_changed` — Phase transition
- `your_votes` — User's own votes
- `timer_update` / `timer_finished` / `timer_stopped` / `timer_started` — Timer events
- `action_added` / `action_updated` — Action item changes
- `participants_updated` — Live participant list

## License

MIT
