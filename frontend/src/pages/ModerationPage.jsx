// Модерация: очередь жалоб и управление пользователями. Видна модераторам и администраторам.
import { useCallback, useEffect, useState } from "react";
import { Link, NavLink, Navigate, useParams } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import Avatar from "../components/Avatar.jsx";
import { FlagIcon, ShieldIcon, UsersIcon } from "../components/Icons.jsx";
import Modal from "../components/Modal.jsx";
import { REASONS, TARGET_NAMES } from "../components/Report.jsx";
import { useToast } from "../components/Toast.jsx";
import { timeAgo } from "../utils.js";
import SupportSection from "../components/SupportSection.jsx";
import { AiAdminPanel } from "../components/messenger/AiAdminPanel.jsx";
import UserCase, { EventRow } from "../components/UserCase.jsx";

import {AdminTestModeControl} from "../components/AdminTestMode.jsx";

const REASON_TEXT = { ...Object.fromEntries(REASONS), review: "Проверка нового пака" };
const ROLE_TEXT = { user: "Пользователь", moderator: "Модератор", admin: "Администратор" };
const BAN_OPTIONS = [
  [1, "1 день"],
  [7, "7 дней"],
  [30, "30 дней"],
  [null, "Навсегда"],
];

function untilText(date) {
  if (!date) return "";
  const d = new Date(date);
  return d.getFullYear() >= 9999 ? "навсегда" : `до ${d.toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" })}`;
}

// Окно «заблокировать»: срок + причина (её увидит пользователь при входе)
function BanModal({ user, onBan, onClose, withRemove = false }) {
  const [days, setDays] = useState(7);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Modal title={`Заблокировать ${user.display_name}`} onClose={onClose}>
      <form
        className="report-form"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          await onBan(days, reason.trim());
          setBusy(false);
        }}
      >
        <div className="segmented" role="radiogroup" aria-label="Срок">
          {BAN_OPTIONS.map(([value, label]) => (
            <button key={label} type="button" className={days === value ? "active" : ""} onClick={() => setDays(value)}>
              {label}
            </button>
          ))}
        </div>
        <label className="field">
          <span className="field-label">Причина — её увидит пользователь</span>
          <input className="input" maxLength={500} placeholder="Например: спам в комментариях" value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
        {withRemove && <p className="muted small">Объект жалобы тоже будет удалён.</p>}
        <div className="row-gap">
          <button className="btn btn-primary danger-bg" disabled={busy}>
            Заблокировать
          </button>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Отмена
          </button>
        </div>
      </form>
    </Modal>
  );
}

function ReportCard({ item, onResolved }) {
  const toast = useToast();
  const [banning, setBanning] = useState(null); // null | "ban" | "remove_ban"
  const [busy, setBusy] = useState(false);
  const [decisionReason, setDecisionReason] = useState("");
  const open = item.reports_count > 0 && onResolved;

  async function resolve(action, ban = {}) {
    if (!(ban.reason || decisionReason).trim()) { toast("Укажите основание решения и правило"); return; }
    setBusy(true);
    try {
      await api.moderationResolve({
        target_type: item.target_type,
        target_id: item.target_id,
        action,
        ban_days: ban.days ?? null,
        reason: ban.reason || decisionReason.trim(),
      });
      toast(
        { dismiss: "Отмечено: нарушения нет", remove: "Удалено", ban: "Автор заблокирован", remove_ban: "Удалено, автор заблокирован" }[action]
      );
      onResolved(item);
      window.dispatchEvent(new Event("mod-count-refresh"));
    } catch (e) {
      toast(e.message);
      setBusy(false);
    }
  }

  const canRemove = item.exists && item.target_type !== "user";
  return (
    <article className="card card-pad mod-card">
      <header className="mod-head">
        <span className="mod-type">{TARGET_NAMES[item.target_type]}</span>
        <span className="mod-count">
          <FlagIcon size={14} /> {item.reports_count}
        </span>
        <span className="muted small">{timeAgo(item.last_at)}</span>
        {!item.exists && <span className="mod-gone">уже удалено</span>}
      </header>

      {item.target_user && (
        <Link to={`/u/${item.target_user.username}`} className="mod-author">
          <Avatar user={item.target_user} size={32} />
          <span>
            {item.target_user.display_name} <span className="muted">@{item.target_user.username}</span>
          </span>
          {item.target_user_banned && <span className="mod-banned">заблокирован</span>}
        </Link>
      )}

      <div className="muted small">
        Всего жалоб на объект: {item.reports_total}
        {item.target_user && <> · На аккаунт и его материалы: {item.owner_reports_total}</>}
      </div>
      {item.status !== "open" && (
        <div className={`mod-verdict ${item.status}`}>
          {item.status === "dismissed" ? "Нарушения нет" : "Решено: нарушение подтверждено"}
          {item.resolved_by && <> · @{item.resolved_by.username}</>}
          {item.resolved_at && <> · {timeAgo(item.resolved_at)}</>}
        </div>
      )}
      {item.snapshot && <blockquote className="mod-snapshot">{item.snapshot}</blockquote>}
      {item.link && item.exists && (
        <Link to={item.link} className="small">
          Открыть на сайте →
        </Link>
      )}

      {open && <label className="field"><span className="field-label">Основание решения и применённое правило (увидят стороны)</span>
        <textarea className="textarea" maxLength={500} value={decisionReason} onChange={(e) => setDecisionReason(e.target.value)} />
      </label>}
      <div className="mod-reasons">
        {Object.entries(item.reasons).map(([reason, n]) => (
          <span key={reason} className="chip">
            {REASON_TEXT[reason] || reason}
            {n > 1 && ` × ${n}`}
          </span>
        ))}
      </div>
      {item.comments.length > 0 && (
        <ul className="mod-comments">
          {item.comments.map((c, i) => (
            <li key={i}>«{c}»</li>
          ))}
        </ul>
      )}

      {open && (
        <div className="mod-actions">
          <button className="btn btn-soft" disabled={busy} onClick={() => resolve("dismiss")}>
            Нарушения нет
          </button>
          {canRemove && (
            <button className="btn btn-soft danger-text" disabled={busy} onClick={() => resolve("remove")}>
              Удалить
            </button>
          )}
          {item.target_user && !item.target_user_banned && (
            <>
              <button className="btn btn-soft danger-text" disabled={busy} onClick={() => setBanning("ban")}>
                Заблокировать автора
              </button>
              {canRemove && (
                <button className="btn btn-primary danger-bg" disabled={busy} onClick={() => setBanning("remove_ban")}>
                  Удалить и заблокировать
                </button>
              )}
            </>
          )}
        </div>
      )}
      {banning && (
        <BanModal
          user={item.target_user}
          withRemove={banning === "remove_ban"}
          onClose={() => setBanning(null)}
          onBan={(days, reason) => resolve(banning, { days, reason })}
        />
      )}
    </article>
  );
}

function ReportsTab({ status }) {
  const toast = useToast();
  const [items, setItems] = useState(null);
  useEffect(() => {
    setItems(null);
    api.moderationQueue(status).then(setItems).catch((e) => toast(e.message));
  }, [status, toast]);

  const removeItem = (item) =>
    setItems((list) => list.filter((i) => !(i.target_type === item.target_type && i.target_id === item.target_id)));

  if (items === null) return <div className="spinner" />;
  if (items.length === 0) {
    return (
      <div className="card empty">
        <ShieldIcon size={28} className="muted" />
        <h3>{status === "open" ? "Жалоб нет" : "Пусто"}</h3>
        <p>{status === "open" ? "Все жалобы рассмотрены — можно выдохнуть." : "Здесь появятся рассмотренные жалобы."}</p>
      </div>
    );
  }
  return items.map((item) => (
    <ReportCard key={`${item.target_type}:${item.target_id}`} item={item} onResolved={status === "open" ? removeItem : null} />
  ));
}

function UsersTab() {
  const { me } = useAuth();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("all"); // all | banned | staff
  const [users, setUsers] = useState(null);
  const [banning, setBanning] = useState(null);
  const [caseOf, setCaseOf] = useState(null);

  const load = useCallback(() => {
    api
      .moderationUsers({ q, banned: filter === "banned" || undefined, staff: filter === "staff" || undefined })
      .then(setUsers)
      .catch((e) => toast(e.message));
  }, [q, filter, toast]);
  useEffect(() => {
    const t = setTimeout(load, 250);
    return () => clearTimeout(t);
  }, [load]);

  const replace = (u) => setUsers((list) => list.map((x) => (x.id === u.id ? u : x)));
  async function act(promise, text) {
    try {
      replace(await promise);
      toast(text);
    } catch (e) {
      toast(e.message);
    }
  }

  return (
    <>
      <div className="card card-pad mod-filters">
        <input className="input" placeholder="Имя, @username или точная почта" value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="segmented">
          {[["all", "Все"], ["banned", "Заблокированные"], ["staff", "Команда"]].map(([v, label]) => (
            <button key={v} type="button" className={filter === v ? "active" : ""} onClick={() => setFilter(v)}>
              {label}
            </button>
          ))}
        </div>
      </div>
      {users === null && <div className="spinner" />}
      {users?.length === 0 && <div className="card empty"><p>Никого не нашлось.</p></div>}
      {users?.length > 0 && (
        <ul className="card member-list mod-users">
          {users.map((u) => (
            <li key={u.id} className="member">
              <Link to={`/u/${u.username}`} className="member-user">
                <Avatar user={u} size={40} />
                <div>
                  <div className="name">
                    {u.display_name}
                    {u.role !== "user" && <span className="chip chip-sm">{ROLE_TEXT[u.role]}</span>}
                  </div>
                  <div className="handle">
                    @{u.username}
                    {u.open_reports > 0 && <span className="danger-text"> · жалоб: {u.open_reports}</span>}
                    {u.muted_until && <span className="danger-text"> · таймаут {untilText(u.muted_until)}</span>}
                    {u.banned_until && (
                      <span className="danger-text">
                        {" "}· заблокирован {untilText(u.banned_until)}
                        {u.ban_reason && ` (${u.ban_reason})`}
                      </span>
                    )}
                  </div>
                </div>
              </Link>
              <div className="row-gap">
                <button className="btn btn-soft btn-sm" onClick={() => setCaseOf(u.username)}>
                  Дело
                </button>
                {me.role === "admin" && u.id !== me.id && (
                  <select
                    className="input input-sm"
                    value={u.role}
                    aria-label="Роль"
                    onChange={(e) => act(api.setUserRole(u.username, e.target.value), "Роль изменена")}
                  >
                    {Object.entries(ROLE_TEXT).map(([v, label]) => (
                      <option key={v} value={v}>{label}</option>
                    ))}
                  </select>
                )}
                {u.id !== me.id &&
                  (u.banned_until ? (
                    <button className="btn btn-soft btn-sm" onClick={() => act(api.unbanUser(u.username), "Блокировка снята")}>
                      Разблокировать
                    </button>
                  ) : (
                    <button className="btn btn-soft btn-sm danger-text" onClick={() => setBanning(u)}>
                      Заблокировать
                    </button>
                  ))}
              </div>
            </li>
          ))}
        </ul>
      )}
      {caseOf && <UserCase username={caseOf} onClose={() => setCaseOf(null)} onChanged={load} />}
      {banning && (
        <BanModal
          user={banning}
          onClose={() => setBanning(null)}
          onBan={async (days, reason) => {
            await act(api.banUser(banning.username, days, reason), "Пользователь заблокирован");
            setBanning(null);
          }}
        />
      )}
    </>
  );
}

// Антиспам и действия: события, которые ждут внимания (автоматические таймауты и баны)
function EventsTab() {
  const toast = useToast();
  const [pending, setPending] = useState(true);
  const [events, setEvents] = useState(null);
  const [caseOf, setCaseOf] = useState(null);

  const load = useCallback(() => {
    api.moderationEvents(pending).then(setEvents).catch((e) => toast(e.message));
  }, [pending, toast]);
  useEffect(load, [load]);

  return (
    <>
      <div className="card card-pad mod-filters">
        <div className="segmented">
          {[[true, "Ждут проверки"], [false, "Все события"]].map(([v, label]) => (
            <button key={label} type="button" className={pending === v ? "active" : ""} onClick={() => setPending(v)}>
              {label}
            </button>
          ))}
        </div>
      </div>
      {events === null && <div className="spinner" />}
      {events?.length === 0 && <div className="card empty"><p>Ничего нового.</p></div>}
      {events?.length > 0 && (
        <ul className="card card-pad case-list">
          {events.map((e) => (
            <div key={e.id} className="case-row">
              <EventRow e={e} withUser />
              <div className="row-gap">
                <button className="btn btn-soft btn-sm" onClick={() => setCaseOf(e.username)}>Дело</button>
                <Link className="btn btn-soft btn-sm" to={`/u/${e.username}`} title="Профиль виден, только если пользователь открыл видимость">
                  Открыть аккаунт
                </Link>
                {e.needs_review && (
                  <button
                    className="btn btn-soft btn-sm"
                    onClick={async () => {
                      await api.reviewEvent(e.id).catch((err) => toast(err.message));
                      load();
                      window.dispatchEvent(new Event("mod-count-refresh"));
                    }}
                  >
                    Просмотрено
                  </button>
                )}
              </div>
            </div>
          ))}
        </ul>
      )}
      {caseOf && <UserCase username={caseOf} onClose={() => setCaseOf(null)} onChanged={load} />}
    </>
  );
}

const SupportIcon = () => <span aria-hidden="true">💬</span>;
const AiIcon = () => <span aria-hidden="true">🤖</span>;

const TABS = [
  ["reports", "Жалобы", FlagIcon],
  ["done", "Рассмотренные", ShieldIcon],
  ["events", "Антиспам", ShieldIcon],
  ["users", "Пользователи", UsersIcon],
  ["support", "Поддержка", SupportIcon],
  ["ai", "ИИ", AiIcon],
  ["test", "Тестовый режим", ShieldIcon],
];

export default function ModerationPage() {
  const { me } = useAuth();
  const { tab = "reports" } = useParams();
  useEffect(() => {
    document.querySelector(".mod-tabs .tab.active")?.scrollIntoView({ inline: "center", block: "nearest" });
  }, [tab]);
  if (me.role !== "moderator" && me.role !== "admin") return <Navigate to="/" replace />;
  const tabs = TABS.filter(([key]) => !["ai", "test"].includes(key) || me.role === "admin"); // Административные инструменты недоступны модераторам
  if (!tabs.some(([key]) => key === tab)) return <Navigate to="/moderation" replace />;

  return (
    <>
      <div className="card card-pad page-head">
        <h2>
          <ShieldIcon size={20} /> Модерация
        </h2>
        <div className="tabs mod-tabs">
          {tabs.map(([key, title, Icon]) => (
            <NavLink key={key} to={key === "reports" ? "/moderation" : `/moderation/${key}`} end className={({ isActive }) => `tab ${isActive ? "active" : ""}`}>
              <Icon size={16} /> {title}
            </NavLink>
          ))}
        </div>
      </div>
      {tab === "test" && <AdminTestModeControl/>}
      {tab === "reports" && <ReportsTab status="open" />}
      {tab === "done" && <ReportsTab status="done" />}
      {tab === "events" && <EventsTab />}
      {tab === "users" && <UsersTab />}
      {tab === "support" && <SupportSection />}
      {tab === "ai" && (
        <div className="card card-pad mod-ai">
          <AiAdminPanel />
        </div>
      )}
    </>
  );
}
