import { Link } from "react-router-dom";
import { shortTime } from "../../utils.js";
import { localDeviceId } from "../../e2e.js";
import { BellOffIcon, LockIcon, UsersIcon } from "../Icons.jsx";
import PresenceAvatar from "../PresenceAvatar.jsx";
import UserName from "../UserName.jsx";

// Как показывать диалог: собеседник — для личного, название и аватар — для группы
export const SAVED_AVATAR = `${typeof window !== "undefined" ? window.location.origin : ""}/icons/saved.svg`;

export function conversationFace(c) {
  if (c.kind === "saved") {
    return { avatar_url: SAVED_AVATAR, display_name: c.title || "Избранное", online: false };
  }
  if (c.kind === "group" || c.kind === "forum") {
    return { avatar_url: c.avatar_url, display_name: c.title || "Группа", online: false };
  }
  return c.peer;
}

function preview(c, myId) {
  const m = c.last_message;
  if (!m) return c.kind === "saved" ? "Заметки для себя" : c.kind === "group" ? "Группа создана" : c.kind === "secret" ? "🔒 Секретный чат создан" : "";
  let prefix = "";
  if (m.sender_id === myId && c.kind !== "saved") prefix = "Вы: ";
  else if (c.kind === "group" && m.sender) prefix = `${m.sender.display_name}: `;
  if (m.secret) return prefix + "🔒 Секретное сообщение";
  if (m.text) return prefix + m.text;
  const kind = m.media?.[0]?.kind;
  if (kind === "voice") return prefix + "🎤 Голосовое сообщение";
  if (kind === "circle") return prefix + "📹 Видеосообщение";
  if (kind === "video") return prefix + "🎬 Видео";
  if (m.media?.length) return prefix + (m.media.length > 1 ? `Фото (${m.media.length})` : "Фото");
  if (m.sticker_id) return prefix + "Стикер";
  if (m.gif) return prefix + "GIF";
  return prefix;
}

// Секретный чат виден только на «своём» устройстве (или пока собеседник его не открыл)
export function visibleOnThisDevice(c, myId) {
  if (c.kind !== "secret" || c.secret_device_id == null) return true;
  return c.secret_device_id === localDeviceId(myId);
}

export default function ConversationList({ conversations: all, activeId, typing, myId }) {
  const conversations = all.filter((c) => visibleOnThisDevice(c, myId));
  if (conversations.length === 0) {
    return (
      <div className="conv-empty">
        <p>Пока нет переписок.</p>
        <p className="muted">
          Откройте профиль человека и нажмите «Написать», создайте группу кнопкой «+» или{" "}
          <Link to="/search">найдите собеседника</Link>.
        </p>
      </div>
    );
  }

  return (
    <ul className="conv-list">
      {conversations.map((c) => {
        const face = conversationFace(c);
        const isTyping = Boolean(typing[c.id]);
        return (
          <li key={c.id}>
            <Link
              to={`/messages/${c.id}`}
              className={`conv-item ${c.id === activeId ? "active" : ""}`}
            >
              <PresenceAvatar user={face} size={48} />
              <div className="conv-body">
                <div className="conv-top">
                  <span className={`conv-name ${c.kind === "secret" ? "secret-name" : ""}`}>
                    {c.kind === "group" && <UsersIcon size={14} className="conv-kind" />}
                    {c.kind === "secret" && <LockIcon size={13} className="conv-kind conv-secret" />}
                    <UserName user={face} />
                    {c.muted && <BellOffIcon size={13} className="conv-muted" aria-label="Без звука" />}
                  </span>
                  {c.last_message && (
                    <span className="conv-time">{shortTime(c.last_message.created_at)}</span>
                  )}
                </div>
                <div className="conv-bottom">
                  <span className={`conv-preview ${isTyping ? "typing" : ""}`}>
                    {isTyping ? "печатает…" : preview(c, myId)}
                  </span>
                  {c.unread_count > 0 && (
                    <span className={`unread-badge ${c.muted ? "muted-badge" : ""}`}>{c.unread_count}</span>
                  )}
                </div>
              </div>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
