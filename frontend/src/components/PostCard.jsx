import PostPoll from "./PostPoll.jsx";
import { MentionText } from "./Mentions.jsx";
import { useLayoutEffect, useRef, useState } from "react";
import Composer from "./Composer.jsx";
import { Switch } from "./Controls.jsx";
import Modal from "./Modal.jsx";
import { Link, useLocation } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { audienceLabel } from "../audience.jsx";
import { timeAgo } from "../utils.js";
import Avatar from "./Avatar.jsx";
import Comments from "./Comments.jsx";
import { Menu } from "./Controls.jsx";
import { CommentIcon, HeartIcon, PinIcon, LockIcon, RepostIcon, SparkIcon, ThumbDownIcon, TrashIcon } from "./Icons.jsx";
import PostMedia from "./PostMedia.jsx";
import { useReport } from "./Report.jsx";
import { useToast } from "./Toast.jsx";
import UserName from "./UserName.jsx";

// Шапка поста. Пост сообщества показываем от имени сообщества;
// в группе (не в канале) добавляем, кто именно написал.
function PostHeader({ post, avatarSize = 40 }) {
  const c = post.community;
  const link = c ? `/c/${c.slug}` : `/u/${post.author.username}`;
  const who = c ? { avatar_url: c.avatar_url, display_name: c.name } : post.author;
  return (
    <div className="post-head">
      <Link to={link}>
        <Avatar user={who} size={avatarSize} />
      </Link>
      <div className="post-author">
        <Link className="name" to={link}>
          {c ? who.display_name : <UserName user={who} />}
        </Link>
        <span className="meta">
          <PostLink id={post.id}>{timeAgo(post.created_at)}</PostLink>
          {c && c.kind === "group" && !post.as_community && (
            <>
              {" · "}
              <Link to={`/u/${post.author.username}`}><UserName user={post.author} /></Link>
            </>
          )}
          {post.audience && (
            <span className="audience-badge" title="Эту запись видят только свои; в рекомендации она не попадает">
              <LockIcon size={11} /> {audienceLabel(post.audience)}
            </span>
          )}
        </span>
      </div>
    </div>
  );
}


// Название (если есть) и текст записи. Длинный текст сворачивается до трёх строк,
// под ним серая кнопка «Читать дальше»; на странице самой записи текст показан целиком.
function PostLink({ id, children }) {
  const location = useLocation();
  const state = location.pathname.startsWith("/c/") ? { background: location } : undefined;
  return <Link to={`/post/${id}`} state={state}>{children}</Link>;
}

function PostBody({ post, expanded = false }) {
  const [open, setOpen] = useState(false);
  const [clamped, setClamped] = useState(false);
  const textRef = useRef(null);
  const full = expanded || open;

  useLayoutEffect(() => {
    const el = textRef.current;
    if (!el || full) return undefined;
    const check = () => setClamped(el.scrollHeight > el.clientHeight + 1);
    check();
    if (typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver(check);
    observer.observe(el);
    return () => observer.disconnect();
  }, [post.text, full]);

  if (!post.title && !post.text) return null;
  return (
    <>
      {post.title && <h3 className="post-title"><MentionText text={post.title} allowed={post.allowed_mentions || []} /></h3>}
      {post.text && (
        <p ref={textRef} className={`post-text ${full ? "" : `post-text-clamp ${clamped ? "post-text-fade" : ""}`}`}>
          <MentionText text={post.text} allowed={post.allowed_mentions || []} />
        </p>
      )}
      {post.text && !full && clamped && (
        <button type="button" className="read-more" onClick={() => setOpen(true)}>
          Читать дальше
        </button>
      )}
    </>
  );
}


export default function PostCard({
  post,
  onChange,
  onDelete,
  onReposted,
  onProfilePin,
  commentsOpen = false,
  recActions = null, // в рекомендациях: { notInterested(post), hideSource(post) }
  onReported = null, // в лентах: после жалобы запись скрывается
}) {
  const { me } = useAuth();
  const toast = useToast();
  const report = useReport();
  const [likeBusy, setLikeBusy] = useState(false);
  const [dislikeBusy, setDislikeBusy] = useState(false);
  const [showComments, setShowComments] = useState(commentsOpen);

  const [repostOpen, setRepostOpen] = useState(false);
  const [permissionsOpen, setPermissionsOpen] = useState(false);
  const [permissionsBusy, setPermissionsBusy] = useState(false);
  const original = post.repost_of;
  const plainRepost = original && !post.community && !post.text && !post.title && !post.media?.length && !post.poll;
  const displayedPost = plainRepost ? original : post;
  const reactionAuthor = displayedPost.author;
  // Удалить: свой пост или (для админа сообщества) любой пост на его стене
  const canDelete = post.can_delete ?? post.author.id === me.id;
  // Репосты считаются у оригинала, поэтому для репоста показываем его счётчик.
  const repostsCount = original ? original.reposts_count : post.reposts_count;

  async function toggleLike() {
    if (likeBusy || dislikeBusy) return;
    setLikeBusy(true);
    const wasLiked = post.liked_by_me;
    // Сразу меняем интерфейс, не дожидаясь сервера (оптимистичное обновление).
    onChange({ ...post, liked_by_me: !wasLiked, likes_count: post.likes_count + (wasLiked ? -1 : 1) });
    try {
      onChange(await (wasLiked ? api.unlike(post.id) : api.like(post.id)));
    } catch (e) {
      onChange(post);
      toast(e.message);
    } finally {
      setLikeBusy(false);
    }
  }

  async function toggleDislike() {
    if (dislikeBusy || likeBusy) return;
    setDislikeBusy(true);
    const was = post.disliked_by_me;
    const staff = post.dislikes_count != null; // количество знают только модераторы
    // Дизлайк снимает лайк
    onChange({
      ...post,
      disliked_by_me: !was,
      liked_by_me: was ? post.liked_by_me : false,
      likes_count: !was && post.liked_by_me ? post.likes_count - 1 : post.likes_count,
      dislikes_count: staff ? post.dislikes_count + (was ? -1 : 1) : post.dislikes_count,
    });
    try {
      onChange(await (was ? api.undislike(post.id) : api.dislike(post.id)));
    } catch (e) {
      onChange(post);
      toast(e.message);
    } finally {
      setDislikeBusy(false);
    }
  }

  function reposted(created) {
    setRepostOpen(false);
    toast(created.community ? "Репост опубликован в группе" : "Репост добавлен в профиль");
    if (original) {
      onChange({ ...post, repost_of: { ...original, reposts_count: original.reposts_count + 1 } });
    } else {
      onChange({ ...post, reposts_count: post.reposts_count + 1 });
    }
    onReposted?.(created);
  }

  async function changePermissions(field, value) {
    setPermissionsBusy(true);
    try { onChange(await api.postPermissions(post.id, { [field]: value })); }
    catch (e) { toast(e.message); }
    finally { setPermissionsBusy(false); }
  }

  async function remove() {
    if (!window.confirm("Удалить запись?")) return;
    try {
      await api.deletePost(post.id);
      onDelete(post.id);
      toast("Запись удалена");
    } catch (e) {
      toast(e.message);
    }
  }

  return (
    <article className="card card-pad">
      {post.pinned_in_profile && <div className="repost-label"><PinIcon size={14} /> Закреплено в профиле</div>}
      {post.rec_reason && (
        <div className="rec-reason" title="Почему эта запись в рекомендациях">
          <SparkIcon size={13} /> {post.rec_reason}
        </div>
      )}
      {(original || post.repost_unavailable) && (
        <div className="repost-label">
          <RepostIcon size={14} /> <Link to={post.community ? `/c/${post.community.slug}` : `/u/${post.author.username}`}>
            {post.community ? post.community.name : `@${post.author.username}`}</Link> поделился записью
        </div>
      )}
      <PostHeader post={displayedPost} />

      <PostBody post={displayedPost} expanded={commentsOpen} />
      <PostMedia media={displayedPost.media} />
      {displayedPost.poll&&<PostPoll poll={displayedPost.poll} postId={displayedPost.id}/>}
      {original && !plainRepost && (
        <div className="repost-box">
          <PostHeader post={original} avatarSize={32} />
          <PostBody post={original} expanded={commentsOpen} />
          <PostMedia media={original.media} />
          {original.poll&&<PostPoll poll={original.poll} postId={original.id}/>}
        </div>
      )}
      {post.repost_unavailable && (
        <div className="repost-box muted">Автор оригинала ограничил доступ к своим записям</div>
      )}
      {!post.text && !original && !post.repost_unavailable && !post.media?.length && !post.poll && (
        <p className="post-text muted">Оригинал записи удалён</p>
      )}

      {repostOpen && (
        <Modal title="Поделиться записью" onClose={() => setRepostOpen(false)}>
          <p className="muted small">Добавьте текст, заголовок, фото, GIF или видео — либо опубликуйте репост без дополнений.</p>
          <Composer choosePublisher repostOfId={post.id} placeholder="Ваша запись к репосту…" onCreated={reposted} />
        </Modal>
      )}
      <div className="post-actions">
        <button
          className={`action ${post.liked_by_me ? "liked" : ""}`}
          onClick={toggleLike}
          disabled={likeBusy || dislikeBusy}
          aria-pressed={post.liked_by_me}
          title="Нравится"
        >
          <HeartIcon size={18} />
          {post.likes_count > 0 && post.likes_count}
        </button>
        {reactionAuthor.id !== me.id && (
          <button
            className={`action ${post.disliked_by_me ? "disliked" : ""}`}
            onClick={toggleDislike}
            disabled={likeBusy || dislikeBusy}
            aria-pressed={post.disliked_by_me}
            title="Не нравится"
          >
            <ThumbDownIcon size={18} />
            {post.dislikes_count > 0 && post.dislikes_count}
          </button>
        )}
        <button className="action" onClick={() => setShowComments((v) => !v)} title="Комментарии">
          <CommentIcon size={18} />
          {displayedPost.comments_count > 0 && displayedPost.comments_count}
        </button>
        {!post.repost_unavailable && !post.audience && post.can_repost !== false && original?.can_repost !== false && (
          <button className="action" onClick={() => setRepostOpen(true)} title="Поделиться">
            <RepostIcon size={18} />
            {repostsCount > 0 && repostsCount}
          </button>
        )}
        <span className="action-spacer" />
        <Menu
          items={[
            post.community && canDelete && { label: "Комментарии и репосты", onClick: () => setPermissionsOpen(true) },
            onProfilePin && {
              label: post.pinned_in_profile ? "Открепить от профиля" : "Закрепить в профиле",
              onClick: () => onProfilePin(post),
            },
            recActions && { label: "Не интересно", onClick: () => recActions.notInterested(post) },
            recActions && {
              label: post.community ? "Не показывать это сообщество" : "Не показывать этого автора",
              onClick: () => recActions.hideSource(post),
            },
            post.author.id !== me.id && {
              label: "Пожаловаться",
              onClick: () => report("post", post.id, onReported && (() => onReported(post.id))),
            },
          ]}
        />
        {canDelete && (
          <button className="action danger" onClick={remove} title="Удалить">
            <TrashIcon size={17} />
          </button>
        )}
      </div>

      {permissionsOpen && <Modal title="Комментарии и репосты" onClose={() => setPermissionsOpen(false)}>
        <fieldset disabled={permissionsBusy} className="post-permissions-editor">
          <Switch label="Комментарии только для участников" checked={post.comments_members_only}
            onChange={(value) => changePermissions("comments_members_only", value)} />
          <Switch label="Репосты только для участников" checked={post.reposts_members_only}
            onChange={(value) => changePermissions("reposts_members_only", value)} />
        </fieldset>
        <p className="field-hint">Общие ограничения комментариев группы также действуют. Уже сделанные репосты сохраняются.</p>
      </Modal>}

      {showComments && (
        <Comments
          post={displayedPost}
          onCountChange={(delta) => {
            const updated = { ...displayedPost, comments_count: Math.max(0, displayedPost.comments_count + delta) };
            onChange(plainRepost ? { ...post, repost_of: updated } : updated);
          }}
        />
      )}
    </article>
  );
}
