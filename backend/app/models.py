"""Таблицы базы данных.

Идеи, взятые из устройства ленты ВК (но реализованные заново):
- репост хранит ссылку на ОРИГИНАЛ (repost_of_id), а не копию текста;
- счётчики лайков/комментариев/репостов денормализованы прямо в посте,
  чтобы лента не считала COUNT(*) на каждый пост;
- лента листается курсором по id (аналог start_from / next_from), а не offset.
"""
from datetime import date, datetime, timezone

from sqlalchemy import Index, Column, Date, DateTime, ForeignKey, ForeignKeyConstraint, Float, Integer, JSON, LargeBinary, String, Table, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.db_types import EncryptedText


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    achievements_visibility: Mapped[str] = mapped_column(String(16), default="everyone")
    profile_timezone: Mapped[str | None] = mapped_column(String(64), default=None)
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    # Почта необязательна: пользователь добавляет её сам, если хочет (анонимный аккаунт — NULL)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, default=None)
    # «Ключ ящика»: почта без +тега и (для Gmail) без точек — по нему ловим второй аккаунт на тот же ящик
    email_key: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, default=None)
    # Пустая строка — пароля нет (аккаунт создан через Google)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(64))
    bio: Mapped[str] = mapped_column(String(500), default="")
    avatar_url: Mapped[str | None] = mapped_column(String(500), default=None)
    cover_url: Mapped[str | None] = mapped_column(String(500), default=None)  # шапка профиля
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Когда пользователь последний раз был в сети (закрыл последнюю вкладку)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    # Номер «поколения» токенов. Смена пароля или «выйти на всех устройствах»
    # увеличивает его — и все ранее выданные токены перестают работать.
    token_version: Mapped[int] = mapped_column(Integer, default=0)

    # Сохраняем факт подтверждения, а не дату рождения. Для старых аккаунтов — NULL.
    rules_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    rules_version: Mapped[str | None] = mapped_column(String(32), default=None)
    age_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    # ---- Безопасность ----
    email_verified: Mapped[bool] = mapped_column(default=False)
    # Идентификатор аккаунта Google («sub»), если входили через Google
    google_sub: Mapped[str | None] = mapped_column(String(64), unique=True, default=None)
    role: Mapped[str] = mapped_column(String(16), default="user")  # user | moderator | admin
    # Блокировка модератором: до какого времени и за что
    banned_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    ban_reason: Mapped[str] = mapped_column(String(500), default="")
    # Блокировку выдал антиспам автоматически: доступ ограничен, но публичной метки «ЗАБАНЕН»
    # нет, пока модератор не подтвердит бан
    ban_auto: Mapped[bool] = mapped_column(default=False)
    # Хэш кода восстановления (для аккаунтов без почты). Сам код показывается один раз.
    recovery_hash: Mapped[str] = mapped_column(String(255), default="")
    # Прошёл ли человек стартовую анкету с выбором приватности (новые аккаунты — нет)
    privacy_chosen: Mapped[bool] = mapped_column(default=True)
    # Таймаут: пока не истёк, нельзя публиковать и писать (читать и входить можно)
    muted_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Антиспам: сколько раз нарушили после предупреждений и когда в последний раз
    spam_strikes: Mapped[int] = mapped_column(Integer, default=0)
    spam_last_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    # ---- Приватность ----
    # Уровни доступа (кто видит): everyone | followers | friends | close | nobody
    #   friends — взаимная подписка, close — мой список «Близкие», nobody — только я.
    # Кто видит профиль целиком (анкету, подписчиков, стену). Остальным — только имя и аватар.
    profile_visibility: Mapped[str] = mapped_column(String(16), default="everyone")
    posts_visibility: Mapped[str] = mapped_column(String(16), default="everyone")
    messages_from: Mapped[str] = mapped_column(String(16), default="everyone")  # everyone | following | nobody
    mentions_from: Mapped[str] = mapped_column(String(16), default="friends", server_default="friends")
    comments_from: Mapped[str] = mapped_column(String(16), default="everyone")  # everyone | followers | nobody
    show_online: Mapped[bool] = mapped_column(default=True)  # видно ли «в сети» и «был(а)…»
    read_receipts: Mapped[bool] = mapped_column(default=True)  # видно ли «прочитано»
    searchable: Mapped[bool] = mapped_column(default=True)  # находят ли меня в поиске
    discoverable: Mapped[bool] = mapped_column(default=False)  # показывать меня в «Возможно знакомы»

    # ---- Уведомления ----
    notify_likes: Mapped[bool] = mapped_column(default=True)
    notify_comments: Mapped[bool] = mapped_column(default=True)
    notify_follows: Mapped[bool] = mapped_column(default=True)
    notify_reposts: Mapped[bool] = mapped_column(default=True)
    desktop_notifications: Mapped[bool] = mapped_column(default=False)  # всплывающие в браузере
    # Push: показывать ли текст сообщения в уведомлении на экране блокировки
    push_preview: Mapped[bool] = mapped_column(default=True)

    # ---- Рекомендации ----
    rec_people: Mapped[bool] = mapped_column(default=True)  # посты людей
    rec_communities: Mapped[bool] = mapped_column(default=True)  # посты сообществ

    achievement_showcase: Mapped[list | None] = mapped_column(JSON(none_as_null=True), default=None)
    invite_code: Mapped[str | None] = mapped_column(String(32), unique=True, default=None)
    inviter_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True, default=None)
    show_invite_score: Mapped[bool] = mapped_column(default=False, server_default=false())
    cosmetics: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), default=None)

    # ---- Внешний вид ----
    appearance: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    wall_public: Mapped[bool] = mapped_column(default=False, server_default=false())
    theme: Mapped[str] = mapped_column(String(16), default="system")  # system | light | dark

    @property
    def public_cosmetics(self) -> dict | None:
        result = dict(self.cosmetics or {})
        preview = result.pop("_admin_preview", [])
        if self.role != "admin":
            for kind in preview:
                result.pop(kind, None)
        if self.role not in ("moderator", "admin"):
            result.pop("moderator", None)
        return result or None

    @property
    def has_password(self) -> bool:
        return bool(self.password_hash)

    @property
    def shown_banned(self) -> bool:
        """Показывать ли всем метку «ЗАБАНЕН»: только бан, выданный или подтверждённый модератором."""
        return self.is_banned and not self.ban_auto

    @property
    def is_banned(self) -> bool:
        if self.banned_until is None:
            return False
        until = self.banned_until
        if until.tzinfo is None:  # SQLite возвращает время без пояса (хранит UTC)
            until = until.replace(tzinfo=timezone.utc)
        return until > utcnow()

    @property
    def is_moderator(self) -> bool:
        return self.role in ("moderator", "admin")


class Follow(Base):
    """follower_id подписан на followee_id."""

    __tablename__ = "follows"

    follower_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    followee_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Media(Base):
    """Загруженное фото или видео. Файл лежит на диске, в базе — путь и размеры.

    Видео сначала «обрабатывается» (status=processing): сервер пережимает его в
    формат, который играет на любом телефоне, и делает обложку."""

    __tablename__ = "media"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    path: Mapped[str] = mapped_column(String(255))  # например "3f/3fa9...e1.webp"
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(8), default="image")  # image | video | voice | circle
    status: Mapped[str] = mapped_column(String(12), default="ready")  # processing | ready | failed
    duration: Mapped[float | None] = mapped_column(Float, default=None)  # секунды (для видео)
    poster_path: Mapped[str | None] = mapped_column(String(255), default=None)  # обложка видео
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Архив: видео в чатах и истории через 24 часа убираются с сайта в закрытую папку.
    # По нажатию файл достаётся обратно ещё на 24 часа (available_until).
    archived: Mapped[bool] = mapped_column(default=False)
    available_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None, index=True)
    waveform_raw: Mapped[str | None] = mapped_column("waveform", String(400), default=None)  # голосовые: «0,12,40,…»

    @property
    def url(self) -> str:
        return f"/files/{self.path}" if self.path and not self.archived else ""

    @property
    def waveform(self) -> list[int] | None:
        return [int(x) for x in self.waveform_raw.split(",")] if self.waveform_raw else None

    @property
    def poster_url(self) -> str | None:
        return f"/files/{self.poster_path}" if self.poster_path else None


# Связка «пост — его фото» с порядком показа. Одно фото — максимум в одном посте.
post_media = Table(
    "post_media",
    Base.metadata,
    Column("post_id", ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True),
    Column("media_id", ForeignKey("media.id", ondelete="CASCADE"), primary_key=True, unique=True),
    Column("position", Integer, nullable=False, default=0),
)


class WallPin(Base):
    __tablename__ = "wall_pins"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    media_id: Mapped[int] = mapped_column(ForeignKey("media.id", ondelete="CASCADE"), primary_key=True)


class PostTag(Base):
    __tablename__ = "post_tags"
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    tag: Mapped[str] = mapped_column(String(256), primary_key=True, index=True)


class Post(Base):
    poll: Mapped["PostPoll | None"] = relationship(viewonly=True, uselist=False)
    local_hour: Mapped[int | None] = mapped_column(Integer, default=None)
    local_weekday: Mapped[int | None] = mapped_column(Integer, default=None)
    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text, default="")
    title: Mapped[str] = mapped_column(String(120), default="", server_default="")  # название записи
    repost_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("posts.id", ondelete="SET NULL"), default=None, index=True
    )
    is_repost: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Пост на стене сообщества (author_id — кто его написал). None — пост на личной стене.
    community_id: Mapped[int | None] = mapped_column(
        ForeignKey("communities.id", ondelete="CASCADE"), default=None, index=True
    )
    as_community: Mapped[bool] = mapped_column(default=False, server_default=false())
    comments_members_only: Mapped[bool] = mapped_column(default=False, server_default=false())
    reposts_members_only: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Кому видна именно эта запись (followers | friends | close). None — как в настройках
    # автора. Записи с видео всегда с ограничением и в рекомендации не попадают.
    audience: Mapped[str | None] = mapped_column(String(16), default=None)
    likes_count: Mapped[int] = mapped_column(Integer, default=0)
    comments_count: Mapped[int] = mapped_column(Integer, default=0)
    reposts_count: Mapped[int] = mapped_column(Integer, default=0)
    dislikes_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # видят только модераторы
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    author: Mapped[User] = relationship()
    repost_of: Mapped["Post | None"] = relationship(remote_side="Post.id")
    community: Mapped["Community | None"] = relationship()
    # viewonly: строки post_media пишем сами (чтобы задать порядок),
    # а при удалении поста их убирает база (ON DELETE CASCADE).
    media: Mapped[list[Media]] = relationship(
        secondary=post_media, order_by=post_media.c.position, viewonly=True
    )


class ProfilePin(Base):
    __tablename__ = "profile_pins"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), unique=True)


class Like(Base):
    __tablename__ = "likes"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    post_id: Mapped[int] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("comments.id", ondelete="SET NULL"))
    # GIF из каталога (ссылка и размеры) — вместо или вместе с текстом
    gif_url: Mapped[str | None] = mapped_column(String(500), default=None)
    gif_width: Mapped[int | None] = mapped_column(Integer, default=None)
    gif_height: Mapped[int | None] = mapped_column(Integer, default=None)

    # Как в сообщениях, сохраняем ссылку для заглушки после удаления стикера.
    sticker_id: Mapped[int | None] = mapped_column(Integer)
    sticker_pack_id: Mapped[int | None] = mapped_column(Integer)

    @property
    def gif(self) -> dict | None:
        if not self.gif_url:
            return None
        return {"url": self.gif_url, "width": self.gif_width or 0, "height": self.gif_height or 0}

    author: Mapped[User] = relationship()


class StickerPack(Base):
    __tablename__ = "sticker_packs"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(48))
    name_key: Mapped[str] = mapped_column(String(144), unique=True)


class Sticker(Base):
    __tablename__ = "stickers"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    pack_id: Mapped[int] = mapped_column(ForeignKey("sticker_packs.id", ondelete="CASCADE"), index=True)
    image: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


class StickerCollection(Base):
    __tablename__ = "sticker_collection"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    pack_id: Mapped[int] = mapped_column(ForeignKey("sticker_packs.id", ondelete="CASCADE"), primary_key=True)


class CommentReaction(Base):
    __tablename__ = "comment_reactions"

    comment_id: Mapped[int] = mapped_column(ForeignKey("comments.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    value: Mapped[int] = mapped_column(Integer)


# ---------- Мессенджер ----------


class Conversation(Base):
    """Диалог. Пока только личный (kind="direct"), позже добавим групповые."""

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), default="direct")  # direct | group | secret | saved
    # Только для групповых чатов
    title: Mapped[str | None] = mapped_column(String(64), default=None)
    avatar_url: Mapped[str | None] = mapped_column(String(500), default=None)
    # Для личного диалога: "меньший_id:больший_id". Уникальность гарантирует,
    # что у двух людей не появится два разных диалога друг с другом.
    direct_key: Mapped[str | None] = mapped_column(String(64), unique=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Для сортировки списка диалогов: сверху — где последнее сообщение новее
    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None, index=True
    )
    # Чат с Roost: обращение в поддержку. Модераторы видят только сообщения обращения
    # (id больше support_from_message_id) и только пока оно открыто.
    support_status: Mapped[str] = mapped_column(String(16), default="closed", server_default="closed")
    support_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    support_from_message_id: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    roost_utc_offset: Mapped[int | None] = mapped_column(Integer, default=None)  # сдвиг от UTC в минутах
    ai_enabled: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # 1 = ИИ-ответы включены
    ai_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)  # согласие
    ai_day: Mapped[int | None] = mapped_column(Integer, default=None)  # день (UTC), за который считается ai_used
    ai_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # ИИ-ответов за этот день
    ai_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # токенов за этот день
    ai_cost_micro: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # потрачено, миллионные доли $
    ai_consent_v: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # версия принятых условий


class ConversationMember(Base):
    __tablename__ = "conversation_members"

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # id последнего прочитанного сообщения. Всё, что новее, — непрочитанное.
    # Хранить одно число дешевле, чем отметку на каждом сообщении.
    last_read_message_id: Mapped[int] = mapped_column(Integer, default=0)
    # В групповом чате: owner (создатель) | admin | member. В личном — всегда member.
    role: Mapped[str] = mapped_column(String(16), default="member")
    # Без звука: чат не считается в счётчике непрочитанных и не всплывает в уведомлениях
    muted: Mapped[bool] = mapped_column(default=False)
    block_voice: Mapped[bool] = mapped_column(default=False, server_default=false())
    block_circle: Mapped[bool] = mapped_column(default=False, server_default=false())
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


message_media = Table(
    "message_media",
    Base.metadata,
    Column("message_id", ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True),
    Column("media_id", ForeignKey("media.id", ondelete="CASCADE"), primary_key=True, unique=True),
    Column("position", Integer, nullable=False, default=0),
)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    reply_to_id: Mapped[int | None] = mapped_column(ForeignKey("messages.id", ondelete="SET NULL"), index=True)
    reply_to: Mapped["Message | None"] = relationship(remote_side="Message.id")
    # Текст хранится зашифрованным (см. app/crypto.py)
    text: Mapped[str] = mapped_column(EncryptedText, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # GIF из каталога (ссылка и размеры) — вместо или вместе с текстом
    sticker_id: Mapped[int | None] = mapped_column(Integer)
    sticker_pack_id: Mapped[int | None] = mapped_column(Integer)
    gif_url: Mapped[str | None] = mapped_column(String(500), default=None)
    gif_width: Mapped[int | None] = mapped_column(Integer, default=None)
    gif_height: Mapped[int | None] = mapped_column(Integer, default=None)
    # Секретный чат: сообщение зашифровано на устройстве отправителя, сервер хранит
    # только непонятный ему шифротекст (text при этом пустой).
    secret_payload: Mapped[str | None] = mapped_column(Text, default=None)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    pinned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    @property
    def gif(self) -> dict | None:
        if not self.gif_url:
            return None
        return {"url": self.gif_url, "width": self.gif_width or 0, "height": self.gif_height or 0}

    sender: Mapped[User] = relationship()
    media: Mapped[list[Media]] = relationship(
        secondary=message_media, order_by=message_media.c.position, viewonly=True
    )


# ---------- Сообщества и каналы ----------


class MessageReaction(Base):
    __tablename__ = "message_reactions"
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    reaction: Mapped[str] = mapped_column(String(8))


forum_media = Table(
    "forum_media", Base.metadata,
    Column("forum_id", ForeignKey("forums.id", ondelete="CASCADE"), primary_key=True),
    Column("media_id", ForeignKey("media.id", ondelete="CASCADE"), primary_key=True, unique=True),
    Column("position", Integer, nullable=False),
)


class Forum(Base):
    __tablename__ = "forums"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), unique=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text)
    anonymous: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    author: Mapped[User] = relationship()
    media: Mapped[list[Media]] = relationship(secondary=forum_media, order_by=forum_media.c.position, viewonly=True)


class ScheduledPost(Base):
    __tablename__ = "scheduled_posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    community_id: Mapped[int | None] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), nullable=True)
    publish_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

scheduled_media = Table(
    "scheduled_media", Base.metadata,
    Column("schedule_id", ForeignKey("scheduled_posts.id", ondelete="CASCADE"), primary_key=True),
    Column("media_id", ForeignKey("media.id", ondelete="CASCADE"), primary_key=True, unique=True),
)


class Community(Base):
    theme: Mapped[str] = mapped_column(String(16), default="default", server_default="default")
    rules: Mapped[str] = mapped_column(String(4000), default="", server_default="")
    """Сообщество. kind="group" — писать на стене могут все участники,
    kind="channel" — только администраторы (как канал в Telegram)."""

    __tablename__ = "communities"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(32), unique=True, index=True)  # адрес: /c/slug
    name: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(String(1000), default="")
    kind: Mapped[str] = mapped_column(String(16), default="group")
    avatar_url: Mapped[str | None] = mapped_column(String(500), default=None)
    cover_url: Mapped[str | None] = mapped_column(String(500), default=None)
    # Денормализованный счётчик — для списков и рекомендаций без COUNT(*)
    members_count: Mapped[int] = mapped_column(Integer, default=0)
    # Кто может комментировать записи: everyone | members | nobody
    comments_policy: Mapped[str] = mapped_column(String(16), default="everyone")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CommunityMember(Base):
    __tablename__ = "community_members"

    community_id: Mapped[int] = mapped_column(
        ForeignKey("communities.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[str] = mapped_column(String(16), default="member")  # owner | admin | member
    # Показывать ли записи сообщества в моей ленте (можно скрыть, не выходя)
    show_in_feed: Mapped[bool] = mapped_column(default=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------- Уведомления ----------


class Notification(Base):
    """Событие для пользователя: like | comment | follow | repost."""

    __tablename__ = "notifications"
    __table_args__ = (Index("uq_notifications_user_achievement", "user_id", "achievement_code", unique=True),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(  # кому
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    actor_id: Mapped[int] = mapped_column(  # кто сделал
        ForeignKey("users.id", ondelete="CASCADE")
    )
    type: Mapped[str] = mapped_column(String(16))
    achievement_code: Mapped[str | None] = mapped_column(String(32), default=None)
    gift_payload: Mapped[dict | None] = mapped_column(JSON, default=None)
    post_id: Mapped[int | None] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), default=None
    )
    comment_id: Mapped[int | None] = mapped_column(
        ForeignKey("comments.id", ondelete="CASCADE"), default=None
    )
    is_read: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    forum_id: Mapped[int | None] = mapped_column(ForeignKey("forums.id", ondelete="CASCADE"))
    message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    forum: Mapped["Forum | None"] = relationship()
    actor: Mapped[User] = relationship(foreign_keys=[actor_id])
    post: Mapped["Post | None"] = relationship()
    comment: Mapped["Comment | None"] = relationship()


# ---------- Сигналы для рекомендаций ----------


class PostView(Base):
    """Пользователь увидел пост (карточка побыла на экране).

    Нужно рекомендациям: не показывать одно и то же повторно, а позже —
    учиться на том, что человек пролистал, а на чём задержался и что лайкнул.
    """

    __tablename__ = "post_views"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    post_id: Mapped[int] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    source: Mapped[str] = mapped_column(String(16), default="feed")  # где увидел
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------- Чёрный список ----------


class Block(Base):
    """blocker_id заблокировал blocked_id: тот не видит записи, не пишет,
    не комментирует, не подписывается; их записи пропадают из моих лент."""

    __tablename__ = "blocks"

    blocker_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    blocked_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------- Управление рекомендациями ----------


class RecFeedback(Base):
    """Пост помечен «Не интересно» — больше не показывать и учитывать как минус."""

    __tablename__ = "rec_feedback"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    post_id: Mapped[int] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RecMute(Base):
    """Автор или сообщество скрыты из рекомендаций («Не показывать записи …»)."""

    __tablename__ = "rec_mutes"
    __table_args__ = (UniqueConstraint("user_id", "author_id", "community_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), default=None
    )
    community_id: Mapped[int | None] = mapped_column(
        ForeignKey("communities.id", ondelete="CASCADE"), default=None
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    author: Mapped["User | None"] = relationship(foreign_keys=[author_id])
    community: Mapped["Community | None"] = relationship()


# ---------- Безопасность ----------


class EmailCode(Base):
    """Одноразовый код из письма: подтверждение почты, сброс пароля, смена почты.
    Сам код не храним — только его хеш (как пароль)."""

    __tablename__ = "email_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    purpose: Mapped[str] = mapped_column(String(16))  # register | reset | email
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), default=None
    )
    code_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    used: Mapped[bool] = mapped_column(default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Report(Base):
    """Жалоба на пост, комментарий, сообщение, пользователя или сообщество."""

    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("reporter_id", "target_type", "target_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    target_type: Mapped[str] = mapped_column(String(16))  # post | comment | message | user | community
    target_id: Mapped[int] = mapped_column(Integer, index=True)
    # Чей это контент — чтобы модератор мог сразу заблокировать нарушителя
    target_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None, index=True
    )
    reason: Mapped[str] = mapped_column(String(16))  # spam | abuse | violence | adult | fake | other
    comment: Mapped[str] = mapped_column(String(1000), default="")
    # Копия текста на момент жалобы: автор может успеть его удалить или изменить
    snapshot: Mapped[str] = mapped_column(EncryptedText, default="")
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)  # open | resolved | dismissed
    resolved_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    reporter: Mapped[User] = relationship(foreign_keys=[reporter_id])
    target_user: Mapped["User | None"] = relationship(foreign_keys=[target_user_id])


# ---------- Приватность и анкета ----------


class CloseFriend(Base):
    """owner_id добавил friend_id в список «Близкие» — им открыто то,
    что помечено «только близким»."""

    __tablename__ = "close_friends"

    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    friend_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProfileField(Base):
    """Пункт анкеты («Город», «Любимая еда»…). У каждого — свой уровень доступа.
    Значение хранится зашифрованным."""

    __tablename__ = "profile_fields"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    value: Mapped[str] = mapped_column(EncryptedText)
    visibility: Mapped[str] = mapped_column(String(16), default="everyone")


class PushSubscription(Base):
    """Устройство, на которое можно присылать push-уведомления (одно на браузер)."""

    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    user_agent: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------- Истории ----------


class Story(Base):
    community_id: Mapped[int | None] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True, default=None)
    community: Mapped["Community | None"] = relationship()
    """История: фото или видео на 24 часа, только для своих."""

    __tablename__ = "stories"

    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    media_id: Mapped[int] = mapped_column(ForeignKey("media.id", ondelete="CASCADE"))
    caption: Mapped[str] = mapped_column(String(300), default="")
    audience: Mapped[str] = mapped_column(String(16), default="followers")  # followers | friends | close
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    author: Mapped[User] = relationship()
    media: Mapped[Media] = relationship()


class StoryLike(Base):
    __tablename__ = "story_likes"
    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StoryComment(Base):
    __tablename__ = "story_comments"
    id: Mapped[int] = mapped_column(primary_key=True)
    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    author: Mapped[User] = relationship()


class StoryView(Base):
    """Кто посмотрел историю (видно только автору)."""

    __tablename__ = "story_views"

    story_id: Mapped[int] = mapped_column(
        ForeignKey("stories.id", ondelete="CASCADE"), primary_key=True
    )
    viewer_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ActivityDay(Base):
    """В какие дни человек заходил — для статистики (активные, заброшенные аккаунты)."""

    __tablename__ = "activity_days"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True, index=True)
    used_android: Mapped[bool] = mapped_column(default=False, server_default=false())
    used_web: Mapped[bool] = mapped_column(default=False, server_default=false())


class E2EDevice(Base):
    """Устройство (браузер) с ключом для секретных чатов. Закрытый ключ хранится
    только на устройстве; сервер знает лишь открытый."""

    __tablename__ = "e2e_devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    public_key: Mapped[str] = mapped_column(String(200))  # P-256, base64
    label: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SecretChat(Base):
    """Секретный чат: переписка двух устройств. Ключ шифрования каждое из них
    вычисляет само (ECDH), сервер его не знает."""

    __tablename__ = "secret_chats"

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    initiator_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    initiator_device_id: Mapped[int] = mapped_column(ForeignKey("e2e_devices.id", ondelete="CASCADE"))
    peer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    peer_device_id: Mapped[int | None] = mapped_column(
        ForeignKey("e2e_devices.id", ondelete="CASCADE"), default=None
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

# ---------- Анонсы обновлений ----------


class Announcement(Base):
    """Плашка «Новое обновление!» для всех пользователей."""

    __tablename__ = "announcements"

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    button_label: Mapped[str] = mapped_column(String(32), default="")
    button_url: Mapped[str] = mapped_column(String(200), default="")
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AnnouncementRead(Base):
    """Кто закрыл плашку: чтобы не показывать её повторно."""

    __tablename__ = "announcement_reads"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    announcement_id: Mapped[int] = mapped_column(
        ForeignKey("announcements.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------- Чат с Roost: напоминания ----------


class RoostReminder(Base):
    """Напоминание: в remind_at фоновая задача пришлёт сообщение от Roost в чат человека."""

    __tablename__ = "roost_reminders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(EncryptedText, default="")
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    fired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


# ---------- Roost ИИ: настройки и память (часть 4б) ----------
from sqlalchemy import String as _SaString, Text as _SaText  # noqa: E402


class RoostSetting(Base):
    """Настройки ИИ из панели администратора (ключ-значение)."""

    __tablename__ = "roost_settings"

    key: Mapped[str] = mapped_column(_SaString(64), primary_key=True)
    value: Mapped[str] = mapped_column(_SaText, default="")


class RoostAiHistory(Base):
    """Последние реплики диалога человека с ИИ (отдельно от переписки с поддержкой)."""

    __tablename__ = "roost_ai_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(_SaString(16))
    text: Mapped[str] = mapped_column(EncryptedText, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------- Личные заметки о людях (видит только автор) ----------


class UserNote(Base):
    """Личное название и заметка владельца owner_id о человеке target_id.
    Читается и меняется только владельцем: у самого человека и у других её нет."""

    __tablename__ = "user_notes"
    __table_args__ = (UniqueConstraint("owner_id", "target_id", name="uq_user_notes_owner_target"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(64), default="")
    note: Mapped[str] = mapped_column(EncryptedText, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)



# ---------- Дизлайки записей ----------


class PostDislike(Base):
    """«Не нравится». Количество видят только модераторы; для рекомендаций работает как «Не интересно»."""

    __tablename__ = "post_dislikes"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    post_id: Mapped[int] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------- Журнал модерации ----------


class ModEvent(Base):
    """Запись в «деле» аккаунта: что происходило с пользователем.

    Антиспам-предупреждения и таймауты, баны и разбаны, предупреждения и заметки
    модераторов. needs_review — событие ждёт внимания модератора (например,
    автоматический таймаут за спам)."""

    __tablename__ = "mod_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # None — действие выполнила система (антиспам)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)
    # spam_warning | spam_timeout | spam_ban | ban | unban | warn | mute | unmute | note | strikes_reset
    kind: Mapped[str] = mapped_column(String(24), index=True)
    text: Mapped[str] = mapped_column(String(1000), default="")
    needs_review: Mapped[bool] = mapped_column(default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    actor: Mapped["User | None"] = relationship(foreign_keys=[actor_id])


class FileDeletion(Base):
    """Задание переживает удаление владельца и перезапуск сервера."""
    __tablename__ = "file_deletions"
    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(String(500))
    area: Mapped[str] = mapped_column(String(16), default="media")
    receipt_id: Mapped[str | None] = mapped_column(ForeignKey("erasure_receipts.id", ondelete="SET NULL"), index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str] = mapped_column(String(64), default="")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)



class ErasureReceipt(Base):
    """Минимальный журнал для повторного удаления после восстановления копии.
    FK на users намеренно нет: запись должна пережить удаление аккаунта.
    """
    __tablename__ = "erasure_receipts"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer)
    account_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PrivacyRequest(Base):
    __tablename__ = "privacy_requests"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    details: Mapped[str] = mapped_column(EncryptedText)
    contact: Mapped[str] = mapped_column(EncryptedText, default="")
    response: Mapped[str] = mapped_column(EncryptedText, default="")
    status: Mapped[str] = mapped_column(String(24), default="new")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    extended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extension_reason: Mapped[str] = mapped_column(EncryptedText, default="")
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PrivacyRequestEvent(Base):
    __tablename__ = "privacy_request_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("privacy_requests.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(24))
    message: Mapped[str] = mapped_column(EncryptedText, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AndroidPushSubscription(Base):
    __tablename__ = "android_push_subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    token: Mapped[str] = mapped_column(EncryptedText())
    binding: Mapped[str] = mapped_column(String(64))
    token_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RewardGrant(Base):
    __tablename__ = "reward_grants"
    __table_args__ = (UniqueConstraint("user_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    granted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), default=None)
    reason: Mapped[str] = mapped_column(String(500), default="")


class RewardControl(Base):
    __tablename__ = "reward_control"
    id: Mapped[int] = mapped_column(primary_key=True)
    beta_closed: Mapped[bool] = mapped_column(default=False, server_default=false())


class AchievementGrant(Base):
    __tablename__ = "achievement_grants"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    code: Mapped[str] = mapped_column(String(48), primary_key=True)
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    seen: Mapped[bool] = mapped_column(default=False, server_default=false())


class AchievementState(Base):
    __tablename__ = "achievement_state"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    metrics: Mapped[dict] = mapped_column(JSON)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GameResult(Base):
    details: Mapped[dict | None] = mapped_column(JSON, default=None)
    __tablename__ = "game_results"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    game: Mapped[str] = mapped_column(String(16))
    outcome: Mapped[str] = mapped_column(String(8))
    points: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ContestState(Base):
    __tablename__ = "contest_state"
    id: Mapped[int] = mapped_column(primary_key=True)
    finalized: Mapped[bool] = mapped_column(default=False)


class ContestEntry(Base):
    __tablename__ = "contest_entries"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    opted_out: Mapped[bool] = mapped_column(default=False)
    excluded: Mapped[bool] = mapped_column(default=False)
    reason: Mapped[str] = mapped_column(String(500), default="")


class ContestResult(Base):
    __tablename__ = "contest_results"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    place: Mapped[int] = mapped_column(Integer, unique=True)
    units: Mapped[int] = mapped_column(Integer)
    direct: Mapped[int] = mapped_column(Integer)
    second: Mapped[int] = mapped_column(Integer)
    choice: Mapped[list | None] = mapped_column(JSON, default=None)


class PostPoll(Base):
    multiple: Mapped[bool] = mapped_column(default=False)
    __tablename__ = "post_polls"
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    question: Mapped[str] = mapped_column(String(240))
    options: Mapped[list] = mapped_column(JSON)
    closed: Mapped[bool] = mapped_column(default=False)


class PollVote(Base):
    __tablename__ = "poll_votes"
    post_id: Mapped[int] = mapped_column(ForeignKey("post_polls.post_id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    option_index: Mapped[int] = mapped_column(Integer)
    voted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PollChoice(Base):
    __tablename__ = "poll_choices"
    __table_args__ = (ForeignKeyConstraint(["post_id", "user_id"], ["poll_votes.post_id", "poll_votes.user_id"], ondelete="CASCADE"),)
    post_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    option_index: Mapped[int] = mapped_column(Integer, primary_key=True)


class GameVisibility(Base):
    __tablename__ = "game_visibility"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    global_visible: Mapped[bool | None] = mapped_column(default=None)
    friends_visible: Mapped[bool | None] = mapped_column(default=None)


class GameAchievementGrant(Base):
    __tablename__ = "game_achievement_grants"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    code: Mapped[str] = mapped_column(String(48), primary_key=True)
    earned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GameLoadout(Base):
    __tablename__ = "game_loadouts"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    choices: Mapped[dict] = mapped_column(JSON, default=dict)


class AdminTestSession(Base):
    __tablename__ = "admin_test_sessions"
    token_hash: Mapped[str] = mapped_column(String(64),primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id",ondelete="CASCADE"),index=True)
    token_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[dict] = mapped_column(JSON,default=dict)


class ChessMatch(Base):
    __tablename__ = "chess_matches"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    creator_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    white_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    black_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    moves: Mapped[list] = mapped_column(JSON, default=list)
    result: Mapped[str | None] = mapped_column(String(16), nullable=True)
    draw_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    emoji: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
