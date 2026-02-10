from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas import BoardCreate, BoardCreated, BoardOut
from app.services.board_service import create_board, get_board

router = APIRouter(prefix="/boards", tags=["boards"])


@router.post("", response_model=BoardCreated)
async def create_board_endpoint(payload: BoardCreate, db: AsyncSession = Depends(get_db)):
    columns = [{"name": c.name, "position": c.position} for c in payload.columns]
    board = await create_board(db, payload.name, columns)
    return BoardCreated(
        board=BoardOut.model_validate(board),
        master_token=board.board_master_token,
    )


@router.get("/{slug}", response_model=BoardOut)
async def get_board_endpoint(slug: str, db: AsyncSession = Depends(get_db)):
    board = await get_board(db, slug)
    if board is None:
        raise HTTPException(status_code=404, detail="Board not found")
    return BoardOut.model_validate(board)
