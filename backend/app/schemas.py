"""Схемы запросов и ответов API (что принимаем и что отдаём наружу)."""
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator


# ---------- Пользователи ----------

# Кто видит: все | подписчики | друзья (взаимная подписка) | близкие | только я
Audience = Literal["everyone", "followers", "friends", "close", "nobody"]


class RegistrationRules(BaseModel):
    # Подтверждение возраста без сбора даты рождения или документов.
    invite_code: str | None = Field(default=None, max_length=32)
    age_confirmed: bool = False
    accepted_terms: bool = False


class UserCreate(RegistrationRules):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_]+$")
    email: EmailStr
    # Требования к паролю проверяет services/passwords.py (с понятными сообщениями)
    password: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=64)


class BotCheck(BaseModel):
    """Поля защиты от ботов в формах регистрации и восстановления."""

    captcha_token: str | None = None  # ответ Cloudflare Turnstile (если включён)
    website: str | None = None  # невидимое поле-ловушка: человек его не заполняет


class SignupIn(BotCheck, RegistrationRules):
    """Регистрация без почты: только имя пользователя и пароль."""

    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(min_length=1, max_length=128)
    display_name: str = Field(default="", max_length=64)  # не указали — будет равно имени пользователя


class SignupResult(BaseModel):
    access_token: str
    token_type: str = "bearer"
    recovery_code: str  # показывается один раз: единственный способ вернуть доступ без почты


class RecoverIn(BotCheck):
    username: str = Field(min_length=3, max_length=32)
    recovery_code: str = Field(min_length=8, max_length=64)
    new_password: str = Field(min_length=1, max_length=128)


class RecoveryCode(BaseModel):
    recovery_code: str


class PrivacyModeIn(BaseModel):
    accepted_policy: bool = False
    mode: Literal["private", "public"]
    display_name: str | None = Field(default=None, min_length=1, max_length=64)
    bio: str | None = Field(default=None, max_length=500)


class PrivacySummary(BaseModel):
    """Что о человеке известно сервису и что из этого публично."""

    mode: str  # private | public | custom
    anonymous: bool  # не указано ни одного личного данного
    provided: list[str]  # что человек указал сам (почта, имя, о себе, фото, пункты анкеты)
    only_email: bool = False  # кроме почты ничего не указано
    public: list[str]  # что из этого видно всем


class RegisterStart(UserCreate, BotCheck):
    """Шаг 1: проверить данные и отправить код на почту."""


class RegisterComplete(UserCreate):
    """Шаг 2: те же данные + код из письма → аккаунт создан."""

    code: str = Field(min_length=4, max_length=12)


class CodeSent(BaseModel):
    sent: bool = True
    resend_after: int  # через сколько секунд можно запросить код снова
    # Только в режиме разработки без почты: код прямо в ответе
    dev_code: str | None = None


class ForgotPassword(BotCheck):
    email: EmailStr


class ResetPassword(BaseModel):
    email: EmailStr
    code: str = Field(min_length=4, max_length=12)
    new_password: str = Field(min_length=1, max_length=128)


class GoogleLogin(RegistrationRules):
    credential: str = Field(min_length=10, max_length=8000)  # ID-токен от кнопки Google


class AuthConfig(BaseModel):
    """Что включено на сервере — сайт по этому решает, какие кнопки показать."""

    google_client_id: str | None
    turnstile_site_key: str | None
    dev_mode: bool
    email_configured: bool
    anonymous_signup: bool = False  # включена ли регистрация без почты


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=64)
    bio: str | None = Field(default=None, max_length=500)
    avatar_url: str | None = Field(default=None, max_length=500)


class UserPublic(BaseModel):
    """То, что видно о пользователе всем."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str
    bio: str
    avatar_url: str | None
    cover_url: str | None = None
    cosmetics: dict | None = Field(default=None, validation_alias=AliasChoices("public_cosmetics", "cosmetics"))
    # «Табличка»: красное «ЗАБАНЕН» рядом с именем — только после бана модерацией
    is_banned: bool = Field(default=False, validation_alias=AliasChoices("shown_banned", "is_banned"))


class UserMe(UserPublic):
    """Свой профиль: плюс приватные поля."""

    email: EmailStr | None = None  # None — человек не указал почту
    created_at: datetime
    privacy_chosen: bool = True
    theme: str = "system"  # тема хранится в аккаунте и синхронизируется между устройствами
    role: str = "user"  # user | moderator | admin
    has_password: bool = True  # False — вход только через Google
    # Ограничен ли доступ (в том числе автоматически антиспамом, без публичной метки)
    restricted: bool = Field(default=False, validation_alias=AliasChoices("is_banned", "restricted"))
    ban_reason: str = ""  # причина действующего бана (только в своём профиле)
    email_verified: bool = True


class Profile(UserPublic):
    # Закрытый профиль: смотрящему не положено видеть подробности —
    # тогда счётчики и «О себе» не отдаются вовсе
    closed: bool = False
    followers_count: int | None
    following_count: int | None
    posts_count: int | None
    is_following: bool  # подписан ли на него тот, кто смотрит
    online: bool = False
    last_seen_at: datetime | None = None
    posts_visible: bool = True  # видит ли смотрящий записи на стене
    can_message: bool = True  # может ли смотрящий написать в личку
    i_blocked: bool = False  # смотрящий заблокировал этого пользователя
    blocked_me: bool = False  # этот пользователь заблокировал смотрящего


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AuthResult(Token):
    new_account: bool = False  # аккаунт только что создан (через Google) — можно предложить настройку


# ---------- Фото ----------

class MediaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str  # относительный адрес: /files/... (клиент дописывает адрес сервера)
    width: int
    height: int
    kind: str = "image"  # image | video | voice | circle
    status: str = "ready"  # processing | ready | failed
    duration: float | None = None
    poster_url: str | None = None
    archived: bool = False  # в архиве: url пустой, достать — POST /media/{id}/restore
    available_until: datetime | None = None  # когда снова уйдёт в архив
    waveform: list[int] | None = None  # голосовые: громкость 0–100 по кусочкам


# ---------- Посты ----------

MAX_PHOTOS_PER_POST = 10


class PostPermissions(BaseModel):
    comments_members_only: bool | None = None
    reposts_members_only: bool | None = None


class PollCreate(BaseModel):
    multiple: bool = False
    question: str = Field(min_length=1,max_length=240)
    options: list[Annotated[str,StringConstraints(min_length=1,max_length=120)]] = Field(min_length=2,max_length=10)

    @field_validator('question')
    @classmethod
    def clean_question(cls,value):
        if not value.strip():
            raise ValueError('Введите вопрос опроса')
        return value.strip()

    @field_validator('options')
    @classmethod
    def clean_options(cls,values):
        values=[v.strip() for v in values]
        if any(not v for v in values) or len({' '.join(v.split()).casefold() for v in values})!=len(values):
            raise ValueError('Варианты должны быть непустыми и разными')
        return values


class PollOptionOut(BaseModel):
    index: int
    text: str
    votes: int


class PollOut(BaseModel):
    multiple: bool = False
    my_votes: list[int] = Field(default_factory=list)
    post_id: int
    question: str
    options: list[PollOptionOut]
    total_votes: int
    my_vote: int | None = None
    closed: bool
    can_close: bool = False


class PostCreate(BaseModel):
    poll: PollCreate | None = None
    text: str = Field(default="", max_length=4000)
    title: str = Field(default="", max_length=120)  # необязательное название
    repost_of_id: int | None = None
    media_ids: list[int] = Field(default_factory=list, max_length=MAX_PHOTOS_PER_POST)
    as_community: bool = False
    comments_members_only: bool = False
    reposts_members_only: bool = False
    # Опубликовать на стене сообщества (иначе — на своей стене)
    community_id: int | None = None
    # Личное видео по умолчанию — подписчикам. В сообществе используется видимость стены.
    audience: Literal["followers", "friends", "close"] | None = None


class ForumCreate(BaseModel):
    title: str = Field(min_length=1, max_length=64)
    description: str = Field(min_length=1, max_length=4000)
    anonymous: bool = False
    media_ids: list[int] = Field(default_factory=list, max_length=MAX_PHOTOS_PER_POST)


class ForumOut(BaseModel):
    id: int
    title: str
    description: str
    anonymous: bool
    created_at: datetime
    author: UserPublic | None
    media: list[MediaOut]
    can_delete: bool = False


class CommunityBrief(BaseModel):
    """Коротко о сообществе — для шапки поста."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    kind: str
    avatar_url: str | None


class PostOut(BaseModel):
    poll: PollOut | None = None
    allowed_mentions: list[str] = Field(default_factory=list)
    id: int
    author: UserPublic
    text: str
    title: str = ""
    created_at: datetime
    likes_count: int
    comments_count: int
    reposts_count: int
    liked_by_me: bool
    disliked_by_me: bool = False
    dislikes_count: int | None = None  # только для модераторов, остальным null
    media: list[MediaOut] = []
    community: CommunityBrief | None = None
    as_community: bool = False
    comments_members_only: bool = False
    reposts_members_only: bool = False
    can_repost: bool = True
    can_delete: bool = False  # автор поста или администратор сообщества
    audience: str | None = None  # followers | friends | close — запись не для всех
    pinned_in_profile: bool = False
    rec_reason: str | None = None  # в рекомендациях: почему пост показан
    is_repost: bool = False
    repost_of: "PostOut | None" = None
    # Это репост записи, которую смотрящему видеть нельзя (автор закрыл записи)
    repost_unavailable: bool = False


class PostPage(BaseModel):
    """Страница ленты. next_from передаётся в start_from следующего запроса."""

    items: list[PostOut]
    next_from: int | None


# ---------- GIF ----------

class GifIn(BaseModel):
    url: str = Field(max_length=500)
    width: int
    height: int


class GifOut(BaseModel):
    url: str
    width: int
    height: int


class GifConfig(BaseModel):
    enabled: bool
    provider: str = "klipy"
    key: str | None = None  # ключ для поиска из браузера (так требует KLIPY)


# ---------- Комментарии ----------

class CommentReactionIn(BaseModel):
    value: Literal[-1, 0, 1]


class CommentCreate(BaseModel):
    parent_id: int | None = None
    text: str = Field(default="", max_length=2000)
    gif: GifIn | None = None
    sticker_id: int | None = Field(default=None, gt=0)


class CommentOut(BaseModel):
    allowed_mentions: list[str] = Field(default_factory=list)
    model_config = ConfigDict(from_attributes=True)

    id: int
    post_id: int
    author: UserPublic
    text: str
    created_at: datetime
    gif: GifOut | None = None
    sticker_id: int | None = None
    sticker_pack_id: int | None = None

    parent_id: int | None = None
    reply_to_username: str | None = None
    likes_count: int = 0
    dislikes_count: int = 0
    my_reaction: int = 0


class CommentPage(BaseModel):
    items: list[CommentOut]
    next_from: int | None


# ---------- Мессенджер ----------

class StickerPackOut(BaseModel):
    id: int
    name: str
    own: bool
    added: bool
    sticker_ids: list[int]


class MessageCreate(BaseModel):
    reply_to_id: int | None = Field(None, gt=0)
    sticker_id: int | None = None
    text: str = Field(default="", max_length=4000)
    media_ids: list[int] = Field(default_factory=list, max_length=MAX_PHOTOS_PER_POST)
    gif: "GifIn | None" = None
    # Секретный чат: зашифрованное на устройстве сообщение (base64). Сервер его не читает.
    secret: str | None = Field(default=None, max_length=24000, pattern=r"^[A-Za-z0-9+/=.]+$")


ReactionKind = Literal["up", "down", "heart", "poop"]


class MessageReactionIn(BaseModel):
    reaction: ReactionKind | None


class MessageQuote(BaseModel):
    id: int
    sender: UserPublic | None
    preview: str


class ChatMediaItem(MediaOut):
    message_id: int
    sender: UserPublic | None


class ChatMediaPage(BaseModel):
    items: list[ChatMediaItem]
    next_before: tuple[int, int] | None = None


class MessageOut(BaseModel):
    reply_to: MessageQuote | None = None
    reactions: dict[ReactionKind, int] = Field(default_factory=dict)
    my_reaction: ReactionKind | None = None
    sticker_id: int | None = None
    sticker_pack_id: int | None = None
    id: int
    conversation_id: int
    sender_id: int
    sender: UserPublic | None = None  # в групповых чатах показываем имя отправителя
    text: str
    created_at: datetime
    media: list[MediaOut] = []
    gif: "GifOut | None" = None
    secret: str | None = None  # шифротекст секретного чата
    edited_at: datetime | None = None  # «изменено»
    pinned_at: datetime | None = None  # закреплено


class MessageEdit(BaseModel):
    text: str = Field(default="", max_length=4000)
    secret: str | None = Field(default=None, max_length=24000, pattern=r"^[A-Za-z0-9+/=.]+$")


class MessagePage(BaseModel):
    """Сообщения от старых к новым и курсоры для перехода в обе стороны."""

    items: list[MessageOut]
    next_before: int | None
    next_after: int | None = None


class Peer(UserPublic):
    """Собеседник: профиль + в сети ли он сейчас."""

    online: bool
    last_seen_at: datetime | None


class ConversationOut(BaseModel):
    id: int
    kind: str  # direct | group | secret | saved («Избранное»)
    # Личный диалог: собеседник. Групповой: None, вместо него title и avatar_url.
    peer: Peer | None
    title: str | None = None
    avatar_url: str | None = None
    members_count: int = 2
    my_role: str = "member"  # owner | admin | member
    last_message: MessageOut | None
    unread_count: int
    # До какого сообщения переписку прочитал собеседник (в группе — хотя бы
    # один из участников). Нужно для двойных галочек.
    peer_last_read_message_id: int
    muted: bool = False  # чат без звука (мои настройки)
    block_voice: bool = False
    block_circle: bool = False
    can_send_voice: bool = True
    can_send_circle: bool = True
    can_send: bool = True  # можно ли писать (личка: приватность собеседника и блокировки)
    # Секретный чат: моё устройство в нём (None — я собеседник и ещё не открыл чат)
    secret_device_id: int | None = None
    secret_active: bool = False
    pinned: MessageOut | None = None  # последнее закреплённое сообщение
    pinned_count: int = 0
    can_pin: bool = True  # в группе закрепляют только админы
    support_status: str = "closed"  # чат с Roost: обращение open | closed


class GroupCreate(BaseModel):
    title: str = Field(min_length=1, max_length=64)
    usernames: list[str] = Field(default_factory=list, max_length=200)


class GroupUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=64)


class MembersAdd(BaseModel):
    usernames: list[str] = Field(min_length=1, max_length=200)


class ConversationMemberOut(BaseModel):
    user: Peer
    role: str


class RoleUpdate(BaseModel):
    role: Literal["admin", "member"]


class DirectCreate(BaseModel):
    username: str


class ReadIn(BaseModel):
    message_id: int


class UnreadOut(BaseModel):
    conversations: int  # сколько диалогов с непрочитанными


# ---------- Сообщества ----------

CommunityName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class CommunityCreate(BaseModel):
    slug: str = Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_]+$")
    name: CommunityName
    description: str = Field(default="", max_length=1000)
    kind: Literal["group", "channel"] = "group"


class CommunityUpdate(BaseModel):
    theme: Literal["default", "ocean", "garden", "sunset", "night", "rose"] | None = None
    rules: str | None = Field(default=None, max_length=4000)
    name: CommunityName | None = None
    description: str | None = Field(default=None, max_length=1000)
    comments_policy: Literal["everyone", "members", "nobody"] | None = None


class CommunityOut(CommunityBrief):
    theme: str = "default"
    rules: str = ""
    cover_url: str | None = None
    description: str
    members_count: int
    my_role: str | None  # None — не участник
    can_post: bool  # может ли смотрящий писать на стене
    comments_policy: str = "everyone"
    show_in_feed: bool = True  # мои настройки: показывать записи в ленте


class CommunityOwnerTransfer(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_]+$")


class CommunityMemberSettings(BaseModel):
    show_in_feed: bool


class CommunityMemberOut(BaseModel):
    user: UserPublic
    role: str


# ---------- Уведомления ----------

class NotificationPost(BaseModel):
    """Пост, к которому относится уведомление, — коротко."""

    id: int
    text: str
    image_url: str | None


class NotificationOut(BaseModel):
    chess: dict | None = None
    gift: dict | None = None
    achievement: dict | None = None
    id: int
    type: str  # like | comment | follow | repost
    actor: UserPublic | None
    post: NotificationPost | None
    forum_id: int | None = None
    message_id: int | None = None
    comment_text: str | None
    is_read: bool
    created_at: datetime


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    next_before: int | None


class CountOut(BaseModel):
    count: int


# ---------- Рекомендации ----------

class ViewsIn(BaseModel):
    """Какие посты пользователь увидел на экране."""

    post_ids: list[int] = Field(min_length=1, max_length=100)
    source: Literal["feed", "recommended", "profile", "community", "post", "search"] = "feed"


class RecommendedPage(BaseModel):
    """Страница рекомендаций. next_from — непрозрачная строка, передайте её как есть."""

    items: list[PostOut]
    next_from: str | None


# ---------- Настройки аккаунта ----------

class SettingsOut(BaseModel):
    profile_timezone: str | None = None
    privacy_chosen: bool
    model_config = ConfigDict(from_attributes=True)

    # Аккаунт
    username: str
    email: EmailStr | None = None
    has_password: bool
    # Приватность
    profile_visibility: str
    posts_visibility: str
    achievements_visibility: str
    messages_from: str
    mentions_from: str
    comments_from: str
    show_online: bool
    read_receipts: bool
    searchable: bool
    discoverable: bool
    # Уведомления
    notify_likes: bool
    notify_comments: bool
    notify_follows: bool
    notify_reposts: bool
    desktop_notifications: bool
    push_preview: bool
    # Рекомендации
    rec_people: bool
    rec_communities: bool
    # Внешний вид
    theme: str
    appearance: dict | None = None
    wall_public: bool = False


class AccountAppearance(BaseModel):
    options: dict[str, str | int | float | bool] = Field(default_factory=dict, max_length=32)
    photo: str | None = Field(default=None, max_length=1_500_000, pattern=r"^data:image/jpeg;base64,[A-Za-z0-9+/]+=*$")


class WallPage(BaseModel):
    public: bool
    items: list[MediaOut] = Field(default_factory=list)
    next_before: int | None = None


class SettingsUpdate(BaseModel):
    """Меняются только переданные поля."""

    profile_visibility: Audience | None = None
    posts_visibility: Audience | None = None
    achievements_visibility: Audience | None = None
    messages_from: Literal["everyone", "following", "nobody"] | None = None
    mentions_from: Literal["everyone", "friends", "nobody"] | None = None
    comments_from: Literal["everyone", "followers", "nobody"] | None = None
    show_online: bool | None = None
    read_receipts: bool | None = None
    searchable: bool | None = None
    discoverable: bool | None = None
    notify_likes: bool | None = None
    notify_comments: bool | None = None
    notify_follows: bool | None = None
    notify_reposts: bool | None = None
    desktop_notifications: bool | None = None
    push_preview: bool | None = None
    rec_people: bool | None = None
    rec_communities: bool | None = None
    appearance: AccountAppearance | None = None
    wall_public: bool | None = None
    theme: Literal["system", "light", "dark"] | None = None


class PasswordConfirm(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class EmailChangeStart(PasswordConfirm):
    email: EmailStr


class EmailChange(BaseModel):
    email: EmailStr
    code: str = Field(min_length=4, max_length=12)


class UsernameChange(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-zA-Z0-9_]+$")


class ConversationSettings(BaseModel):
    muted: bool | None = None
    block_voice: bool | None = None
    block_circle: bool | None = None


class RecHideIn(BaseModel):
    """Скрыть из рекомендаций автора (username) или сообщество (slug)."""

    username: str | None = None
    slug: str | None = None


class RecMuteOut(BaseModel):
    id: int
    author: UserPublic | None
    community: CommunityBrief | None


# ---------- Анкета и «Близкие» ----------

class ProfileFieldDef(BaseModel):
    key: str
    label: str
    placeholder: str
    max_length: int
    default_visibility: str


class ProfileFieldIn(BaseModel):
    key: str = Field(max_length=32)
    value: str = Field(max_length=500)
    visibility: Audience = "everyone"


class ProfileFieldsIn(BaseModel):
    fields: list[ProfileFieldIn] = Field(max_length=50)


class ProfileFieldOut(BaseModel):
    key: str
    label: str
    value: str
    visibility: str


class AboutItem(BaseModel):
    key: str
    label: str
    value: str


# ---------- Жалобы и модерация ----------

ReportTarget = Literal["post", "comment", "message", "user", "community", "sticker_pack", "forum"]
ReportReason = Literal["spam", "abuse", "violence", "adult", "fake", "other"]


class ReportIn(BaseModel):
    target_type: ReportTarget
    target_id: int
    reason: ReportReason
    comment: str = Field(default="", max_length=1000)


class ReportCreated(BaseModel):
    id: int


class ModerationItem(BaseModel):
    """Одна «карточка» очереди: все открытые жалобы на один объект."""

    target_type: str
    target_id: int
    reports_count: int
    reports_total: int = 0
    owner_reports_total: int = 0
    reasons: dict[str, int]  # причина → сколько раз
    comments: list[str]  # что написали жалующиеся
    snapshot: str  # текст на момент первой жалобы
    exists: bool  # объект ещё не удалён
    link: str | None  # где посмотреть на сайте
    target_user: UserPublic | None
    target_user_banned: bool
    first_at: datetime
    last_at: datetime
    status: str = "open"  # open | resolved | dismissed
    resolved_at: datetime | None = None
    resolved_by: UserPublic | None = None  # кто рассмотрел


class ModerationAction(BaseModel):
    target_type: ReportTarget
    target_id: int
    # dismiss — нарушения нет; remove — удалить; ban — заблокировать автора;
    # remove_ban — и то и другое
    action: Literal["dismiss", "remove", "ban", "remove_ban"]
    ban_days: int | None = Field(default=None, ge=1, le=3650)  # None — навсегда
    reason: str = Field(default="", max_length=500)  # причина бана — её увидит пользователь


class BanIn(BaseModel):
    days: int | None = Field(default=None, ge=1, le=3650)
    reason: str = Field(default="", max_length=500)


class RoleIn(BaseModel):
    role: Literal["user", "moderator", "admin"]


class ModUser(UserPublic):
    role: str
    banned_until: datetime | None
    ban_reason: str
    open_reports: int
    muted_until: datetime | None = None
    spam_strikes: int = 0
    ban_auto: bool = False  # заблокирован антиспамом, ждёт решения модератора


class ModEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    text: str
    needs_review: bool
    created_at: datetime
    actor: UserPublic | None = None  # None — система (антиспам)
    username: str | None = None  # чьё это дело (в общей ленте событий)


class CaseReport(BaseModel):
    """Жалоба из «дела» аккаунта (и на него, и его собственные)."""

    id: int
    target_type: str
    target_id: int
    reason: str
    comment: str
    snapshot: str
    status: str
    created_at: datetime
    reporter: UserPublic | None = None


class UserCase(BaseModel):
    """Всё об аккаунте для модератора: состояние, журнал, жалобы на него."""

    user: ModUser
    created_at: datetime
    muted_until: datetime | None
    spam_strikes: int
    events: list[ModEventOut]
    reports_against: list[CaseReport]
    reports_against_total: int
    reports_by_total: int  # сколько жалоб подал сам (много отклонённых — признак злоупотребления)
    reports_by_dismissed: int


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class MuteIn(BaseModel):
    minutes: int = Field(ge=1, le=43200)  # до 30 суток
    reason: str = Field(default="", max_length=500)


# ---------- Push-уведомления ----------

class PushKey(BaseModel):
    enabled: bool
    public_key: str


class PushKeys(BaseModel):
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class PushSubscribeIn(BaseModel):
    """Ровно то, что отдаёт браузер: subscription.toJSON()."""

    endpoint: str = Field(max_length=1000)
    keys: PushKeys


class PushUnsubscribeIn(BaseModel):
    endpoint: str = Field(max_length=1000)


# ---------- Истории ----------

class StoryCreate(BaseModel):
    community_id: int | None = Field(default=None, gt=0)
    media_id: int
    caption: str = Field(default="", max_length=300)
    audience: Literal["followers", "friends", "close"] = "followers"


class StoryOut(BaseModel):
    community_id: int | None = None
    can_manage: bool = False
    can_interact: bool = True
    likes_count: int = 0
    liked_by_me: bool = False
    comments_count: int = 0
    id: int
    media: MediaOut
    caption: str
    audience: str
    created_at: datetime
    expires_at: datetime
    seen: bool = False
    views_count: int | None = None  # только для автора


class StoryArchivePage(BaseModel):
    community: CommunityBrief | None = None
    items: list[StoryOut]
    next_from: int | None = None


class StoryGroup(BaseModel):
    """Истории одного человека — один кружок в ленте историй."""

    author: UserPublic | None = None
    community: CommunityBrief | None = None
    can_manage: bool = False
    stories: list[StoryOut]
    all_seen: bool


class StoryCommentCreate(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class StoryCommentOut(BaseModel):
    id: int
    author: UserPublic
    text: str
    created_at: datetime
    can_delete: bool = False


class StoryCommentPage(BaseModel):
    items: list[StoryCommentOut]
    next_before: int | None = None


class StoryViewer(BaseModel):
    liked: bool = False
    user: UserPublic
    viewed_at: datetime


PostOut.model_rebuild()
MessageCreate.model_rebuild()
MessageOut.model_rebuild()


# ---------- Статистика для владельца ----------


class DayCount(BaseModel):
    day: date
    count: int


class AdminStats(BaseModel):
    generated_at: datetime
    users_total: int
    users_today: int
    users_7d: int
    users_30d: int
    users_google: int
    users_banned: int
    online_now: int
    online_android: int = 0
    online_web: int = 0
    online_both: int = 0
    online_unknown: int = 0
    today_android: int = 0
    today_web: int = 0
    today_both: int = 0
    today_unknown: int = 0
    active_today: int
    active_7d: int
    active_30d: int
    abandoned: int  # не заходили больше недели
    never_returned: int  # из них — зарегистрировались и больше не приходили
    push_devices: int
    posts_total: int
    posts_today: int
    comments_total: int
    likes_total: int
    messages_total: int
    messages_today: int
    secret_chats: int
    group_chats: int
    communities: int
    stories_active: int
    videos: int
    voices: int
    sticker_packs_total: int
    reports_open: int
    registrations: list[DayCount]
    active_users: list[DayCount]
    messages: list[DayCount]
    uptime_seconds: int
    uploads_bytes: int
    archive_bytes: int
    db_bytes: int
    disk_total_bytes: int
    disk_free_bytes: int
    memory_total_bytes: int
    memory_free_bytes: int


# ---------- Друзья и подписчики ----------


class ConnectionItem(BaseModel):
    user: "Peer"
    since: datetime  # когда подписались
    i_follow: bool
    follows_me: bool


class ConnectionPage(BaseModel):
    items: list[ConnectionItem]
    next_offset: int | None = None


class ConnectionCounts(BaseModel):
    friends: int
    followers: int
    following: int

class AnnouncementIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    button_label: str = Field(default="", max_length=32)
    button_url: str = Field(default="", max_length=200)


class AnnouncementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    button_label: str
    button_url: str
    created_at: datetime