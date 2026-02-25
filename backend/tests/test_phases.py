import json

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from starlette.testclient import TestClient

from app.database import get_db
from app.main import app
from app.models import Base


@pytest.fixture
def tc(tmp_path):
    """File-based SQLite DB, patched app, yields TestClient."""
    db_path = tmp_path / "test.db"
    db_url = f"sqlite+aiosqlite:///{db_path}"

    engine = create_async_engine(
        db_url, echo=False,
        connect_args={"check_same_thread": False},
    )

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    import app.routers.ws as ws_module
    original_ws_session = ws_module.async_session
    ws_module.async_session = session_factory

    # Patch the engine used by lifespan to create tables
    import app.database as db_module
    original_engine = db_module.engine
    db_module.engine = engine

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    ws_module.async_session = original_ws_session
    db_module.engine = original_engine


def _create_board(tc, name="Test Retro"):
    resp = tc.post("/api/boards", json={"name": name})
    data = resp.json()
    return data["board"]["slug"], data["master_token"], data["board"]


def _drain_participants(ws):
    """Consume participants_updated messages after WS connect."""
    # After connect: participants_updated (to self) + participants_updated (broadcast)
    for _ in range(2):
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "participants_updated"


def _recv_skip_participants(ws):
    """Receive next WS message, skipping any participants_updated."""
    while True:
        msg = json.loads(ws.receive_text())
        if msg["type"] != "participants_updated":
            return msg


def _ws_init(ws, voting=False):
    """Receive board_state + drain init messages. Returns board_state data."""
    msg = json.loads(ws.receive_text())
    assert msg["type"] == "board_state"
    ws.receive_text()  # participants_updated (direct)
    if voting:
        ws.receive_text()  # your_votes
    ws.receive_text()  # participants_updated (broadcast)
    return msg["data"]


def _advance_to_phase(tc, slug, master_token, target_phase, voting_config=None):
    """Helper to advance board through phases up to target_phase."""
    phase_order = ["WRITING", "GROUPING", "VOTING", "ACTIONS"]
    target_idx = phase_order.index(target_phase)
    with tc.websocket_connect(f"/ws/{slug}?token=phase_advancer") as ws:
        _ws_init(ws)
        for phase in phase_order[1:target_idx + 1]:
            msg_data = {"phase": phase, "master_token": master_token}
            if phase == "VOTING" and voting_config:
                msg_data["voting_config"] = voting_config
            ws.send_text(json.dumps({"type": "change_phase", "data": msg_data}))
            # Drain timer_stopped if present, then board_state
            msg = json.loads(ws.receive_text())
            if msg["type"] == "timer_stopped":
                ws.receive_text()  # board_state


def _start_writing_timer(tc, slug, master_token):
    """Start the writing phase timer so cards can be added."""
    with tc.websocket_connect(f"/ws/{slug}?token=timer_starter") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "start_timer",
            "data": {"master_token": master_token, "seconds": 300},
        }))
        ws.receive_text()  # timer_started


# ---- Writing Phase Tests ----

def test_add_card_via_ws(tc):
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)

        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Great teamwork!"},
        }))

        msg = json.loads(ws.receive_text())
        assert msg["type"] == "card_added"
        assert msg["data"]["text"] == "Great teamwork!"
        assert msg["data"]["column_id"] == col_id


def test_card_text_masked_for_others(tc):
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    # User1 adds a card
    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws1:
        _ws_init(ws1)
        ws1.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Hello World"},
        }))
        ws1.receive_text()  # card_added for author

    # User2 connects and should see masked text
    with tc.websocket_connect(f"/ws/{slug}?token=user2") as ws2:
        data = _ws_init(ws2)
        cards = data["cards"]
        assert len(cards) == 1
        assert cards[0]["text"] == "Xxxxx Xxxxx"


def test_card_visible_to_author(tc):
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws1:
        _ws_init(ws1)
        ws1.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "My Secret Card"},
        }))
        ws1.receive_text()

    # Reconnect — author should see real text
    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws1:
        data = _ws_init(ws1)
        cards = data["cards"]
        assert len(cards) == 1
        assert cards[0]["text"] == "My Secret Card"


# ---- Phase Transition Tests ----

def test_phase_transition_writing_to_grouping(tc):
    slug, master_token, board = _create_board(tc)

    with tc.websocket_connect(f"/ws/{slug}?token=master") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "change_phase",
            "data": {"phase": "GROUPING", "master_token": master_token},
        }))
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "board_state"
        assert msg["data"]["phase"] == "GROUPING"


def test_phase_transition_requires_master_token(tc):
    slug, master_token, board = _create_board(tc)

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "change_phase",
            "data": {"phase": "GROUPING", "master_token": "wrong-token"},
        }))
        # No response expected; verify via REST
    resp = tc.get(f"/api/boards/{slug}")
    assert resp.json()["phase"] == "WRITING"


# ---- Grouping Phase Tests ----

def test_merge_cards_in_grouping(tc):
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    # Add two cards
    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Card A"},
        }))
        card_a = json.loads(ws.receive_text())["data"]
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Card B"},
        }))
        card_b = json.loads(ws.receive_text())["data"]

    # Transition to GROUPING
    with tc.websocket_connect(f"/ws/{slug}?token=master") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "change_phase",
            "data": {"phase": "GROUPING", "master_token": master_token},
        }))
        msg = json.loads(ws.receive_text())
        if msg["type"] == "timer_stopped":
            ws.receive_text()  # board_state

        ws.send_text(json.dumps({
            "type": "merge_cards",
            "data": {"source_id": card_a["id"], "target_id": card_b["id"]},
        }))
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "cards_merged"
        assert msg["data"]["source_id"] == card_a["id"]
        assert msg["data"]["target_id"] == card_b["id"]
        assert "Card A" in msg["data"]["target_text"]


def test_merge_not_allowed_in_writing(tc):
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Card A"},
        }))
        card_a = json.loads(ws.receive_text())["data"]
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Card B"},
        }))
        card_b = json.loads(ws.receive_text())["data"]
        # Try merge in WRITING — should be ignored
        ws.send_text(json.dumps({
            "type": "merge_cards",
            "data": {"source_id": card_a["id"], "target_id": card_b["id"]},
        }))

    resp = tc.get(f"/api/boards/{slug}")
    cards = [c for c in resp.json()["cards"] if c["merged_into_id"] is None]
    assert len(cards) == 2


def test_ungroup_card_in_grouping(tc):
    """Ungrouping a merged card restores it as a standalone card."""
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    # Add two cards
    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Card A"},
        }))
        card_a = json.loads(ws.receive_text())["data"]
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Card B"},
        }))
        card_b = json.loads(ws.receive_text())["data"]

    # Transition to GROUPING, merge, then ungroup
    with tc.websocket_connect(f"/ws/{slug}?token=master") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "change_phase",
            "data": {"phase": "GROUPING", "master_token": master_token},
        }))
        msg = json.loads(ws.receive_text())
        if msg["type"] == "timer_stopped":
            ws.receive_text()  # board_state

        # Merge A into B
        ws.send_text(json.dumps({
            "type": "merge_cards",
            "data": {"source_id": card_a["id"], "target_id": card_b["id"]},
        }))
        merge_msg = json.loads(ws.receive_text())
        assert merge_msg["type"] == "cards_merged"

        # Ungroup A from B
        ws.send_text(json.dumps({
            "type": "ungroup_card",
            "data": {"card_id": card_a["id"]},
        }))
        ungroup_msg = json.loads(ws.receive_text())
        assert ungroup_msg["type"] == "card_ungrouped"
        assert ungroup_msg["data"]["source"]["id"] == card_a["id"]
        assert ungroup_msg["data"]["source"]["merged_into_id"] is None
        assert ungroup_msg["data"]["target"]["id"] == card_b["id"]
        # Target text should no longer contain Card A's text
        assert "Card A" not in ungroup_msg["data"]["target"]["text"]
        assert "Card B" in ungroup_msg["data"]["target"]["text"]

    # Verify via REST
    resp = tc.get(f"/api/boards/{slug}")
    visible = [c for c in resp.json()["cards"] if c["merged_into_id"] is None]
    assert len(visible) == 2


def test_ungroup_not_allowed_in_writing(tc):
    """Ungroup should be ignored when the board is in WRITING phase."""
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    # Add two cards and merge them in GROUPING
    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Card X"},
        }))
        card_x = json.loads(ws.receive_text())["data"]
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Card Y"},
        }))
        card_y = json.loads(ws.receive_text())["data"]

    # Try ungroup in WRITING — should be ignored
    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "ungroup_card",
            "data": {"card_id": card_x["id"]},
        }))

    # Cards should remain as-is (both still visible, nothing changed)
    resp = tc.get(f"/api/boards/{slug}")
    visible = [c for c in resp.json()["cards"] if c["merged_into_id"] is None]
    assert len(visible) == 2


def test_ungroup_nonmerged_card_no_op(tc):
    """Ungrouping a card that isn't merged should be a no-op."""
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Solo card"},
        }))
        card = json.loads(ws.receive_text())["data"]

        # Advance to GROUPING in the same connection
        ws.send_text(json.dumps({
            "type": "change_phase",
            "data": {"phase": "GROUPING", "master_token": master_token},
        }))
        msg = json.loads(ws.receive_text())
        if msg["type"] == "timer_stopped":
            ws.receive_text()  # board_state

        # Try ungroup on a card that was never merged — should be a no-op
        ws.send_text(json.dumps({
            "type": "ungroup_card",
            "data": {"card_id": card["id"]},
        }))

    # Verify via REST that nothing changed
    resp = tc.get(f"/api/boards/{slug}")
    visible = [c for c in resp.json()["cards"] if c["merged_into_id"] is None]
    assert len(visible) == 1
    assert visible[0]["text"] == "Solo card"


# ---- Voting Phase Tests ----

def test_voting_basic(tc):
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Good stuff"},
        }))
        card = json.loads(ws.receive_text())["data"]

    _advance_to_phase(tc, slug, master_token, "VOTING")

    with tc.websocket_connect(f"/ws/{slug}?token=user2") as ws:
        _ws_init(ws, voting=True)

        ws.send_text(json.dumps({
            "type": "vote", "data": {"card_id": card["id"]},
        }))
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "your_votes"
        assert card["id"] in msg["data"]["card_ids"]
        assert msg["data"].get("error") is None


def test_voting_no_multi_vote(tc):
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Card"},
        }))
        card = json.loads(ws.receive_text())["data"]

    _advance_to_phase(tc, slug, master_token, "VOTING")

    with tc.websocket_connect(f"/ws/{slug}?token=user2") as ws:
        _ws_init(ws, voting=True)

        ws.send_text(json.dumps({
            "type": "vote", "data": {"card_id": card["id"]},
        }))
        msg1 = _recv_skip_participants(ws)
        assert msg1["data"].get("error") is None

        ws.send_text(json.dumps({
            "type": "vote", "data": {"card_id": card["id"]},
        }))
        msg2 = _recv_skip_participants(ws)
        assert msg2["data"]["error"] == "Multiple votes on same card not allowed"


def test_voting_self_vote_disallowed(tc):
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "My card"},
        }))
        card = json.loads(ws.receive_text())["data"]

    _advance_to_phase(tc, slug, master_token, "VOTING", voting_config={
        "votes_per_user": 5, "allow_multi_vote": False, "allow_self_vote": False,
    })

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws, voting=True)

        ws.send_text(json.dumps({
            "type": "vote", "data": {"card_id": card["id"]},
        }))
        msg = _recv_skip_participants(ws)
        assert msg["data"]["error"] == "Cannot vote on own card"


def test_vote_budget_exhaustion(tc):
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    card_ids = []
    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        for i in range(3):
            ws.send_text(json.dumps({
                "type": "add_card",
                "data": {"column_id": col_id, "text": f"Card {i}"},
            }))
            card = json.loads(ws.receive_text())["data"]
            card_ids.append(card["id"])

    _advance_to_phase(tc, slug, master_token, "VOTING", voting_config={
        "votes_per_user": 2, "allow_multi_vote": False, "allow_self_vote": True,
    })

    with tc.websocket_connect(f"/ws/{slug}?token=user2") as ws:
        _ws_init(ws, voting=True)

        for cid in card_ids[:2]:
            ws.send_text(json.dumps({
                "type": "vote", "data": {"card_id": cid},
            }))
            _recv_skip_participants(ws)

        ws.send_text(json.dumps({
            "type": "vote", "data": {"card_id": card_ids[2]},
        }))
        msg = _recv_skip_participants(ws)
        assert msg["data"]["error"] == "No votes remaining"


# ---- Actions Phase Tests ----

def test_finalize_votes_sorts_cards(tc):
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    card_ids = []
    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        for text in ["Low votes", "High votes"]:
            ws.send_text(json.dumps({
                "type": "add_card",
                "data": {"column_id": col_id, "text": text},
            }))
            card = json.loads(ws.receive_text())["data"]
            card_ids.append(card["id"])

    _advance_to_phase(tc, slug, master_token, "VOTING")

    # User2 votes on "High votes" card
    with tc.websocket_connect(f"/ws/{slug}?token=user2") as ws:
        _ws_init(ws, voting=True)
        ws.send_text(json.dumps({
            "type": "vote", "data": {"card_id": card_ids[1]},
        }))
        _recv_skip_participants(ws)

    # User3 also votes on "High votes"
    with tc.websocket_connect(f"/ws/{slug}?token=user3") as ws:
        _ws_init(ws, voting=True)
        ws.send_text(json.dumps({
            "type": "vote", "data": {"card_id": card_ids[1]},
        }))
        _recv_skip_participants(ws)

    # Finalize → ACTIONS
    with tc.websocket_connect(f"/ws/{slug}?token=master") as ws:
        _ws_init(ws, voting=True)
        ws.send_text(json.dumps({
            "type": "change_phase",
            "data": {"phase": "ACTIONS", "master_token": master_token},
        }))
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "board_state"
        assert msg["data"]["phase"] == "ACTIONS"

        visible_cards = [c for c in msg["data"]["cards"]
                         if c["merged_into_id"] is None and c["column_id"] == col_id]
        assert visible_cards[0]["vote_count"] >= visible_cards[-1]["vote_count"]
        assert visible_cards[0]["text"] == "High votes"


def test_action_items(tc):
    slug, master_token, board = _create_board(tc)

    # Advance to ACTIONS
    with tc.websocket_connect(f"/ws/{slug}?token=master") as ws:
        _ws_init(ws)
        for phase in ["GROUPING", "VOTING", "ACTIONS"]:
            ws.send_text(json.dumps({
                "type": "change_phase",
                "data": {"phase": phase, "master_token": master_token},
            }))
            ws.receive_text()

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)

        ws.send_text(json.dumps({
            "type": "add_action",
            "data": {"text": "Follow up on deployment"},
        }))
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "action_added"
        assert msg["data"]["text"] == "Follow up on deployment"
        action_id = msg["data"]["id"]

        ws.send_text(json.dumps({
            "type": "update_action",
            "data": {"action_id": action_id, "text": "Updated: Follow up on CI/CD"},
        }))
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "action_updated"
        assert msg["data"]["text"] == "Updated: Follow up on CI/CD"


# ---- Text Masking Tests ----

def test_mask_text():
    from app.services.board_service import mask_text

    assert mask_text("Hello World") == "Xxxxx Xxxxx"
    assert mask_text("abc DEF 123") == "xxx XXX 000"
    assert mask_text("It's great!") == "Xx'x xxxxx!"
    assert mask_text("") == ""


def test_unvote(tc):
    slug, master_token, board = _create_board(tc)
    col_id = board["columns"][0]["id"]
    _start_writing_timer(tc, slug, master_token)

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)
        ws.send_text(json.dumps({
            "type": "add_card",
            "data": {"column_id": col_id, "text": "Card"},
        }))
        card = json.loads(ws.receive_text())["data"]

    _advance_to_phase(tc, slug, master_token, "VOTING")

    with tc.websocket_connect(f"/ws/{slug}?token=user2") as ws:
        _ws_init(ws, voting=True)

        ws.send_text(json.dumps({
            "type": "vote", "data": {"card_id": card["id"]},
        }))
        msg = _recv_skip_participants(ws)
        assert card["id"] in msg["data"]["card_ids"]

        ws.send_text(json.dumps({
            "type": "unvote", "data": {"card_id": card["id"]},
        }))
        msg = _recv_skip_participants(ws)
        assert card["id"] not in msg["data"]["card_ids"]


# ---- Participant Tests ----

def test_participants_on_connect(tc):
    slug, master_token, board = _create_board(tc)

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        # board_state
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "board_state"

        # participants_updated (to self on connect)
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "participants_updated"
        participants = msg["data"]["participants"]
        assert len(participants) == 1
        assert participants[0]["token"] == "user1"
        assert participants[0]["display_name"] == "Anonymous"

        # participants_updated (broadcast after join)
        ws.receive_text()


def test_set_display_name(tc):
    slug, master_token, board = _create_board(tc)

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws:
        _ws_init(ws)

        ws.send_text(json.dumps({
            "type": "set_display_name",
            "data": {"display_name": "Alice"},
        }))
        msg = json.loads(ws.receive_text())
        assert msg["type"] == "participants_updated"
        participants = msg["data"]["participants"]
        assert len(participants) == 1
        assert participants[0]["display_name"] == "Alice"


def test_participants_multiple_users(tc):
    slug, master_token, board = _create_board(tc)

    with tc.websocket_connect(f"/ws/{slug}?token=user1") as ws1:
        _ws_init(ws1)

        ws1.send_text(json.dumps({
            "type": "set_display_name",
            "data": {"display_name": "Alice"},
        }))
        ws1.receive_text()  # participants_updated

        with tc.websocket_connect(f"/ws/{slug}?token=user2") as ws2:
            _ws_init(ws2)

            ws2.send_text(json.dumps({
                "type": "set_display_name",
                "data": {"display_name": "Bob"},
            }))
            msg = json.loads(ws2.receive_text())
            assert msg["type"] == "participants_updated"
            participants = msg["data"]["participants"]
            tokens = {p["token"] for p in participants}
            assert "user1" in tokens
            assert "user2" in tokens
            names = {p["display_name"] for p in participants}
            assert "Alice" in names
            assert "Bob" in names
