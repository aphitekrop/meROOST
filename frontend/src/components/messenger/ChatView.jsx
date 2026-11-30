import { useChatViewportAnchor } from "../../hooks/useChatViewportAnchor.js";
import { MentionText } from "../Mentions.jsx";
import { Fragment, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../../api.js";
import { useAuth } from "../../auth.jsx";
import { useRealtimeEvent } from "../../hooks/useRealtimeEvent.js";
import { clockTime, dayLabel, isSameDay, lastSeenText, plural } from "../../utils.js";
import { getDevice, openSecretChat, secretSupported } from "../../e2e.js";
import {
  ArrowLeftIcon,
  BellOffIcon,
  CheckIcon,
  DoubleCheckIcon,
  CloseIcon,
  LockIcon,
  PinIcon,
  SettingsIcon,
  TrashIcon,
} from "../Icons.jsx";
import PostMedia from "../PostMedia.jsx";
import ChatVideo from "../chat-media/ChatVideo.jsx";
import CirclePlayer from "../chat-media/CirclePlayer.jsx";
import VoicePlayer from "../chat-media/VoicePlayer.jsx";
import PresenceAvatar from "../PresenceAvatar.jsx";
import { StickerMessage } from "../StickerPacks.jsx";
import { GifImage } from "../ExpressionPicker.jsx";
import { Menu } from "../Controls.jsx";
import { useReport } from "../Report.jsx";
import { useToast } from "../Toast.jsx";
import ChatGallery from "./ChatGallery.jsx";
import ChatComposer from "./ChatComposer.jsx";
import { RoostOpenBar, RoostSupportBar, RoostToolbar } from "./RoostSupport.jsx";
import { conversationFace } from "./ConversationList.jsx";
import { DirectSettingsModal, GroupInfoModal } from "./GroupModals.jsx";
import UserName from "../UserName.jsx";

const NEAR_BOTTOM_PX = 120;
const GROUP_GAP_MS = 5 * 60 * 1000; // сообщения подряд в пределах 5 минут — одной группой

function MessageMedia({ media }) {
  if (!media.length) return null;
  const kind = media[0].kind;
  if (kind === "voice") return <VoicePlayer media={media[0]} />;
  if (kind === "circle") return <CirclePlayer media={media[0]} />;
  if (kind === "video") return <ChatVideo media={media[0]} />;
  return <PostMedia media={media} allowSave={false} />;
}

// GIF внутри секретного сообщения сервер не проверял — пускаем только из каталога KLIPY
function safeGif(url) {
  try {
    const u = new URL(url);
    return u.protocol === "https:" && (u.hostname === "klipy.com" || u.hostname.endsWith(".klipy.com"));
  } catch {
    return false;
  }
}

// Секретное сообщение: расшифровываем на этом устройстве
function SecretBody({ message, session }) {
  const [data, setData] = useState(undefined);
  useEffect(() => {
    let alive = true;
    if (session?.decrypt) session.decrypt(message.id, message.secret).then((d) => alive && setData(d));
    return () => {
      alive = false;
    };
  }, [message.id, message.secret, session]);
  if (data === undefined) return <p className="msg-text muted">…</p>;
  if (data === null) return <p className="msg-text msg-undecryptable">🔒 Не удалось расшифровать</p>;
  return (
    <>
      {data.g && safeGif(data.g.url) && <GifImage gif={data.g} />}
      {data.t && <MessageText text={data.t} />}
    </>
  );
}

const EDIT_WINDOW_MS = 48 * 60 * 60 * 1000;

function MessageText({ text }) {
  const invitation=text.match(/^Приглашаю вас сразиться со мной!\n\/games\/chess\/([a-f0-9-]{36})$/);
  if(invitation) return <a className="chess-invite-card" href={`/games/chess/${invitation[1]}`}><b>♟ Приглашаю вас сразиться со мной!</b><span>Шахматы с другом · Открыть приглашение</span></a>;
  return <p className="msg-text"><MentionText text={text} stickerLinks /></p>;
}

const REACTIONS = [
  ["up", "👍", "Палец вверх"], ["down", "👎", "Палец вниз"],
  ["heart", "❤️", "Сердце"], ["poop", "💩", "Какашка"],
];

function MessageBubble({ message, mine, read, grouped, showSender, session, actions, onReact, onJump }) {
  const kind = message.media[0]?.kind;
  // «Кружочек» без текста показываем без пузыря, как в Telegram
  const bare = kind === "circle" && !message.text && !message.reply_to;
  const stickerOnly = Boolean(message.sticker_id && !message.text && !message.media.length && !message.gif);
  const counts = message.reactions || {};
  const total = Object.values(counts).reduce((sum, count) => sum + count, 0);
  const preview = onReact && (REACTIONS.find(([kind]) => kind === message.my_reaction && counts[kind])
    || REACTIONS.find(([kind]) => counts[kind]));
  return (
    <div
      id={`msg-${message.id}`}
      className={`msg ${mine ? "mine" : "theirs"} ${grouped ? "grouped" : ""} ${message.pinned_at ? "is-pinned" : ""}`}
    >
      <div className={`bubble ${bare ? "bubble-bare" : ""} ${stickerOnly ? "bubble-sticker" : ""} ${kind === "voice" ? "bubble-voice" : ""}`}>
        {showSender && message.sender && (
          <Link to={`/u/${message.sender.username}`} className="msg-sender">
            <UserName user={message.sender} />
          </Link>
        )}
        {message.reply_to && <button type="button" className="msg-quote"
          onClick={() => onJump(message.reply_to.id)}>
          <strong>{message.reply_to.sender?.display_name || "Пользователь"}</strong>
          <span>{message.reply_to.preview}</span>
        </button>}
        <MessageMedia media={message.media} />
        {message.secret && <SecretBody message={message} session={session} />}
        {message.sticker_id && <StickerMessage key={message.sticker_id} message={message} />}
        {message.gif && <GifImage gif={message.gif} />}
        {message.text && <MessageText text={message.text} />}
        <span className="msg-meta">
          {message.pinned_at && <PinIcon size={11} className="msg-pin" aria-label="Закреплено" />}
          {message.edited_at && <span className="msg-edited">изменено</span>}
          {clockTime(message.created_at)}
          {mine &&
            read !== null &&
            (read ? (
              <DoubleCheckIcon size={15} className="tick read" aria-label="Прочитано" />
            ) : (
              <CheckIcon size={15} className="tick" aria-label="Отправлено" />
            ))}
        </span>
      </div>
      {(actions.length > 0 || onReact) && (
        <div className={`msg-actions ${preview ? "msg-actions-reacted" : ""}`}>
          <Menu items={actions} label="Действия с сообщением" align={mine ? "left" : "right"}
            trigger={preview && <span className="msg-reaction-badge" aria-hidden="true">
              <span>{preview[1]}</span><small>{total > 99 ? "99+" : total}</small>
            </span>}
            quickItems={onReact ? REACTIONS.map(([kind, icon, label]) => ({
              icon, label, count: counts[kind], active: message.my_reaction === kind, onClick: () => onReact(kind),
            })) : []} />
        </div>
      )}
    </div>
  );
}

// Полоска «Закреплено» под шапкой. Нажатие — к сообщению; если закреплённых
// несколько, каждое следующее нажатие показывает предыдущее закреплённое.
function PinnedBar({ conversation, session, onJump, onUnpin }) {
  const [pins, setPins] = useState(null);
  const [index, setIndex] = useState(0);
  const pinnedKey = `${conversation.pinned?.id}:${conversation.pinned_count}`;
  useEffect(() => {
    setPins(null);
    setIndex(0);
  }, [pinnedKey]);
  if (!conversation.pinned) return null;
  const current = pins ? pins[index % pins.length] : conversation.pinned;

  async function next() {
    onJump(current.id);
    if (conversation.pinned_count < 2) return;
    let list = pins;
    if (!list) {
      list = await api.pins(conversation.id).catch(() => null);
      if (!list?.length) return;
      setPins(list);
    }
    setIndex((i) => (i + 1) % list.length);
  }

  return (
    <div className="pinned-bar">
      <button type="button" className="pinned-main" onClick={next}>
        <PinIcon size={16} />
        <span className="pinned-text">
          <strong>
            Закреплено
            {conversation.pinned_count > 1 && ` · ${(pins ? index % pins.length : 0) + 1} из ${conversation.pinned_count}`}
          </strong>
          <span>{current.secret ? <SecretPreview message={current} session={session} /> : messagePreview(current)}</span>
        </span>
      </button>
      {conversation.can_pin && (
        <button type="button" className="pinned-close" onClick={() => onUnpin(current)} aria-label="Открепить" title="Открепить">
          <CloseIcon size={16} />
        </button>
      )}
    </div>
  );
}

function messagePreview(m) {
  if (m.secret) return "Секретное сообщение";
  if (m.text) return m.text;
  const kind = m.media?.[0]?.kind;
  if (kind === "voice") return "🎤 Голосовое сообщение";
  if (kind === "circle") return "📹 Видеосообщение";
  if (kind === "video") return "🎬 Видео";
  if (m.media?.length) return "📷 Фото";
  if (m.sticker_id) return "Стикер";
  if (m.gif) return "GIF";
  return "Сообщение";
}

function SecretPreview({ message, session }) {
  const [text, setText] = useState("🔒 …");
  useEffect(() => {
    let alive = true;
    session?.decrypt?.(message.id, message.secret).then((d) => alive && setText(d?.t || (d?.g ? "GIF" : "🔒 Сообщение")));
    return () => {
      alive = false;
    };
  }, [message.id, message.secret, session]);
  return text;
}

function SecretBanner({ session }) {
  return (
    <div className="secret-banner">
      <LockIcon size={22} />
      <strong>Секретный чат</strong>
      <span>
        Сообщения шифруются на этом устройстве. Ни сервер, ни владелец сайта не могут их прочитать. Чат доступен только
        на этом устройстве, на него нельзя пожаловаться и его нельзя переслать.
      </span>
      {session?.emoji && (
        <>
          <div className="secret-emoji" aria-label="Отпечаток ключа">
            {session.emoji.join(" ")}
          </div>
          <span className="muted small">
            Сверьте эти эмодзи с собеседником при встрече или по телефону. Совпадают — переписку никто не подменяет.
          </span>
        </>
      )}
    </div>
  );
}

export default function ChatView({ conversationId, typingUserId, onBack, embedded = false }) {
  const { me } = useAuth();
  const toast = useToast();
  const [conversation, setConversation] = useState(null);
  const [messages, setMessages] = useState([]);
  const [nextBefore, setNextBefore] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [error, setError] = useState(null);
  const [membersById, setMembersById] = useState({}); // для групп: имена «кто печатает»
  const [showInfo, setShowInfo] = useState(false);
  const [showMedia, setShowMedia] = useState(false);
  const [reply, setReply] = useState(null);
  const [nextAfter, setNextAfter] = useState(null);
  const [loadingNewer, setLoadingNewer] = useState(false);
  const historical = nextAfter != null;
  const liveMessages = useRef(new Map());
  const paging = useRef(false);
  const pendingJump = useRef(null);
  const historyRequest = useRef(0);
  const [session, setSession] = useState(null); // секретный чат на этом устройстве
  const [editing, setEditing] = useState(null); // {message, text} — правим своё сообщение
  const navigate = useNavigate();
  const report = useReport();

  const scroller = useRef(null);
  useChatViewportAnchor(scroller, conversationId, loading);
  const stickToBottom = useRef(true); // прокручивать ли вниз при новых сообщениях
  const keepPosition = useRef(null); // позиция перед подгрузкой старых сообщений
  const readSent = useRef(0);

  const takeLiveMessagesAfter = useCallback((id) => {
    const queued = [...liveMessages.current.values()].filter((m) => m.id > id).sort((a, b) => a.id - b.id);
    liveMessages.current.clear();
    return queued;
  }, []);

  const load = useCallback(async () => {
    const request = ++historyRequest.current;
    try {
      const [conv, page] = await Promise.all([
        api.conversation(conversationId),
        api.messages(conversationId),
      ]);
      if (request !== historyRequest.current) return;
      setNextAfter(null);
      const queued = takeLiveMessagesAfter(page.items.at(-1)?.id ?? 0);
      pendingJump.current = null;
      stickToBottom.current = true;
      setConversation(conv);
      setMessages([...page.items, ...queued]);
      setNextBefore(page.next_before);
      setError(null);
    } catch (e) {
      if (request === historyRequest.current) setError(e.status === 404 ? "Диалог не найден" : e.message);
    } finally {
      if (request === historyRequest.current) setLoading(false);
    }
  }, [conversationId, takeLiveMessagesAfter]);

  useEffect(() => {
    setLoading(true);
    setConversation(null);
    setMessages([]);
    setEditing(null);
    readSent.current = 0;
    load();
  }, [load]);

  // После обрыва связи догружаем то, что могли пропустить
  useRealtimeEvent("connected", () => { if (!historical) load(); });

  const isGroup = ["group", "forum"].includes(conversation?.kind);
  const isSecret = conversation?.kind === "secret";
  const isSaved = conversation?.kind === "saved";
  const [blurred, setBlurred] = useState(false);

  // Секретный чат: размываем переписку, когда окно теряет фокус или вкладка скрыта
  useEffect(() => {
    if (!isSecret) {
      setBlurred(false);
      return;
    }
    const hide = () => setBlurred(true);
    const check = () => setBlurred(document.hidden || !document.hasFocus());
    window.addEventListener("blur", hide);
    window.addEventListener("focus", check);
    document.addEventListener("visibilitychange", check);
    check();
    return () => {
      window.removeEventListener("blur", hide);
      window.removeEventListener("focus", check);
      document.removeEventListener("visibilitychange", check);
    };
  }, [isSecret]);
  const secretKey = isSecret ? `${conversation.id}:${conversation.secret_active}` : null;
  useEffect(() => {
    if (!secretKey) return;
    let alive = true;
    setSession(null);
    openSecretChat(me.id, conversationId)
      .then((s) => alive && setSession(s))
      .catch((e) => alive && setSession({ status: "error", message: e.message }));
    return () => {
      alive = false;
    };
  }, [secretKey, conversationId, me.id]);

  async function startSecret(username) {
    try {
      const device = await getDevice(me.id);
      const conv = await api.secretCreate(username, device.id);
      navigate(`/messages/${conv.id}`);
    } catch (e) {
      toast(e.message);
    }
  }

  async function togglePin(m) {
    try {
      if (m.pinned_at) await api.unpinMessage(conversationId, m.id);
      else await api.pinMessage(conversationId, m.id);
      setConversation(await api.conversation(conversationId));
    } catch (e) {
      toast(e.message);
    }
  }

  async function jumpTo(messageId) {
    const request = ++historyRequest.current;
    stickToBottom.current = false;
    keepPosition.current = null;
    if (highlightMessage(messageId)) return;
    try {
      const page = await api.messages(conversationId, { around: messageId });
      if (request !== historyRequest.current) return;
      pendingJump.current = messageId;
      setNextAfter(page.next_after);
      const latestId = page.items.at(-1).id;
      const queued = page.next_after == null ? takeLiveMessagesAfter(latestId) : [];
      setMessages((prev) => [
        ...page.items,
        ...(page.next_after == null && !historical ? prev.filter((m) => m.id > latestId) : queued),
      ]);
      setNextBefore(page.next_before);
    } catch (e) { if (request === historyRequest.current) toast(e.message); }
  }

  function highlightMessage(messageId) {
    const container = scroller.current;
    const el = container?.querySelector(`#msg-${messageId}`);
    if (!el) return false;
    const offset = el.getBoundingClientRect().top - container.getBoundingClientRect().top;
    container.scrollTop += offset - Math.max(0, (container.clientHeight - el.offsetHeight) / 2);
    el.classList.remove("flash");
    void el.offsetWidth; // перезапуск анимации подсветки
    el.classList.add("flash");
    return true;
  }

  async function startEdit(m) {
    let text = m.text;
    if (m.secret) {
      const data = await session?.decrypt?.(m.id, m.secret);
      if (!data?.t) return toast("Это сообщение нельзя изменить");
      text = data.t;
    }
    setEditing({ message: m, text });
  }

  function forgetMessage(id) {
    setMessages((items) => items.filter((item) => item.id !== id)
      .map((item) => item.reply_to?.id === id ? { ...item, reply_to: null } : item));
    setEditing((current) => current?.message.id === id ? null : current);
    setReply((current) => current?.id === id ? null : current);
  }

  async function removeMessage(m) {
    if (!window.confirm("Удалить сообщение у всех участников чата?")) return;
    try {
      await api.deleteMessage(conversationId, m.id);
      forgetMessage(m.id);
      setConversation(await api.conversation(conversationId));
    } catch (e) { toast(e.message); }
  }

  function applyReaction({ message_id, reactions, actor_id, reaction }) {
    stickToBottom.current = isNearBottom();
    setMessages((items) => items.map((item) => item.id === message_id
      ? { ...item, reactions, my_reaction: actor_id === me.id ? reaction : item.my_reaction }
      : item));
  }

  const inFlightReactions = useRef(new Set());
  async function react(m, kind) {
    if (inFlightReactions.current.has(m.id)) return;
    inFlightReactions.current.add(m.id);
    try {
      const result = await api.reactToMessage(conversationId, m.id, kind === m.my_reaction ? null : kind);
      applyReaction(result);
    } catch (e) { toast(e.message); }
    finally { inFlightReactions.current.delete(m.id); }
  }

  function actionsFor(m) {
    const mine = m.sender_id === me.id;
    const fresh = Date.now() - new Date(m.created_at).getTime() < EDIT_WINDOW_MS;
    const editable =
      mine &&
      (conversation.kind === "saved" || fresh) &&
      (m.secret ? session?.status === "active" : Boolean(m.text));
    return [
      conversation.can_send && { label: "Ответить", onClick: () => {
        setEditing(null);
        setReply(m);
      } },
      conversation.can_pin && { label: m.pinned_at ? "Открепить" : "Закрепить", onClick: () => togglePin(m) },
      editable && { label: "Изменить", onClick: () => startEdit(m) },
      mine && { label: "Удалить", danger: true, onClick: () => removeMessage(m) },
      m.text && navigator.clipboard && {
        label: "Копировать текст",
        onClick: () => navigator.clipboard.writeText(m.text).then(() => toast("Скопировано")),
      },
      !mine && !m.secret && conversation.kind !== "saved" && {
        label: "Пожаловаться",
        danger: true,
        onClick: () => report("message", m.id),
      },
    ].filter(Boolean);
  }

  async function deleteSecret() {
    if (!window.confirm("Удалить секретный чат? Он исчезнет у обоих, восстановить переписку будет нельзя.")) return;
    try {
      await api.secretDelete(conversationId);
      onBack();
    } catch (e) {
      toast(e.message);
    }
  }
  const membersKey = isGroup ? `${conversation.id}:${conversation.members_count}` : null;
  useEffect(() => {
    if (!membersKey) return;
    api
      .groupMembers(conversationId)
      .then((list) => setMembersById(Object.fromEntries(list.map((m) => [m.user.id, m.user]))))
      .catch(() => {});
  }, [membersKey, conversationId]);

  // Группу переименовали, поменяли состав или исключили меня
  useRealtimeEvent("conversation", (e) => {
    if (e.conversation_id !== conversationId) return;
    api
      .conversation(conversationId)
      .then(setConversation)
      .catch((err) => setError(err.status === 404 ? "Вы больше не участник этого чата" : err.message));
  });

  function isNearBottom() {
    const el = scroller.current;
    return !el || el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM_PX;
  }

  const addMessage = useCallback((message) => {
    setMessages((prev) => (prev.some((m) => m.id === message.id) ? prev : [...prev, message]));
  }, []);

  useRealtimeEvent("message", ({ message }) => {
    if (message.conversation_id !== conversationId) return;
    if (historical) {
      liveMessages.current.set(message.id, message);
      return;
    }
    // Если человек листает историю — не дёргаем его вниз чужим сообщением
    stickToBottom.current = message.sender_id === me.id || isNearBottom();
    addMessage(message);
  });

  // Сообщение исправили или закрепили (в том числе в другой вкладке)
  useRealtimeEvent("message_reaction", (event) => {
    if (event.conversation_id === conversationId) applyReaction(event);
  });

  useRealtimeEvent("message_updated", ({ message }) => {
    if (message.conversation_id !== conversationId) return;
    if (liveMessages.current.has(message.id)) liveMessages.current.set(message.id, message);
    setMessages((prev) => prev.map((m) => (m.id === message.id ? { ...message, reactions: m.reactions, my_reaction: m.my_reaction } : m)));
  });

  useRealtimeEvent("message_deleted", ({ conversation_id, message_id }) => {
    if (conversation_id !== conversationId) return;
    liveMessages.current.delete(message_id);
    forgetMessage(message_id);
    if (conversation?.pinned_count) {
      api.conversation(conversationId).then(setConversation).catch(() => {});
    }
  });

  useRealtimeEvent("read", (e) => {
    if (e.conversation_id !== conversationId || e.user_id === me.id) return;
    setConversation((c) =>
      c && {
        ...c,
        peer_last_read_message_id: Math.max(c.peer_last_read_message_id, e.last_read_message_id),
      }
    );
  });

  useRealtimeEvent("presence", (e) => {
    setConversation((c) =>
      c && c.peer && c.peer.id === e.user_id
        ? { ...c, peer: { ...c.peer, online: e.online, last_seen_at: e.last_seen_at ?? c.peer.last_seen_at } }
        : c
    );
  });

  // Прокрутка: вниз — при открытии и новых сообщениях; на месте — при подгрузке старых
  useLayoutEffect(() => {
    const el = scroller.current;
    if (!el) return;
    if (pendingJump.current !== null) {
      highlightMessage(pendingJump.current);
      pendingJump.current = null;
    } else if (keepPosition.current) {
      const { height, top } = keepPosition.current;
      el.scrollTop = el.scrollHeight - height + top;
      keepPosition.current = null;
    } else if (stickToBottom.current) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages, loading]);

  async function loadOlder() {
    if (paging.current || nextBefore == null) return;
    paging.current = true;
    const request = historyRequest.current;
    setLoadingOlder(true);
    const el = scroller.current;
    try {
      const page = await api.messages(conversationId, { before: nextBefore });
      if (request !== historyRequest.current) return;
      keepPosition.current = { height: el.scrollHeight, top: el.scrollTop };
      stickToBottom.current = false;
      setMessages((prev) => {
        const ids = new Set(prev.map((m) => m.id));
        return [...page.items.filter((m) => !ids.has(m.id)), ...prev];
      });
      setNextBefore(page.next_before);
    } catch (e) {
      if (request === historyRequest.current) toast(e.message);
    } finally {
      paging.current = false;
      setLoadingOlder(false);
    }
  }

  async function loadNewer() {
    if (paging.current || nextAfter == null) return;
    paging.current = true;
    const request = historyRequest.current;
    setLoadingNewer(true);
    try {
      const page = await api.messages(conversationId, { after: nextAfter });
      if (request !== historyRequest.current) return;
      const lastId = page.items.at(-1)?.id ?? nextAfter;
      const queued = page.next_after == null ? takeLiveMessagesAfter(lastId) : [];
      stickToBottom.current = false;
      setMessages((prev) => [...prev, ...page.items, ...queued]);
      setNextAfter(page.next_after);
    } catch (e) {
      if (request === historyRequest.current) toast(e.message);
    } finally {
      paging.current = false;
      setLoadingNewer(false);
    }
  }

  // Отмечаем прочитанным последнее сообщение собеседника — если вкладка на экране
  const markRead = useCallback(() => {
    if (document.visibilityState !== "visible") return;
    for (let i = messages.length - 1; i >= 0; i--) {
      const m = messages[i];
      if (m.sender_id === me.id) continue;
      if (m.id > readSent.current) {
        readSent.current = m.id;
        api.markRead(conversationId, m.id).catch(() => {});
      }
      break;
    }
  }, [messages, conversationId, me.id]);

  useEffect(() => {
    markRead();
    document.addEventListener("visibilitychange", markRead);
    return () => document.removeEventListener("visibilitychange", markRead);
  }, [markRead]);

  if (error) {
    return (
      <div className="chat-placeholder">
        <p>{error}</p>
      </div>
    );
  }
  if (loading || !conversation) {
    return (
      <div className="chat-placeholder">
        <div className="spinner" />
      </div>
    );
  }

  const face = conversationFace(conversation);
  const typingName = typingUserId ? membersById[typingUserId]?.display_name : null;
  let status;
  if (typingUserId) status = isGroup ? `${typingName || "Кто-то"} печатает…` : "печатает…";
  else if (isGroup)
    status = `${conversation.members_count} ${plural(conversation.members_count, ["участник", "участника", "участников"])}`;
  else status = lastSeenText(face);
  if (isSecret && !typingUserId) status = "секретный чат";
  if (isSaved) status = "заметки, видите только вы";
  const headerInner = (
    <>
      <PresenceAvatar user={face} size={40} />
      <div className="chat-peer-info">
        <div className={`chat-peer-name ${isSecret ? "secret-name" : ""}`}>
          {isSecret && <LockIcon size={14} />} <UserName user={face} />
        </div>
        <div className={`chat-peer-status ${typingUserId ? "typing" : face.online ? "online" : ""}`}>
          {status}
        </div>
      </div>
    </>
  );

  return (
    <div className="chat">
      <div className="chat-wallpaper" aria-hidden="true" />
      {!embedded && <header className="chat-header">
        <button className="btn btn-ghost btn-sm chat-back" onClick={onBack} aria-label="Назад к диалогам">
          <ArrowLeftIcon size={20} />
        </button>
        {isGroup ? (
          <button className="chat-peer chat-peer-btn" onClick={() => setShowInfo(true)} title="О группе">
            {headerInner}
          </button>
        ) : isSaved ? (
          <div className="chat-peer">{headerInner}</div>
        ) : (
          <Link to={`/u/${face.username}`} className="chat-peer">
            {headerInner}
          </Link>
        )}
        <span className="grow" />
        {conversation.muted && <BellOffIcon size={18} className="muted" aria-label="Без звука" />}
        {conversation.kind === "direct" && secretSupported() && conversation.can_send && (
          <button
            className="btn btn-ghost btn-sm icon-btn"
            onClick={() => startSecret(face.username)}
            title="Начать секретный чат (сквозное шифрование)"
            aria-label="Начать секретный чат"
          >
            <LockIcon size={18} />
          </button>
        )}
        {isSecret && (
          <button className="btn btn-ghost btn-sm icon-btn" onClick={deleteSecret} title="Удалить секретный чат" aria-label="Удалить секретный чат">
            <TrashIcon size={18} />
          </button>
        )}
          <button
            className="btn btn-ghost btn-sm icon-btn"
            onClick={() => setShowInfo(true)}
            title="Настройки чата"
            aria-label="Настройки чата"
          >
            <SettingsIcon size={18} />
          </button>
      </header>}

      {conversation.kind === "roost" && conversation.support_status === "open" && (
        <RoostOpenBar onChanged={setConversation} />
      )}
      {conversation.kind === "roost" && (
        <RoostToolbar onChanged={setConversation} paused={conversation.support_status === "open"} />
      )}
      {embedded && <button type="button" className="btn btn-ghost btn-sm self-start" onClick={() => setShowMedia(true)}>Фото и видео чата</button>}
      {embedded && typingUserId && <p className="forum-typing small muted" role="status">{status}</p>}
      <PinnedBar
        conversation={conversation}
        session={session}
        onJump={jumpTo}
        onUnpin={(m) => togglePin({ ...m, pinned_at: m.pinned_at || true })}
      />

      <div
        className={`chat-scroll ${isSecret ? "secret-mode" : ""} ${isSecret && blurred ? "secret-blurred" : ""}`}
        onContextMenu={isSecret ? (e) => e.preventDefault() : undefined}
        ref={scroller}
        onPointerDownCapture={(e) => {
          if (e.target.closest?.("video, .circle, .archived-cover")) {
            const field = document.activeElement;
            if (field?.matches(".chat-input")) field.blur();
          }
        }}
        onScroll={(e) => {
          if (e.currentTarget.scrollTop < 80) loadOlder();
        }}
      >
        {loadingOlder && <div className="spinner" />}
        {isSecret && <SecretBanner session={session} />}
        {messages.length === 0 && !isSecret && (
          <div className="chat-empty">
            <PresenceAvatar user={face} size={72} />
            <p>
              {isGroup
                ? embedded ? "Начните обсуждение" : "Напишите первое сообщение в группу"
                : isSaved
                  ? "Сохраняйте сюда заметки, ссылки, фото и голосовые. Их видите только вы."
                  : `Напишите ${face.display_name} первое сообщение`}
            </p>
          </div>
        )}
        {messages.map((m, i) => {
          const prev = messages[i - 1];
          const newDay = !prev || !isSameDay(prev.created_at, m.created_at);
          const grouped =
            !newDay &&
            prev.sender_id === m.sender_id &&
            new Date(m.created_at) - new Date(prev.created_at) < GROUP_GAP_MS;
          return (
            <Fragment key={m.id}>
              {newDay && <div className="day-sep"><span>{dayLabel(m.created_at)}</span></div>}
              <MessageBubble
                message={m}
                showSender={isGroup && !grouped && m.sender_id !== me.id}
                mine={m.sender_id === me.id}
                read={isSaved ? null : m.id <= conversation.peer_last_read_message_id}
                grouped={grouped}
                session={session}
                onJump={jumpTo}
                actions={actionsFor(m)}
                onReact={m.secret ? undefined : (kind) => react(m, kind)}
              />
            </Fragment>
          );
        })}
        {historical && (
          <button type="button" className="btn btn-ghost btn-sm chat-history-more"
            disabled={loadingNewer || loadingOlder} onClick={loadNewer}>
            {loadingNewer ? "Загрузка…" : "Показать более новые сообщения"}
          </button>
        )}
      </div>

      {historical && <button type="button" className="btn btn-ghost btn-sm" onClick={load}>К последним сообщениям</button>}
      {conversation.kind === "roost" && !conversation.can_send ? (
        <RoostSupportBar onChanged={setConversation} />
      ) : !conversation.can_send ? (
        <div className="chat-blocked muted">
          Вы не можете писать этому пользователю: он(а) ограничил(а) личные сообщения.
        </div>
      ) : isSecret && session?.status !== "active" ? (
        <div className="chat-blocked muted">
          {!session
            ? "Подключаемся…"
            : session.status === "waiting"
              ? `Ждём, пока ${face.display_name} откроет секретный чат. Сообщения можно будет отправить после этого.`
              : session.status === "other-device"
                ? "Этот секретный чат открыт на другом вашем устройстве. Здесь он недоступен — так он и защищён."
                : `Не удалось подключиться: ${session.message}`}
        </div>
      ) : (
      <ChatComposer
        conversationId={conversationId}
        secret={isSecret ? session : null}
        editing={editing}
        reply={reply}
        replyPreview={reply ? messagePreview(reply) : ""}
        onCancelReply={() => setReply(null)}
        canSendVoice={conversation.can_send_voice}
        canSendCircle={conversation.can_send_circle}
        onCancelEdit={() => setEditing(null)}
        onEdited={(message) => {
          setEditing(null);
          setMessages((prev) => prev.map((x) => (x.id === message.id ? { ...message, reactions: x.reactions, my_reaction: x.my_reaction } : x)));
        }}
        onSent={(message) => {
          setReply(null);
          if (historical) { load(); return; }
          stickToBottom.current = true;
          addMessage(message);
        }}
        onError={toast}
      />
      )}

      {showMedia && <ChatGallery id={conversationId} onClose={() => setShowMedia(false)} onJump={jumpTo} />}
      {showInfo && !isGroup && (
        <DirectSettingsModal
          conversation={conversation}
          onClose={() => setShowInfo(false)}
          onChanged={setConversation}
          onMedia={() => { setShowInfo(false); setShowMedia(true); }}
        />
      )}
      {showInfo && isGroup && (
        <GroupInfoModal
          conversation={conversation}
          onClose={() => setShowInfo(false)}
          onChanged={setConversation}
          onMedia={() => { setShowInfo(false); setShowMedia(true); }}
          onLeft={() => {
            setShowInfo(false);
            onBack();
          }}
        />
      )}
    </div>
  );
}
