import InviteCopyButton from "../components/InviteCopyButton.jsx";
import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { MessageIcon, SearchIcon, UserPlusIcon, UsersIcon } from "../components/Icons.jsx";
import PresenceAvatar from "../components/PresenceAvatar.jsx";
import { useToast } from "../components/Toast.jsx";
import { lastSeenText } from "../utils.js";
import UserName from "../components/UserName.jsx";

const TABS = [
  { key: "friends", label: "Друзья", empty: "Друзья — это взаимные подписки. Подпишитесь на тех, кто подписан на вас." },
  { key: "followers", label: "Подписчики", empty: "На вас пока никто не подписан." },
  { key: "following", label: "Подписки", empty: "Вы пока ни на кого не подписаны." },
];

function Row({ item, tab, onChange }) {
  const toast = useToast();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const u = item.user;

  async function run(fn, patch, message) {
    setBusy(true);
    try {
      await fn();
      onChange(patch);
      if (message) toast(message);
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function write() {
    try {
      const conv = await api.openDirect(u.username);
      navigate(`/messages/${conv.id}`);
    } catch (e) {
      toast(e.message);
    }
  }

  const status = u.online ? "в сети" : lastSeenText(u);
  return (
    <li className="friend-row">
      <Link to={`/u/${u.username}`} className="friend-main">
        <PresenceAvatar user={u} size={48} />
        <span className="friend-text">
          <b><UserName user={u} /></b>
          <span className="muted small">
            @{u.username}
            {status ? ` · ${status}` : ""}
          </span>
        </span>
      </Link>
      <span className="friend-actions">
        <button className="btn btn-ghost btn-sm icon-btn" onClick={write} title="Написать" aria-label="Написать">
          <MessageIcon size={18} />
        </button>
        {!item.i_follow ? (
          <button
            className="btn btn-primary btn-sm"
            disabled={busy}
            onClick={() => run(() => api.follow(u.username), { i_follow: true }, item.follows_me ? "Теперь вы друзья" : null)}
          >
            <UserPlusIcon size={16} /> {item.follows_me ? "В ответ" : "Подписаться"}
          </button>
        ) : (
          <button
            className="btn btn-soft btn-sm"
            disabled={busy}
            onClick={() => run(() => api.unfollow(u.username), { i_follow: false, removed: tab !== "followers" })}
          >
            Отписаться
          </button>
        )}
        {tab === "followers" && (
          <button
            className="btn btn-ghost btn-sm"
            disabled={busy}
            title="Убрать из подписчиков — он(а) перестанет видеть записи «для подписчиков»"
            onClick={() => {
              if (window.confirm(`Убрать ${u.display_name} из подписчиков?`)) {
                run(() => api.removeFollower(u.username), { removed: true });
              }
            }}
          >
            Убрать
          </button>
        )}
      </span>
    </li>
  );
}

// Друзья (взаимные подписки), подписчики и подписки. Эти списки видите только вы.
export default function FriendsPage() {
  const [params, setParams] = useSearchParams();
  const tab = TABS.some((t) => t.key === params.get("tab")) ? params.get("tab") : "friends";
  const [counts, setCounts] = useState(null);
  const [q, setQ] = useState("");
  const [items, setItems] = useState(null);
  const [next, setNext] = useState(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const toast = useToast();

  const loadCounts = useCallback(() => api.connectionCounts().then(setCounts).catch(() => {}), []);
  useEffect(() => {
    loadCounts();
  }, [loadCounts]);

  useEffect(() => {
    let alive = true;
    setItems(null);
    const t = setTimeout(() => {
      api
        .connections(tab, q.trim())
        .then((page) => {
          if (!alive) return;
          setItems(page.items);
          setNext(page.next_offset);
        })
        .catch((e) => {
          if (!alive) return;
          toast(e.message);
          setItems([]);
        });
    }, q ? 250 : 0);
    return () => {
      alive = false;
      clearTimeout(t);
    };
  }, [tab, q, toast]);

  async function more() {
    setLoadingMore(true);
    try {
      const page = await api.connections(tab, q.trim(), next);
      setItems((prev) => [...prev, ...page.items]);
      setNext(page.next_offset);
    } catch (e) {
      toast(e.message);
    } finally {
      setLoadingMore(false);
    }
  }

  function update(id, patch) {
    setItems((prev) =>
      patch.removed ? prev.filter((i) => i.user.id !== id) : prev.map((i) => (i.user.id === id ? { ...i, ...patch } : i))
    );
    loadCounts();
  }

  const current = TABS.find((t) => t.key === tab);

  return (
    <>
      <div className="friends-invite-heading"><h2>Друзья</h2><InviteCopyButton /></div>
      <div className="tabs card friends-tabs" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={tab === t.key}
            className={`tab ${tab === t.key ? "active" : ""}`}
            onClick={() => {
              setQ("");
              setParams(t.key === "friends" ? {} : { tab: t.key }, { replace: true });
            }}
          >
            {t.label}
            {counts && <span className="tab-count">{counts[t.key]}</span>}
          </button>
        ))}
      </div>

      <div className="card card-pad friends-card">
        <label className="friends-search">
          <SearchIcon size={18} />
          <input
            className="input"
            placeholder={`Поиск: ${current.label.toLowerCase()}`}
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </label>

        {items === null ? (
          <ul className="friend-list">
            {[0, 1, 2, 3].map((i) => (
              <li key={i} className="friend-row">
                <span className="friend-main">
                  <span className="sk-avatar skeleton" style={{ width: 48, height: 48, borderRadius: "50%" }} />
                  <span className="friend-text">
                    <span className="sk-line skeleton w40" />
                    <span className="sk-line skeleton w25" />
                  </span>
                </span>
              </li>
            ))}
          </ul>
        ) : items.length === 0 ? (
          <div className="friends-empty muted">
            <UsersIcon size={28} />
            <p>{q ? "Никого не нашли" : current.empty}</p>
            {!q && (
              <Link className="btn btn-primary" to="/search">
                Найти людей
              </Link>
            )}
          </div>
        ) : (
          <ul className="friend-list">
            {items.map((item) => (
              <Row key={item.user.id} item={item} tab={tab} onChange={(patch) => update(item.user.id, patch)} />
            ))}
          </ul>
        )}
        {next != null && (
          <div className="center-pad">
            <button className="btn btn-soft" onClick={more} disabled={loadingMore}>
              {loadingMore ? "Загружаем…" : "Показать ещё"}
            </button>
          </div>
        )}
        <p className="muted small friends-note">Эти списки видите только вы.</p>
      </div>
    </>
  );
}
