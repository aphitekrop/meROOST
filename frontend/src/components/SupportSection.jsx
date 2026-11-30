import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import Avatar from "./Avatar.jsx";
import { useToast } from "./Toast.jsx";
import {currentSubscription,enablePush,pushSupported} from "../pwa.js";
import {useRealtimeEvent} from "../hooks/useRealtimeEvent.js";
import { timeAgo } from "../utils.js";

// Вкладка «Поддержка» в модерации: открытые обращения, ответы от имени Roost и рассылка.
// Модератор видит только сообщения открытого обращения, а не всю переписку человека с Roost.

function Thread({ ticket, onChanged }) {
  const toast = useToast();
  const id = ticket.conversation_id;
  const [messages, setMessages] = useState(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.supportMessages(id).then(setMessages).catch(() => {});
  }, [id]);

  useEffect(() => {
    setMessages(null);
    load();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, [load]);

  async function reply(e) {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    try {
      await api.supportReply(id, text.trim());
      setText("");
      load();
      onChanged();
    } catch (err) {
      toast(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function closeTicket() {
    setBusy(true);
    try {
      await api.supportCloseTicket(id);
      toast("Обращение закрыто");
      onChanged();
    } catch (err) {
      toast(err.message);
      setBusy(false);
    }
  }

  return (
    <section className="card card-pad">
      <h3>
        {ticket.user ? `${ticket.user.display_name} (@${ticket.user.username})` : "Обращение"}
      </h3>
      {messages === null && <div className="spinner" />}
      <div className="support-thread">
        {messages?.map((m) => {
          const fromUser = ticket.user && m.sender_id === ticket.user.id;
          return (
            <div key={m.id} className={`support-msg ${fromUser ? "" : "from-roost"}`}>
              <span className="meta">
                {fromUser ? ticket.user.display_name : "Roost"} · {timeAgo(m.created_at)}
              </span>
              <span>{m.text}</span>
            </div>
          );
        })}
      </div>
      <form className="support-form" onSubmit={reply}>
        <textarea
          className="input"
          rows={3}
          maxLength={4000}
          placeholder="Ответ от имени Roost"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="row-gap">
          <button className="btn btn-primary" disabled={busy || !text.trim()}>
            Ответить
          </button>
          <button type="button" className="btn btn-soft" disabled={busy} onClick={closeTicket}>
            Закрыть обращение
          </button>
        </div>
      </form>
    </section>
  );
}

function BroadcastPanel() {
  const toast = useToast();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  async function send(e) {
    e.preventDefault();
    if (!text.trim()) return;
    if (!window.confirm("Отправить это сообщение ВСЕМ пользователям от имени Roost? Отменить будет нельзя.")) return;
    setBusy(true);
    try {
      const r = await api.roostBroadcast(text.trim());
      setText("");
      toast(`Отправлено: ${r.sent}`);
    } catch (err) {
      toast(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card card-pad">
      <h3>Рассылка от Roost</h3>
      <p className="muted small">Сообщение придёт в чат с Roost у всех пользователей (и push, если сайт закрыт).</p>
      <form className="support-form" onSubmit={send}>
        <textarea
          className="input"
          rows={3}
          maxLength={4000}
          placeholder="Например: Добавили новые цвета оформления. Загляните в Настройки → Внешний вид."
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button className="btn btn-primary" disabled={busy || !text.trim()}>
          Отправить всем
        </button>
      </form>
    </section>
  );
}

function SupportAlerts(){
  const toast=useToast(),[enabled,setEnabled]=useState(false),[busy,setBusy]=useState(false);
  useEffect(()=>{currentSubscription().then(s=>setEnabled(Boolean(s))).catch(()=>{});},[]);
  return <section className="card card-pad"><h3>Уведомления поддержки</h3><p className="muted small">Новые обращения и сообщения отображаются в колокольчике и счётчике модерации. Включите push на этом устройстве, чтобы узнавать о них вне сайта.</p><button type="button" className="btn btn-soft" disabled={busy||!pushSupported()} onClick={async()=>{setBusy(true);try{await enablePush();setEnabled(true);toast("Уведомления включены на этом устройстве");}catch(e){toast(e.message);}finally{setBusy(false);}}}>{busy?"Подождите…":enabled?"Проверить подключение уведомлений":"Включить уведомления поддержки"}</button>{!pushSupported()&&<p className="muted small">Push недоступен в этом браузере. Уведомления внутри сайта работают.</p>}</section>;
}

export default function SupportSection() {
  const { me } = useAuth();
  const [queue, setQueue] = useState(null);
  const [openId, setOpenId] = useState(null);

  const refresh = useCallback(() => {
    api.supportQueue().then(setQueue).catch(() => {});
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 15000);
    return () => clearInterval(t);
  }, [refresh]);

  useRealtimeEvent("moderation",refresh);
  const current = queue?.find((t) => t.conversation_id === openId) ?? null;
  useEffect(() => {
    // Обращение закрыли (человек или другой модератор): убираем переписку с экрана
    if (queue && openId !== null && !current) setOpenId(null);
  }, [queue, openId, current]);

  return (
    <>
      <SupportAlerts/>
      <section className="card card-pad">
        <h3>Открытые обращения{queue ? ` · ${queue.length}` : ""}</h3>
        {queue === null && <div className="spinner" />}
        {queue?.length === 0 && <p className="muted">Открытых обращений нет.</p>}
        {queue?.length > 0 && (
          <ul className="member-list">
            {queue.map((t) => (
              <li key={t.conversation_id} className="member">
                <button type="button" className="member-user" onClick={() => setOpenId(t.conversation_id)}>
                  {t.user && <Avatar user={t.user} size={40} />}
                  <div>
                    <div className="name">{t.user ? t.user.display_name : "Обращение"}</div>
                    <div className="handle">{t.snippet || "Пока без сообщений"}</div>
                  </div>
                </button>
                <span className="muted small">{timeAgo(t.last_user_at || t.opened_at)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      {current && <Thread key={current.conversation_id} ticket={current} onChanged={refresh} />}
      {me.role === "admin" && <BroadcastPanel />}
    </>
  );
}
