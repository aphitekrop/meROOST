import { CloseIcon } from "./Icons.jsx";

// Превью прикреплённых фото со статусом загрузки и кнопкой «убрать»
export default function AttachList({ photos, onRemove, small = false }) {
  if (!photos.length) return null;
  return (
    <div className={`attach-list ${small ? "attach-list-sm" : ""}`}>
      {photos.map((p) => (
        <div key={p.key} className={`attach ${p.status}`}>
          <img src={p.preview} alt="" />
          {p.status === "uploading" && <span className="attach-spinner" />}
          {p.status === "error" && <span className="attach-error">Ошибка</span>}
          <button
            type="button"
            className="attach-remove"
            onClick={() => onRemove(p.key)}
            aria-label="Убрать фото"
          >
            <CloseIcon size={14} />
          </button>
        </div>
      ))}
    </div>
  );
}
