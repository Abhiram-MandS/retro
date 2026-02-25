import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.models import Phase
from app.schemas import ActionItemOut, BoardOut, CardOut
from app.services.board_service import (
    add_action_item,
    add_card,
    add_vote,
    change_phase,
    clear_user_votes,
    finalize_votes,
    get_board,
    get_user_votes,
    get_vote_counts_by_user,
    mask_text,
    merge_cards,
    remove_vote,
    ungroup_card,
    update_action_item,
    update_card,
    update_voting_config,
)
from app.ws.manager import manager

router = APIRouter()

# In-memory timer tasks per board slug
_timer_tasks: dict[str, asyncio.Task] = {}


async def _timer_loop(slug: str, seconds: int) -> None:
    """Background coroutine that counts down and broadcasts timer updates."""
    remaining = seconds
    while remaining > 0:
        await manager.broadcast(slug, {"type": "timer_update", "data": {"remaining": remaining}})
        await asyncio.sleep(1)
        remaining -= 1

    await manager.broadcast(slug, {"type": "timer_finished", "data": {}})
    _timer_tasks.pop(slug, None)


async def _broadcast_participants(slug: str, db: AsyncSession | None = None, board=None) -> None:
    participants = manager.get_participants(slug)
    if db and board and board.phase == Phase.VOTING:
        vote_counts = await get_vote_counts_by_user(db, board.id)
        for p in participants:
            p["votes_used"] = vote_counts.get(p["token"], 0)
    await manager.broadcast(slug, {
        "type": "participants_updated",
        "data": {"participants": participants},
    })


async def _broadcast_board_state(slug: str, board, phase_only: bool = False) -> None:
    if phase_only:
        await manager.broadcast(slug, {
            "type": "phase_changed",
            "data": {"phase": board.phase.value if hasattr(board.phase, "value") else board.phase},
        })
    else:
        board_data = BoardOut.model_validate(board).model_dump(mode="json")
        await manager.broadcast(slug, {"type": "board_state", "data": board_data})


@router.websocket("/ws/{slug}")
async def websocket_endpoint(ws: WebSocket, slug: str, token: str = ""):
    if not token:
        await ws.close(code=4001, reason="Missing token")
        return

    async with async_session() as db:
        board = await get_board(db, slug)
    if board is None:
        await ws.close(code=4004, reason="Board not found")
        return

    await manager.connect(slug, token, ws)

    # Send initial board state
    try:
        async with async_session() as db:
            board = await get_board(db, slug)
            board_data = BoardOut.model_validate(board).model_dump(mode="json")

            # Mask cards if in WRITING phase
            if board.phase == Phase.WRITING:
                for card in board_data["cards"]:
                    if card["author_token"] != token and card["merged_into_id"] is None:
                        card["text"] = mask_text(card["text"])

            await ws.send_text(json.dumps({"type": "board_state", "data": board_data}))

            # Send current participants
            participants = manager.get_participants(slug)
            if board.phase == Phase.VOTING:
                vote_counts = await get_vote_counts_by_user(db, board.id)
                for p in participants:
                    p["votes_used"] = vote_counts.get(p["token"], 0)
            await ws.send_text(json.dumps({
                "type": "participants_updated",
                "data": {"participants": participants},
            }))

            # Send user's votes if in VOTING phase
            if board.phase == Phase.VOTING:
                votes = await get_user_votes(db, board.id, token)
                await ws.send_text(json.dumps({
                    "type": "your_votes",
                    "data": {"card_ids": [v.card_id for v in votes]},
                }))
    except WebSocketDisconnect:
        manager.disconnect(slug, token, ws)
        return

    # Notify others about the new participant
    async with async_session() as db:
        board = await get_board(db, slug)
        await _broadcast_participants(slug, db, board)

    try:
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            msg_type = msg.get("type")
            data = msg.get("data", {})

            if msg_type == "set_display_name":
                manager.set_display_name(slug, token, data.get("display_name", "Anonymous"))
                async with async_session() as db:
                    board = await get_board(db, slug)
                    await _broadcast_participants(slug, db, board)
                continue

            async with async_session() as db:
                board = await get_board(db, slug)
                if board is None:
                    break

                if msg_type == "add_card":
                    if board.phase != Phase.WRITING:
                        continue
                    card = await add_card(db, board.id, data["column_id"], data["text"], token)
                    card_out = CardOut.model_validate(card).model_dump(mode="json")
                    # Send real text to author
                    await manager.send_to_user(slug, token, {
                        "type": "card_added", "data": card_out,
                    })
                    # Send masked text to others
                    masked_out = {**card_out, "text": mask_text(card.text)}
                    await manager.broadcast(slug, {
                        "type": "card_added", "data": masked_out,
                    }, exclude_token=token)

                elif msg_type == "update_card":
                    if board.phase != Phase.WRITING:
                        continue
                    card = await update_card(db, data["card_id"], data["text"])
                    if card and card.author_token == token:
                        card_out = CardOut.model_validate(card).model_dump(mode="json")
                        await manager.send_to_user(slug, token, {
                            "type": "card_updated", "data": card_out,
                        })
                        masked_out = {**card_out, "text": mask_text(card.text)}
                        await manager.broadcast(slug, {
                            "type": "card_updated", "data": masked_out,
                        }, exclude_token=token)

                elif msg_type == "typing":
                    await manager.broadcast(slug, {
                        "type": "card_typing",
                        "data": {"column_id": data["column_id"], "user_token": token},
                    }, exclude_token=token)

                elif msg_type == "merge_cards":
                    if board.phase != Phase.GROUPING:
                        continue
                    result = await merge_cards(db, data["source_id"], data["target_id"])
                    if result:
                        source, target = result
                        await manager.broadcast(slug, {
                            "type": "cards_merged",
                            "data": {
                                "source_id": source.id,
                                "target_id": target.id,
                                "target_text": target.text,
                            },
                        })

                elif msg_type == "ungroup_card":
                    if board.phase != Phase.GROUPING:
                        continue
                    result = await ungroup_card(db, data["card_id"])
                    if result:
                        source, target = result
                        source_out = CardOut.model_validate(source).model_dump(mode="json")
                        target_out = CardOut.model_validate(target).model_dump(mode="json")
                        await manager.broadcast(slug, {
                            "type": "card_ungrouped",
                            "data": {
                                "source": source_out,
                                "target": target_out,
                            },
                        })

                elif msg_type == "drag_start":
                    if board.phase != Phase.GROUPING:
                        continue
                    card_id = data.get("card_id")
                    color = data.get("color")
                    if card_id and manager.start_drag(slug, token, card_id):
                        await manager.broadcast(slug, {
                            "type": "card_drag_started",
                            "data": {"card_id": card_id, "user_token": token, "color": color},
                        }, exclude_token=token)

                elif msg_type == "drag_end":
                    if board.phase != Phase.GROUPING:
                        continue
                    card_id = data.get("card_id")
                    if card_id:
                        manager.end_drag(slug, token, card_id)
                        await manager.broadcast(slug, {
                            "type": "card_drag_ended",
                            "data": {"card_id": card_id, "user_token": token},
                        }, exclude_token=token)
                        await manager.broadcast(slug, {
                            "type": "card_drag_over",
                            "data": {"card_id": None},
                        })

                elif msg_type == "drag_over":
                    if board.phase != Phase.GROUPING:
                        continue
                    target_card_id = data.get("card_id")
                    color = data.get("color")
                    await manager.broadcast(slug, {
                        "type": "card_drag_over",
                        "data": {"card_id": target_card_id, "color": color},
                    }, exclude_token=token)

                elif msg_type == "vote":
                    if board.phase != Phase.VOTING:
                        continue
                    error = await add_vote(db, board, data["card_id"], token)
                    votes = await get_user_votes(db, board.id, token)
                    await manager.send_to_user(slug, token, {
                        "type": "your_votes",
                        "data": {
                            "card_ids": [v.card_id for v in votes],
                            "error": error,
                        },
                    })
                    await _broadcast_participants(slug, db, board)

                elif msg_type == "unvote":
                    if board.phase != Phase.VOTING:
                        continue
                    await remove_vote(db, board.id, data["card_id"], token)
                    votes = await get_user_votes(db, board.id, token)
                    await manager.send_to_user(slug, token, {
                        "type": "your_votes",
                        "data": {"card_ids": [v.card_id for v in votes]},
                    })
                    await _broadcast_participants(slug, db, board)

                elif msg_type == "clear_votes":
                    if board.phase != Phase.VOTING:
                        continue
                    await clear_user_votes(db, board.id, token)
                    await manager.send_to_user(slug, token, {
                        "type": "your_votes",
                        "data": {"card_ids": []},
                    })
                    await _broadcast_participants(slug, db, board)

                elif msg_type == "reaction":
                    if board.phase != Phase.ACTIONS:
                        continue
                    emoji = data.get("emoji", "")
                    if emoji:
                        await manager.broadcast(slug, {
                            "type": "reaction",
                            "data": {"emoji": emoji, "token": token},
                        })

                elif msg_type == "add_action":
                    if board.phase not in (Phase.GROUPING, Phase.VOTING, Phase.ACTIONS):
                        continue
                    item = await add_action_item(db, board.id, data["text"])
                    await manager.broadcast(slug, {
                        "type": "action_added",
                        "data": ActionItemOut.model_validate(item).model_dump(mode="json"),
                    })

                elif msg_type == "update_action":
                    if board.phase not in (Phase.GROUPING, Phase.VOTING, Phase.ACTIONS):
                        continue
                    item = await update_action_item(db, data["action_id"], data["text"])
                    if item:
                        await manager.broadcast(slug, {
                            "type": "action_updated",
                            "data": ActionItemOut.model_validate(item).model_dump(mode="json"),
                        })

                # --- Board master commands ---
                elif msg_type == "update_hide_authors":
                    if data.get("master_token") != board.board_master_token:
                        continue
                    board.hide_authors = bool(data.get("hide_authors", True))
                    await db.commit()
                    await manager.broadcast(slug, {
                        "type": "hide_authors_updated",
                        "data": {"hide_authors": board.hide_authors},
                    })

                elif msg_type == "change_phase":
                    if data.get("master_token") != board.board_master_token:
                        continue
                    new_phase = Phase(data["phase"])

                    # Clear all drag locks when leaving GROUPING
                    if board.phase == Phase.GROUPING and new_phase != Phase.GROUPING:
                        manager._dragging.pop(slug, None)

                    if new_phase == Phase.VOTING:
                        # Apply voting config if provided
                        cfg = data.get("voting_config", {})
                        if cfg:
                            await update_voting_config(
                                db, board,
                                cfg.get("votes_per_user", board.votes_per_user),
                                cfg.get("allow_multi_vote", board.allow_multi_vote),
                                cfg.get("allow_self_vote", board.allow_self_vote),
                            )

                    if new_phase == Phase.ACTIONS:
                        cards = await finalize_votes(db, board)
                        board = await get_board(db, slug)
                    else:
                        board = await change_phase(db, board, new_phase)
                        board = await get_board(db, slug)

                    # Cancel any ongoing timer
                    if slug in _timer_tasks:
                        _timer_tasks[slug].cancel()
                        del _timer_tasks[slug]
                    if board.timer_started_at is not None:
                        board.timer_seconds = None
                        board.timer_started_at = None
                        await db.commit()
                        await manager.broadcast(slug, {"type": "timer_stopped", "data": {}})

                    await _broadcast_board_state(slug, board)

                elif msg_type == "start_timer":
                    if data.get("master_token") != board.board_master_token:
                        continue
                    seconds = data.get("seconds", 300)
                    board.timer_seconds = seconds
                    board.timer_started_at = datetime.now(timezone.utc)
                    await db.commit()

                    # Cancel existing timer
                    if slug in _timer_tasks:
                        _timer_tasks[slug].cancel()
                    _timer_tasks[slug] = asyncio.create_task(_timer_loop(slug, seconds))
                    await manager.broadcast(slug, {"type": "timer_started", "data": {"seconds": seconds}})

                elif msg_type == "stop_timer":
                    if data.get("master_token") != board.board_master_token:
                        continue
                    if slug in _timer_tasks:
                        _timer_tasks[slug].cancel()
                        del _timer_tasks[slug]
                    board.timer_seconds = None
                    board.timer_started_at = None
                    await db.commit()
                    await manager.broadcast(slug, {"type": "timer_stopped", "data": {}})

    except WebSocketDisconnect:
        pass
    finally:
        # Release any drag locks held by this user
        released = manager.release_user_drags(slug, token)
        for card_id in released:
            await manager.broadcast(slug, {
                "type": "card_drag_ended",
                "data": {"card_id": card_id, "user_token": token},
            })
        manager.disconnect(slug, token, ws)
        async with async_session() as db:
            board = await get_board(db, slug)
            await _broadcast_participants(slug, db, board)
