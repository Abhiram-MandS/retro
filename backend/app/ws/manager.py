import json
from collections import defaultdict

from fastapi import WebSocket


class ConnectionManager:
    """Manages WebSocket connections per board slug."""

    def __init__(self) -> None:
        # board_slug -> list of (user_token, websocket)
        self._connections: dict[str, list[tuple[str, WebSocket]]] = defaultdict(list)
        # board_slug -> { user_token: display_name }
        self._display_names: dict[str, dict[str, str]] = defaultdict(dict)
        # board_slug -> { card_id: user_token } — cards currently being dragged
        self._dragging: dict[str, dict[str, str]] = defaultdict(dict)

    async def connect(self, slug: str, user_token: str, ws: WebSocket) -> None:
        await ws.accept()
        self._connections[slug].append((user_token, ws))

    def disconnect(self, slug: str, user_token: str, ws: WebSocket) -> None:
        conns = self._connections[slug]
        self._connections[slug] = [
            (t, w) for t, w in conns if not (t == user_token and w is ws)
        ]
        if not self._connections[slug]:
            del self._connections[slug]
            self._display_names.pop(slug, None)
            self._dragging.pop(slug, None)
        else:
            # Remove display name only if user has no remaining connections
            still_connected = any(t == user_token for t, _ in self._connections[slug])
            if not still_connected:
                self._display_names[slug].pop(user_token, None)
                # Release any drag locks held by this user
                self._dragging[slug] = {
                    cid: tok for cid, tok in self._dragging[slug].items() if tok != user_token
                }

    def set_display_name(self, slug: str, user_token: str, name: str) -> None:
        self._display_names[slug][user_token] = name

    def start_drag(self, slug: str, user_token: str, card_id: str) -> bool:
        """Mark a card as being dragged. Returns False if already locked by another user."""
        current = self._dragging[slug].get(card_id)
        if current and current != user_token:
            return False
        self._dragging[slug][card_id] = user_token
        return True

    def end_drag(self, slug: str, user_token: str, card_id: str) -> None:
        """Release a drag lock on a card."""
        if self._dragging[slug].get(card_id) == user_token:
            del self._dragging[slug][card_id]

    def get_dragged_cards(self, slug: str) -> dict[str, str]:
        """Return {card_id: user_token} for all cards being dragged."""
        return dict(self._dragging.get(slug, {}))

    def release_user_drags(self, slug: str, user_token: str) -> list[str]:
        """Release all drag locks for a user. Returns list of released card IDs."""
        released = [cid for cid, tok in self._dragging[slug].items() if tok == user_token]
        for cid in released:
            del self._dragging[slug][cid]
        return released

    def get_participants(self, slug: str) -> list[dict[str, str]]:
        seen: set[str] = set()
        participants: list[dict[str, str]] = []
        for token, _ in self._connections.get(slug, []):
            if token not in seen:
                seen.add(token)
                participants.append({
                    "token": token,
                    "display_name": self._display_names.get(slug, {}).get(token, "Anonymous"),
                })
        return participants

    async def broadcast(self, slug: str, message: dict, exclude_token: str | None = None) -> None:
        conns = list(self._connections.get(slug, []))
        for token, ws in conns:
            if exclude_token and token == exclude_token:
                continue
            try:
                await ws.send_text(json.dumps(message))
            except Exception:
                self.disconnect(slug, token, ws)

    async def send_to_user(self, slug: str, user_token: str, message: dict) -> None:
        conns = list(self._connections.get(slug, []))
        for token, ws in conns:
            if token == user_token:
                try:
                    await ws.send_text(json.dumps(message))
                except Exception:
                    self.disconnect(slug, token, ws)

    def get_connection_count(self, slug: str) -> int:
        return len(self._connections.get(slug, []))


manager = ConnectionManager()
