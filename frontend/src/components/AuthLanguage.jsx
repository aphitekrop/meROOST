export default function AuthLanguage({ value = "en", onChange = () => {} }) {
  return <div className="auth-language" aria-label="Authentication language">
    <button type="button" className={value === "ru" ? "active" : ""} onClick={() => onChange("ru")}>Русский</button>
    <button type="button" className={value === "en" ? "active" : ""} onClick={() => onChange("en")}>English</button>
  </div>;
}
