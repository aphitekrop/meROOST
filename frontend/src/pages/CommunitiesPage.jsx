import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { groupsChanged } from "../hooks/useManagedGroups.js";
import { api } from "../api.js";
import Avatar from "../components/Avatar.jsx";
import { MegaphoneIcon, PlusIcon, UsersIcon } from "../components/Icons.jsx";
import Modal from "../components/Modal.jsx";
import { plural } from "../utils.js";

export function KindBadge({ kind }) {
  if (kind === "forum") return <span className="kind-badge">Форум</span>;
  return kind === "channel" ? (
    <span className="kind-badge channel">
      <MegaphoneIcon size={12} /> Канал
    </span>
  ) : (
    <span className="kind-badge">
      <UsersIcon size={12} /> Группа
    </span>
  );
}

export function membersText(n, kind) {
  const words = kind === "channel" ? ["подписчик", "подписчика", "подписчиков"] : ["участник", "участника", "участников"];
  return `${n} ${plural(n, words)}`;
}

function CommunityRow({ c }) {
  return (
    <Link to={`/c/${c.slug}`} className="community-row">
      <Avatar user={{ avatar_url: c.avatar_url, display_name: c.name }} size={48} />
      <div className="community-row-body">
        <div className="community-row-name">
          {c.name} <KindBadge kind={c.kind} />
        </div>
        <div className="muted small">
          {membersText(c.members_count, c.kind)}
          {c.my_role && " · вы участник"}
        </div>
      </div>
    </Link>
  );
}

function CreateCommunityModal({ onClose }) {
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", slug: "", description: "", kind: "group" });
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    if (!/^[a-zA-Z0-9_]{3,32}$/.test(form.slug)) {
      setError("Адрес: 3–32 символа, латиница, цифры и _");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const c = await api.createCommunity({
        name: form.name.trim(),
        slug: form.slug.trim(),
        description: form.description.trim(),
        kind: form.kind,
      });
      groupsChanged();
      navigate(`/c/${c.slug}`);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  }

  return (
    <Modal title="Новая группа или канал" onClose={onClose}>
      <form className="edit-form" onSubmit={submit}>
        <div className="kind-picker">
          {[
            ["group", UsersIcon, "Группа", "Писать на стене могут все участники"],
            ["channel", MegaphoneIcon, "Канал", "Публикуют только администраторы"],
          ].map(([value, Icon, title, hint]) => (
            <label key={value} className={`kind-option ${form.kind === value ? "active" : ""}`}>
              <input type="radio" name="kind" value={value} checked={form.kind === value} onChange={set("kind")} />
              <Icon size={22} />
              <b>{title}</b>
              <span className="muted small">{hint}</span>
            </label>
          ))}
        </div>
        <label className="field">
          <span className="field-label">Название</span>
          <input className="input" required maxLength={64} autoFocus value={form.name} onChange={set("name")} />
        </label>
        <label className="field">
          <span className="field-label">Адрес</span>
          <input className="input" required maxLength={32} placeholder="cats_club" value={form.slug} onChange={set("slug")} />
          <span className="field-hint">Страница будет по адресу /c/{form.slug || "адрес"}</span>
        </label>
        <label className="field">
          <span className="field-label">Описание</span>
          <textarea className="textarea" rows={3} maxLength={1000} value={form.description} onChange={set("description")} />
        </label>
        {error && <div className="alert alert-error">{error}</div>}
        <button className="btn btn-primary" disabled={saving}>
          {saving ? "Создаём…" : "Создать"}
        </button>
      </form>
    </Modal>
  );
}

export default function CommunitiesPage() {
  const [params, setParams] = useSearchParams();
  const tab = ["all", "owned"].includes(params.get("tab")) ? params.get("tab") : "mine";
  const setTab = (value) => setParams(value === "mine" ? {} : { tab: value });
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("");
  const [more, setMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const requestVersion = useRef(0);
  const [items, setItems] = useState(null);
  const [error, setError] = useState(null);
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    let alive = true;
    requestVersion.current += 1;
    setLoadingMore(false);
    setItems(null);
    setError(null);
    setMore(false);
    const delay = tab === "all" && query ? 300 : 0;
    const timer = setTimeout(() => {
      (tab !== "all" ? api.myCommunities() : api.communities(query.trim(), kind || undefined))
        .then((list) => { if (alive) { setItems(tab === "owned" ? list.filter(c => c.my_role === "owner") : list); setError(null); setMore(tab === "all" && list.length === 30); } })
        .catch((e) => alive && setError(e.message));
    }, delay);
    return () => {
      alive = false;
      requestVersion.current += 1;
      clearTimeout(timer);
    };
  }, [tab, query, kind]);

  async function loadMore() {
    const version = requestVersion.current;
    setLoadingMore(true);
    try {
      const next = await api.communities(query.trim(), kind || undefined, items.length);
      if (version !== requestVersion.current) return;
      setItems((prev) => [...prev, ...next.filter(c => !prev.some(old => old.id === c.id))]);
      setMore(next.length === 30);
      setError(null);
    } catch (e) { if (version === requestVersion.current) setError(e.message); }
    finally { if (version === requestVersion.current) setLoadingMore(false); }
  }

  return (
    <section className="card">
      <header className="section-head">
        <h2>Группы</h2>
        <button className="btn btn-primary btn-sm" onClick={() => setCreating(true)}>
          <PlusIcon size={16} /> Создать
        </button>
      </header>

      <div className="tabs tabs-inline" role="tablist">
        <button className={`tab ${tab === "mine" ? "active" : ""}`} onClick={() => setTab("mine")}>
          Участвую
        </button>
        <button className={`tab ${tab === "owned" ? "active" : ""}`} onClick={() => setTab("owned")}>Мои группы</button>
        <button className={`tab ${tab === "all" ? "active" : ""}`} onClick={() => setTab("all")}>
          Поиск
        </button>
      </div>

      <div className="section-pad">
        {tab === "all" && (
          <div className="edit-form">
            <select className="input" aria-label="Тип группы" value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">Группы и каналы</option><option value="group">Группы</option><option value="channel">Каналы</option>
            </select>
            <input
              className="input"
              type="search"
              placeholder="Название или адрес группы"
              autoFocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
        )}
        {error && <div className="alert alert-error">{error}</div>}
        {items === null && !error && <div className="spinner" />}
        {items?.length === 0 && (
          <div className="empty">
            {tab !== "all" ? (
              <>
                <h3>Вы пока не вступили ни в одну группу</h3>
                <p>Найдите интересные или создайте своё.</p>
                <button className="btn btn-soft" onClick={() => setTab("all")}>
                  Найти группы
                </button>
              </>
            ) : (
              <p>Ничего не нашлось</p>
            )}
          </div>
        )}
        <div className="community-list">
          {items?.map((c) => (
            <CommunityRow key={c.id} c={c} />
          ))}
        </div>
        {more && <button className="btn btn-soft" disabled={loadingMore} onClick={loadMore}>{loadingMore ? "Загружаем…" : "Ещё группы"}</button>}
      </div>

      {creating && <CreateCommunityModal onClose={() => setCreating(false)} />}
    </section>
  );
}
