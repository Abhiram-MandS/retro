import time

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import User
from app.services.auth_service import hash_password


async def _create_admin_user(db_engine, username: str, password: str) -> None:
    session_factory = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        session.add(
            User(
                username=username,
                password_hash=hash_password(password),
                is_admin=True,
            )
        )
        await session.commit()


@pytest.mark.asyncio
async def test_admin_boards_requires_login(client):
    resp = await client.get("/admin/boards")
    assert resp.status_code == 200
    assert "Admin Login" in resp.text
    assert "Reset password" not in resp.text
    assert "Register" not in resp.text


@pytest.mark.asyncio
async def test_admin_login_takes_around_one_second_even_when_user_missing(client):
    started = time.perf_counter()
    resp = await client.post(
        "/admin/login",
        data={
            "username": "missing-admin",
            "password": "wrong-password",
            "next_path": "/admin/boards",
        },
    )
    elapsed = time.perf_counter() - started
    assert resp.status_code == 200
    assert elapsed >= 0.95


@pytest.mark.asyncio
async def test_admin_can_login_and_view_paginated_boards(client, db_engine):
    await _create_admin_user(db_engine, username="admin", password="admin123")

    for i in range(21):
        create_resp = await client.post("/api/boards", json={"name": f"Board {i}"})
        assert create_resp.status_code == 200

    login_resp = await client.post(
        "/admin/login",
        data={
            "username": "admin",
            "password": "admin123",
            "next_path": "/admin/boards",
        },
    )
    assert login_resp.status_code == 303
    cookies = login_resp.cookies

    page_1_resp = await client.get("/admin/boards?page=1&per_page=20", cookies=cookies)
    assert page_1_resp.status_code == 200
    assert "Board 20" in page_1_resp.text
    assert "Board 0" not in page_1_resp.text
    assert "Page 1 / 2" in page_1_resp.text
    assert "Current Phase" in page_1_resp.text
    assert "Last Activity" in page_1_resp.text

    page_2_resp = await client.get("/admin/boards?page=2&per_page=20", cookies=cookies)
    assert page_2_resp.status_code == 200
    assert "Board 0" in page_2_resp.text
