import { useEffect, useState } from "react";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";

const KINDS = { access: "Доступ и копия данных", rectification: "Исправление", erasure: "Удаление", restriction: "Ограничение обработки", portability: "Переносимость", objection: "Возражение", withdrawal: "Отзыв согласия", other: "Другой вопрос о данных" };
const STATES = { new: "Зарегистрирован", in_review: "Рассматривается", waiting_user: "Нужно уточнение", completed: "Завершён", rejected: "Отказ с объяснением" };
const date = (v) => v ? new Date(v).toLocaleString() : "—";

function RequestCard({ item, admin, refresh }) {
  const [status, setStatus] = useState("in_review");
  const [response, setResponse] = useState("");
  const [extend, setExtend] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const closed = ["completed", "rejected"].includes(item.status);
  async function update(e) {
    e.preventDefault(); setBusy(true); setError("");
    try {
      await api.privacyRequestUpdate(item.id, { status, response, expected_updated_at: item.updated_at,
        extend_months: extend ? Number(extend) : null, extension_reason: reason });
      await refresh();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return <article className="card card-pad" style={{ marginTop: 12 }}>
    <h3>{KINDS[item.kind]} — {STATES[item.status]}</h3>
    <p className="small">Номер: <code style={{ overflowWrap: "anywhere" }}>{item.id}</code></p>
    <p className="small">Получен: {date(item.created_at)} · Срок ответа: {date(item.due_at)}</p>
    {item.overdue && <p className="alert alert-error">Срок ответа истёк. Можно написать на Aphitekrop@gmail.com, указав номер обращения.</p>}
    <p style={{ whiteSpace: "pre-wrap" }}>{item.details}</p>
    {item.contact && <p className="small">Контакт для ответа: {item.contact}</p>}
    {item.history.map((event, i) => <div key={i} style={{ marginTop: 8 }}>
      <strong>{STATES[event.status]} · {date(event.created_at)}</strong>
      <p style={{ whiteSpace: "pre-wrap" }}>{event.message}</p>
    </div>)}
    {!admin && item.status === "waiting_user" && <form className="auth-form" onSubmit={async (e) => {
      e.preventDefault(); setBusy(true); setError("");
      try { await api.privacyRequestReply(item.id, { message: response, expected_updated_at: item.updated_at }); await refresh(); }
      catch (e) { setError(e.message); } finally { setBusy(false); }
    }}>
      <label className="field"><span>Ваше уточнение</span><textarea className="textarea" required maxLength={4000} value={response} onChange={(e) => setResponse(e.target.value)} /></label>
      {error && <p className="alert alert-error">{error}</p>}
      <button className="btn btn-primary" disabled={busy}>Отправить уточнение</button>
    </form>}
    {admin && !closed && <form className="auth-form" onSubmit={update}>
      <p className="small muted">Изменение статуса не выполняет удаление или исправление автоматически. Сначала выполните действия и опишите результат. При отказе укажите основание и доступные способы обжалования.</p>
      <label className="field"><span>Статус</span><select className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
        {Object.entries(STATES).filter(([k]) => k !== "new").map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select></label>
      <label className="field"><span>Ответ пользователю</span><textarea className="textarea" required maxLength={4000} value={response} onChange={(e) => setResponse(e.target.value)} /></label>
      {!item.extended_at && <>
        <label className="field"><span>Продление при необходимости</span><select className="input" value={extend} onChange={(e) => setExtend(e.target.value)}>
          <option value="">Без продления</option><option value="1">Ещё один месяц</option><option value="2">Ещё два месяца</option>
        </select></label>
        {extend && <label className="field"><span>Причина продления (увидит пользователь)</span><textarea className="textarea" required maxLength={2000} value={reason} onChange={(e) => setReason(e.target.value)} /></label>}
      </>}
      {error && <p className="alert alert-error">{error}</p>}
      <button className="btn btn-primary" disabled={busy}>{busy ? "Сохраняем…" : "Сохранить ответ"}</button>
    </form>}
  </article>;
}

export default function PrivacyRequests() {
  const { me } = useAuth();
  const admin = me?.role === "admin";
  const [mine, setMine] = useState([]), [queue, setQueue] = useState([]), [cleanup, setCleanup] = useState(null);
  const [kind, setKind] = useState("access"), [details, setDetails] = useState(""), [contact, setContact] = useState("");
  const [error, setError] = useState(""), [notice, setNotice] = useState(""), [busy, setBusy] = useState(false);
  async function load() {
    const [own, staff, files] = await Promise.all([api.privacyRequests(), admin ? api.privacyRequestQueue() : [], admin ? api.privacyCleanup() : null]);
    setMine(own); setQueue(staff); setCleanup(files);
  }
  useEffect(() => { load().catch((e) => setError(e.message)); }, [admin]);
  async function submit(e) {
    e.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      const result = await api.privacyRequestCreate({ kind, details, contact: contact.trim() || null });
      setNotice(`Запрос зарегистрирован: ${result.id}. Сохраните этот номер.`); setDetails(""); await load();
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  return <section className="card card-pad settings-section">
    <h2>Запросы о персональных данных</h2>
    <p>Здесь можно обратиться к оператору и увидеть ответ. Пароли, коды восстановления и документы личности не нужны. Регистрация обращения не означает автоматического выполнения запрошенных действий.</p>
    <p className="small">Срок по умолчанию — один календарный месяц. При необходимом продлении оператор указывает причину в первый месяц. Email-канал остаётся доступен без аккаунта: <a href="mailto:Aphitekrop@gmail.com">Aphitekrop@gmail.com</a>.</p>
    <p className="small muted">Если собираетесь удалить аккаунт, сохраните номер и при желании укажите контакт для ответа: после удаления доступ к этому кабинету прекратится. При несогласии с ответом можно обратиться к оператору, компетентному надзорному органу или в суд.</p>
    <form className="auth-form" onSubmit={submit}>
      <label className="field"><span>Тип запроса</span><select className="input" value={kind} onChange={(e) => setKind(e.target.value)}>
        {Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select></label>
      <label className="field"><span>Что требуется</span><textarea className="textarea" required maxLength={4000} rows={4} value={details} onChange={(e) => setDetails(e.target.value)} /></label>
      <label className="field"><span>Email для ответа (необязательно)</span><input className="input" type="email" maxLength={254} value={contact} onChange={(e) => setContact(e.target.value)} /></label>
      <button className="btn btn-primary" disabled={busy}>{busy ? "Отправляем…" : "Подать запрос"}</button>
    </form>
    {notice && <p role="status">{notice}</p>}{error && <p className="alert alert-error">{error}</p>}
    <button className="btn btn-soft" onClick={() => load().catch((e) => setError(e.message))}>Обновить список</button>
    <h3>Мои обращения (последние 50)</h3>
    {!mine.length && <p className="muted">Обращений пока нет.</p>}
    {mine.map((item) => <RequestCard key={item.id + item.updated_at} item={item} refresh={load} />)}
    {admin && <>
      <h2>Кабинет администратора: обращения</h2>
      <p className="small">Сначала незавершённые, по сроку ответа; показано до 100 обращений. Обычные модераторы к этому разделу доступа не имеют.</p>
      {queue.map((item) => <RequestCard key={item.id + item.updated_at} item={item} admin refresh={load} />)}
      <h3>Удаление файлов</h3>
      <p>В очереди: {cleanup?.pending_files ?? "—"}. С ошибкой предыдущей попытки: {cleanup?.failed_files ?? "—"}.</p>
      <button className="btn btn-soft" onClick={async () => { try { await api.privacyCleanupRetry(); await load(); } catch (e) { setError(e.message); } }}>Повторить очистку очереди</button>
      <p className="small">Последние 30 квитанций. Ноль файлов в очереди не подтверждает удаление резервных копий.</p>
      {cleanup?.receipts.map((r) => <p className="small" key={r.id}><code>{r.id}</code> · {date(r.created_at)} · осталось файлов: {r.pending_files}</p>)}
    </>}
  </section>;
}
