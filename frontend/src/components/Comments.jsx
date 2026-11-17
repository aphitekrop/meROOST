import MentionField, { MentionText } from "./Mentions.jsx";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { timeAgo } from "../utils.js";
import Avatar from "./Avatar.jsx";
import { ExpressionPicker, ExpressionToggle, GifImage, useInsertAtCursor } from "./ExpressionPicker.jsx";
import { ArrowUpIcon, FlagIcon, HeartIcon, ReplyIcon, ThumbDownIcon, TrashIcon } from "./Icons.jsx";
import { useReport } from "./Report.jsx";
import { useToast } from "./Toast.jsx";
import UserName from "./UserName.jsx";
import { StickerMessage } from "./StickerPacks.jsx";

export default function Comments({ post, onCountChange }) {
  const { me } = useAuth();
  const toast = useToast();
  const report = useReport();
  const [items, setItems] = useState([]);
  const [nextFrom, setNextFrom] = useState(null);
  const [loading, setLoading] = useState(true);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [picker, setPicker] = useState(false);
  const [pickerTab, setPickerTab] = useState("emoji");
  const pickerToggle = useRef(null);
  const [reply, setReply] = useState(null);
  const [reacting, setReacting] = useState(null);
  const input = useRef(null);
  const insert = useInsertAtCursor(input, text, setText);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    api
      .comments(post.id)
      .then((page) => {
        if (!alive) return;
        setItems(page.items);
        setNextFrom(page.next_from);
      })
      .catch((e) => alive && toast(e.message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [post.id, toast]);

  async function loadMore() {
    setLoading(true);
    try {
      const page = await api.comments(post.id, nextFrom);
      setItems((prev) => [...prev, ...page.items]);
      setNextFrom(page.next_from);
    } catch (e) {
      toast(e.message);
    } finally {
      setLoading(false);
    }
  }

  async function send(e, gif = null, stickerId = null) {
    e?.preventDefault();
    const value = gif || stickerId ? "" : text.trim();
    if ((!value && !gif && !stickerId) || sending) return false;
    setSending(true);
    try {
      const comment = await api.addComment(post.id, value, gif, reply?.id, stickerId);
      setPicker(false);
      setItems((prev) => [...prev, comment]);
      if (!gif && !stickerId) setText("");
      setReply(null);
      onCountChange(+1);
      return true;
    } catch (err) {
      toast(err.message);
      return false;
    } finally {
      setSending(false);
    }
  }

  async function react(comment, value) {
    if (reacting !== null) return;
    setReacting(comment.id);
    try {
      const result = await api.reactToComment(post.id, comment.id, comment.my_reaction === value ? 0 : value);
      setItems((prev) => prev.map((item) => item.id === result.id ? result : item));
    } catch (e) {
      toast(e.message);
    } finally {
      setReacting(null);
    }
  }

  async function remove(comment) {
    if (!window.confirm("Удалить комментарий?")) return;
    try {
      await api.deleteComment(post.id, comment.id);
      setItems((prev) => prev.filter((c) => c.id !== comment.id).map((c) =>
        c.parent_id === comment.id ? { ...c, parent_id: null, reply_to_username: null } : c));
      setReply((current) => current?.id === comment.id ? null : current);
      onCountChange(-1);
    } catch (e) {
      toast(e.message);
    }
  }

  const canDelete = (c) => c.author.id === me.id || post.author.id === me.id || me.role === "moderator" || me.role === "admin";

  useEffect(() => {
    if (reply) input.current?.focus({ preventScroll: true });
  }, [reply]);

  const ids = new Set(items.map((comment) => comment.id));
  const threads = new Map();
  for (const comment of items) {
    const parent = ids.has(comment.parent_id) ? comment.parent_id : null;
    if (!threads.has(parent)) threads.set(parent, []);
    threads.get(parent).push(comment);
  }

  function renderForm() {
    return (
      <>
      {reply && (
        <div className="row-gap small">
          Ответ для <Link to={`/u/${reply.author.username}`}>@{reply.author.username}</Link>
          <button type="button" className="link-btn" onClick={() => setReply(null)}>Отменить</button>
        </div>
      )}
      <form className="comment-form" onSubmit={send}>
        {picker && (
          <ExpressionPicker anchorRef={pickerToggle} initialTab={pickerTab} onTabChange={setPickerTab}
            onEmoji={insert} onGif={(gif) => send(null, gif)} onSticker={(id) => send(null, null, id)}
            onClose={() => setPicker(false)} />
        )}
        <Avatar user={me} size={32} />
        <MentionField
          ref={input}
          className="textarea"
          rows={1}
          placeholder="Написать комментарий…"
          value={text}
          maxLength={2000}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            // Enter — отправить, Shift+Enter — новая строка
            if (e.key === "Enter" && !e.shiftKey) send(e);
          }}
        />
        <ExpressionToggle ref={pickerToggle} open={picker} onClick={() => setPicker((v) => !v)} />
        <button
          className="btn btn-primary btn-sm"
          disabled={!text.trim() || sending}
          title="Отправить"
          aria-label="Отправить"
        >
          <ArrowUpIcon size={16} />
        </button>
      </form>
      </>
    );
  }

  function renderThread(parent, depth = 0) {
    return (threads.get(parent) || []).map((c) => (
      <div className="comment-thread-item" key={c.id}>
        <div className="comment" id={`comment-${c.id}`} key={c.id}>
          <Link to={`/u/${c.author.username}`}>
            <Avatar user={c.author} size={32} />
          </Link>
          <div className="comment-body">
            <div className="comment-bubble">
              <Link className="name" to={`/u/${c.author.username}`}>
                <UserName user={c.author} />
              </Link>
              {c.parent_id && (
                <div className="comment-parent">
                  {c.reply_to_username && <Link to={`/u/${c.reply_to_username}`}>@{c.reply_to_username}</Link>}
                  <button type="button" className="link-btn" title="К исходному комментарию" aria-label="К исходному комментарию"
                    onClick={() => document.getElementById(`comment-${c.parent_id}`)?.scrollIntoView({ block: "center" })}>
                    <ReplyIcon size={13} />
                  </button>
                </div>
              )}
              {c.text && <p><MentionText text={c.text} allowed={c.allowed_mentions || []} /></p>}
              {c.sticker_id && <StickerMessage message={c} />}
              {!c.sticker_id && c.gif && <GifImage gif={c.gif} maxWidth={220} />}
            </div>
            <div className="comment-meta">
              <span className="comment-age">{timeAgo(c.created_at)}</span>
              <div className="comment-actions">
              <button className="link-btn comment-icon-action" aria-label="Ответить" title="Ответить"
                onClick={() => setReply(c)}><ReplyIcon size={15} /></button>
              <button className="link-btn comment-icon-action" aria-label={`Нравится, ${c.likes_count}`} title="Нравится"
                aria-pressed={c.my_reaction === 1} disabled={reacting !== null} onClick={() => react(c, 1)}>
                <HeartIcon size={15} /> {c.likes_count || null}
              </button>
              <button className="link-btn comment-icon-action" aria-label={`Не нравится, ${c.dislikes_count}`} title="Не нравится"
                aria-pressed={c.my_reaction === -1} disabled={reacting !== null} onClick={() => react(c, -1)}>
                <ThumbDownIcon size={15} /> {c.dislikes_count || null}
              </button>
              {canDelete(c) && (
                <button className="link-btn comment-icon-action" aria-label="Удалить" title="Удалить"
                  onClick={() => remove(c)}><TrashIcon size={15} /></button>
              )}
              {c.author.id !== me.id && (
                <button className="link-btn comment-icon-action" aria-label="Пожаловаться" title="Пожаловаться"
                  onClick={() => report("comment", c.id)}><FlagIcon size={15} /></button>
              )}
              </div>
            </div>
          </div>
        </div>
        {reply?.id === c.id && <div className="comment-inline-reply">{renderForm()}</div>}
        {threads.has(c.id) && <div className={`comment-thread ${depth >= 3 ? "comment-thread-flat" : ""}`}>
          {renderThread(c.id, depth + 1)}
        </div>}
      </div>
    ));
  }

  return (
    <div className="comments">
      {renderThread(null)}

      {loading && <div className="spinner" />}
      {!loading && nextFrom != null && (
        <button className="btn btn-ghost btn-sm" onClick={loadMore}>
          Показать ещё комментарии
        </button>
      )}
      {!loading && items.length === 0 && <div className="muted">Комментариев пока нет</div>}

      {!reply && renderForm()}
    </div>
  );
}
