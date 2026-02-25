import uuid

from nanoid import generate as nanoid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import ActionItem, Board, Card, Column, Phase, Vote


_ALNUM = "abcdefghijklmnopqrstuvwxyz0123456789"


def _slug() -> str:
    slug = nanoid(size=8)
    if not slug[0].isalnum():
        slug = nanoid(alphabet=_ALNUM, size=1) + slug[1:]
    if not slug[-1].isalnum():
        slug = slug[:-1] + nanoid(alphabet=_ALNUM, size=1)
    return slug


async def create_board(db: AsyncSession, name: str, columns: list[dict]) -> Board:
    board = Board(
        id=str(uuid.uuid4()),
        slug=_slug(),
        name=name,
        board_master_token=str(uuid.uuid4()),
    )
    db.add(board)
    for col in columns:
        db.add(Column(
            id=str(uuid.uuid4()),
            board_id=board.id,
            name=col["name"],
            position=col["position"],
        ))
    await db.commit()
    # Reload with all relationships
    return await get_board(db, board.slug)


async def get_board(db: AsyncSession, slug: str) -> Board | None:
    # Expire all to ensure we get fresh data after mutations
    db.expire_all()
    stmt = (
        select(Board)
        .where(Board.slug == slug)
        .options(
            selectinload(Board.columns).selectinload(Column.cards),
            selectinload(Board.cards),
            selectinload(Board.action_items),
        )
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def change_phase(db: AsyncSession, board: Board, new_phase: Phase) -> Board:
    board.phase = new_phase
    board.timer_seconds = None
    board.timer_started_at = None
    await db.commit()
    await db.refresh(board)
    return board


async def update_voting_config(
    db: AsyncSession,
    board: Board,
    votes_per_user: int,
    allow_multi_vote: bool,
    allow_self_vote: bool,
) -> Board:
    board.votes_per_user = votes_per_user
    board.allow_multi_vote = allow_multi_vote
    board.allow_self_vote = allow_self_vote
    await db.commit()
    await db.refresh(board)
    return board


def mask_text(text: str) -> str:
    """Replace letters with X/x preserving case, spaces, and punctuation."""
    result = []
    for ch in text:
        if ch.isupper():
            result.append("X")
        elif ch.islower():
            result.append("x")
        elif ch.isdigit():
            result.append("0")
        else:
            result.append(ch)
    return "".join(result)


async def add_card(
    db: AsyncSession, board_id: str, column_id: str, text: str, author_token: str
) -> Card:
    # Determine position
    stmt = select(Card).where(Card.column_id == column_id, Card.merged_into_id.is_(None))
    result = await db.execute(stmt)
    existing = result.scalars().all()
    position = len(existing)

    card = Card(
        id=str(uuid.uuid4()),
        column_id=column_id,
        board_id=board_id,
        text=text,
        author_token=author_token,
        position=position,
    )
    db.add(card)
    await db.commit()
    await db.refresh(card)
    return card


async def update_card(db: AsyncSession, card_id: str, text: str) -> Card | None:
    stmt = select(Card).where(Card.id == card_id)
    result = await db.execute(stmt)
    card = result.scalar_one_or_none()
    if card is None:
        return None
    card.text = text
    await db.commit()
    await db.refresh(card)
    return card


async def merge_cards(db: AsyncSession, source_id: str, target_id: str) -> tuple[Card, Card] | None:
    source_stmt = select(Card).where(Card.id == source_id)
    target_stmt = select(Card).where(Card.id == target_id)
    source_result = await db.execute(source_stmt)
    target_result = await db.execute(target_stmt)
    source = source_result.scalar_one_or_none()
    target = target_result.scalar_one_or_none()
    if source is None or target is None:
        return None

    # Append source text to target with separator
    target.text = target.text + "\n───\n" + source.text
    source.merged_into_id = target.id
    await db.commit()
    await db.refresh(source)
    await db.refresh(target)
    return source, target


async def add_vote(
    db: AsyncSession, board: Board, card_id: str, user_token: str
) -> str | None:
    """Returns None on success, or an error string."""
    # Check vote budget
    stmt = select(Vote).where(Vote.board_id == board.id, Vote.user_token == user_token)
    result = await db.execute(stmt)
    user_votes = result.scalars().all()
    if len(user_votes) >= board.votes_per_user:
        return "No votes remaining"

    # Check multi-vote
    if not board.allow_multi_vote:
        already = any(v.card_id == card_id for v in user_votes)
        if already:
            return "Multiple votes on same card not allowed"

    # Check self-vote
    if not board.allow_self_vote:
        card_stmt = select(Card).where(Card.id == card_id)
        card_result = await db.execute(card_stmt)
        card = card_result.scalar_one_or_none()
        if card and card.author_token == user_token:
            return "Cannot vote on own card"

    vote = Vote(
        id=str(uuid.uuid4()),
        card_id=card_id,
        user_token=user_token,
        board_id=board.id,
    )
    db.add(vote)
    await db.commit()
    return None


async def remove_vote(
    db: AsyncSession, board_id: str, card_id: str, user_token: str
) -> bool:
    stmt = select(Vote).where(
        Vote.board_id == board_id,
        Vote.card_id == card_id,
        Vote.user_token == user_token,
    )
    result = await db.execute(stmt)
    vote = result.scalars().first()
    if vote is None:
        return False
    await db.delete(vote)
    await db.commit()
    return True


async def clear_user_votes(
    db: AsyncSession, board_id: str, user_token: str
) -> None:
    stmt = select(Vote).where(Vote.board_id == board_id, Vote.user_token == user_token)
    result = await db.execute(stmt)
    for vote in result.scalars().all():
        await db.delete(vote)
    await db.commit()


async def get_user_votes(db: AsyncSession, board_id: str, user_token: str) -> list[Vote]:
    stmt = select(Vote).where(Vote.board_id == board_id, Vote.user_token == user_token)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_vote_counts_by_user(db: AsyncSession, board_id: str) -> dict[str, int]:
    """Return {user_token: vote_count} for all users on this board."""
    stmt = select(Vote).where(Vote.board_id == board_id)
    result = await db.execute(stmt)
    counts: dict[str, int] = {}
    for v in result.scalars().all():
        counts[v.user_token] = counts.get(v.user_token, 0) + 1
    return counts


async def finalize_votes(db: AsyncSession, board: Board) -> list[Card]:
    """Compute vote counts, sort cards, transition to ACTIONS."""
    # Count votes per card
    stmt = select(Vote).where(Vote.board_id == board.id)
    result = await db.execute(stmt)
    all_votes = result.scalars().all()

    vote_counts: dict[str, int] = {}
    for v in all_votes:
        vote_counts[v.card_id] = vote_counts.get(v.card_id, 0) + 1

    # Update card vote_counts
    card_stmt = select(Card).where(
        Card.board_id == board.id, Card.merged_into_id.is_(None)
    )
    card_result = await db.execute(card_stmt)
    cards = list(card_result.scalars().all())

    for card in cards:
        card.vote_count = vote_counts.get(card.id, 0)

    # Sort by votes descending within each column
    from collections import defaultdict
    by_column: dict[str, list[Card]] = defaultdict(list)
    for card in cards:
        by_column[card.column_id].append(card)

    for col_cards in by_column.values():
        col_cards.sort(key=lambda c: c.vote_count, reverse=True)
        for i, card in enumerate(col_cards):
            card.position = i

    board.phase = Phase.ACTIONS
    board.timer_seconds = None
    board.timer_started_at = None
    await db.commit()
    return cards


async def ungroup_card(db: AsyncSession, card_id: str) -> tuple[Card, Card] | None:
    """Remove a card from its merged group, restoring it as a standalone card."""
    stmt = select(Card).where(Card.id == card_id)
    result = await db.execute(stmt)
    source = result.scalar_one_or_none()
    if source is None or source.merged_into_id is None:
        return None

    target_stmt = select(Card).where(Card.id == source.merged_into_id)
    target_result = await db.execute(target_stmt)
    target = target_result.scalar_one_or_none()
    if target is None:
        return None

    # Remove source's text contribution from the target's combined text
    sep = "\n───\n"
    needle = sep + source.text
    idx = target.text.find(needle)
    if idx >= 0:
        target.text = target.text[:idx] + target.text[idx + len(needle):]
    else:
        # Source text might be at the beginning (unlikely but handle it)
        needle = source.text + sep
        if target.text.startswith(needle):
            target.text = target.text[len(needle):]

    # Detach source from group
    source.merged_into_id = None

    # Place source at the end of its column's visible cards
    pos_stmt = select(Card).where(
        Card.column_id == source.column_id, Card.merged_into_id.is_(None)
    )
    pos_result = await db.execute(pos_stmt)
    source.position = len(pos_result.scalars().all())

    await db.commit()
    await db.refresh(source)
    await db.refresh(target)
    return source, target


async def add_action_item(db: AsyncSession, board_id: str, text: str) -> ActionItem:
    stmt = select(ActionItem).where(ActionItem.board_id == board_id)
    result = await db.execute(stmt)
    existing = result.scalars().all()

    item = ActionItem(
        id=str(uuid.uuid4()),
        board_id=board_id,
        text=text,
        position=len(existing),
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


async def update_action_item(db: AsyncSession, action_id: str, text: str) -> ActionItem | None:
    stmt = select(ActionItem).where(ActionItem.id == action_id)
    result = await db.execute(stmt)
    item = result.scalar_one_or_none()
    if item is None:
        return None
    item.text = text
    await db.commit()
    await db.refresh(item)
    return item
