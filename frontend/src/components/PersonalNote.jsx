import { useState } from "react";
import { api } from "../api.js";
import Modal from "./Modal.jsx";
import { useToast } from "./Toast.jsx";

// Заметка под описанием профиля. Видит только тот, кто её написал.
export function PersonalNoteBlock({ note, onEdit }) {
  return (
    <div className="personal-note">
      <div className="personal-note-title">Ваша заметка · видна только вам</div>
      <p>{note}</p>
      <button type="button" className="link-btn" onClick={onEdit}>
        Изменить
      </button>
    </div>
  );
}

// Окно: личное название + заметка. Пустые поля и «Убрать» стирают пометку.
export function PersonalNoteModal({ profile, initial, onClose, onSaved }) {
  const toast = useToast();
  const [alias, setAlias] = useState(initial?.alias || "");
  const [note, setNote] = useState(initial?.note || "");
  const [busy, setBusy] = useState(false);
  const exists = !!(initial?.alias || initial?.note);

  async function save(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const saved = await api.saveUserNote(profile.username, { alias: alias.trim(), note: note.trim() });
      onSaved(saved);
      toast(saved.alias || saved.note ? "Сохранено" : "Заметка убрана");
    } catch (err) {
      toast(err.message);
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await api.deleteUserNote(profile.username);
      onSaved({ user_id: profile.id, alias: "", note: "" });
      toast("Заметка убрана");
    } catch (err) {
      toast(err.message);
      setBusy(false);
    }
  }

  return (
    <Modal title={`Заметка о ${profile.display_name}`} onClose={onClose}>
      <form className="report-form" onSubmit={save}>
        <p className="muted small">
          Видите только вы. {profile.display_name} об этом не узнает, у него в профиле ничего не появится.
        </p>
        <label className="field">
          <span className="field-label">Личное название</span>
          <input
            className="input"
            maxLength={64}
            placeholder={profile.display_name}
            value={alias}
            onChange={(e) => setAlias(e.target.value)}
          />
        </label>
        <label className="field">
          <span className="field-label">Заметка</span>
          <textarea className="textarea" rows={4} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
        </label>
        <div className="row-gap">
          <button className="btn btn-primary" disabled={busy}>
            Сохранить
          </button>
          {exists && (
            <button type="button" className="btn btn-soft danger-text" disabled={busy} onClick={remove}>
              Убрать
            </button>
          )}
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Отмена
          </button>
        </div>
      </form>
    </Modal>
  );
}
