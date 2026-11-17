"""Отправка писем. Пока SMTP не настроен — письмо печатается в консоль сервера."""
import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.config import settings

log = logging.getLogger("uvicorn.error")


def _password() -> str:
    # Gmail показывает пароль приложения с пробелами («abcd efgh …») — их часто копируют
    if "gmail" in settings.smtp_host or "google" in settings.smtp_host:
        return settings.smtp_password.replace(" ", "")
    return settings.smtp_password


def _send_sync(to: str, subject: str, text: str) -> None:
    msg = EmailMessage()
    msg["From"] = settings.smtp_from or settings.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(text)
    context = ssl.create_default_context()
    if settings.smtp_ssl:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=context, timeout=15) as s:
            if settings.smtp_user:
                s.login(settings.smtp_user, _password())
            s.send_message(msg)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as s:
            s.starttls(context=context)
            if settings.smtp_user:
                s.login(settings.smtp_user, _password())
            s.send_message(msg)


def _send_relay_sync(to: str, subject: str, text: str) -> None:
    """Через Google Apps Script: наш сервер стучится по HTTPS, а письмо
    отправляет сам Gmail. Работает, даже когда почтовые порты закрыты."""
    import httpx

    r = httpx.post(
        settings.email_relay_url,
        json={
            "secret": settings.email_relay_secret,
            "to": to,
            "subject": subject,
            "text": text,
            "name": settings.site_name,
        },
        follow_redirects=True,  # Google отвечает перенаправлением на страницу с результатом
        timeout=30,
    )
    r.raise_for_status()
    try:
        result = r.json()
    except ValueError:
        raise RuntimeError(
            "Мостик ответил не JSON — проверьте, что в развёртывании Apps Script выбран доступ "
            "«Все» (Anyone) и адрес заканчивается на /exec"
        )
    if not result.get("ok"):
        raise RuntimeError(f"Мостик отказал: {result.get('error')}")


def send_sync(to: str, subject: str, text: str) -> None:
    if settings.email_relay_url:
        _send_relay_sync(to, subject, text)
    else:
        _send_sync(to, subject, text)


async def send_email(to: str, subject: str, text: str) -> None:
    if not settings.email_configured:
        if not settings.dev_mode:
            raise RuntimeError("Почтовый сервис не настроен")
        log.warning("\n===== ПИСЬМО (SMTP не настроен) =====\nКому: %s\nТема: %s\n\n%s\n" + "=" * 37,
                    to, subject, text)
        return
    # smtplib блокирующий — отправляем в отдельном потоке, чтобы не тормозить сервер
    await asyncio.to_thread(send_sync, to, subject, text)


PURPOSE_TEXT = {
    "register": ("Код подтверждения", "Ваш код для регистрации в {site}: {code}"),
    "reset": ("Сброс пароля", "Код для сброса пароля в {site}: {code}"),
    "email": ("Подтверждение новой почты", "Код для смены почты в {site}: {code}"),
}


async def send_code(to: str, purpose: str, code: str, minutes: int) -> None:
    subject, first_line = PURPOSE_TEXT[purpose]
    text = (
        first_line.format(site=settings.site_name, code=code)
        + f"\n\nКод действует {minutes} минут. Никому его не сообщайте —"
        " даже тем, кто представляется поддержкой.\n\n"
        "Если вы ничего не запрашивали, просто проигнорируйте это письмо.\n\n"
        f"{settings.site_name} — {settings.site_url}"
    )
    await send_email(to, f"{subject}: {code}", text)
