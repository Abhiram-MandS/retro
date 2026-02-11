import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.database import async_session, engine
from app.models import Base, User
from app.services.auth_service import hash_password


async def migrate_admin_user(username: str, password: str) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as session:
        stmt = select(User).where(User.username == username)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        password_hash = hash_password(password)

        if user is None:
            session.add(
                User(
                    username=username,
                    password_hash=password_hash,
                    is_admin=True,
                )
            )
            action = "created"
        else:
            user.password_hash = password_hash
            user.is_admin = True
            action = "updated"

        await session.commit()
        print(f"Admin user {action}: {username}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create or reset an admin user password.",
    )
    parser.add_argument("--username", required=True, help="Admin username")
    parser.add_argument("--password", required=True, help="Admin password")
    return parser.parse_args()


async def _main() -> None:
    args = parse_args()
    await migrate_admin_user(args.username, args.password)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(_main())
