"""Точка входа. Запуск: uvicorn app.main:app --reload"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import engine
from app.migrate import upgrade_database
from app.routers import (
    admin,
    announcements,
    discover,
    auth,
    communities,
    feed,
    media,
    messenger,
    moderation,
    notifications,
    posts,
    scheduled_posts,
    chess_game,
    push,
    roost,
    settings as settings_router,
    secret,
    stories,
    users,
    ws,
)
from app.services import contest as contest_service
from app.services import archive as archive_service
from app.services import roost as roost_service
from app.services import roost_assistant
from app.services import video_queue, erasure
from app.routers import achievements, rewards, forums, stickers, wall, files, privacy_requests

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_: FastAPI):
    from app.services.scheduled_posts import publication_loop
    # На хостинге (DEV_MODE=false) не запускаемся с настройками «для разработки»
    if not settings.dev_mode:
        problems = settings.production_problems()
        if problems:
            raise RuntimeError(
                "Сервер не настроен для публикации:\n  - " + "\n  - ".join(problems)
            )
        for warning in settings.production_warnings():
            log.warning("ВНИМАНИЕ: %s", warning)
    # Приводим базу к последней версии схемы (папка migrations/versions).
    if settings.auto_migrate:
        await upgrade_database()
    await roost_service.ensure_roost_for_all()
    await video_queue.resume_after_restart()
    cleanup = asyncio.create_task(archive_service.archive_loop())
    erasures = asyncio.create_task(erasure.cleanup_loop())
    reminders = asyncio.create_task(roost_assistant.reminders_loop())
    contest_task=asyncio.create_task(contest_service.freeze_loop())
    publications = asyncio.create_task(publication_loop())
    yield
    publications.cancel()
    contest_task.cancel()
    cleanup.cancel()
    reminders.cancel()
    erasures.cancel()
    await asyncio.gather(cleanup, reminders, erasures, contest_task, publications, return_exceptions=True)
    await engine.dispose()


VERSION = "0.6"
BUILD_ID = "roost-0.6-social-stories"

app = FastAPI(title="Roost API", version=VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    # На сервере сайт и API живут на одном адресе — посторонним сайтам доступа нет
    allow_origin_regex=settings.cors_origin_regex if settings.dev_mode else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Erasure-Receipt","X-Roost-Test-Expired"],
)



@app.middleware("http")
async def security_headers(request, call_next):
    """Заголовки, которые браузер использует для защиты: не угадывать тип файла,
    не встраивать API в чужие страницы, не передавать адрес на чужие сайты."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer ") and response.status_code < 400:
        response.set_cookie("roost_media", authorization[7:], httponly=True,
                            secure=not settings.dev_mode, samesite="lax", path="/",
                            max_age=settings.access_token_ttl_minutes * 60)
    uid = getattr(request.state, "achievement_user_id", None)
    if uid and request.method in ("POST", "PUT", "PATCH", "DELETE") and response.status_code < 400 and not request.url.path.startswith("/achievements"):
        from app.services.achievements import invalidate
        invalidate(uid)
    return response


from app.routers import test_mode
app.include_router(test_mode.router)
app.include_router(auth.router)
app.include_router(rewards.router)
app.include_router(achievements.router)
app.include_router(users.router)
app.include_router(posts.router)
app.include_router(scheduled_posts.router)
app.include_router(chess_game.router)
app.include_router(feed.router)
app.include_router(media.router)
app.include_router(messenger.router)
from app.routers import games, contest, polls
app.include_router(polls.router)
app.include_router(contest.router)
app.include_router(games.router)
app.include_router(notifications.router)
app.include_router(communities.router)
app.include_router(wall.router)
app.include_router(forums.router)
app.include_router(stickers.router)
app.include_router(settings_router.router)
app.include_router(moderation.router)
app.include_router(push.router)
app.include_router(stories.router)
app.include_router(admin.router)
app.include_router(secret.router)
app.include_router(roost.router)
app.include_router(announcements.router)
app.include_router(discover.router)
app.include_router(ws.router)


# Загруженные фото отдаются по адресу /files/...
app.include_router(files.router)
app.include_router(privacy_requests.router)


@app.get("/health", tags=["Служебное"])
async def health():
    # Номер версии помогает понять, какой код сейчас запущен
    return {"status": "ok", "version": VERSION, "build": BUILD_ID,
            "features": {"registration_min_age": 16, "protected_media": True}}
