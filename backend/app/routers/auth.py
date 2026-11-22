"""Регистрация, вход, вход через Google, восстановление пароля.

Регистрация в два шага (почта подтверждается ДО создания аккаунта):
  1. POST /auth/register/start — проверяем данные, отправляем код на почту;
  2. POST /auth/register       — те же данные + код → аккаунт создан, сразу вход.
"""
import asyncio
import re
import secrets
from typing import Annotated

from fastapi import APIRouter, Query, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.deps import DB, OptionalUser
from app.models import User, utcnow
from app.realtime import manager
from app.schemas import (
    AuthConfig,
    AuthResult,
    CodeSent,
    ForgotPassword,
    GoogleLogin,
    RecoverIn,
    RegisterComplete,
    RegisterStart,
    ResetPassword,
    SignupIn,
    SignupResult,
    Token,
    UserCreate,
)
from app.security import create_access_token, hash_password, verify_password
from app.services import bots, email_codes, email_policy, ratelimit, recovery
from app.services.privacy import apply_preset
from app.services.passwords import ensure_strong
from app.services.ratelimit import check, client_ip
from app.services.roost import ensure_roost_chat

router = APIRouter(prefix="/auth", tags=["Авторизация"])

# Совпадают с адресами API и сайта — такие имена занимать нельзя.
RESERVED_USERNAMES = {
    "me", "search", "admin", "support", "settings", "blocks", "moderation",
    "moderator", "root", "system", "roost", "help", "api", "login", "register",
}


USERNAME_TAKEN = "Этот никнейм занят"
USERNAME_RESERVED = "Этот никнейм зарезервирован"


async def username_problem(db: DB, username: str, *, own_id: int | None = None) -> str | None:
    if username in RESERVED_USERNAMES:
        return "reserved"
    stmt = select(User.id).where(User.username == username)
    if own_id is not None:
        stmt = stmt.where(User.id != own_id)
    return "taken" if await db.scalar(stmt) is not None else None


async def ensure_username_available(db: DB, username: str, *, own_id: int | None = None) -> None:
    problem = await username_problem(db, username, own_id=own_id)
    if problem:
        raise HTTPException(409, USERNAME_RESERVED if problem == "reserved" else USERNAME_TAKEN)


@router.get("/username-availability")
async def username_availability(
    request: Request, db: DB, viewer: OptionalUser,
    username: str = Query(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_]+$"),
):
    check("username_check", client_ip(request))
    problem = await username_problem(db, username.lower(), own_id=viewer.id if viewer else None)
    return {"available": problem is None, "reason": problem}


@router.get("/config", response_model=AuthConfig)
async def auth_config():
    """Какие способы входа и проверки включены (сайт показывает нужные кнопки)."""
    return AuthConfig(
        google_client_id=settings.google_client_id or None,
        turnstile_site_key=settings.turnstile_site_key or None,
        dev_mode=settings.dev_mode,
        email_configured=settings.email_configured,
        anonymous_signup=settings.allow_anonymous_signup,
    )


# ---------- Регистрация ----------


RULES_VERSION = "2026-11-17"


def confirm_registration(data, user: User | None = None) -> None:
    if not data.age_confirmed:
        raise HTTPException(422, "Регистрация доступна с 16 лет. Подтвердите возраст")
    if not data.accepted_terms:
        raise HTTPException(422, "Для регистрации необходимо принять условия использования")
    if user is not None:
        user.rules_accepted_at = user.age_confirmed_at = utcnow()
        user.rules_version = RULES_VERSION


async def _validate_new_account(db: DB, data: UserCreate) -> tuple[str, str]:
    confirm_registration(data)
    username = data.username.lower()
    email = data.email.lower()
    await ensure_username_available(db, username)
    if settings.block_disposable_email and email_policy.is_disposable(email):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Одноразовые почтовые адреса не принимаются — укажите свою постоянную почту",
        )
    if await email_policy.email_taken(db, email):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "На эту почту уже есть аккаунт — войдите или восстановите пароль",
        )
    await ensure_strong(
        data.password, username=username, email=email, display_name=data.display_name
    )
    return username, email


@router.post("/signup", response_model=SignupResult, status_code=status.HTTP_201_CREATED)
async def signup(data: SignupIn, request: Request, db: DB):
    """Регистрация БЕЗ почты и телефона: имя пользователя + пароль.

    Аккаунт создаётся приватным (см. services/privacy.PRIVATE_PRESET): о человеке сервис знает
    только имя пользователя и хэш пароля. Взамен почты выдаётся код восстановления — его
    показывают один раз. Почту, имя и прочее человек добавляет сам, если захочет."""
    confirm_registration(data)
    if not settings.allow_anonymous_signup:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Регистрация без почты отключена. Зарегистрируйтесь с почтой"
        )
    ip = client_ip(request)
    check("signup_ip", ip, count=False)
    if bots.honeypot_triggered(data.website):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Не удалось создать аккаунт")
    await bots.verify_captcha(data.captcha_token, ip)
    username = data.username.lower()
    await ensure_username_available(db, username)
    display_name = data.display_name.strip() or username
    await ensure_strong(data.password, username=username, email="", display_name=display_name)

    code = recovery.generate()
    user = User(
        username=username,
        email=None,
        password_hash=hash_password(data.password),
        display_name=display_name,
        email_verified=False,
        recovery_hash=recovery.hash_code(code),
        privacy_chosen=False,  # покажем стартовую анкету с выбором приватности
    )
    confirm_registration(data, user)
    from app.services.rewards import bind_inviter
    await bind_inviter(db, user, data.invite_code)
    apply_preset(user, "private")
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:  # кто-то занял имя в ту же секунду
        await db.rollback()
        raise HTTPException(409, USERNAME_TAKEN)
    await db.refresh(user)
    token = create_access_token(user)
    try:
        await ensure_roost_chat(db, user.id)
    except Exception:  # не страшно: чат создастся при первом заходе в сообщения
        await db.rollback()
    ratelimit.record("signup_ip", ip)
    return SignupResult(access_token=token, recovery_code=code)


@router.post("/password/recover", response_model=SignupResult)
async def recover_password(data: RecoverIn, request: Request, db: DB):
    """Вернуть доступ по коду восстановления (для аккаунтов без почты).

    Код одноразовый: после успеха выдаётся новый, старый перестаёт работать.
    Ответ на неверное имя и неверный код одинаковый — по нему нельзя узнать, есть ли такой аккаунт."""
    ip = client_ip(request)
    name = data.username.lower().strip()
    keys = (("recover_fail", f"{name}|{ip}"), ("recover_fail_ip", ip))
    for limit_name, key in keys:
        check(limit_name, key, count=False)
    user = await db.scalar(select(User).where(func.lower(User.username) == name))
    if user is None or not recovery.check_code(data.recovery_code, user.recovery_hash):
        for limit_name, key in keys:
            ratelimit.record(limit_name, key)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Неверное имя пользователя или код восстановления")
    await ensure_strong(
        data.new_password, username=user.username, email=user.email or "", display_name=user.display_name
    )
    new_code = recovery.generate()
    user.password_hash = hash_password(data.new_password)
    user.recovery_hash = recovery.hash_code(new_code)
    user.token_version = (user.token_version or 0) + 1  # все старые сессии закрываются
    await db.commit()
    await db.refresh(user)
    await manager.drop_user(user.id)
    for limit_name, key in keys:
        ratelimit.reset(limit_name, key)
    return SignupResult(access_token=create_access_token(user), recovery_code=new_code)


@router.post("/register/start", response_model=CodeSent)
async def register_start(data: RegisterStart, request: Request, db: DB):
    """Шаг 1: проверить данные и отправить 6-значный код на почту."""
    ip = client_ip(request)
    check("email_code_ip", ip)
    if bots.honeypot_triggered(data.website):
        return CodeSent(resend_after=email_codes.RESEND_SECONDS)  # боту делаем вид, что всё хорошо
    await bots.verify_captcha(data.captcha_token, ip)
    _, email = await _validate_new_account(db, data)
    check("email_code", email)
    code = await email_codes.issue(db, email, "register")
    return CodeSent(resend_after=email_codes.RESEND_SECONDS, dev_code=email_codes.dev_code(code))


@router.post("/register", response_model=AuthResult, status_code=status.HTTP_201_CREATED)
async def register(data: RegisterComplete, request: Request, db: DB):
    """Шаг 2: код из письма верный → создаём аккаунт и сразу входим."""
    ip = client_ip(request)
    check("code_check_ip", ip)
    check("register_ip", ip, count=False)
    username, email = await _validate_new_account(db, data)
    await email_codes.consume(db, email, "register", data.code)

    user = User(
        username=username,
        password_hash=hash_password(data.password),
        display_name=data.display_name.strip(),
        email_verified=True,
        privacy_chosen=False,  # покажем стартовую анкету с выбором приватности
    )
    email_policy.apply_email(user, email)
    confirm_registration(data, user)
    from app.services.rewards import bind_inviter
    await bind_inviter(db, user, data.invite_code)
    apply_preset(user, "private")  # новый аккаунт приватный; открыть его можно только самому
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:  # кто-то занял имя в ту же секунду
        await db.rollback()
        await ensure_username_available(db, username)
        raise HTTPException(status.HTTP_409_CONFLICT, "На эту почту уже есть аккаунт")
    await db.refresh(user)
    token = create_access_token(user)
    try:
        await ensure_roost_chat(db, user.id)
    except Exception:  # не страшно: чат создастся при первом заходе в сообщения
        await db.rollback()
    ratelimit.record("register_ip", ip)
    return AuthResult(access_token=token, new_account=True)

# ---------- Вход ----------


@router.post("/login", response_model=Token)
async def login(request: Request, form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DB):
    """Вход по имени пользователя ИЛИ email. Поле формы называется username (стандарт OAuth2).

    Защита от подбора: 5 неудачных попыток к аккаунту с одного адреса — пауза 15 минут.
    Лимит считает только НЕудачные попытки, поэтому владельцу аккаунта он не мешает.
    """
    ip = client_ip(request)
    login_value = form.username.lower().strip()
    fails = (("login_fail", f"{login_value}|{ip}"), ("login_fail_account", login_value),
             ("login_fail_ip", ip))
    for name, key in fails:
        check(name, key, count=False)

    user = await db.scalar(
        select(User).where(or_(func.lower(User.username) == login_value, User.email == login_value))
    )
    if user is not None and not user.has_password:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "У этого аккаунта нет пароля — он входит через Google. "
            "Нажмите «Войти через Google» или задайте пароль через «Забыли пароль?»",
        )
    if user is None or not verify_password(form.password, user.password_hash):
        for name, key in fails:
            ratelimit.record(name, key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный логин или пароль")

    ratelimit.reset("login_fail", f"{login_value}|{ip}")
    return Token(access_token=create_access_token(user))


# ---------- Вход через Google ----------


async def _free_username(db: DB, email: str) -> str:
    base = re.sub(r"[^a-z0-9_]", "", email.split("@")[0].lower())[:24]
    if len(base) < 3:
        base = f"user{base}"
    candidates = [base] + [f"{base}{secrets.randbelow(9000) + 1000}" for _ in range(20)]
    for name in candidates:
        if name in RESERVED_USERNAMES:
            continue
        if not await db.scalar(select(User.id).where(User.username == name)):
            return name
    return f"user{secrets.token_hex(6)}"


@router.post("/google", response_model=AuthResult)
async def google_login(data: GoogleLogin, request: Request, db: DB):
    """Вход или регистрация через Google. Почта у Google уже подтверждена.

    - уже входили через Google → вход;
    - есть аккаунт с той же почтой → привязываем Google к нему;
    - иначе создаём новый аккаунт (имя пользователя — из почты, его можно сменить).
    """
    check("google_ip", client_ip(request))
    # Проверка подписи скачивает ключи Google — делаем это в отдельном потоке
    claims = await asyncio.to_thread(bots.verify_google_token, data.credential)
    sub = str(claims["sub"])
    email = str(claims.get("email", "")).lower()
    email_ok = claims.get("email_verified") is True and bool(email)

    new_account = False
    user = await db.scalar(select(User).where(User.google_sub == sub))
    if user is None and email_ok:
        user = await db.scalar(select(User).where(User.email == email))
        if user is not None:
            user.google_sub = sub
            user.email_verified = True
    if user is None:
        confirm_registration(data)
        if not email_ok:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "У аккаунта Google нет подтверждённой почты")
        if settings.block_disposable_email and email_policy.is_disposable(email):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Одноразовые почтовые адреса не принимаются")
        if await email_policy.email_taken(db, email):
            raise HTTPException(status.HTTP_409_CONFLICT, "На эту почту уже есть аккаунт — войдите по паролю")
        username = await _free_username(db, email)
        user = User(
            username=username,
            password_hash="",
            display_name=(str(claims.get("name") or "").strip() or username)[:64],
            email_verified=True,
            google_sub=sub,
            privacy_chosen=False,
        )
        email_policy.apply_email(user, email)
        confirm_registration(data, user)
        from app.services.rewards import bind_inviter
        await bind_inviter(db, user, data.invite_code)
        apply_preset(user, "private")
        db.add(user)
        new_account = True

    await db.commit()
    await db.refresh(user)
    return AuthResult(access_token=create_access_token(user), new_account=new_account)


# ---------- Восстановление пароля ----------


@router.post("/password/forgot", response_model=CodeSent)
async def forgot_password(data: ForgotPassword, request: Request, db: DB):
    """Отправить код для сброса пароля. Ответ одинаковый, есть такой аккаунт или нет, —
    чтобы по этой форме нельзя было узнать, чья почта зарегистрирована."""
    ip = client_ip(request)
    check("email_code_ip", ip)
    if bots.honeypot_triggered(data.website):
        return CodeSent(resend_after=email_codes.RESEND_SECONDS)
    await bots.verify_captcha(data.captcha_token, ip)
    email = data.email.lower()
    check("email_code", email)
    user = await db.scalar(select(User).where(User.email == email))
    code = None
    if user is not None:
        code = await email_codes.issue(db, email, "reset", user.id)
    return CodeSent(
        resend_after=email_codes.RESEND_SECONDS,
        dev_code=email_codes.dev_code(code) if code else None,
    )


@router.post("/password/reset", response_model=Token)
async def reset_password(data: ResetPassword, request: Request, db: DB):
    """Новый пароль по коду из письма. Все остальные устройства выходят из аккаунта."""
    check("code_check_ip", client_ip(request))
    email = data.email.lower()
    user = await db.scalar(select(User).where(User.email == email))
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Код устарел — запросите новый")
    await ensure_strong(
        data.new_password, username=user.username, email=user.email or "", display_name=user.display_name
    )
    await email_codes.consume(db, email, "reset", data.code)
    user.password_hash = hash_password(data.new_password)
    user.email_verified = True
    user.token_version = (user.token_version or 0) + 1
    await db.commit()
    await db.refresh(user)
    await manager.drop_user(user.id)
    ratelimit.reset("login_fail_account", user.username)
    ratelimit.reset("login_fail_account", user.email)
    return Token(access_token=create_access_token(user))
