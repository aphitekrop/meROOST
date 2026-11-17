// «Дело» аккаунта для модератора: состояние, журнал действий, жалобы на пользователя и инструменты.
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import Modal from "./Modal.jsx";
import { REASONS } from "./Report.jsx";
import { useToast } from "./Toast.jsx";
import { timeAgo } from "../utils.js";

const REASON_TEXT = Object.fromEntries(REASONS);

export const EVENT_TEXT = {
  spam_warning: "Антиспам: предупреждение",
  spam_timeout: "Антиспам: таймаут",
  spam_ban: "Антиспам: блокировка",
  ban: "Блокировка",
  unban: "Блокировка снята",
  warn: "Предупреждение модератора",
  mute: "Таймаут",
  unmute: "Таймаут снят",
  note: "Заметка",
  strikes_reset: "Лесенка антиспама сброшена",
};
const BAD = new Set(["spam_timeout", "spam_ban", "ban", "warn", "mute"]);

const MUTES = [[10, "10 мин"], [60, "1 час"], [1440, "1 сутки"], [10080, "7 суток"]];
const STATUS_TEXT = { open: "открыта", resolved: "решена", dismissed: "отклонена" };

function when(date) {
  return new Date(date).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" });
}

export function EventRow({ e, withUser = false }) {
  return (
    <li className={`case-event${BAD.has(e.kind) ? " bad" : ""}${e.kind === "note" ? " note" : ""}`}>
      <div className="case-event-head">
        <b>{EVENT_TEXT[e.kind] || e.kind}</b>
        {withUser && e.username && <span> · @{e.username}</span>}
        <span className="muted small">
          {" "}· {when(e.created_at)} · {e.actor ? `@${e.actor.username}` : "система"}
        </span>
      </div>
      {e.text && <div className="case-event-text">{e.text}</div>}
    </li>
  );
}

export default function UserCase({ username, onClose, onChanged }) {
  const toast = useToast();
  const [data, setData] = useState(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api.userCase(username).then(setData).catch((e) => toast(e.message));
  }, [username, toast]);
  useEffect(load, [load]);

  async function run(promise, done) {
    setBusy(true);
    try {
      await promise;
      toast(done);
      setText("");
      load();
      onChanged?.();
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  const u = data?.user;
  return (
    <Modal title={`Дело: @${username}`} onClose={onClose}>
      {!data && <div className="spinner" />}
      {data && (
        <div className="case">
          <Link to={`/u/${username}`} className="small" onClick={onClose}>
            Открыть аккаунт → (видно то, что пользователь сделал открытым)
          </Link>
          <div className="case-state">
            <span>Регистрация: {when(data.created_at)}</span>
            <span>Лесенка антиспама: {data.spam_strikes}</span>
            <span>Жалоб на него: {data.reports_against_total}</span>
            <span>
              Подал жалоб: {data.reports_by_total}
              {data.reports_by_dismissed > 0 && ` (отклонено ${data.reports_by_dismissed})`}
            </span>
            {u.banned_until && (
              <span className="danger-text">
                {u.ban_auto ? "Ограничен антиспамом (метки «ЗАБАНЕН» нет)" : "Забанен модерацией (метка «ЗАБАНЕН» видна всем)"}:{" "}
                {u.ban_reason || "без причины"}
              </span>
            )}
            {data.muted_until && <span className="danger-text">Таймаут до {when(data.muted_until)}</span>}
          </div>

          {u.banned_until && u.ban_auto && (
            <div className="banned-banner">
              <div>Автоматическое ограничение ждёт решения: подтвердите бан (появится метка «ЗАБАНЕН») или снимите.</div>
              <div className="row-gap">
                <button className="btn btn-sm danger-bg" disabled={busy} onClick={() => run(api.banUser(username, null, "нарушение правил (антиспам)"), "Бан подтверждён")}>
                  Подтвердить бан
                </button>
                <button className="btn btn-sm" disabled={busy} onClick={() => run(api.unbanUser(username), "Ограничение снято")}>
                  Снять ограничение
                </button>
              </div>
            </div>
          )}
          {u.banned_until && !u.ban_auto && (
            <div className="row-gap case-actions">
              <button className="btn btn-soft btn-sm" disabled={busy} onClick={() => run(api.unbanUser(username), "Бан снят")}>
                Снять бан
              </button>
            </div>
          )}

          <label className="field">
            <span className="field-label">Текст (заметка — только для модераторов; предупреждение получит пользователь)</span>
            <textarea className="input" rows={2} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} />
          </label>
          <div className="row-gap case-actions">
            <button className="btn btn-soft btn-sm" disabled={busy || !text.trim()} onClick={() => run(api.userNote(username, text.trim()), "Заметка добавлена")}>
              Заметка
            </button>
            <button className="btn btn-soft btn-sm" disabled={busy || !text.trim()} onClick={() => run(api.userWarn(username, text.trim()), "Предупреждение отправлено")}>
              Предупредить
            </button>
            {MUTES.map(([min, label]) => (
              <button key={min} className="btn btn-soft btn-sm" disabled={busy} onClick={() => run(api.userMute(username, min, text.trim()), `Таймаут: ${label}`)}>
                Таймаут {label}
              </button>
            ))}
            {data.muted_until && (
              <button className="btn btn-soft btn-sm" disabled={busy} onClick={() => run(api.userUnmute(username), "Таймаут снят")}>
                Снять таймаут
              </button>
            )}
            {data.spam_strikes > 0 && (
              <button className="btn btn-soft btn-sm" disabled={busy} onClick={() => run(api.userResetStrikes(username), "Лесенка сброшена")}>
                Сбросить антиспам
              </button>
            )}
          </div>

          <h4>Журнал</h4>
          {data.events.length === 0 ? <p className="muted small">Записей нет.</p> : <ul className="case-list">{data.events.map((e) => <EventRow key={e.id} e={e} />)}</ul>}

          <h4>Жалобы на пользователя</h4>
          {data.reports_against.length === 0 ? (
            <p className="muted small">Жалоб не было.</p>
          ) : (
            <ul className="case-list">
              {data.reports_against.map((r) => (
                <li key={r.id} className="case-event">
                  <div className="case-event-head">
                    <b>{REASON_TEXT[r.reason] || r.reason}</b>
                    <span className="muted small">
                      {" "}· {r.target_type} #{r.target_id} · {STATUS_TEXT[r.status]} · {timeAgo(r.created_at)}
                      {r.reporter && ` · от @${r.reporter.username}`}
                    </span>
                  </div>
                  {r.comment && <div className="case-event-text">«{r.comment}»</div>}
                  {r.snapshot && <div className="case-event-text muted">{r.snapshot.slice(0, 300)}</div>}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Modal>
  );
}
