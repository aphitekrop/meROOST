"""Команды для администратора сервера. Запуск из папки backend:

    python -m app.cli make-admin ivan        — сделать ivan администратором
    python -m app.cli make-moderator ivan    — сделать модератором
    python -m app.cli unban ivan             — снять блокировку
    python -m app.cli privacy-requests-purge 2026-01-01 [--apply] — очистка закрытых обращений
    python -m app.cli privacy-ledger-export /secure/ledger.json — сохранить журнал отдельно от копии
    python -m app.cli privacy-ledger-replay /secure/ledger.json — проверить восстановленную БД
    python -m app.cli privacy-ledger-replay /secure/ledger.json --apply — повторить удаления
    python -m app.cli android-push-check     — проверить FCM без вывода секретов и отправки push
    python -m app.cli android-update-push    — сообщить подписанным Android-устройствам об обновлении
    python -m app.cli gen-secret             — случайный JWT_SECRET для .env
    python -m app.cli gen-key                — ключ шифрования DATA_KEYS для .env
    python -m app.cli reencrypt              — зашифровать старые данные текущим ключом
    python -m app.cli test-email you@mail.ru — проверить отправку почты и объяснить ошибку
"""
import asyncio
import secrets
import sys

from sqlalchemy import select

from app import crypto
from app.db import SessionLocal, engine
from app.migrate import upgrade_database
from app.models import Message, ProfileField, Report, User


async def _set_role(username: str, role: str) -> None:
    await upgrade_database()
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.username == username.lower()))
        if user is None:
            sys.exit(f"Пользователь {username} не найден")
        user.role = role
        await db.commit()
    print(f"Готово: @{username.lower()} теперь {role}")


async def _unban(username: str) -> None:
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.username == username.lower()))
        if user is None:
            sys.exit(f"Пользователь {username} не найден")
        user.banned_until = None
        user.ban_reason = ""
        await db.commit()
    print(f"Готово: @{username.lower()} разблокирован")


async def _reencrypt() -> None:
    """Перешифровать всё первым ключом из DATA_KEYS: после смены ключа
    или чтобы зашифровать сообщения, написанные до версии 0.9.

    Колонки типа EncryptedText сами расшифровывают при чтении (любым из
    ключей) и шифруют при записи (первым ключом), поэтому достаточно
    прочитать значение и записать его обратно."""
    await upgrade_database()
    columns = ((Message, "text"), (ProfileField, "value"), (Report, "snapshot"))
    total = failed = 0
    async with engine.begin() as conn:
        for model, name in columns:
            table = model.__table__
            pk = list(table.primary_key.columns)
            rows = (await conn.execute(select(*pk, table.c[name]))).all()
            for *keys, value in rows:
                if not value:
                    continue
                if value == crypto.FAILED:  # не расшифровалось — не трогаем, иначе потеряем
                    failed += 1
                    continue
                where = [c == k for c, k in zip(pk, keys)]
                await conn.execute(table.update().where(*where).values({name: value}))
                total += 1
    print(f"Готово: перешифровано значений — {total}")
    if failed:
        print(f"Не удалось расшифровать — {failed}: добавьте старый ключ в DATA_KEYS (через запятую)")


def _test_email(to: str) -> None:
    """Пошаговая проверка почты с понятным объяснением, что не так."""
    import smtplib
    import socket
    import ssl

    from app.config import settings
    from app.services.mailer import _send_relay_sync, _send_sync

    if settings.email_relay_url:
        print("Отправка через мостик Google Apps Script (HTTPS)…")
        try:
            _send_relay_sync(to, "Проверка почты", "Если вы читаете это письмо — отправка работает.")
        except Exception as e:
            sys.exit(f"✗ {type(e).__name__}: {e}\n"
                     "  Проверьте EMAIL_RELAY_URL (адрес развёртывания, оканчивается на /exec)"
                     " и что EMAIL_RELAY_SECRET совпадает с SECRET в скрипте.")
        print("✓ Письмо отправлено! Проверьте ящик (и папку «Спам»).")
        return

    if not settings.smtp_host:
        sys.exit("SMTP_HOST не задан — письма пишутся только в журнал. Настройте: socnet config")
    print(f"Сервер почты: {settings.smtp_host}:{settings.smtp_port}, "
          f"{'SSL' if settings.smtp_ssl else 'STARTTLS'}, логин {settings.smtp_user or '(нет)'}")

    print("\n1) Доступны ли порты почтового сервера с этого сервера:")
    open_ports = []
    for port in (465, 587):
        try:
            with socket.create_connection((settings.smtp_host, port), timeout=6):
                print(f"   порт {port}: открыт")
                open_ports.append(port)
        except OSError as e:
            print(f"   порт {port}: ЗАКРЫТ ({type(e).__name__})")
    if settings.smtp_port not in open_ports:
        print(f"\n✗ Порт {settings.smtp_port} недоступен. Скорее всего, хостинг блокирует отправку почты"
              " (так делают многие, чтобы с их серверов не рассылали спам).")
        if open_ports:
            p = open_ports[0]
            print(f"  Открыт порт {p}: попробуйте его — SMTP_PORT={p}, SMTP_SSL={'true' if p == 465 else 'false'}.")
        print("  Или напишите в поддержку хостинга: «Откройте, пожалуйста, исходящие порты 465 и 587"
              " для отправки писем с моего сервера».")
        print("  Или обойдите блокировку через «мостик» Google (по HTTPS): инструкция в"
              " /opt/socnet/app/deploy/gmail-relay.gs, команда socnet relay-secret.")
        sys.exit(1)

    print(f"\n2) Вход и отправка письма на {to}…")
    try:
        _send_sync(to, "Проверка почты", "Если вы читаете это письмо — отправка работает.")
    except smtplib.SMTPAuthenticationError as e:
        sys.exit(f"✗ Почтовый сервер не принял логин или пароль: {e.smtp_code} {e.smtp_error!r}\n"
                 "  Для Gmail нужен «пароль приложения» (16 букв, без пробелов) и включённая"
                 " двухэтапная проверка. Обычный пароль от почты не подойдёт.")
    except (ssl.SSLError, smtplib.SMTPServerDisconnected) as e:
        sys.exit(f"✗ Ошибка шифрования: {e}\n"
                 "  Порт 465 → SMTP_SSL=true; порт 587 → SMTP_SSL=false.")
    except Exception as e:
        sys.exit(f"✗ {type(e).__name__}: {e}")
    print("✓ Письмо отправлено! Проверьте ящик (и папку «Спам»).")


def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cmd = args[0]
    if cmd == "android-push-check":
        from app.services.fcm import diagnose
        async def run_check():
            try:
                await diagnose()
            finally:
                await engine.dispose()
        asyncio.run(run_check())
        return
    if cmd == "android-update-push":
        from app.services.fcm import notify_update
        async def run_push():
            await upgrade_database()
            print(f"Android push: отправлено {await notify_update()}")
            await engine.dispose()
        asyncio.run(run_push())
        return
    if cmd == "privacy-requests-purge" and len(args) >= 2:
        from datetime import datetime
        from app.services.privacy_records import purge_closed
        async def run_purge():
            await upgrade_database()
            print(await purge_closed(datetime.fromisoformat(args[1]), apply="--apply" in args[2:]))
            await engine.dispose()
        asyncio.run(run_purge())
        return
    if cmd in ("privacy-ledger-export", "privacy-ledger-replay") and len(args) >= 2:
        from app.services.erasure_ledger import export_ledger, replay_ledger
        async def run_ledger():
            await upgrade_database()
            if cmd == "privacy-ledger-export":
                print(f"Экспортировано квитанций: {await export_ledger(args[1])}")
            else:
                print(await replay_ledger(args[1], apply="--apply" in args[2:]))
            await engine.dispose()
        asyncio.run(run_ledger())
        return
    if cmd == "gen-secret":
        print(f"JWT_SECRET={secrets.token_urlsafe(48)}")
    elif cmd == "gen-key":
        print(f"DATA_KEYS={crypto.generate_key()}")
    elif cmd in ("make-admin", "make-moderator", "make-user") and len(args) == 2:
        role = {"make-admin": "admin", "make-moderator": "moderator", "make-user": "user"}[cmd]
        asyncio.run(_set_role(args[1], role))
    elif cmd == "unban" and len(args) == 2:
        asyncio.run(_unban(args[1]))
    elif cmd == "reencrypt":
        asyncio.run(_reencrypt())
    elif cmd == "test-email" and len(args) == 2:
        _test_email(args[1])
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
