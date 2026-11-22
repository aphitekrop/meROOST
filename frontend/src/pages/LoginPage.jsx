import { inviteHref } from "../invites.js";
import AuthLanguage from "../components/AuthLanguage.jsx";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { GoogleButton, PasswordInput, useAuthConfig } from "../components/AuthWidgets.jsx";
import { Logo } from "../components/Layout.jsx";
import ThemeToggle from "../components/ThemeToggle.jsx";

export default function LoginPage() {
  const [language, setLanguage] = useState(() => localStorage.getItem("roost-auth-language") || "en");
  const t = (ru, en) => language === "en" ? en : ru;
  const { login, loginWithToken } = useAuth();
  const config = useAuthConfig();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [sending, setSending] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setSending(true);
    setError(null);
    try {
      await login(username.trim(), password);
    } catch (err) {
      setError(err.message);
      setSending(false);
    }
  }

  async function google(credential) {
    setError(null);
    try {
      const { access_token, new_account } = await api.googleLogin(credential);
      await loginWithToken(access_token, new_account ? "/welcome" : "/");
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="auth-page">
      <ThemeToggle className="auth-theme-toggle" />
      <AuthLanguage value={language} onChange={(v) => { setLanguage(v); localStorage.setItem("roost-auth-language", v); }} />
      <div className="card auth-card">
        <Logo />
        <h1>{t("С возвращением", "Welcome back")}</h1>
        <p className="auth-sub">{t("Войдите, чтобы увидеть ленту", "Sign in to see your feed")}</p>
        <form className="auth-form" onSubmit={submit}>
          <label className="field">
            <span className="field-label">{t("Имя пользователя или почта", "Username or email")}</span>
            <input
              className="input"
              autoComplete="username"
              autoFocus
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </label>
          <div className="field">
            <div className="field-label-row">
              <label className="field-label" htmlFor="login-password">
                Пароль
              </label>
              <Link to="/forgot" className="small">
                {t("Забыли пароль?", "Forgot password?")}
              </Link>
            </div>
            <PasswordInput id="login-password" required value={password} onChange={setPassword} />
          </div>
          {error && <div className="alert alert-error">{error}</div>}
          <button className="btn btn-primary btn-block" disabled={sending}>
            {sending ? t("Входим…", "Signing in…") : t("Войти", "Sign in")}
          </button>
          <Link to="/recover" className="small recover-link">
            {t("Нет почты? Войти по коду восстановления", "No email? Sign in with a recovery code")}
          </Link>
        </form>
        <GoogleButton clientId={config?.google_client_id} onCredential={google} />
        <div className="auth-foot">
          {t("Нет аккаунта?", "New to Roost?")} <Link to={inviteHref("/register")}>{t("Зарегистрироваться", "Create an account")}</Link>
        </div>
        <p className="small"><Link to="/help/errors">Ошибки и помощь</Link> · <Link to="/terms">Правила</Link> · <Link to="/legal-contact">Обращения и жалобы</Link></p>
      </div>
    </div>
  );
}
