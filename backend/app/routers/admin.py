from datetime import datetime, timezone
from math import ceil

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import ActionItem, Board, Card
from app.services.auth_service import (
    SESSION_COOKIE_NAME,
    authenticate_admin,
    create_admin_session,
    delete_admin_session,
    get_admin_by_session_token,
)

router = APIRouter(prefix="/admin", tags=["admin"])
templates = Jinja2Templates(directory="app/templates")


def _to_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _safe_next(next_path: str | None) -> str:
    if not next_path:
        return "/admin/boards"
    if not next_path.startswith("/") or next_path.startswith("//"):
        return "/admin/boards"
    return next_path


def _render_login(
    request: Request,
    next_path: str = "/admin/boards",
    error: str | None = None,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="admin_login.html",
        context={
            "next_path": _safe_next(next_path),
            "error": error,
        },
    )


@router.get("/login", response_class=HTMLResponse)
async def admin_login_page(
    request: Request,
    next: str = "/admin/boards",
    db: AsyncSession = Depends(get_db),
):
    user = await get_admin_by_session_token(
        db,
        request.cookies.get(SESSION_COOKIE_NAME),
    )
    if user is not None:
        return RedirectResponse(url="/admin/boards", status_code=303)
    return _render_login(request, next_path=next)


@router.post("/login", response_class=HTMLResponse)
async def admin_login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    next_path: str = Form("/admin/boards"),
    db: AsyncSession = Depends(get_db),
):
    user = await authenticate_admin(db, username=username, password=password)
    if user is None:
        return _render_login(
            request,
            next_path=next_path,
            error="Invalid credentials.",
        )

    token = await create_admin_session(db, user.id)
    response = RedirectResponse(url=_safe_next(next_path), status_code=303)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24,
        secure=request.url.scheme == "https",
    )
    return response


@router.post("/logout")
async def admin_logout(request: Request, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    await delete_admin_session(db, token)
    response = RedirectResponse(url="/admin/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response


@router.get("/boards", response_class=HTMLResponse)
async def admin_boards_page(
    request: Request,
    page: int = 1,
    per_page: int = 20,
    db: AsyncSession = Depends(get_db),
):
    user = await get_admin_by_session_token(
        db,
        request.cookies.get(SESSION_COOKIE_NAME),
    )
    if user is None:
        return _render_login(
            request=request,
            next_path=str(request.url.path),
        )

    per_page = max(1, min(per_page, 100))
    page = max(1, page)

    total_stmt = select(func.count(Board.id))
    total_result = await db.execute(total_stmt)
    total_count = int(total_result.scalar_one() or 0)
    total_pages = max(1, ceil(total_count / per_page))
    if page > total_pages:
        page = total_pages

    card_count_subq = (
        select(func.count(Card.id))
        .where(Card.board_id == Board.id)
        .correlate(Board)
        .scalar_subquery()
    )
    latest_card_subq = (
        select(func.max(Card.created_at))
        .where(Card.board_id == Board.id)
        .correlate(Board)
        .scalar_subquery()
    )
    latest_action_subq = (
        select(func.max(ActionItem.created_at))
        .where(ActionItem.board_id == Board.id)
        .correlate(Board)
        .scalar_subquery()
    )
    last_activity_expr = func.max(
        Board.created_at,
        func.coalesce(latest_card_subq, Board.created_at),
        func.coalesce(latest_action_subq, Board.created_at),
    ).label("last_activity_at")

    stmt = (
        select(
            Board.created_at,
            Board.name,
            Board.slug,
            Board.phase,
            card_count_subq.label("card_count"),
            last_activity_expr,
        )
        .order_by(Board.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    result = await db.execute(stmt)
    rows = result.all()

    boards = []
    for row in rows:
        boards.append(
            {
                "created_at": _to_utc(row.created_at),
                "name": row.name,
                "slug": row.slug,
                "phase": row.phase.value if hasattr(row.phase, "value") else row.phase,
                "card_count": int(row.card_count or 0),
                "last_activity_at": _to_utc(row.last_activity_at),
            }
        )

    return templates.TemplateResponse(
        request=request,
        name="admin_boards.html",
        context={
            "boards": boards,
            "page": page,
            "per_page": per_page,
            "total_pages": total_pages,
            "total_count": total_count,
        },
    )
