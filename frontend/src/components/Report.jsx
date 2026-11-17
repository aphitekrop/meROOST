// «Пожаловаться» из любого места: const report = useReport(); report("post", id);
import { createContext, useCallback, useContext, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import Modal from "./Modal.jsx";
import { useToast } from "./Toast.jsx";

export const REASONS = [
  ["spam", "Спам или реклама"],
  ["abuse", "Оскорбления, травля"],
  ["violence", "Насилие или угрозы"],
  ["adult", "Материалы для взрослых"],
  ["fake", "Мошенничество или фейк"],
  ["other", "Другое"],
];

export const TARGET_NAMES = {
  post: "запись",
  comment: "комментарий",
  message: "сообщение",
  user: "пользователя",
  community: "сообщество",
  forum: "форум",
  sticker_pack: "стикерпак",
};

const ReportContext = createContext(() => {});

function ReportModal({ target, onClose }) {
  const toast = useToast();
  const [reason, setReason] = useState(null);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.report(target.type, target.id, reason, comment.trim());
      toast("Жалоба отправлена. Спасибо — модераторы проверят");
      target.onSent?.();
      onClose();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <Modal title={`Пожаловаться на ${TARGET_NAMES[target.type]}`} onClose={onClose}>
      <p className="small"><Link to="/legal-contact" target="_blank" rel="noopener noreferrer">Незаконный контент, авторские права и обжалование</Link></p>
      <form className="report-form" onSubmit={submit}>
        <div className="report-reasons" role="radiogroup" aria-label="Причина">
          {REASONS.map(([value, label]) => (
            <label key={value} className={`report-reason ${reason === value ? "active" : ""}`}>
              <input type="radio" name="reason" value={value} checked={reason === value} onChange={() => setReason(value)} />
              {label}
            </label>
          ))}
        </div>
        <label className="field">
          <span className="field-label">Подробности (необязательно)</span>
          <textarea className="textarea" rows={3} maxLength={1000} value={comment} onChange={(e) => setComment(e.target.value)} />
        </label>
        {target.type === "message" && (
          <p className="muted small">Модераторы увидят текст этого сообщения — и только его.</p>
        )}
        {error && <div className="alert alert-error">{error}</div>}
        <div className="row-gap">
          <button className="btn btn-primary" disabled={!reason || busy}>
            {busy ? "Отправляем…" : "Отправить жалобу"}
          </button>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Отмена
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function ReportProvider({ children }) {
  const [target, setTarget] = useState(null);
  const open = useCallback((type, id, onSent) => setTarget({ type, id, onSent }), []);
  const close = useCallback(() => setTarget(null), []);
  return (
    <ReportContext.Provider value={open}>
      {children}
      {target && <ReportModal target={target} onClose={close} />}
    </ReportContext.Provider>
  );
}

export function useReport() {
  return useContext(ReportContext);
}
