import { useRef, useState } from "react";
import Avatar from "./Avatar.jsx";
import { CameraIcon } from "./Icons.jsx";
import { EDIT_AVATAR, openPhotoEditor } from "./PhotoEditor.jsx";
import { useToast } from "./Toast.jsx";

// Аватар, по клику на который выбирается новое фото.
// Перед загрузкой открывается редактор: фото двигается и приближается под круглую рамку.
// upload(file) должен вернуть обновлённый объект (пользователь, сообщество, чат).
export default function AvatarUploader({ user, upload, onUploaded, size = 96, disabled = false }) {
  const toast = useToast();
  const input = useRef(null);
  const [busy, setBusy] = useState(false);

  if (disabled) return <Avatar user={user} size={size} />;

  async function onFile(file) {
    if (!file) return;
    const edited = await openPhotoEditor(file, EDIT_AVATAR);
    if (!edited) return;
    setBusy(true);
    try {
      onUploaded(await upload(edited));
      toast("Фото обновлено");
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      className={`avatar-upload ${busy ? "busy" : ""}`}
      onClick={() => input.current.click()}
      disabled={busy}
      title="Сменить фото"
    >
      <Avatar user={user} size={size} />
      <span className="avatar-upload-overlay">
        {busy ? <span className="attach-spinner" /> : <CameraIcon size={Math.round(size / 4)} />}
      </span>
      <input
        ref={input}
        type="file"
        accept="image/*"
        hidden
        onChange={(e) => {
          onFile(e.target.files[0]);
          e.target.value = "";
        }}
      />
    </button>
  );
}
