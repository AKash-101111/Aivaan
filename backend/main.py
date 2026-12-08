import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.exceptions import AppError, app_error_handler
from app.routers import chats, messages, profile, settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app_settings = get_settings()

app = FastAPI(
    title="Aivaan API",
    description="Backend REST API for Aivaan — Discover. Learn. Explore.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(AppError, app_error_handler)

app.include_router(profile.router)
app.include_router(settings.router)
app.include_router(chats.router)
app.include_router(messages.router)


@app.get("/", tags=["Health"])
def root() -> dict[str, str]:
    return {"name": "Aivaan API", "status": "ok"}


@app.get("/health", tags=["Health"])
def health() -> dict[str, str]:
    return {"status": "healthy", "service": "aivaan-backend"}
