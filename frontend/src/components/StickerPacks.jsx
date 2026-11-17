import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useLocation, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "../auth.jsx";
import { api } from "../api.js";
import { mediaUrl } from "../config.js";
import { EDIT_POST, openPhotoEditor } from "./PhotoEditor.jsx";
import { useReport } from "./Report.jsx";
import { useToast } from "./Toast.jsx";
import Modal from "./Modal.jsx";
import { PlusIcon } from "./Icons.jsx";

const fileAccept = "image/png,image/webp,.png,.webp";

export function StickerImage({ id, revision }) {
  return <img className="sticker-image" src={stickerUrl(id, revision)} alt="Стикер" loading="lazy"
    onError={(e) => { e.currentTarget.hidden = true; e.currentTarget.parentElement?.classList.add("sticker-missing"); }} />;
}

export function StickerMessage({ message }) {
  const location = useLocation();
  return (
    <Link className="sticker-message" to={`/stickers/${message.sticker_pack_id}`} state={{ stickerBackground: location }} aria-label="Открыть стикерпак">
      <StickerImage id={message.sticker_id} />
      <span className="sticker-fallback">Стикер удалён · Открыть пак</span>
    </Link>
  );
}

function stickerUrl(id, revision) {
  return mediaUrl(`/stickers/images/${id}${revision ? `?v=${revision}` : ""}`);
}

function StickerPreview({ file }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    const url = URL.createObjectURL(file);
    setUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return url && <img className="sticker-image" src={url} alt={file.name} />;
}

function editSticker(file) {
  return openPhotoEditor(file, { ...EDIT_POST, title: "Редактировать стикер", maxSide: 512, preserveAlpha: true });
}

export function CreateStickerPack() {
  const navigate = useNavigate();
  const { state } = useLocation();
  const [name, setName] = useState("");
  const [files, setFiles] = useState([]);
  const [check, setCheck] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const available = check?.name === name ? check.available : null;

  useEffect(() => {
    if (name.trim().length < 2) return undefined;
    let active = true;
    const timer = setTimeout(() => {
      api.stickerPackName(name).then((value) => {
        if (active) setCheck({ name, available: value.available });
      }).catch(() => {});
    }, 300);
    return () => { active = false; clearTimeout(timer); };
  }, [name]);

  async function submit(e) {
    e.preventDefault();
    if (busy || editing || files.length < 1 || files.length > 20 || available === false) return;
    setBusy(true);
    setError("");
    try {
      const pack = await api.createStickerPack(name, files);
      navigate(`/stickers/${pack.id}`, { replace: true, state });
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function edit(index) {
    setEditing(true);
    try {
      const edited = await editSticker(files[index]);
      if (edited) setFiles((current) => current.map((file, i) => i === index ? edited : file));
    } catch (e) { setError(e.message); }
    finally { setEditing(false); }
  }

  return (
    <section className="card card-pad sticker-editor">
      <Link to={state?.returnTo || "/messages"}>← Вернуться в чат</Link>
      <h1>Создать стикерпак</h1>
      <form className="sticker-pack-form" onSubmit={submit}>
        <label className="field">
          <span className="field-label">Название пака</span>
          <input className="input" value={name} minLength={2} maxLength={48} required onChange={(e) => setName(e.target.value)} />
        </label>
        {available !== null && <p className="small" role="status">{available ? "Название свободно" : "Название занято"}</p>}
        <label className="field">
          <span className="field-label">Изображения PNG или WebP, до 2 МБ каждое</span>
          <input type="file" accept={fileAccept} multiple disabled={busy || editing} onChange={(e) => {
            const picked = Array.from(e.target.files);
            if (files.length + picked.length > 20) setError("В паке может быть не больше 20 стикеров");
            else { setFiles((current) => [...current, ...picked]); setError(""); }
            e.target.value = "";
          }} />
        </label>
        <p className="muted small sticker-editor-count" aria-live="polite">Выбрано стикеров: {files.length} из 20</p>
        <div className="sticker-grid sticker-edit-grid">
          {files.map((file, index) => <div key={index} className="sticker-pack-item">
            <StickerPreview file={file} />
            <button type="button" className="link-btn" disabled={busy || editing}
              onClick={() => edit(index)}>Редактировать</button>
            <button type="button" className="link-btn danger-text" disabled={busy || editing}
              onClick={() => setFiles((current) => current.filter((_, i) => i !== index))}>Убрать</button>
          </div>)}
        </div>
        {error && <p className="danger-text small" role="alert">{error}</p>}
        <button className="btn btn-primary" disabled={busy || editing || name.trim().length < 2 || available === false || !files.length}>
          {busy ? "Загружаем…" : "Создать пак"}
        </button>
      </form>
    </section>
  );
}

export const OPEN_STICKERS_EVENT = "roost:open-stickers";

function readStickerPreference(userId, key) {
  try { return JSON.parse(localStorage.getItem(`roost.stickers.${userId}.${key}`)); }
  catch { return null; }
}

function writeStickerPreference(userId, key, value) {
  try { localStorage.setItem(`roost.stickers.${userId}.${key}`, JSON.stringify(value)); }
  catch {}
}

export function MyStickers({ onSticker, onOpenPack, preferredPack }) {
  const location = useLocation();
  const { me } = useAuth();
  const userId = me.id;
  const [packs, setPacks] = useState(null);
  const [activeId, setActiveId] = useState(() => preferredPack ?? readStickerPreference(userId, "active"));
  const [recent, setRecent] = useState(() => {
    const stored = readStickerPreference(userId, "recent");
    return Array.isArray(stored) ? stored : [];
  });
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [sending, setSending] = useState(false);
  const sendingRef = useRef(false);
  const gridRef = useRef(null);
  useEffect(() => {
    let active = true;
    api.stickerPacks().then((result) => active && setPacks(result)).catch((e) => active && setError(e.message));
    return () => { active = false; };
  }, [attempt]);
  useEffect(() => {
    if (gridRef.current) gridRef.current.scrollTop = 0;
  }, [activeId]);

  function selectPack(id) {
    setActiveId(id);
    writeStickerPreference(userId, "active", id);
  }

  async function send(id) {
    if (sendingRef.current) return;
    sendingRef.current = true;
    setSending(true);
    try {
      if (await onSticker(id)) {
        const next = [id, ...recent.filter((item) => item !== id)].slice(0, 24);
        writeStickerPreference(userId, "recent", next);
        setRecent(next);
      }
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }

  if (error) return <div className="picker-empty">
    <p role="alert">{error}</p>
    <button type="button" className="btn btn-soft btn-sm" onClick={() => {
      setError("");
      setAttempt((n) => n + 1);
    }}>Повторить</button>
  </div>;
  if (!packs) return <div className="spinner" />;

  const available = new Set(packs.flatMap((pack) => pack.sticker_ids));
  const recentIds = recent.filter((id) => available.has(id));
  const showRecent = recentIds.length > 0 && (activeId == null || activeId === "recent");
  const pack = showRecent ? null : packs.find((item) => item.id === activeId) ?? packs[0];
  const ids = showRecent ? recentIds : pack?.sticker_ids ?? [];
  const returnTo = location.pathname + location.search;
  const createLink = <Link className="btn btn-soft btn-sm" to="/stickers/new" state={{ returnTo }}
    onClick={onOpenPack}>Создать стикерпак</Link>;

  if (!packs.length) return <div className="picker-empty sticker-picker-empty">
    <p>Создайте свой пак или откройте чужой стикер в чате, чтобы добавить его пак.</p>
    {createLink}
  </div>;

  return (
    <div className="sticker-picker">
      <div className="sticker-picker-head">
        <strong>{showRecent ? "Недавние" : pack.name}</strong>
        {pack && <Link to={`/stickers/${pack.id}`}
          state={pack.own ? { returnTo } : { stickerBackground: location }} onClick={onOpenPack}
          className="link-btn">{pack.own ? "Редактировать" : "О паке"}</Link>}
      </div>
      <div ref={gridRef} className="sticker-picker-grid sticker-grid" aria-label="Стикеры">
        {ids.map((id, i) => (
          <button type="button" key={id} className="sticker-choice" onClick={() => send(id)}
            disabled={sending} aria-label={`Отправить стикер ${i + 1}`}><StickerImage id={id} /></button>
        ))}
        {!ids.length && <p className="muted small">В паке пока нет стикеров.</p>}
      </div>
      <div className="sticker-picker-footer">
        <div className="sticker-pack-rail" role="group" aria-label="Стикерпаки">
          {recentIds.length > 0 && <button type="button" className="sticker-pack-tab"
            aria-pressed={showRecent} onClick={() => selectPack("recent")}>Недавние</button>}
          {packs.map((item) => <button type="button" key={item.id} className="sticker-pack-tab"
            aria-pressed={pack?.id === item.id} onClick={() => selectPack(item.id)}>
            {item.sticker_ids[0] && <StickerImage id={item.sticker_ids[0]} />}
            <span>{item.name}</span>
          </button>)}
        </div>
        <Link className="btn btn-soft btn-sm sticker-create-link" to="/stickers/new" state={{ returnTo }}
          onClick={onOpenPack} aria-label="Создать стикерпак" title="Создать стикерпак"><PlusIcon size={20} /></Link>
      </div>
    </div>
  );
}

export default function StickerPackPage({ preview = false }) {
  const navigate = useNavigate();
  const { id } = useParams();
  const { state } = useLocation();
  const { me } = useAuth();
  const [revisions, setRevisions] = useState({});
  const openRef = useRef(false);
  const [pack, setPack] = useState(null);
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const report = useReport();
  const toast = useToast();
  const link = new URL(`/stickers/${id}`, window.location.href).href;
  useEffect(() => {
    let active = true;
    openRef.current = true;
    setPack(null);
    setFiles([]);
    setError("");
    api.stickerPack(id).then((value) => active && setPack(value)).catch((e) => active && setError(e.message));
    return () => { active = false; openRef.current = false; };
  }, [id]);

  async function run(action) {
    setBusy(true);
    try {
      const result = await action();
      setPack(result);
      return result;
    }
    catch (e) { toast(e.message); }
    finally { setBusy(false); }
  }

  async function editSaved(stickerId) {
    const response = await fetch(stickerUrl(stickerId, revisions[stickerId]));
    if (!response.ok) throw new Error("Не удалось открыть стикер");
    const edited = await editSticker(new File([await response.blob()], "sticker.webp", { type: "image/webp" }));
    if (!edited) return pack;
    const result = await api.replaceSticker(pack.id, stickerId, edited);
    setRevisions((current) => ({ ...current, [stickerId]: Date.now() }));
    return result;
  }

  async function share() {
    try {
      if (navigator.share) await navigator.share({ title: pack.name, url: link });
      else { await navigator.clipboard.writeText(link); toast("Ссылка скопирована"); }
    } catch (e) { if (e.name !== "AbortError") toast("Не удалось поделиться паком"); }
  }

  function close() {
    openRef.current = false;
    if (preview) navigate(-1);
    else navigate("/", { replace: true });
  }
  if (error || !pack || String(pack.id) !== id) {
    const content = error ? <p role="alert">{error}</p> : <div className="spinner" />;
    return preview ? <Modal sheet title="Стикерпак" onClose={close}>{content}</Modal> : content;
  }
  const origin = state?.stickerBackground;
  const returnTo = origin ? origin.pathname + origin.search : state?.returnTo;
  const canDelete = pack.own || me.role === "moderator" || me.role === "admin";

  async function removePack() {
    if (busy || !window.confirm("Удалить стикерпак для всех? Стикеры из него больше не будут открываться.")) return;
    setBusy(true);
    try {
      await api.deleteStickerPack(pack.id);
      if (!openRef.current) return;
      toast("Стикерпак удалён");
      if (preview) close();
      else navigate(returnTo || "/messages", { replace: true });
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (pack.own && preview) return <Navigate to={`/stickers/${pack.id}`} state={{ returnTo }} replace />;
  if (!pack.own) {
    const inChat = preview && /^\/(messages|forums)\/\d+$/.test(origin?.pathname ?? "");
    function openInChat() {
      writeStickerPreference(me.id, "active", pack.id);
      close();
      window.dispatchEvent(new CustomEvent(OPEN_STICKERS_EVENT, { detail: pack.id }));
    }

    async function add() {
      const result = await run(() => api.addStickerPack(pack.id));
      if (!result || !openRef.current) return;
      if (inChat) openInChat();
      else toast("Пак добавлен в «Мои стикеры»");
    }

    return (
      <Modal sheet title={pack.name} onClose={close} footer={
        <button type="button" className="btn btn-primary" disabled={busy || (pack.added && !inChat)}
          onClick={pack.added ? openInChat : add}>
          {pack.added ? (inChat ? "Открыть в чате" : "В моих стикерах") : "Добавить"}
        </button>
      }>
        <p className="small muted sticker-preview-info">
          Стикеров: {pack.sticker_ids.length}{pack.added ? " · В моих стикерах" : ""}
        </p>
        <div className="sticker-grid sticker-preview-grid">
          {pack.sticker_ids.map((stickerId) => <StickerImage key={stickerId} id={stickerId} />)}
        </div>
        <div className="row-gap">
          <button type="button" className="btn btn-soft btn-sm" onClick={share}>Поделиться</button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => report("sticker_pack", pack.id)}>Пожаловаться</button>
          {canDelete && <button type="button" className="btn btn-ghost btn-sm danger-text"
            disabled={busy} onClick={removePack}>Удалить пак</button>}
          {pack.added && <button type="button" className="btn btn-ghost btn-sm" disabled={busy}
            onClick={() => run(() => api.removeStickerPack(pack.id))}>Убрать из моих</button>}
        </div>
      </Modal>
    );
  }

  return (
    <section className="card card-pad sticker-editor">
      {returnTo && <Link to={returnTo}>← Вернуться в чат</Link>}
      <h1>{pack.name}</h1>
      <p className="muted small sticker-editor-count">Стикеров в паке: {pack.sticker_ids.length} из 20</p>
      <div className="row-gap">
        <button className="btn btn-soft" onClick={share}>Поделиться</button>
        <button type="button" className="btn btn-ghost danger-text" disabled={busy} onClick={removePack}>Удалить пак</button>
      </div>
      <label className="field sticker-pack-link">
        <span className="field-label">Ссылка на пак</span>
        <input className="input" readOnly value={link} onFocus={(e) => e.target.select()} />
      </label>
      <div className="sticker-grid sticker-edit-grid">
        {pack.sticker_ids.map((stickerId) => <div className="sticker-pack-item" key={stickerId}>
          <StickerImage id={stickerId} revision={revisions[stickerId]} />
          <button type="button" className="link-btn" disabled={busy}
            onClick={() => run(() => editSaved(stickerId))}>Редактировать</button>
          <button type="button" className="link-btn danger-text" disabled={busy}
            onClick={() => run(() => api.removeSticker(pack.id, stickerId))}>Удалить</button>
        </div>)}
      </div>
      {pack.sticker_ids.length < 20 && (
        <form className="sticker-pack-form" onSubmit={(e) => {
          e.preventDefault();
          const form = e.currentTarget;
          run(async () => {
            const result = await api.addStickers(pack.id, files);
            form.reset();
            setFiles([]);
            return result;
          });
        }}>
          <label className="field">
            <span className="field-label">Новые стикеры · осталось мест {20 - pack.sticker_ids.length}</span>
            <input type="file" accept={fileAccept} multiple onChange={(e) => setFiles(Array.from(e.target.files))} />
          </label>
          <button className="btn btn-primary" disabled={busy || !files.length || pack.sticker_ids.length + files.length > 20}>
            Добавить стикеры
          </button>
        </form>
      )}
    </section>
  );
}
