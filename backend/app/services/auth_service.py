import asyncio
import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import AdminSession, User

PASSWORD_ITERATIONS = 200_000
DUMMY_PASSWORD_HASH = (
    "pbkdf2_sha256$200000$Y29uc3RhbnRfdGltZV9zYWx0$"
    "r7X86tyj8fKY7AW4K2fRymgkc3Vuy5kF4tqKIF6TQKQ="
)
SESSION_COOKIE_NAME = "retro_admin_session"
SESSION_TTL_HOURS = 24


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    digest_b64 = base64.b64encode(digest).decode("ascii")
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt_b64}${digest_b64}"


def verify_password(password: str, encoded_hash: str) -> bool:
    try:
        algo, iterations_str, salt_b64, expected_b64 = encoded_hash.split("$", 3)
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    try:
        iterations = int(iterations_str)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(expected_b64)
    except (ValueError, TypeError):
        return False
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(digest, expected)


async def verify_password_with_fixed_delay(password: str, encoded_hash: str) -> bool:
    verify_task = asyncio.to_thread(verify_password, password, encoded_hash)
    sleep_task = asyncio.sleep(1)
    verified, _ = await asyncio.gather(verify_task, sleep_task)
    return bool(verified)


async def authenticate_admin(db: AsyncSession, username: str, password: str) -> User | None:
    stmt = select(User).where(User.username == username)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    password_hash = user.password_hash if user else DUMMY_PASSWORD_HASH
    valid_password = await verify_password_with_fixed_delay(password, password_hash)
    if not valid_password or user is None or not user.is_admin:
        return None
    return user


async def create_admin_session(db: AsyncSession, user_id: str) -> str:
    await db.execute(
        delete(AdminSession).where(
            AdminSession.expires_at <= datetime.now(timezone.utc)
        )
    )

    token = secrets.token_urlsafe(32)
    session = AdminSession(
        user_id=user_id,
        token=token,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=SESSION_TTL_HOURS),
    )
    db.add(session)
    await db.commit()
    return token


async def get_admin_by_session_token(db: AsyncSession, token: str | None) -> User | None:
    if not token:
        return None
    stmt = (
        select(AdminSession)
        .options(selectinload(AdminSession.user))
        .where(
            AdminSession.token == token,
            AdminSession.expires_at > datetime.now(timezone.utc),
        )
    )
    result = await db.execute(stmt)
    session = result.scalar_one_or_none()
    if session is None or not session.user.is_admin:
        return None
    return session.user


async def delete_admin_session(db: AsyncSession, token: str | None) -> None:
    if not token:
        return
    await db.execute(delete(AdminSession).where(AdminSession.token == token))
    await db.commit()
