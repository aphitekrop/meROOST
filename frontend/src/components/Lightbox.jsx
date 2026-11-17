import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api } from "../api.js";
import { useToast } from "./Toast.jsx";
import { mediaUrl } from "../config.js";
import { ChevronLeftIcon, ChevronRightIcon, CloseIcon } from "./Icons.jsx";

// Просмотр фото во весь экран. Стрелки ← → листают, Esc закрывает.
export default function Lightbox({ media, startIndex = 0, onClose, allowSave = true, onJump }) {
  const overlay = useRef(null);
  const [index, setIndex] = useState(startIndex);
  const toast = useToast();
  const [restored, setRestored] = useState({});
  const [opening, setOpening] = useState(false);
  const [openError, setOpenError] = useState("");
  const [saving, setSaving] = useState(false);
  const count = media.length;
  const prev = () => setIndex((i) => (i - 1 + count) % count);
  const next = () => setIndex((i) => (i + 1) % count);

  useEffect(() => {
    function onKey(e) {
      if (overlay.current !== [...document.querySelectorAll(".modal-overlay, .lightbox, .story-overlay")].at(-1)) return;
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowLeft") setIndex((i) => (i - 1 + count) % count);
      if (e.key === "ArrowRight") setIndex((i) => (i + 1) % count);
    }
    document.addEventListener("keydown", onKey);
    // Пока открыт просмотр, страница под ним не прокручивается
    return () => {
      document.removeEventListener("keydown", onKey);
    };
  }, [count, onClose]);

  const current = media[index];
  const item = restored[current.id] || current;
  const video = item.kind === "video" || item.kind === "circle";
  useEffect(() => { setOpenError(""); }, [index]);

  async function restore() {
    setOpening(true);
    setOpenError("");
    try {
      const fresh = await api.restoreMedia(item.id);
      setRestored((current) => ({ ...current, [item.id]: { ...item, ...fresh } }));
    } catch (e) { setOpenError(e.message); }
    finally { setOpening(false); }
  }
  const url = mediaUrl(item.url);

  async function share() {
    const absolute = new URL(url, window.location.href).href;
    try {
      if (navigator.share) await navigator.share({ url: absolute });
      else {
        await navigator.clipboard.writeText(absolute);
        toast("Ссылка скопирована");
      }
    } catch (e) {
      if (e.name !== "AbortError") toast("Не удалось поделиться файлом");
    }
  }

  async function save() {
    setSaving(true);
    try {
      await api.saveWallMedia(item.id);
      toast("Сохранено на стену");
    } catch (e) { toast(e.message); }
    finally { setSaving(false); }
  }

  return createPortal(
    <div ref={overlay} className="lightbox" onClick={onClose} role="dialog" aria-modal="true"
      aria-label={video ? "Просмотр видео" : "Просмотр фото"}>
      <button className="lightbox-btn lightbox-close" onClick={onClose} aria-label="Закрыть">
        <CloseIcon />
      </button>
      {count > 1 && (
        <>
          <button
            className="lightbox-btn lightbox-prev"
            onClick={(e) => (e.stopPropagation(), prev())}
            aria-label="Предыдущее фото"
          >
            <ChevronLeftIcon size={28} />
          </button>
          <button
            className="lightbox-btn lightbox-next"
            onClick={(e) => (e.stopPropagation(), next())}
            aria-label="Следующее фото"
          >
            <ChevronRightIcon size={28} />
          </button>
          <div className="lightbox-counter">
            {index + 1} из {count}
          </div>
        </>
      )}
      {onJump && <button type="button" className="btn btn-soft btn-sm lightbox-jump" onClick={(e) => {
        e.stopPropagation();
        onJump(item);
      }}>Перейти к медиа</button>}
      {url && <div className="lightbox-actions" onClick={(e) => e.stopPropagation()}>
        <button type="button" className="btn btn-soft" onClick={share}>Поделиться</button>
        <a className="btn btn-soft" href={url} download target="_blank" rel="noopener">Скачать</a>
        {allowSave && <button type="button" className="btn btn-primary" disabled={saving}
          onClick={save}>Сохранить на стену</button>}
      </div>}
      {!url ? (
        <div className="lightbox-restore" onClick={(e) => e.stopPropagation()}>
          <button type="button" className="btn btn-soft btn-sm" disabled={opening} onClick={restore}>
            {opening ? "Загружаем…" : "Открыть из архива"}
          </button>
          {openError && <p role="alert">{openError}</p>}
        </div>
      ) : video ? (
        <video className="lightbox-img" src={url} poster={mediaUrl(item.poster_url)}
          controls playsInline onClick={(e) => e.stopPropagation()} />
      ) : <img
        className="lightbox-img"
        src={mediaUrl(item.url)}
        width={item.width}
        height={item.height}
        alt=""
        onClick={(e) => e.stopPropagation()}
      />}
    </div>,
    document.body
  );
}
