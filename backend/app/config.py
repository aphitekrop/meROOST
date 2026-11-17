"""Настройки приложения. Читаются из переменных окружения или файла .env."""
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "dev-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Режим разработки: коды из писем показываются в консоли сервера и прямо
    # на сайте, разрешены небезопасные настройки по умолчанию.
    # На хостинге ОБЯЗАТЕЛЬНО DEV_MODE=false — сервер тогда проверит, что
    # секреты заданы, и не запустится с настройками «для разработки».
    dev_mode: bool = True

    # По умолчанию SQLite-файл: запуск без Docker и без настройки.
    # Для PostgreSQL: postgresql+asyncpg://socnet:socnet@localhost:5432/socnet
    database_url: str = "sqlite+aiosqlite:///./dev.db"

    # Секрет для подписи токенов. ОБЯЗАТЕЛЬНО поменяйте в .env перед публикацией.
    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 60 * 24 * 7  # неделя

    # Ключ шифрования личных данных (сообщения, анкета). Создать:
    #     python -m app.cli gen-key
    # Можно перечислить несколько через запятую: первым шифруется новое,
    # остальными только расшифровывается старое (смена ключа без потери данных).
    # ПОТЕРЯ КЛЮЧА = ПОТЕРЯ ЗАШИФРОВАННЫХ ДАННЫХ. Храните копию отдельно от базы.
    data_keys: str = ""

    # Применять миграции базы автоматически при запуске сервера.
    auto_migrate: bool = True

    # Куда сохранять загруженные фото и сколько мегабайт разрешено на файл.
    media_dir: str = "uploads"
    max_upload_mb: int = 10
    max_video_mb: int = 100  # видео до минуты с телефона обычно 20–80 МБ

    # Адреса веб-клиента, которым разрешено обращаться к API из браузера.
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    # Для разработки разрешаем любой порт на этом компьютере.
    # На хостинге оставьте только адрес своего сайта в cors_origins.
    cors_origin_regex: str | None = r"http://(localhost|127\.0\.0\.1):\d+"

    # Адрес сайта — для ссылок в письмах
    site_url: str = "http://localhost:5173"
    site_name: str = "Roost"

    # ---- Почта (SMTP) ----
    # Пока не задано — письма не отправляются, а печатаются в консоль сервера.
    # Пример для Яндекса: smtp.yandex.ru, 465, smtp_ssl=true, пароль приложения.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""  # «От кого», например no-reply@мой-домен.ru
    smtp_ssl: bool = False  # true — порт 465 (SSL сразу); false — STARTTLS

    # Отправка через «мостик» Google Apps Script — по обычному HTTPS (порт 443).
    # Нужна, если хостинг закрыл почтовые порты 465/587. Если задано — важнее SMTP.
    # Инструкция: deploy/gmail-relay.gs
    email_relay_url: str = ""
    email_relay_secret: str = ""

    # ---- Вход через Google ----
    # Client ID из Google Cloud Console (OAuth 2.0, тип «Веб-приложение»).
    # Пусто — кнопки «Войти через Google» нет.
    google_client_id: str = ""

    # ---- Регистрация ----
    # Регистрация без почты (/auth/signup). Выключена: почта нужна, чтобы не плодили аккаунты.
    allow_anonymous_signup: bool = False
    # Дополнительные запрещённые одноразовые почтовые домены (через запятую)
    extra_disposable_domains: str = ""
    # Не принимать одноразовые почтовые сервисы (mailinator и подобные)
    block_disposable_email: bool = True

    # ---- Защита от ботов: Cloudflare Turnstile (бесплатная «капча без картинок») ----
    # Пусто — проверка выключена (остаются ловушка для ботов и лимиты).
    turnstile_site_key: str = ""
    turnstile_secret: str = ""

    # ---- Лимиты запросов (защита от спама и подбора паролей) ----
    rate_limit_enabled: bool = True
    # За обратным прокси (nginx, Caddy) настоящий адрес клиента приходит
    # в заголовке X-Forwarded-For. Включайте ТОЛЬКО за своим прокси:
    # иначе адрес может подделать кто угодно.
    trust_proxy_headers: bool = False

    # Проверять новый пароль по базе утёкших паролей haveibeenpwned.com.
    # Отправляются только первые 5 символов хеша — сам пароль не уходит.
    check_pwned_passwords: bool = False

    # ---- GIF (каталог KLIPY) ----
    # Ключ: klipy.com → Developers → Create API Key. Пусто — вкладки GIF нет.
    klipy_api_key: str = ""
    # С каких серверов разрешены ссылки на GIF
    gif_media_hosts: str = "klipy.com"

    # ---- Push-уведомления ----
    push_enabled: bool = True
    fcm_enabled: bool = False
    fcm_notify_updates: bool = True
    fcm_project_id: str = "meroost-dd126"
    fcm_credentials_file: str = ""
    # Ключи VAPID. Не заданы — создаются сами и хранятся в файле vapid.json
    # рядом с папкой фото (на сервере: /opt/socnet/data/vapid.json).
    vapid_private_key: str = ""
    vapid_public_key: str = ""

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_host or self.email_relay_url)

    def production_problems(self) -> list[str]:
        """Что не настроено для публикации (проверяется при DEV_MODE=false)."""
        problems = []
        if self.jwt_secret == DEFAULT_JWT_SECRET or len(self.jwt_secret) < 32:
            problems.append("JWT_SECRET: задайте свой случайный секрет (python -m app.cli gen-secret)")
        if not self.data_keys:
            problems.append("DATA_KEYS: задайте ключ шифрования (python -m app.cli gen-key)")
        return problems

    def production_warnings(self) -> list[str]:
        """Не мешает запуску, но стоит исправить."""
        if not self.email_configured:
            return [
                "Почта не настроена (ни SMTP_HOST, ни EMAIL_RELAY_URL): отправка писем недоступна. "
                "В production коды не выводятся в журнал. Настройте почту для регистрации с email."
            ]
        return []


settings = Settings()
