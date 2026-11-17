// Кому видны видео-записи и истории. «Друзья» — взаимная подписка,
// «Близкие» — ваш личный список (Настройки → Приватность).
export const AUDIENCES = [
  { value: "followers", label: "Подписчики", hint: "все, кто на вас подписан" },
  { value: "friends", label: "Друзья", hint: "только взаимные подписки" },
  { value: "close", label: "Близкие", hint: "ваш список близких друзей" },
];

export const audienceLabel = (value) => AUDIENCES.find((a) => a.value === value)?.label || "";

export function AudienceSelect({ value, onChange, compact = false }) {
  return (
    <label className={`audience-select ${compact ? "compact" : ""}`} title="Кто увидит">
      <span className="muted small">Кто увидит:</span>
      <select className="input input-sm" value={value} onChange={(e) => onChange(e.target.value)}>
        {AUDIENCES.map((a) => (
          <option key={a.value} value={a.value}>
            {a.label}
          </option>
        ))}
      </select>
    </label>
  );
}
