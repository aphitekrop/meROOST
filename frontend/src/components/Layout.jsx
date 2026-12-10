import {SparkIcon} from "./Icons.jsx";
import InviteCopyButton from "./InviteCopyButton.jsx";
import AchievementWatcher from "./achievements/AchievementWatcher.jsx";
import { GAMES_ENABLED } from "../features.js";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useManagedGroups } from "../hooks/useManagedGroups.js";
import PullToRefresh from "./PullToRefresh.jsx";
import { isAndroidApp } from "../native.js";
import { refreshPage } from "../refreshPage.js";
import { RefreshIcon } from "./Icons.jsx";
import { useLayoutMetrics } from "../hooks/useLayoutMetrics.js";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { APP_NAME } from "../config.js";
import { useRealtimeEvent } from "../hooks/useRealtimeEvent.js";
import { forgetPushOnLogout, syncPush, useNotificationClicks } from "../pwa.js";
import Avatar from "./Avatar.jsx";
import BannedBanner from "./BannedBanner.jsx";
import UserName from "./UserName.jsx";
import { useThemeToggle } from "./ThemeToggle.jsx";
import {
  ArchiveIcon,
  BellIcon,
  ChartIcon,
  HeartHandIcon,
  HomeIcon,
  GameIcon,
  LogoutIcon,
  MessageIcon,
  MoonIcon,
  SunIcon,
  SearchIcon,
  SettingsIcon,
  ShieldIcon,
  UserIcon,
  UsersIcon,
} from "./Icons.jsx";

export function Logo() {
  return (
    <Link to="/" className="logo">
      <img className="logo-mark" src="/icons/logo.svg" alt="" width="32" height="32" />
      <span className="logo-text">
        {APP_NAME}
        <span className="logo-beta">0.6 · beta</span>
      </span>
    </Link>
  );
}

// Сколько диалогов с непрочитанными — для значка в меню и заголовка вкладки
function useUnreadCount(myId) {
  const [count, setCount] = useState(0);
  const refresh = useCallback(() => {
    api
      .unreadCount()
      .then((r) => setCount(r.conversations))
      .catch(() => {});
  }, []);

  useEffect(refresh, [refresh]);
  useRealtimeEvent("connected", refresh);
  useRealtimeEvent("message", (e) => {
    if (e.message.sender_id !== myId) refresh();
  });
  useRealtimeEvent("message_deleted", ({ forum }) => { if (!forum) refresh(); });
  useRealtimeEvent("read", (e) => {
    if (e.user_id === myId) refresh();
  });

  return count;
}

// Непрочитанные уведомления — для колокольчика
function useNotificationCount() {
  const [count, setCount] = useState(0);
  const refresh = useCallback(() => {
    api
      .notificationsUnread()
      .then((r) => setCount(r.count))
      .catch(() => {});
  }, []);
  useEffect(refresh, [refresh]);
  useRealtimeEvent("connected", refresh);
  useRealtimeEvent("notification", (e) => setCount(e.unread));
  useRealtimeEvent("notifications_read", () => setCount(0));
  return [count, setCount];
}

// Всплывающие уведомления браузера о новых сообщениях (если включены в настройках).
// Не беспокоим, если чат «без звука» или он и так открыт на экране.
function useDesktopNotifications(myId, enabled) {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  useRealtimeEvent("message", ({ message, muted }) => {
    if (!enabled || muted || message.sender_id === myId) return;
    if (!("Notification" in window) || Notification.permission !== "granted") return;
    const chatOpen = pathname === `/messages/${message.conversation_id}`;
    if (chatOpen && !document.hidden) return;
    const title = message.sender?.display_name || "Новое сообщение";
    const body = message.text || (message.media?.length ? "Фото" : "");
    const n = new Notification(title, { body, tag: `conv-${message.conversation_id}` });
    n.onclick = () => {
      window.focus();
      navigate(`/messages/${message.conversation_id}`);
      n.close();
    };
  });
}

// Сколько объектов ждут модератора (обновляется раз в минуту)
function useModerationCount(enabled) {
  const [count, setCount] = useState(0);
  const { pathname } = useLocation();
  const load = useCallback(() => {
    if (enabled) api.moderationCount().then((r) => setCount(r.count)).catch(() => {});
  }, [enabled]);
  useEffect(() => {
    if (!enabled) return;
    load();
    const t = setInterval(load, 60_000);
    window.addEventListener("mod-count-refresh", load);
    return () => {
      clearInterval(t);
      window.removeEventListener("mod-count-refresh", load);
    };
  }, [enabled, pathname, load]);
  // Сервер сообщает о новой жалобе или срабатывании антиспама сразу
  useRealtimeEvent("moderation", load);
  return count;
}

function Counter({ value }) {
  if (!value) return null;
  return <span className="nav-dot">{value > 99 ? "99+" : value}</span>;
}

// Меню под аватаром: профиль, сообщества, настройки, модерация, тема, выход
function AccountMenu({ me, isModerator, reports, onLogout }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const { pathname } = useLocation();
  const theme = useThemeToggle();

  useEffect(() => setOpen(false), [pathname]); // перешли по ссылке — закрываем
  useEffect(() => {
    if (!open) return;
    const close = (e) => !ref.current?.contains(e.target) && setOpen(false);
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className="account-menu" ref={ref}>
      <button
        type="button"
        className="account-btn"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label="Меню аккаунта"
      >
        <span className="nav-icon">
          <Avatar user={me} size={34} />
          {isModerator && <Counter value={reports} />}
        </span>
        <span className="topbar-name"><UserName user={me} /></span>
      </button>
      {open && (
        <div className="account-dropdown card" role="menu">
          {/* Временно скрыто; маршрут и страница конкурса сохранены для будущего возвращения.
          <Link to="/contest" className="contest-menu-link" role="menuitem"><span aria-hidden="true">✦</span> КОНКУРС</Link>
          */}
          <Link to={`/u/${me.username}`} className="account-head" role="menuitem">
            <Avatar user={me} size={44} />
            <span className="account-head-text">
              <b><UserName user={me} /></b>
              <span className="muted small">@{me.username}</span>
            </span>
          </Link>
          <div className="account-sep" />
          <Link to={`/u/${me.username}`} role="menuitem">
            <UserIcon size={19} /> Профиль
          </Link>
          <div className="friends-menu-entry"><Link to="/friends" role="menuitem">
            <HeartHandIcon size={19} /> Друзья и подписчики
          </Link><InviteCopyButton /></div>
          <Link to="/communities" role="menuitem">
            <UsersIcon size={19} /> Группы
          </Link>
          <Link to="/stories/archive" role="menuitem">
            <ArchiveIcon size={19} /> Архив историй
          </Link>
          <Link to="/scheduled-posts" role="menuitem"><ArchiveIcon size={19}/> Отложенные записи</Link>
          <Link to="/achievements" role="menuitem"><SparkIcon size={19}/> Достижения</Link>
          <Link to="/settings" role="menuitem">
            <SettingsIcon size={19} /> Настройки
          </Link>
          {isModerator && (
            <Link to="/moderation" role="menuitem">
              <ShieldIcon size={19} /> Модерация
              {reports > 0 && <span className="account-count">{reports > 99 ? "99+" : reports}</span>}
            </Link>
          )}
          {me.role === "admin" && (
            <Link to="/admin/stats" role="menuitem">
              <ChartIcon size={19} /> Статистика
            </Link>
          )}
          {isAndroidApp() && <button type="button" role="menuitem" onClick={() => { setOpen(false); refreshPage(); }}>
            <RefreshIcon size={19} /> Обновить страницу
          </button>}
          <div className="account-sep" />
          <button type="button" role="menuitem" onClick={theme.toggle}>
            {theme.isDark ? <SunIcon size={19} /> : <MoonIcon size={19} />} {theme.label}
          </button>
          <button type="button" role="menuitem" className="danger-text" onClick={onLogout}>
            <LogoutIcon size={19} /> Выйти
          </button>
        </div>
      )}
    </div>
  );
}

export default function Layout() {
  const { me, logout, settings } = useAuth();
  const ownedGroups = useManagedGroups().some(c => c.my_role === "owner");
  const unread = useUnreadCount(me.id);
  useDesktopNotifications(me.id, Boolean(settings?.desktop_notifications));
  const [notifications, setNotifications] = useNotificationCount();
  const isModerator = me.role === "moderator" || me.role === "admin";
  const navigate = useNavigate();
  useNotificationClicks(navigate);
  // Подписка этого устройства на push привязывается к вошедшему аккаунту
  useEffect(() => {
    syncPush();
    const refreshPush = () => { if (!document.hidden) syncPush(); };
    document.addEventListener("visibilitychange", refreshPush);
    return () => document.removeEventListener("visibilitychange", refreshPush);
  }, [me.id]);
  const reports = useModerationCount(isModerator);
  const { pathname } = useLocation();
  // Мессенджеру, настройкам и каталогу игр нужно больше места, чем колонке ленты
  const chatLayout = pathname.startsWith("/messages") || /^\/forums\/\d+$/.test(pathname);
  useLayoutMetrics(pathname);
  const gamesLayout = pathname === "/games" || pathname === "/games/";
  const wide = chatLayout || gamesLayout || pathname.startsWith("/settings");

  // На странице уведомлений счётчик сразу гасим
  useEffect(() => {
    if (pathname === "/notifications") setNotifications(0);
  }, [pathname, notifications, setNotifications]);

  // Число в заголовке вкладки: непрочитанные диалоги + уведомления
  useEffect(() => {
    const total = unread + notifications;
    document.title = total > 0 ? `(${total}) ${APP_NAME}` : APP_NAME;
  }, [unread, notifications]);

  if (GAMES_ENABLED && (/^\/games\/(mines|sudoku|solitaire|snake|2048|water|mahjong|hexa)\/?$/.test(pathname)||pathname.startsWith("/games/chess"))) return <Outlet />;

  return (
    <div className={chatLayout ? `chat-layout ${/^\/messages\/\d+\/?$/.test(pathname) ? "active-chat-layout" : ""}` : "standard-layout"}>
      <AchievementWatcher userId={me.id} />
      <PullToRefresh />
      <header className="topbar">
        <div className="topbar-inner">
          <Logo />
          <div className="topbar-user">
            <Link
              to="/notifications"
              className="btn btn-ghost btn-sm bell"
              title="Уведомления"
              aria-label={notifications ? `Уведомления: ${notifications} новых` : "Уведомления"}
            >
              <span className="nav-icon">
                <BellIcon size={21} />
                <Counter value={notifications} />
              </span>
            </Link>
            <AccountMenu
              me={me}
              isModerator={isModerator}
              reports={reports}
              onLogout={async () => {
                await forgetPushOnLogout();
                logout();
              }}
            />
          </div>
        </div>
      </header>

      <div className={`page ${wide ? "page-wide" : ""} ${gamesLayout ? "page-games" : ""}`}>
        <nav className="sidenav">
          <NavLink to="/" end>
            <span className="nav-icon"><HomeIcon /></span><span className="nav-label">Лента</span>
          </NavLink>
          <NavLink to="/search">
            <span className="nav-icon"><SearchIcon /></span><span className="nav-label">Поиск</span>
          </NavLink>
          <NavLink to="/messages">
            <span className="nav-icon">
              <MessageIcon />
              <Counter value={unread} />
            </span>
            <span className="nav-label"><span className="nav-label-long">Сообщения</span><span className="nav-label-short">Чаты</span></span>
          </NavLink>
          {GAMES_ENABLED && <NavLink to="/games"><span className="nav-icon"><GameIcon /></span><span className="nav-label">Игры</span></NavLink>}
          {/* Остальные разделы на телефоне доступны через меню аватара. */}
          <NavLink to={ownedGroups ? "/communities?tab=owned" : "/communities"} className={ownedGroups ? "nav-group-owner" : "nav-extra"}>
            <span className="nav-icon"><UsersIcon /></span><span className="nav-label"><span className="group-nav-desktop">Группы</span><span className="group-nav-mobile">Группа</span></span>
          </NavLink>
          <NavLink to={`/u/${me.username}`} className="nav-extra">
            <span className="nav-icon"><UserIcon /></span><span className="nav-label">Профиль</span>
          </NavLink>
          <div className="nav-extra friends-nav-entry"><NavLink to="/friends">
            <span className="nav-icon"><HeartHandIcon /></span><span className="nav-label">Друзья</span>
          </NavLink><InviteCopyButton /></div>
          {isModerator && (
            <NavLink to="/moderation" className="nav-extra">
              <span className="nav-icon">
                <ShieldIcon />
                <Counter value={reports} />
              </span>
              <span className="nav-label">Модерация</span>
            </NavLink>
          )}
        </nav>

        <main className={`content ${wide ? "content-wide" : ""}`}>
          <BannedBanner me={me} />
          <Outlet />
        </main>
      </div>
    </div>
  );
}
