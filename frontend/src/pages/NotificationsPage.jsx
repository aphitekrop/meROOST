import { FRAME_CODES } from "../cosmeticCatalog.js";
import AchievementMedal from "../components/achievements/AchievementMedal.jsx";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import Avatar from "../components/Avatar.jsx";
import { CommentIcon, HeartIcon, RepostIcon, UserPlusIcon } from "../components/Icons.jsx";
import { mediaUrl } from "../config.js";
import { useRealtimeEvent } from "../hooks/useRealtimeEvent.js";
import { timeAgo } from "../utils.js";
import UserName from "../components/UserName.jsx";

const KINDS = {
  mention: { Icon: CommentIcon, text: "отметил(а) вас", cls: "comment" },
  like: { Icon: HeartIcon, text: "оценил(а) вашу запись", cls: "like" },
  comment: { Icon: CommentIcon, text: "прокомментировал(а) вашу запись", cls: "comment" },
  repost: { Icon: RepostIcon, text: "поделился(ась) вашей записью", cls: "repost" },
  reply: { Icon: CommentIcon, text: "ответил(а) на ваш комментарий", cls: "comment" },
  follow: { Icon: UserPlusIcon, text: "подписался(ась) на вас", cls: "follow" },
};

const TABS = [
  ["", "Все"], ["gift", "Подарки"], ["achievement", "Достижения"], ["like", "Лайки"], ["repost", "Репосты"],
  ["reply", "Ответы"], ["mention", "Отметки"], ["comment", "Комментарии"], ["follow", "Подписки"],
];

function NotificationItem({ n }) {
  if(n.type==="chess"&&n.chess) return <li className={`notif ${n.is_read?"":"unread"}`}><Link to={`/games/chess/${n.chess.id}`} className="chess-invite-card"><b>♟ Приглашаю вас сразиться со мной!</b><span>{n.actor?.display_name||"Друг"} приглашает в шахматы · Открыть приглашение</span></Link></li>;
  if(n.type==="support") return <li className={`notif ${n.is_read?"":"unread"}`}><Link to="/moderation/support" className="notif-body"><b>Поддержка Roost</b><div>Новое обращение или сообщение. Открыть очередь поддержки.</div><time className="muted small">{timeAgo(n.created_at)}</time></Link></li>;
  if(n.type==="gift"&&n.gift){
    const gift=n.gift,frame=gift.codes.find(code=>FRAME_CODES.includes(code));
    const target=gift.set_id?`/settings/appearance/customization?set=${encodeURIComponent(gift.set_id)}`:`/settings/appearance/customization?reward=${encodeURIComponent(gift.codes[0])}`;
    return <li className={`notif notif-gift ${n.is_read?"":"unread"}`}><Link className="notif-gift-art" to={target} aria-label="Открыть подарок"><Avatar user={{display_name:"✦",cosmetics:{frame}}} size={44}/></Link><Link to={target} className="notif-body"><b>Вам подарок от администратора!</b><div>{gift.name}</div><div className="notif-snippet">Уже в вашей коллекции. Откройте, чтобы выбрать оформление.</div><div className="notif-time">{timeAgo(n.created_at)}</div></Link></li>;
  }
  if(n.type==="achievement"&&n.achievement){
    const a=n.achievement;
    const target=`/achievements?achievement=${encodeURIComponent(a.code)}`;
    return <li className={`notif ${n.is_read?"":"unread"}`}><Link to={target} className="notif-achievement-art"><AchievementMedal item={a} size={48}/></Link><Link to={target} className="notif-body"><b>Получено достижение «{a.name}»</b><div className="notif-snippet">{a.description}</div><div className="notif-time">{timeAgo(n.created_at)}</div></Link></li>;
  }
  const kind = KINDS[n.type] || { Icon: HeartIcon, text: n.type, cls: "" };
  const target = n.forum_id ? `/forums/${n.forum_id}` : n.post ? `/post/${n.post.id}` : n.actor ? `/u/${n.actor.username}` : "/";
  return (
    <li className={`notif ${n.is_read ? "" : "unread"}`}>
      <Link to={n.actor ? `/u/${n.actor.username}` : target} className="notif-avatar">
        <Avatar user={n.actor || { display_name: "Аноним" }} size={44} />
        <span className={`notif-badge ${kind.cls}`}>
          <kind.Icon size={12} />
        </span>
      </Link>
      <Link to={target} className="notif-body">
        <div>
          <b>{n.actor ? <UserName user={n.actor} /> : "Аноним"}</b> {kind.text}
        </div>
        {n.comment_text && <div className="notif-quote">«{n.comment_text}»</div>}
        {!n.comment_text && n.post?.text && <div className="notif-snippet">{n.post.text}</div>}
        <div className="notif-time">{timeAgo(n.created_at)}</div>
      </Link>
      {n.post?.image_url && (
        <Link to={target}>
          <img className="notif-thumb" src={mediaUrl(n.post.image_url)} alt="" />
        </Link>
      )}
    </li>
  );
}

export default function NotificationsPage() {
  const requestScope = useRef(null);
  const [kind, setKind] = useState("");
  const [items, setItems] = useState([]);
  const [nextBefore, setNextBefore] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = useCallback(async (before, signal) => {
    setLoading(true);
    try {
      const page = await api.notifications(before, kind || undefined);
      if (signal?.aborted) return;
      setItems((prev) => (before ? [...prev, ...page.items] : page.items));
      setNextBefore(page.next_before);
      setError(null);
      // Открыли список — всё прочитано (подсветка новых остаётся до ухода со страницы)
      if (!before) api.markNotificationsRead().catch(() => {});
    } catch (e) {
      if (!signal?.aborted) setError(e.message);
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [kind]);

  useEffect(() => {
    const controller = new AbortController();
    requestScope.current = controller;
    load(undefined, controller.signal);
    return () => controller.abort();
  }, [load]);

  useRealtimeEvent("notification", ({ notification }) => {
    if (kind && notification.type !== kind) return;
    setItems((prev) => [notification, ...prev.filter((n) => n.id !== notification.id)]);
    api.markNotificationsRead().catch(() => {});
  });

  return (
    <section className="card">
      <header className="section-head">
        <h2>Уведомления</h2>
      </header>
      <div className="tabs notif-tabs" aria-label="Тип уведомления">
        {TABS.map(([value, label]) => (
          <button key={value} className={`tab ${kind === value ? "active" : ""}`}
            aria-pressed={kind === value} onClick={() => {
              if (kind === value) return;
              setItems([]);
              setNextBefore(null);
              setKind(value);
            }}>{label}</button>
        ))}
      </div>
      {error && <div className="alert alert-error">{error}</div>}
      {!loading && items.length === 0 && !error && (
        <div className="empty">
          <h3>Пока ничего нового</h3>
          <p>Здесь появятся лайки, комментарии, репосты и новые подписчики.</p>
        </div>
      )}
      <ul className="notif-list">
        {items.map((n) => (
          <NotificationItem key={n.id} n={n} />
        ))}
      </ul>
      {loading && <div className="spinner" />}
      {!loading && nextBefore != null && (
        <div className="center-pad">
          <button className="btn btn-soft" onClick={() => load(nextBefore, requestScope.current?.signal)}>
            Показать ещё
          </button>
        </div>
      )}
    </section>
  );
}
