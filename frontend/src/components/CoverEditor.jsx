import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { mediaUrl } from "../config.js";
import { CameraIcon } from "./Icons.jsx";
import { EDIT_COVER, openPhotoEditor } from "./PhotoEditor.jsx";
import { useToast } from "./Toast.jsx";

// Картинка шапки. Если не загрузилась, владельцу показываем причину (ответ сервера и адрес).
export function CoverImage({ src, debug }) {
  const [problem, setProblem] = useState(null);
  useEffect(() => setProblem(null), [src]);
  const url = mediaUrl(src); // так же, как у аватарок: к пути добавляется адрес сервера

  async function failed() {
    if (!debug) return;
    try {
      const r = await fetch(url, { cache: "no-store" });
      setProblem(`сервер ответил ${r.status} (${r.headers.get("content-type") || "без типа"})`);
    } catch (e) {
      setProblem(`файл недоступен: ${e.message}`);
    }
  }

  return (
    <>
      <img className="cover-img" src={url} alt="" onError={failed} />
      {problem && (
        <div className="cover-problem">
          Шапка не загрузилась: {problem}
          <br />
          {url}
        </div>
      )}
    </>
  );
}

// Кнопки на шапке своего профиля: добавить, заменить, убрать.
export default function CoverEditor({ hasCover, onChanged, upload = api.uploadCover, removeCover = api.deleteCover }) {
  const toast = useToast();
  const input = useRef(null);
  const [busy, setBusy] = useState(false);

  async function pick(file) {
    if (!file) return;
    const edited = await openPhotoEditor(file, EDIT_COVER);
    if (!edited) return;
    setBusy(true);
    try {
      onChanged(await upload(edited));
      toast("Шапка обновлена");
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm("Убрать шапку профиля?")) return;
    setBusy(true);
    try {
      onChanged(await removeCover());
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="cover-actions">
      <button type="button" className="btn btn-soft btn-sm" disabled={busy} onClick={() => input.current.click()}>
        <CameraIcon size={16} /> {hasCover ? "Изменить шапку" : "Добавить шапку"}
      </button>
      {hasCover && (
        <button type="button" className="btn btn-soft btn-sm danger-text" disabled={busy} onClick={remove}>
          Убрать
        </button>
      )}
      <input
        ref={input}
        type="file"
        accept="image/*"
        hidden
        onChange={(e) => {
          pick(e.target.files[0]);
          e.target.value = "";
        }}
      />
    </div>
  );
}
