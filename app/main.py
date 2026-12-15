import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import get_auth_service, require_frontend
from app.api.endpoints import account, books, chat, chats, library, recommendations, providers
from app.config import ANONYMOUS_CHAT_RETENTION_DAYS, CORS_ORIGINS
from app.services.anthropic_service import get_anthropic_service
from app.services.library_store import get_library_store
from app.services.openlibrary_service import get_openlibrary_service
from app.services.semantic_scholar_service import get_semantic_scholar_service
from app.services.supabase_service import get_supabase_service
from app.services.tmdb_service import get_tmdb_service

RESET = "\033[0m"
LEVEL_COLORS = {
    logging.DEBUG:    "\033[36m",    # cyan
    logging.INFO:     "\033[32m",    # green
    logging.WARNING:  "\033[33m",    # yellow
    logging.ERROR:    "\033[31m",    # red
    logging.CRITICAL: "\033[1;31m",  # bold red
}

class ColorFormatter(logging.Formatter):
    def format(self, record):
        color = LEVEL_COLORS.get(record.levelno, RESET)
        record.levelname = f"{color}{record.levelname}{RESET}"
        record.name = f"\033[35m{record.name}{RESET}"  # magenta for logger name
        return super().format(record)

handler = logging.StreamHandler()
handler.setFormatter(ColorFormatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[handler])

RETENTION_INTERVAL_SECONDS = 24 * 60 * 60


async def _delete_inactive_guests_daily() -> None:
    """Once a day (first run shortly after startup), delete guest users with no activity in the retention
    window. Deleting the user removes their chats and library with it."""
    logger = logging.getLogger("app.retention")
    await asyncio.sleep(60)
    while True:
        try:
            guests = await get_library_store().inactive_guests(ANONYMOUS_CHAT_RETENTION_DAYS)
            deleted = 0
            for guest_id in guests:
                try:
                    await get_auth_service().delete_user(guest_id)
                    deleted += 1
                except Exception:
                    logger.exception("Couldn't delete inactive guest %s", guest_id)
            logger.info("Deleted %d inactive guests", deleted)
        except Exception:
            logger.exception("Deleting inactive guests failed")
        await asyncio.sleep(RETENTION_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(_: FastAPI):
    retention = asyncio.create_task(_delete_inactive_guests_daily())
    yield
    retention.cancel()
    # Services are shared for the app's lifetime; close their connection pools on shutdown.
    for service in (get_anthropic_service(), get_tmdb_service(), get_supabase_service(), get_openlibrary_service(),
                    get_semantic_scholar_service()):
        await service.close()


app = FastAPI(
    title="PikFlix API",
    description="A FastAPI server for handling content recommendations",
    version="1.0.0",
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Only the frontend's proxy may call /api (see app/auth.py)
app.middleware("http")(require_frontend)

# Include routers
app.include_router(recommendations.router, prefix="/api/recommendations", tags=["recommendations"])
app.include_router(providers.router, prefix="/api/providers", tags=["providers"])
app.include_router(books.router, prefix="/api/books", tags=["books"])
app.include_router(chats.router, prefix="/api/chats", tags=["chats"])
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(account.router, prefix="/api/account", tags=["account"])
app.include_router(library.router, prefix="/api/library", tags=["library"])

@app.get("/health")
async def health_check():
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)