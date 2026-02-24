from datetime import datetime

from pydantic import BaseModel, Field


# ---------- Board ----------
class ColumnCreate(BaseModel):
    name: str
    position: int


class BoardCreate(BaseModel):
    name: str
    columns: list[ColumnCreate] = Field(
        default_factory=lambda: [
            ColumnCreate(name="Loved", position=0),
            ColumnCreate(name="Learned", position=1),
            ColumnCreate(name="Lacked", position=2),
            ColumnCreate(name="Longed For", position=3),
        ]
    )


class ColumnOut(BaseModel):
    id: str
    name: str
    position: int
    model_config = {"from_attributes": True}


class CardOut(BaseModel):
    id: str
    column_id: str
    text: str
    author_token: str
    merged_into_id: str | None = None
    position: int
    vote_count: int
    created_at: datetime
    model_config = {"from_attributes": True}


class ActionItemOut(BaseModel):
    id: str
    text: str
    position: int
    created_at: datetime
    model_config = {"from_attributes": True}


class BoardOut(BaseModel):
    id: str
    slug: str
    name: str
    phase: str
    timer_seconds: int | None = None
    timer_started_at: datetime | None = None
    votes_per_user: int
    allow_multi_vote: bool
    allow_self_vote: bool
    hide_authors: bool
    created_at: datetime
    columns: list[ColumnOut] = []
    cards: list[CardOut] = []
    action_items: list[ActionItemOut] = []
    model_config = {"from_attributes": True}


class BoardCreated(BaseModel):
    board: BoardOut
    master_token: str


# ---------- Voting config ----------
class VotingConfig(BaseModel):
    votes_per_user: int = 5
    allow_multi_vote: bool = False
    allow_self_vote: bool = True
