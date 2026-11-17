import { isAndroidApp } from "../native.js";
// Общие детали форм входа и регистрации: поле пароля с подсказками,
// кнопка «Войти через Google», проверка «не робот», ввод кода из письма.
import { useEffect, useId, useRef, useState } from "react";
import { api } from "../api.js";
import { passwordChecks, passwordStrength } from "../passwordRules.js";
import { useTheme } from "../theme.js";
import { CheckIcon, EyeIcon, EyeOffIcon } from "./Icons.jsx";

// ---------- Настройки сервера (какие кнопки показывать) ----------

let configPromise = null;
export function useAuthConfig() {
  const [config, setConfig] = useState(null);
  useEffect(() => {
    configPromise ??= api.authConfig().catch(() => {
      configPromise = null; // сервер недоступен — попробуем в следующий раз
      return { google_client_id: null, turnstile_site_key: null, dev_mode: false };
    });
    let alive = true;
    configPromise.then((c) => alive && setConfig(c));
    return () => {
      alive = false;
    };
  }, []);
  return config;
}

// Подгрузка внешнего скрипта один раз
const scripts = {};
function loadScript(src) {
  scripts[src] ??= new Promise((resolve, reject) => {
    const el = document.createElement("script");
    el.src = src;
    el.async = true;
    el.onload = resolve;
    el.onerror = () => {
      delete scripts[src];
      reject(new Error("Не удалось загрузить " + src));
    };
    document.head.appendChild(el);
  });
  return scripts[src];
}

// ---------- Пароль ----------

const STRENGTH = ["", "Слабый", "Средний", "Хороший", "Отличный"];

export function PasswordInput({ value, onChange, autoComplete = "current-password", ...rest }) {
  const [shown, setShown] = useState(false);
  return (
    <div className="password-input">
      <input
        className="input"
        type={shown ? "text" : "password"}
        autoComplete={autoComplete}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        {...rest}
      />
      <button
        type="button"
        className="password-eye"
        onClick={() => setShown((v) => !v)}
        aria-label={shown ? "Скрыть пароль" : "Показать пароль"}
        title={shown ? "Скрыть пароль" : "Показать пароль"}
      >
        {shown ? <EyeOffIcon size={18} /> : <EyeIcon size={18} />}
      </button>
    </div>
  );
}

// Новый пароль: поле + полоска надёжности + список требований
export function NewPasswordField({ label = "Пароль", value, onChange, who, autoFocus }) {
  const checks = passwordChecks(value, who);
  const level = passwordStrength(value, who);
  const id = useId();
  return (
    <div className="field">
      <label className="field-label" htmlFor={id}>
        {label}
      </label>
      <PasswordInput id={id} value={value} onChange={onChange} autoComplete="new-password" required autoFocus={autoFocus} />
      {value && (
        <div className={`strength strength-${level}`} aria-live="polite">
          <span className="strength-bar">
            <span />
          </span>
          <span className="strength-text">{STRENGTH[level]}</span>
        </div>
      )}
      <ul className="password-checks">
        {checks.map((c) => (
          <li key={c.text} className={c.ok ? "ok" : ""}>
            <CheckIcon size={14} /> {c.text}
          </li>
        ))}
      </ul>
    </div>
  );
}

// ---------- Код из письма ----------

export function CodeInput({ value, onChange, autoFocus = true }) {
  return (
    <input
      className="input code-input"
      inputMode="numeric"
      autoComplete="one-time-code"
      placeholder="000000"
      maxLength={6}
      required
      autoFocus={autoFocus}
      value={value}
      onChange={(e) => onChange(e.target.value.replace(/\D/g, "").slice(0, 6))}
      aria-label="Код из письма"
    />
  );
}

// Кнопка «Отправить ещё раз» с обратным отсчётом
export function ResendButton({ seconds, onResend }) {
  const [left, setLeft] = useState(seconds);
  useEffect(() => setLeft(seconds), [seconds]);
  useEffect(() => {
    if (left <= 0) return;
    const t = setTimeout(() => setLeft((v) => v - 1), 1000);
    return () => clearTimeout(t);
  }, [left]);
  return (
    <button type="button" className="link-btn" disabled={left > 0} onClick={onResend}>
      {left > 0 ? `Отправить код ещё раз через ${left} с` : "Отправить код ещё раз"}
    </button>
  );
}

// В режиме разработки (почта не настроена) сервер присылает код прямо в ответе
export function DevCodeHint({ code, onUse }) {
  if (!code) return null;
  return (
    <div className="alert alert-info">
      Режим разработки: почта не настроена, поэтому код показан здесь (и в консоли сервера):{" "}
      <button type="button" className="link-btn" onClick={() => onUse(code)}>
        <b>{code}</b>
      </button>
    </div>
  );
}

// ---------- Защита от ботов ----------

// Невидимое поле-ловушка: человек его не видит, а простые боты заполняют
export function Honeypot({ value, onChange }) {
  return (
    <input
      className="hp-field"
      type="text"
      name="website"
      tabIndex={-1}
      autoComplete="off"
      aria-hidden="true"
      value={value}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

// Cloudflare Turnstile: «капча» без картинок. Показывается, только если включена на сервере.
export function Captcha({ siteKey, onToken }) {
  const box = useRef(null);
  const { theme: resolved } = useTheme();
  useEffect(() => {
    if (!siteKey) return;
    let widgetId = null;
    let cancelled = false;
    loadScript("https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit")
      .then(() => {
        if (cancelled || !box.current) return;
        widgetId = window.turnstile.render(box.current, {
          sitekey: siteKey,
          theme: resolved === "dark" ? "dark" : "light",
          language: "ru",
          callback: (token) => onToken(token),
          "expired-callback": () => onToken(null),
          "error-callback": () => onToken(null),
        });
      })
      .catch(() => onToken(null));
    return () => {
      cancelled = true;
      if (widgetId !== null) window.turnstile?.remove(widgetId);
    };
  }, [siteKey, resolved, onToken]);
  if (!siteKey) return null;
  return <div ref={box} className="captcha" />;
}

// ---------- Google ----------

export function GoogleButton({ clientId, onCredential, text = "signin_with" }) {
  const box = useRef(null);
  const callback = useRef(onCredential);
  callback.current = onCredential;
  const { theme: resolved } = useTheme();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!clientId || isAndroidApp()) return;
    let cancelled = false;
    loadScript("https://accounts.google.com/gsi/client")
      .then(() => {
        if (cancelled || !box.current) return;
        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: (response) => callback.current(response.credential),
          ux_mode: "popup",
        });
        box.current.innerHTML = "";
        window.google.accounts.id.renderButton(box.current, {
          theme: resolved === "dark" ? "filled_black" : "outline",
          size: "large",
          shape: "pill",
          text,
          locale: "ru",
          width: Math.min(box.current.offsetWidth || 320, 400),
        });
      })
      .catch(() => setFailed(true));
    return () => {
      cancelled = true;
    };
  }, [clientId, resolved, text]);

  if (!clientId) return null;
  if (isAndroidApp()) return <p className="muted small">В Android beta войдите по логину и паролю. Для аккаунта Google сначала задайте пароль через восстановление в браузере.</p>;
  return (
    <>
      <div className="auth-divider">
        <span>или</span>
      </div>
      {failed ? (
        <p className="muted small center">Не удалось загрузить вход через Google — проверьте интернет.</p>
      ) : (
        <div ref={box} className="google-btn" />
      )}
    </>
  );
}
