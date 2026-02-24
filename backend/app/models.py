import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum as PyEnum

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Phase(str, PyEnum):
    WRITING = "WRITING"
    GROUPING = "GROUPING"
    VOTING = "VOTING"
    ACTIONS = "ACTIONS"


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _session_expires_at() -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=24)


class Board(Base):
    __tablename__ = "boards"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    slug: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    phase: Mapped[Phase] = mapped_column(Enum(Phase), default=Phase.WRITING)
    timer_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timer_started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    votes_per_user: Mapped[int] = mapped_column(Integer, default=5)
    allow_multi_vote: Mapped[bool] = mapped_column(Boolean, default=False)
    allow_self_vote: Mapped[bool] = mapped_column(Boolean, default=True)
    hide_authors: Mapped[bool] = mapped_column(Boolean, default=True)
    board_master_token: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    columns: Mapped[list["Column"]] = relationship(
        back_populates="board", cascade="all, delete-orphan", order_by="Column.position"
    )
    cards: Mapped[list["Card"]] = relationship(
        back_populates="board", cascade="all, delete-orphan", order_by="Card.position"
    )
    votes: Mapped[list["Vote"]] = relationship(
        back_populates="board", cascade="all, delete-orphan"
    )
    action_items: Mapped[list["ActionItem"]] = relationship(
        back_populates="board", cascade="all, delete-orphan", order_by="ActionItem.position"
    )


class Column(Base):
    __tablename__ = "columns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    board_id: Mapped[str] = mapped_column(ForeignKey("boards.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))
    position: Mapped[int] = mapped_column(Integer)

    board: Mapped["Board"] = relationship(back_populates="columns")
    cards: Mapped[list["Card"]] = relationship(
        back_populates="column", cascade="all, delete-orphan", order_by="Card.position"
    )


class Card(Base):
    __tablename__ = "cards"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    column_id: Mapped[str] = mapped_column(ForeignKey("columns.id", ondelete="CASCADE"))
    board_id: Mapped[str] = mapped_column(ForeignKey("boards.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    author_token: Mapped[str] = mapped_column(String(36))
    merged_into_id: Mapped[str | None] = mapped_column(
        ForeignKey("cards.id", ondelete="SET NULL"), nullable=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)
    vote_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    column: Mapped["Column"] = relationship(back_populates="cards")
    board: Mapped["Board"] = relationship(back_populates="cards")
    votes: Mapped[list["Vote"]] = relationship(
        back_populates="card", cascade="all, delete-orphan"
    )
    merged_children: Mapped[list["Card"]] = relationship(
        back_populates="merged_into", remote_side=[merged_into_id],
        foreign_keys=[merged_into_id],
    )
    merged_into: Mapped["Card | None"] = relationship(
        back_populates="merged_children", remote_side=[id],
        foreign_keys=[merged_into_id],
    )


class Vote(Base):
    __tablename__ = "votes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"))
    user_token: Mapped[str] = mapped_column(String(36))
    board_id: Mapped[str] = mapped_column(ForeignKey("boards.id", ondelete="CASCADE"))

    card: Mapped["Card"] = relationship(back_populates="votes")
    board: Mapped["Board"] = relationship(back_populates="votes")


class ActionItem(Base):
    __tablename__ = "action_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    board_id: Mapped[str] = mapped_column(ForeignKey("boards.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text, default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    board: Mapped["Board"] = relationship(back_populates="action_items")


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    username: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(1024))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    sessions: Mapped[list["AdminSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class AdminSession(Base):
    __tablename__ = "admin_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, default=_session_expires_at, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    user: Mapped["User"] = relationship(back_populates="sessions")
