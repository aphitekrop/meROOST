import { MentionText } from "../components/Mentions.jsx";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { mediaUrl } from "../config.js";
import { api } from "../api.js";
import Avatar from "../components/Avatar.jsx";
import Composer from "../components/Composer.jsx";
import { CommentIcon, FlagIcon, PlusIcon, TrashIcon, VideoIcon } from "../components/Icons.jsx";
import ChatView from "../components/messenger/ChatView.jsx";
import { useReport } from "../components/Report.jsx";
import PostMedia from "../components/PostMedia.jsx";
import { useRealtimeEvent } from "../hooks/useRealtimeEvent.js";
import { timeAgo } from "../utils.js";

export function ForumList() {
  const [forums, setForums] = useState(null);
  const [legacy, setLegacy] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [more, setMore] = useState(false);
  useEffect(() => {
    let active = true;
    api.forums().then((items) => {
      if (active) { setForums(items); setMore(items.length === 30); }
    }).catch((e) => active && setError(e.message));
    api.communities(undefined, "forum").then((items) => active && setLegacy(items)).catch(() => {});
    return () => { active = false; };
  }, []);

  async function loadMore() {
    setBusy(true);
    try {
      const items = await api.forums(forums.at(-1).id);
      setForums((current) => [...current, ...items]);
      setMore(items.length === 30);
      setError("");
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  return (
    <section className="card">
      <header className="section-head">
        <h2>Форумы</h2>
        <Link to="/forums/new" className="btn btn-primary btn-sm"><PlusIcon size={16} /> Создать форум</Link>
      </header>
      {error && <p className="card-pad danger-text" role="alert">{error}</p>}
      {!forums && !error && <div className="spinner" />}
      {forums?.length === 0 && !legacy.length && <p className="card-pad muted">Пока нет форумов.</p>}
      {forums?.map((forum) => (
        <Link className="forum-row" key={forum.id} to={`/forums/${forum.id}`}>
          <span className="forum-row-icon"><CommentIcon size={22} /></span>
          <span className="forum-row-text"><strong>{forum.title}</strong><span>{forum.description}</span></span>
          <time className="small muted">{timeAgo(forum.created_at)}</time>
        </Link>
      ))}
      {more && <div className="center-pad"><button className="btn btn-soft" disabled={busy} onClick={loadMore}>Показать ещё</button></div>}
      {legacy.length > 0 && <div className="card-pad">
        <h3>Форумы прежнего формата</h3>
        {legacy.map((forum) => <Link className="forum-row" key={forum.id} to={`/c/${forum.slug}`}>{forum.name}</Link>)}
      </div>}
    </section>
  );
}

export function CreateForumPage() {
  const navigate = useNavigate();
  return (
    <>
      <header className="card card-pad"><Link to="/?tab=forums">← Форумы</Link><h1>Создать форум</h1></header>
      <Composer forum onCreated={(forum) => navigate(`/forums/${forum.id}`, { replace: true })} />
    </>
  );
}

function ForumTopic({ forum, onReport, onDelete, deleting }) {
  const [expanded, setExpanded] = useState(false);
  const [clipped, setClipped] = useState(false);
  const preview = useRef(null);
  const attachment = forum.media[0];
  const cover = attachment?.kind === "video" ? attachment.poster_url : attachment?.url;

  useLayoutEffect(() => {
    const el = preview.current;
    if (expanded || !el) return undefined;
    const measure = () => setClipped(el.scrollHeight > el.clientHeight + 1);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [expanded, forum.description]);

  return (
    <article className={`card forum-topic ${expanded ? "forum-topic-expanded" : ""}`}>
      <header className="row-gap forum-topic-meta">
        <Link to="/?tab=forums" aria-label="Назад к форумам">←</Link>
        <Avatar user={forum.author || { display_name: "Аноним" }} size={24} />
        {forum.author ? <Link to={`/u/${forum.author.username}`}>{forum.author.display_name}</Link> : <strong>Аноним</strong>}
        <time className="small muted">{timeAgo(forum.created_at)}</time>
        <span className="grow" />
        {forum.can_delete && <button type="button" className="btn btn-ghost btn-sm danger-text"
          aria-label="Удалить форум" title="Удалить форум" disabled={deleting} onClick={onDelete}>
          <TrashIcon size={15} />
        </button>}
        <button className="btn btn-ghost btn-sm" aria-label="Пожаловаться на форум" title="Пожаловаться"
          onClick={onReport}><FlagIcon size={14} /></button>
      </header>
      <div className="forum-topic-copy">
        <div className="forum-topic-text">
          <h1><MentionText text={forum.title} /></h1>
          <p ref={preview} className={`post-text ${expanded ? "" : "post-text-clamp"} ${!expanded && clipped ? "post-text-fade" : ""}`}>
            <MentionText text={forum.description} />
          </p>
        </div>
        {!expanded && attachment && (
          <button type="button" className="forum-attachment-preview" aria-label="Показать вложения"
            onClick={() => setExpanded(true)}>
            {cover ? <img src={mediaUrl(cover)} alt="" /> : <VideoIcon size={19} />}
            {forum.media.length > 1 && <span>{forum.media.length}</span>}
          </button>
        )}
      </div>
      {expanded && <PostMedia media={forum.media} allowSave={false} />}
      {(clipped || attachment || expanded) && <button type="button" className="read-more"
        aria-expanded={expanded} onClick={() => setExpanded((value) => !value)}>
        {expanded ? "Свернуть" : "Читать дальше"}
      </button>}
    </article>
  );
}

export default function ForumPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [deleting, setDeleting] = useState(false);
  const report = useReport();
  const [forum, setForum] = useState(null);
  const [conversationId, setConversationId] = useState(null);
  const [typing, setTyping] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setForum(null);
    setConversationId(null);
    setError("");
    api.forum(id).then((item) => {
      if (active) setForum(item);
      return active ? api.joinForumChat(id) : null;
    }).then((chat) => {
      if (active && chat) setConversationId(chat.conversation_id);
    }).catch((e) => active && setError(e.message));
    return () => { active = false; };
  }, [id]);

  useRealtimeEvent("typing", (event) => {
    if (event.conversation_id === conversationId) setTyping(event);
  });

  useEffect(() => {
    if (!typing) return undefined;
    const timer = setTimeout(() => setTyping(null), 3000);
    return () => clearTimeout(timer);
  }, [typing]);

  async function remove() {
    if (deleting || !window.confirm("Удалить форум и всю переписку в нём?")) return;
    setDeleting(true);
    try {
      await api.deleteForum(id);
      navigate("/?tab=forums", { replace: true });
    } catch (e) {
      setError(e.message);
    } finally {
      setDeleting(false);
    }
  }

  return (
    <>
      {!forum && <Link to="/?tab=forums">← Форумы</Link>}
      {error && <p className="card card-pad danger-text" role="alert">{error}</p>}
      {!forum && !error && <div className="spinner" />}
      {forum && <ForumTopic key={forum.id} forum={forum} deleting={deleting} onDelete={remove} onReport={() => report("forum", forum.id)} />}
      {forum && <section className="card forum-chat" aria-label="Чат форума">
        <header className="section-head"><h2>Чат форума</h2></header>
        {conversationId ? <ChatView key={conversationId} conversationId={conversationId}
          typingUserId={typing?.conversation_id === conversationId ? typing.user_id : null} embedded />
          : !error && <div className="spinner" />}
      </section>}
    </>
  );
}
