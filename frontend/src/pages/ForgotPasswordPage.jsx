import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import {
  Captcha,
  CodeInput,
  DevCodeHint,
  Honeypot,
  NewPasswordField,
  ResendButton,
  useAuthConfig,
} from "../components/AuthWidgets.jsx";
import { Logo } from "../components/Layout.jsx";
import ThemeToggle from "../components/ThemeToggle.jsx";
import { passwordOk } from "../passwordRules.js";

// Восстановление пароля: почта → код из письма → новый пароль.
// Этой же формой задают пароль те, кто регистрировался через Google.
export default function ForgotPasswordPage() {
  const { me, loginWithToken, replaceToken } = useAuth();
  const config = useAuthConfig();
  const navigate = useNavigate();
  const [email, setEmail] = useState(me?.email || "");
  const [step, setStep] = useState("email");
  const [sent, setSent] = useState(null);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [captcha, setCaptcha] = useState(null);
  const [honeypot, setHoneypot] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function sendCode(e) {
    e?.preventDefault();
    if (config?.turnstile_site_key && !captcha) return setError("Подтвердите, что вы не робот");
    setBusy(true);
    setError(null);
    try {
      setSent(await api.forgotPassword({ email: email.trim(), captcha_token: captcha, website: honeypot }));
      setStep("code");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function reset(e) {
    e.preventDefault();
    if (!passwordOk(password, { email })) return setError("Пароль не подходит — посмотрите подсказки");
    setBusy(true);
    setError(null);
    try {
      const { access_token } = await api.resetPassword(email.trim(), code, password);
      if (me) replaceToken(access_token);
      else await loginWithToken(access_token);
      navigate(me ? "/settings/security" : "/", { replace: true });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <ThemeToggle className="auth-theme-toggle" />
      <div className="card auth-card">
        <Logo />
        <h1>{me ? "Задать пароль" : "Восстановление пароля"}</h1>
        {step === "email" ? (
          <>
            <p className="auth-sub">Пришлём код на почту, к которой привязан аккаунт.</p>
            <form className="auth-form" onSubmit={sendCode}>
              <label className="field">
                <span className="field-label">Почта</span>
                <input
                  className="input"
                  type="email"
                  required
                  autoFocus
                  autoComplete="email"
                  value={email}
                  readOnly={Boolean(me)}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </label>
              <Honeypot value={honeypot} onChange={setHoneypot} />
              <Captcha siteKey={config?.turnstile_site_key} onToken={setCaptcha} />
              {error && <div className="alert alert-error">{error}</div>}
              <button className="btn btn-primary btn-block" disabled={busy}>
                {busy ? "Отправляем…" : "Получить код"}
              </button>
            </form>
          </>
        ) : (
          <>
            <p className="auth-sub">
              Если аккаунт с почтой <b>{email}</b> существует, на неё пришёл код. Введите его и новый пароль.
            </p>
            <form className="auth-form" onSubmit={reset}>
              <DevCodeHint code={sent?.dev_code} onUse={setCode} />
              <label className="field">
                <span className="field-label">Код из письма</span>
                <CodeInput value={code} onChange={setCode} />
              </label>
              <NewPasswordField label="Новый пароль" value={password} onChange={setPassword} who={{ email }} autoFocus={false} />
              {error && <div className="alert alert-error">{error}</div>}
              <button className="btn btn-primary btn-block" disabled={busy || code.length !== 6}>
                {busy ? "Сохраняем…" : "Сохранить пароль и войти"}
              </button>
              <div className="auth-links">
                <ResendButton seconds={sent?.resend_after ?? 60} onResend={sendCode} />
                <button type="button" className="link-btn" onClick={() => setStep("email")}>
                  Другая почта
                </button>
              </div>
              <p className="muted small">После смены пароля все остальные устройства выйдут из аккаунта.</p>
            </form>
          </>
        )}
        <div className="auth-foot">
          {me ? <Link to="/settings/security">Вернуться в настройки</Link> : <Link to="/login">Вернуться ко входу</Link>}
        </div>
      </div>
    </div>
  );
}
