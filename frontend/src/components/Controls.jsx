import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { MoreIcon } from "./Icons.jsx";

// Переключатель «вкл/выкл» с подписью и пояснением
export function Switch({ checked, onChange, label, hint, disabled = false }) {
  return (
    <label className={`switch-row ${disabled ? "disabled" : ""}`}>
      <span className="switch-text">
        <span className="switch-label">{label}</span>
        {hint && <span className="switch-hint">{hint}</span>}
      </span>
      <input
        type="checkbox"
        className="switch-input"
        checked={Boolean(checked)}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span className="switch" aria-hidden="true" />
    </label>
  );
}

// Выбор одного варианта из нескольких: options = [[value, label], ...]
export function Choice({ label, hint, value, options, onChange }) {
  return (
    <div className="choice-row">
      <div className="switch-text">
        <span className="switch-label">{label}</span>
        {hint && <span className="switch-hint">{hint}</span>}
      </div>
      <div className="segmented" role="radiogroup" aria-label={label}>
        {options.map(([v, text]) => (
          <button
            key={v}
            type="button"
            role="radio"
            aria-checked={value === v}
            className={value === v ? "active" : ""}
            onClick={() => value !== v && onChange(v)}
          >
            {text}
          </button>
        ))}
      </div>
    </div>
  );
}

// Выпадающее меню «⋯». items = [{label, onClick, danger}]
// Список рисуется поверх страницы (портал в body, position: fixed): так его не обрезает
// и не перекрывает лента сообщений, а у нижнего края экрана он раскрывается вверх.
export function Menu({ items, label = "Ещё", align = "right", quickItems = [], trigger, className = "", listClassName = "", disabled = false, focusItems = false }) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState(null);
  const btnRef = useRef(null);
  const listRef = useRef(null);
  const focused = useRef(false);

  const place = useCallback(() => {
    const btn = btnRef.current;
    const list = listRef.current;
    if (!btn || !list) return;
    const r = btn.getBoundingClientRect();
    const w = list.offsetWidth;
    const h = list.offsetHeight;
    const margin = 8;
    let left = align === "left" ? r.left : r.right - w;
    left = Math.max(margin, Math.min(left, window.innerWidth - w - margin));
    let top = r.bottom + 4;
    if (top + h > window.innerHeight - margin) top = Math.max(margin, r.top - h - 4);
    setPos({ top, left });
  }, [align]);

  useLayoutEffect(() => {
    if (open) place();
    else { setPos(null); focused.current = false; }
  }, [open, place]);

  useEffect(() => {
    if (!open) return;
    const outside = (e) => {
      const t = e.target;
      if (t instanceof Node && (btnRef.current?.contains(t) || listRef.current?.contains(t))) return;
      setOpen(false);
    };
    const onScroll = (e) => {
      if (e.target instanceof Node && listRef.current?.contains(e.target)) return;
      setOpen(false);
    };
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", onKey);
    window.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", place);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("scroll", onScroll, true);
      window.removeEventListener("resize", place);
    };
  }, [open, place]);

  useEffect(() => {
    if (!open || !pos || !focusItems || focused.current) return;
    focused.current = true;
    const list = listRef.current;
    (list?.querySelector('[aria-checked="true"]') || list?.querySelector("button"))?.focus();
  }, [open, pos, focusItems]);

  function navigateItems(event) {
    if (!focusItems) return;
    const buttons = [...listRef.current.querySelectorAll("button:not(:disabled)")];
    const index = buttons.indexOf(document.activeElement);
    let next;
    if (event.key === "ArrowDown") next = (index + 1) % buttons.length;
    if (event.key === "ArrowUp") next = (index - 1 + buttons.length) % buttons.length;
    if (event.key === "Home") next = 0;
    if (event.key === "End") next = buttons.length - 1;
    if (next !== undefined) { event.preventDefault(); buttons[next]?.focus(); }
    if (event.key === "Escape") {
      event.preventDefault(); event.stopPropagation(); setOpen(false); btnRef.current?.focus();
    }
    if (event.key === "Tab") setOpen(false);
  }

  const visible = items.filter(Boolean);
  if (!visible.length && !quickItems.length) return null;

  return (
    <div className={`menu ${className}`}>
      <button
        type="button"
        ref={btnRef}
        disabled={disabled}
        className="action menu-btn"
        onClick={() => setOpen((v) => !v)}
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        title={label}
      >
        {trigger || <MoreIcon size={18} />}
      </button>
      {open &&
        createPortal(
          <ul
            ref={listRef}
            className={`menu-list menu-portal ${listClassName}`}
            role="menu"
            aria-label={label}
            onKeyDown={navigateItems}
            style={{ top: pos?.top ?? 0, left: pos?.left ?? 0, visibility: pos ? "visible" : "hidden" }}
          >
            {quickItems.length > 0 && <li className="msg-reaction-picker" role="presentation">
              {quickItems.map((item) => <button type="button" role="menuitemcheckbox" key={item.label}
                aria-checked={item.active} aria-label={item.label} title={item.label} onClick={() => {
                  setOpen(false);
                  item.onClick();
                }}>{item.icon}{item.count > 0 && <small>{item.count}</small>}</button>)}
            </li>}
            {visible.map((item) => (
              <li key={item.key ?? item.label}>
                <button
                  type="button"
                  role={typeof item.checked === "boolean" ? "menuitemradio" : "menuitem"}
                  aria-checked={typeof item.checked === "boolean" ? item.checked : undefined}
                  className={item.danger ? "danger-text" : ""}
                  onClick={() => {
                    setOpen(false);
                    item.onClick();
                    if (focusItems) btnRef.current?.focus();
                  }}
                >
                  {item.content ?? item.label}
                </button>
              </li>
            ))}
          </ul>,
          document.body
        )}
    </div>
  );
}
