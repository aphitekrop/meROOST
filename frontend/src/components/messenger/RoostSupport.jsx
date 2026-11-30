import { useCallback, useEffect, useState } from "react";
import { api } from "../../api.js";
import Modal from "../Modal.jsx";
import { useToast } from "../Toast.jsx";

const SUPPORT_CONFIRM =
  "Позвать поддержку?\n\nМодераторы увидят только сообщения, которые вы напишете в этом чате с этого момента. Остальную переписку с Roost они не видят.";

// Запасной вариант: поле ввода закрыто, пока не открыто обращение (сейчас писать можно всегда)
export function RoostSupportBar({ onChanged }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  async function call() {
    if (!window.confirm(SUPPORT_CONFIRM)) return;
    setBusy(true);
    try {
      onChanged(await api.supportOpen());
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="chat-blocked support-bar">
      <p className="muted">Здесь Roost рассказывает о новостях сети.</p>
      <button type="button" className="btn btn-primary" disabled={busy} onClick={call}>
        Позвать поддержку
      </button>
    </div>
  );
}

// Над перепиской, пока обращение открыто: честно показываем, кто читает
export function RoostOpenBar({ onChanged }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  async function finish() {
    setBusy(true);
    try {
      onChanged(await api.supportClose());
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="support-open-bar">
      <p>Вы на связи с поддержкой: модераторы видят сообщения этого обращения.</p>
      <button type="button" className="btn btn-soft btn-sm" disabled={busy} onClick={finish}>
        Завершить
      </button>
    </div>
  );
}

const PRESETS = [
  ["10 минут", 10],
  ["30 минут", 30],
  ["1 час", 60],
  ["3 часа", 180],
  ["Завтра в 9:00", "tomorrow"],
];

function pad(n) {
  return String(n).padStart(2, "0");
}
// Значение для <input type="datetime-local"> в местном времени
function toInput(d) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
function inMinutes(minutes) {
  return toInput(new Date(Date.now() + minutes * 60000));
}
function tomorrowNine() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  d.setHours(9, 0, 0, 0);
  return toInput(d);
}

// Часовой пояс нужен только для команд в чате вроде «напомни завтра в 9:00». Он нигде не
// сохраняется, пока человек сам не разрешит, и его можно удалить. Окно «Напоминания» его не требует.
function TimezoneOptIn() {
  const toast = useToast();
  const [saved, setSaved] = useState(null); // null — загрузка; число или "none"

  useEffect(() => {
    api.roostTimezoneGet().then((r) => setSaved(r.utc_offset_minutes ?? "none")).catch(() => setSaved("none"));
  }, []);
  if (saved === null) return null;

  async function allow() {
    try {
      const offset = -new Date().getTimezoneOffset();
      await api.roostTimezone(offset);
      setSaved(offset);
      toast("Часовой пояс сохранён");
    } catch (e) {
      toast(e.message);
    }
  }
  async function forget() {
    try {
      await api.roostTimezoneDelete();
      setSaved("none");
      toast("Часовой пояс удалён");
    } catch (e) {
      toast(e.message);
    }
  }

  return (
    <div className="timezone-optin muted small">
      {saved === "none" ? (
        <>
          Для команд в чате вроде «напомни завтра в 9:00» нужен ваш часовой пояс. По умолчанию он не сохраняется — время
          считается по UTC.{" "}
          <button type="button" className="link-btn" onClick={allow}>Запомнить мой часовой пояс</button>
        </>
      ) : (
        <>
          Сохранён часовой пояс UTC{saved >= 0 ? "+" : "−"}
          {Math.abs(saved / 60)}.{" "}
          <button type="button" className="link-btn" onClick={forget}>Удалить</button>
        </>
      )}
    </div>
  );
}

function RemindersModal({ onClose }) {
  const toast = useToast();
  const [text, setText] = useState("");
  const [when, setWhen] = useState(() => inMinutes(30));
  const [items, setItems] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.roostReminders().then(setItems).catch(() => setItems([]));
  }, []);
  useEffect(load, [load]);

  async function add(e) {
    e.preventDefault();
    const date = new Date(when);
    if (!text.trim() || Number.isNaN(date.getTime())) return;
    if (date.getTime() <= Date.now()) {
      toast("Выберите время в будущем");
      return;
    }
    setBusy(true);
    try {
      await api.roostAddReminder({ text: text.trim(), remind_at: date.toISOString() });
      setText("");
      toast("Напоминание создано");
      load();
    } catch (err) {
      toast(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function cancel(id) {
    try {
      await api.roostCancelReminder(id);
      load();
    } catch (err) {
      toast(err.message);
    }
  }

  return (
    <Modal title="Напоминания" onClose={onClose}>
      <form className="report-form" onSubmit={add}>
        <label className="field">
          <span className="field-label">О чём напомнить</span>
          <input
            className="input"
            maxLength={500}
            value={text}
            placeholder="Например: позвонить маме"
            onChange={(e) => setText(e.target.value)}
          />
        </label>
        <div className="reminder-presets">
          {PRESETS.map(([label, value]) => (
            <button
              key={label}
              type="button"
              className="chip"
              onClick={() => setWhen(value === "tomorrow" ? tomorrowNine() : inMinutes(value))}
            >
              {label}
            </button>
          ))}
        </div>
        <label className="field">
          <span className="field-label">Когда</span>
          <input className="input" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
        </label>
        <button className="btn btn-primary" disabled={busy || !text.trim()}>
          Напомнить
        </button>
      </form>

      <TimezoneOptIn />

      <h4 className="reminder-title">Ваши напоминания</h4>
      {items === null && <div className="spinner" />}
      {items?.length === 0 && <p className="muted small">Пока ничего не поставлено.</p>}
      {items?.length > 0 && (
        <ul className="reminder-list">
          {items.map((r) => (
            <li key={r.id}>
              <div>
                <div>{r.text}</div>
                <div className="muted small">
                  {new Date(r.remind_at).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" })}
                </div>
              </div>
              <button type="button" className="btn btn-soft btn-sm" onClick={() => cancel(r.id)}>
                Отменить
              </button>
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}

// Над полем ввода в чате с Roost, пока обращение не открыто
export function RoostToolbar({ onChanged, paused = false }) {
  const toast = useToast();
  const [showReminders, setShowReminders] = useState(false);
  const [busy, setBusy] = useState(false);

  async function callSupport() {
    if (!window.confirm(SUPPORT_CONFIRM)) return;
    setBusy(true);
    try {
      onChanged(await api.supportOpen());
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="roost-toolbar">
      <button type="button" className="btn btn-soft btn-sm" onClick={() => setShowReminders(true)}>
        ⏰ Напоминания
      </button>
      <button type="button" className="btn btn-soft btn-sm" disabled={busy||paused} onClick={callSupport}>
        Позвать поддержку
      </button>
      <AiToggle paused={paused} />
      {paused && <span className="small muted">Открыто обращение: помощник и напоминания приостановлены. Нажмите «Завершить», чтобы вернуться к ним.</span>}
      {showReminders && <RemindersModal onClose={() => setShowReminders(false)} />}
    </div>
  );
}

// Управление ИИ остаётся видимым и объясняет недоступность сервиса.
function AiToggle({ paused = false }) {
  const toast = useToast();
  const [st, setSt] = useState(null);
  const [loadError,setLoadError]=useState(false);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.roostAi().then(setSt).catch(() => setLoadError(true));
  }, []);

  if (!st) return <span className="small muted">{loadError ? "Не удалось проверить ИИ. Обновите чат." : "Проверяем ИИ…"}</span>;
  if (!st.available || paused) return <span className="small muted" role="status"><button type="button" className="btn btn-soft btn-sm" disabled>🤖 ИИ: недоступен</button> {paused ? "Пауза на время обращения" : st.unavailable_reason || "Не подключён на сервере"}</span>;

  async function apply(enabled, consent = false) {
    setBusy(true);
    try {
      setSt(await api.roostSetAi({ enabled, consent }));
      setAsking(false);
      toast(enabled ? "ИИ-ответы включены" : "ИИ-ответы выключены");
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  function click() {
    if (st.enabled) apply(false);
    else if (st.consented) apply(true);
    else setAsking(true);
  }

  return (
    <>
      <button
        type="button"
        className="btn btn-soft btn-sm"
        disabled={busy}
        title={`Сегодня использовано ${st.used_today} из ${st.limit || "∞"}`}
        onClick={click}
      >
        🤖 ИИ: {st.enabled ? "вкл" : "выкл"}
      </button>
      {asking && (
        <Modal title="Включить ИИ-ответы?" onClose={() => setAsking(false)}>
          <p>
            Если включить, ваши вопросы в этом чате будут отправляться стороннему сервису OpenRouter и
            бесплатным ИИ-моделям его партнёров.
          </p>
          <ul>
            <li>Провайдеры бесплатных моделей могут сохранять тексты и обучать на них свои модели.</li>
            <li>Не пишите пароли, адреса, телефоны и чужие личные данные.</li>
            <li>Ваши ленты, чужие переписки и данные сети ИИ не видит. Для связного разговора последние реплики вашего диалога с ИИ хранятся на сервере сети (в зашифрованном виде) и отправляются вместе с новым вопросом. Команда «/забудь» стирает их.</li>
            <li>ИИ может ставить напоминания по вашей просьбе.</li>
            <li>Пока открыто обращение в поддержку, ИИ молчит и ничего не отправляет.</li>
            <li>Ответы ИИ бывают неверными и не заменяют специалиста.</li>
            <li>Лимит: {st.limit ? `${st.limit} вопросов в день` : "без дневного лимита"}. Выключить ИИ можно в любой момент.</li>
          </ul>
          <button type="button" className="btn btn-primary" disabled={busy} onClick={() => apply(true, true)}>
            Согласен, включить
          </button>{" "}
          <button type="button" className="btn btn-soft" onClick={() => setAsking(false)}>
            Отмена
          </button>
        </Modal>
      )}
    </>
  );
}
