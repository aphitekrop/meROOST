// Сравнение «приватный» и «публичный» аккаунт + что с данными. Показывается в стартовой анкете
// и вверху настроек приватности. onPick — если нужны кликабельные карточки.
import { MODES, PRIVATE_NOTE, PUBLIC_NOTE } from "../privacyText.js";

export default function PrivacyCompare({ value, onPick }) {
  return (
    <div className="privacy-compare">
      <div className="privacy-cards">
        {Object.entries(MODES).map(([key, mode]) => {
          const Tag = onPick ? "button" : "div";
          return (
            <Tag
              key={key}
              type={onPick ? "button" : undefined}
              className={`privacy-card${value === key ? " active" : ""}${onPick ? " clickable" : ""}`}
              aria-pressed={onPick ? value === key : undefined}
              onClick={onPick ? () => onPick(key) : undefined}
            >
              <div className="privacy-card-head">
                <b>{mode.title}</b>
                <span className="chip chip-sm">{mode.badge}</span>
              </div>
              <ul>
                {mode.items.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            </Tag>
          );
        })}
      </div>
      <p className="muted small">{PUBLIC_NOTE}</p>
      <p className="muted small">{PRIVATE_NOTE}</p>
    </div>
  );
}
