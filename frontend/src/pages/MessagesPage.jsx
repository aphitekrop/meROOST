import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import ChatView from "../components/messenger/ChatView.jsx";
import ConversationList from "../components/messenger/ConversationList.jsx";
import { NewGroupModal } from "../components/messenger/GroupModals.jsx";
import { PlusIcon } from "../components/Icons.jsx";
import { useRealtimeEvent } from "../hooks/useRealtimeEvent.js";

const TYPING_SHOW_MS = 4000; // сколько показывать «печатает…» после последнего сигнала

// Мессенджер: слева список диалогов, справа переписка.
// На телефоне — по одному экрану: список или переписка.
export default function MessagesPage() {
  const { id } = useParams();
  const activeId = id ? Number(id) : null;
  const navigate = useNavigate();
  const { me } = useAuth();

  const [conversations, setConversations] = useState(null);
  const [error, setError] = useState(null);
  const [typing, setTyping] = useState({}); // id диалога → {at, userId}
  const [creatingGroup, setCreatingGroup] = useState(false);
  const conversationsRef = useRef(conversations);
  conversationsRef.current = conversations;

  const load = useCallback(() => {
    api
      .conversations()
      .then((list) => {
        setConversations(list);
        setError(null);
      })
      .catch((e) => setError(e.message));
  }, []);

  useEffect(load, [load]);
  useRealtimeEvent("message_deleted", ({ forum }) => { if (!forum) load(); });
  useRealtimeEvent("connected", load);

  useRealtimeEvent("message", ({ message, forum }) => {
    if (forum) return;
    const list = conversationsRef.current;
    if (!list) return;
    const current = list.find((c) => c.id === message.conversation_id);
    if (!current) {
      load(); // новый диалог — проще перезагрузить список
      return;
    }
    const mine = message.sender_id === me.id;
    const open = message.conversation_id === activeId && document.visibilityState === "visible";
    const updated = {
      ...current,
      last_message: message,
      unread_count: mine || open ? current.unread_count : current.unread_count + 1,
    };
    // Диалог с новым сообщением поднимается наверх
    setConversations((prev) => [updated, ...prev.filter((c) => c.id !== updated.id)]);
    setTyping((t) => {
      if (!t[message.conversation_id]) return t;
      const next = { ...t };
      delete next[message.conversation_id];
      return next;
    });
  });

  useRealtimeEvent("read", (e) => {
    setConversations((prev) =>
      prev?.map((c) => {
        if (c.id !== e.conversation_id) return c;
        if (e.user_id === me.id) {
          const all = !c.last_message || e.last_read_message_id >= c.last_message.id;
          return all ? { ...c, unread_count: 0 } : c;
        }
        return {
          ...c,
          peer_last_read_message_id: Math.max(c.peer_last_read_message_id, e.last_read_message_id),
        };
      })
    );
  });

  // Изменилось название, аватар или состав группы — перезагружаем список
  useRealtimeEvent("conversation", load);

  useRealtimeEvent("presence", (e) => {
    setConversations((prev) =>
      prev?.map((c) =>
        c.peer && c.peer.id === e.user_id
          ? { ...c, peer: { ...c.peer, online: e.online, last_seen_at: e.last_seen_at ?? c.peer.last_seen_at } }
          : c
      )
    );
  });

  useRealtimeEvent("typing", (e) => {
    if (e.user_id === me.id) return;
    const at = Date.now();
    setTyping((t) => ({ ...t, [e.conversation_id]: { at, userId: e.user_id } }));
    setTimeout(() => {
      setTyping((t) => {
        if (t[e.conversation_id]?.at !== at) return t; // пришёл более свежий сигнал
        const next = { ...t };
        delete next[e.conversation_id];
        return next;
      });
    }, TYPING_SHOW_MS);
  });

  // Открыли диалог — его непрочитанные сразу гасим в списке
  useEffect(() => {
    if (!activeId) return;
    setConversations((prev) =>
      prev?.map((c) => (c.id === activeId && c.unread_count ? { ...c, unread_count: 0 } : c))
    );
  }, [activeId]);

  return (
    <div className={`card messenger ${activeId ? "has-active" : ""}`}>
      <aside className="conv-pane">
        <div className="conv-pane-head">
          <h2>Сообщения</h2>
          <button
            className="btn btn-soft btn-sm icon-btn"
            onClick={() => setCreatingGroup(true)}
            title="Новая группа"
            aria-label="Новая группа"
          >
            <PlusIcon size={18} />
          </button>
        </div>
        {error && <div className="alert alert-error">{error}</div>}
        {conversations === null && !error ? (
          <div className="spinner" />
        ) : (
          conversations && (
            <ConversationList
              conversations={conversations}
              activeId={activeId}
              typing={typing}
              myId={me.id}
            />
          )
        )}
      </aside>

      <section className="chat-pane">
        {activeId ? (
          <ChatView
            key={activeId}
            conversationId={activeId}
            typingUserId={typing[activeId]?.userId ?? null}
            onBack={() => navigate("/messages")}
          />
        ) : (
          <div className="chat-placeholder">
            <p className="muted">Выберите диалог слева</p>
          </div>
        )}
      </section>
      {creatingGroup && <NewGroupModal onClose={() => setCreatingGroup(false)} />}
    </div>
  );
}
