import { registrationInvite } from "../invites.js";
import RegistrationRules from "../components/RegistrationRules.jsx";
import UsernameAvailability, { useUsernameAvailability } from "../components/UsernameAvailability.jsx";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Captcha, GoogleButton, Honeypot, NewPasswordField, useAuthConfig } from "../components/AuthWidgets.jsx";
import { Logo } from "../components/Layout.jsx";
import RecoveryCode from "../components/RecoveryCode.jsx";
import ThemeToggle from "../components/ThemeToggle.jsx";
import { passwordOk } from "../passwordRules.js";
import { ANON_PROMISE } from "../privacyText.js";

// Регистрация без почты и телефона: имя пользователя + пароль.
// После неё один раз показываем код восстановления, затем — стартовая анкета (/welcome).
export default function SignupPage() {
  const { loginWithToken } = useAuth();
  const config = useAuthConfig();
  const [ageConfirmed, setAgeConfirmed] = useState(false);
  const [form, setForm] = useState({ display_name: "", username: "", password: "", password2: "" });
  const [accepted, setAccepted] = useState(false);
  const [captcha, setCaptcha] = useState(null);
  const [honeypot, setHoneypot] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState(null); // { access_token, recovery_code }

  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value });
  const usernameCheck = useUsernameAvailability(form.username);
  const who = { username: form.username, email: "", displayName: form.display_name };

  function validate() {
    if (!ageConfirmed) return "Регистрация доступна с 16 лет";
    if (!/^[a-zA-Z0-9_]{3,32}$/.test(form.username.trim()))
      return "Имя пользователя: 3–32 символа, латиница, цифры и _";
    if (!passwordOk(form.password, who)) return "Пароль не подходит — посмотрите подсказки под полем";
    if (form.password !== form.password2) return "Пароли не совпадают";
    if (!accepted) return "Отметьте, что вы ознакомились с политикой конфиденциальности";
    if (config?.turnstile_site_key && !captcha) return "Подтвердите, что вы не робот";
    return null;
  }

  async function submit(e) {
    e.preventDefault();
    if (busy || usernameCheck.message) return;
    const problem = validate();
    if (problem) return setError(problem);
    setBusy(true);
    setError(null);
    try {
      setCreated(
        await api.signup({
          invite_code: registrationInvite(),
          age_confirmed: ageConfirmed,
          accepted_terms: accepted,
          username: form.username.trim(),
          password: form.password,
          display_name: form.display_name.trim(),
          captcha_token: captcha,
          website: honeypot,
        })
      );
    } catch (err) {
      if (!usernameCheck.showSubmitError(err)) setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function google(credential) {
    setError(null);
    try {
      const { access_token, new_account } = await api.googleLogin(credential, { invite_code: registrationInvite(), age_confirmed: ageConfirmed, accepted_terms: accepted });
      await loginWithToken(access_token, new_account ? "/welcome" : "/");
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="auth-page">
      <ThemeToggle className="auth-theme-toggle" />
      <div className="card auth-card">
        <Logo />
        {created ? (
          <>
            <h1>Аккаунт создан</h1>
            <RecoveryCode
              code={created.recovery_code}
              doneLabel="Продолжить"
              onDone={() => loginWithToken(created.access_token, "/welcome")}
            />
          </>
        ) : (
          <>
            <h1>Создать аккаунт</h1>
            <div className="privacy-promise" role="note">
              <div className="privacy-promise-title">Почта и телефон не нужны</div>
              <p>{ANON_PROMISE}</p>
              <p>Любые данные о себе вы сможете добавить позже сами — по желанию. Новый аккаунт приватный.</p>
            </div>
            <form className="auth-form" onSubmit={submit}>
              <label className="field">
                <span className="field-label">Имя пользователя</span>
                <input className="input" required autoFocus autoComplete="username" maxLength={32} value={form.username} onChange={set("username")} {...usernameCheck.inputProps} />
                <UsernameAvailability check={usernameCheck} />
                <span className="field-hint">Латиница, цифры и _. Не используйте настоящее имя, если хотите остаться анонимным.</span>
              </label>
              <label className="field">
                <span className="field-label">Отображаемое имя (необязательно)</span>
                <input className="input" maxLength={64} value={form.display_name} onChange={set("display_name")} />
                <span className="field-hint">Если оставить пустым, будет совпадать с именем пользователя.</span>
              </label>
              <NewPasswordField value={form.password} onChange={(v) => setForm({ ...form, password: v })} who={who} />
              <label className="field">
                <span className="field-label">Пароль ещё раз</span>
                <input className="input" type="password" required autoComplete="new-password" value={form.password2} onChange={set("password2")} />
              </label>
              <Honeypot value={honeypot} onChange={setHoneypot} />
              <Captcha siteKey={config?.turnstile_site_key} onToken={setCaptcha} />
              <RegistrationRules age={ageConfirmed} setAge={setAgeConfirmed} accepted={accepted} setAccepted={setAccepted} />
              {error && <div className="alert alert-error">{error}</div>}
              <button className="btn btn-primary btn-block" disabled={busy || Boolean(usernameCheck.message)}>
                {busy ? "Создаём аккаунт…" : "Создать аккаунт"}
              </button>
            </form>
            <GoogleButton clientId={config?.google_client_id} onCredential={google} text="signup_with" />
            <p className="muted small">Вход через Google передаёт нам вашу почту — для анонимности используйте обычную регистрацию.</p>
          </>
        )}
        <div className="auth-foot">
          Уже есть аккаунт? <Link to="/login">Войти</Link>
        </div>
      </div>
    </div>
  );
}
