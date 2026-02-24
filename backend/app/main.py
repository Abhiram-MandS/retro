from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.models import Base
from app.routers.admin import router as admin_router
from app.routers.boards import router as boards_router
from app.routers.ws import router as ws_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    import app.database as db_module
    async with db_module.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Migrate: add hide_authors column to existing boards table
        import sqlalchemy
        try:
            await conn.execute(sqlalchemy.text(
                "ALTER TABLE boards ADD COLUMN hide_authors BOOLEAN DEFAULT 1"
            ))
        except Exception:
            pass  # Column already exists
    yield
    await db_module.engine.dispose()


app = FastAPI(title="RetroBoard API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(boards_router, prefix="/api")
app.include_router(ws_router)
app.include_router(admin_router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
