import { useEffect, useId, useRef } from "react";
import { createPortal } from "react-dom";
import { CloseIcon } from "./Icons.jsx";

// Модальное окно поверх страницы. Закрывается по Esc и клику мимо окна.
export default function Modal({ title, onClose, children, wide = false, sheet = false, footer }) {
  const overlay = useRef(null);
  const titleId = useId();
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape" && overlay.current === [...document.querySelectorAll(".modal-overlay, .lightbox, .story-overlay")].at(-1)) onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
    };
  }, [onClose]);

  return createPortal(
    <div ref={overlay} className={`modal-overlay ${sheet ? "modal-sheet-overlay" : ""}`} onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`card modal ${wide ? "modal-wide" : ""}`} role="dialog" aria-modal="true" aria-labelledby={titleId}>
        <header className="modal-head">
          <h2 id={titleId}>{title}</h2>
          <button className="btn btn-ghost btn-sm modal-close" onClick={onClose} aria-label="Закрыть" autoFocus={sheet}>
            <CloseIcon size={18} />
          </button>
        </header>
        <div className="modal-body">{children}</div>
        {footer && <footer className="modal-footer">{footer}</footer>}
      </div>
    </div>,
    document.body
  );
}
