import { inviteHref } from "../invites.js";
import { registrationInvite } from "../invites.js";
import RegistrationRules from "../components/RegistrationRules.jsx";
import UsernameAvailability, { useUsernameAvailability } from "../components/UsernameAvailability.jsx";
import AuthLanguage from "../components/AuthLanguage.jsx";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import {
  Captcha,
  CodeInput,
  DevCodeHint,
  GoogleButton,
  Honeypot,
  NewPasswordField,
  ResendButton,
  useAuthConfig,
} from "../components/AuthWidgets.jsx";
import { MailIcon } from "../components/Icons.jsx";
import { Logo } from "../components/Layout.jsx";
import ThemeToggle from "../components/ThemeToggle.jsx";
import { passwordOk } from "../passwordRules.js";

// Регистрация в два шага, как на сервере:
//   1) данные + пароль → письмо с кодом;  2) код → аккаунт создан, сразу вход.
export default function RegisterPage() {
  const [language, setLanguage] = useState(() => localStorage.getItem("roost-auth-language") || "ru");
  const t = (ru, en) => language === "en" ? en : ru;
  const { loginWithToken } = useAuth();
  const config = useAuthConfig();
  const [ageConfirmed, setAgeConfirmed] = useState(false);
  const [form, setForm] = useState({ display_name: "", username: "", email: "", password: "", password2: "" });
  const [step, setStep] = useState("form"); // form | code
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(null); // ответ сервера: resend_after, dev_code
  const [captcha, setCaptcha] = useState(null);
  const [honeypot, setHoneypot] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [acceptedPrivacy, setAcceptedPrivacy] = useState(false);

  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value });
  const usernameCheck = useUsernameAvailability(form.username);
  const who = { username: form.username, email: form.email, displayName: form.display_name };
  const payload = () => ({
    invite_code: registrationInvite(),
    age_confirmed: ageConfirmed,
    accepted_terms: acceptedPrivacy,
    username: form.username.trim(),
    email: form.email.trim(),
    password: form.password,
    display_name: form.display_name.trim(),
  });

  function validate() {
    if (!ageConfirmed) return "Регистрация доступна с 16 лет";
    if (!/^[a-zA-Z0-9_]{3,32}$/.test(form.username.trim()))
      return "Имя пользователя: 3–32 символа, латиница, цифры и _";
    if (!passwordOk(form.password, who)) return "Пароль не подходит — посмотрите подсказки под полем";
    if (form.password !== form.password2) return "Пароли не совпадают";
    if (!acceptedPrivacy) return t("Подтвердите, что вы ознакомились с политикой конфиденциальности", "Please confirm that you have read the Privacy Policy");
    if (config?.turnstile_site_key && !captcha) return "Подтвердите, что вы не робот";
    return null;
  }

  async function sendCode(e) {
    e?.preventDefault();
    if (busy) return;
    if (usernameCheck.message) { setStep("form"); return; }
    const problem = validate();
    if (problem) return setError(problem);
    setBusy(true);
    setError(null);
    try {
      setSent(await api.registerStart({ ...payload(), captcha_token: captcha, website: honeypot }));
      setStep("code");
      setCode("");
    } catch (err) {
      if (!usernameCheck.showSubmitError(err)) setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function finish(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { access_token } = await api.register({ ...payload(), code });
      await loginWithToken(access_token, "/welcome");
    } catch (err) {
      if (usernameCheck.showSubmitError(err)) setStep("form");
      else setError(err.message);
      setBusy(false);
    }
  }

  async function google(credential) {
    if (!acceptedPrivacy) {
      setError(t("Сначала ознакомьтесь с политикой конфиденциальности и отметьте галочку", "Please read and accept the Privacy Policy checkbox first"));
      return;
    }
    setError(null);
    try {
      const { access_token, new_account } = await api.googleLogin(credential, { invite_code: registrationInvite(), age_confirmed: ageConfirmed, accepted_terms: acceptedPrivacy });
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
        {step === "form" ? (
          <>
            <h1>{t("Создать аккаунт", "Create an account")}</h1>
            <p className="auth-sub">{t("Это займёт меньше минуты", "It takes less than a minute")}</p>
            <form className="auth-form" onSubmit={sendCode}>
              <label className="field">
                <span className="field-label">{t("Как вас зовут", "Your name")}</span>
                <input className="input" required maxLength={64} autoFocus value={form.display_name} onChange={set("display_name")} />
              </label>
              <label className="field">
                <span className="field-label">{t("Имя пользователя", "Username")}</span>
                <input className="input" required autoComplete="username" maxLength={32} value={form.username} onChange={set("username")} {...usernameCheck.inputProps} />
                <UsernameAvailability check={usernameCheck} />
                <span className="field-hint">{t("Латиница, цифры и _. Будет в адресе профиля.", "Latin letters, numbers and _. This appears in your profile URL.")}</span>
              </label>
              <label className="field">
                <span className="field-label">{t("Почта", "Email address")}</span>
                <input className="input" type="email" required autoComplete="email" value={form.email} onChange={set("email")} />
                <span className="field-hint">{t("Пришлём код, чтобы убедиться, что почта ваша.", "We’ll email you a verification code.")}</span>
              </label>
              <NewPasswordField value={form.password} onChange={(v) => setForm({ ...form, password: v })} who={who} />
              <label className="field">
                <span className="field-label">{t("Пароль ещё раз", "Confirm password")}</span>
                <input className="input" type="password" required autoComplete="new-password" value={form.password2} onChange={set("password2")} />
              </label>
              <Honeypot value={honeypot} onChange={setHoneypot} />
              <RegistrationRules age={ageConfirmed} setAge={setAgeConfirmed} accepted={acceptedPrivacy} setAccepted={setAcceptedPrivacy} />
              <Captcha siteKey={config?.turnstile_site_key} onToken={setCaptcha} />
              {error && <div className="alert alert-error">{error}</div>}
              <button className="btn btn-primary btn-block" disabled={busy || Boolean(usernameCheck.message)}>
                {busy ? t("Отправляем код…", "Sending code…") : t("Продолжить", "Continue")}
              </button>
            </form>
            <GoogleButton clientId={config?.google_client_id} onCredential={google} text="signup_with" />
          </>
        ) : (
          <>
            <div className="auth-icon">
              <MailIcon size={28} />
            </div>
            <h1>{t("Проверьте почту", "Check your email")}</h1>
            <p className="auth-sub">
              Мы отправили 6-значный код на <b>{form.email}</b>. Введите его, чтобы закончить регистрацию.
            </p>
            <form className="auth-form" onSubmit={finish}>
              <DevCodeHint code={sent?.dev_code} onUse={setCode} />
              <CodeInput value={code} onChange={setCode} />
              {error && <div className="alert alert-error">{error}</div>}
              <button className="btn btn-primary btn-block" disabled={busy || code.length !== 6}>
                {busy ? t("Создаём аккаунт…", "Creating account…") : t("Подтвердить и войти", "Verify and sign in")}
              </button>
              <div className="auth-links">
                <ResendButton seconds={sent?.resend_after ?? 60} onResend={sendCode} />
                <button type="button" className="link-btn" onClick={() => { setStep("form"); setError(null); }}>
                  {t("Изменить данные", "Edit details")}
                </button>
              </div>
              <p className="muted small">{t("Письма нет? Проверьте папку «Спам». Код действует 15 минут.", "Didn’t receive the email? Check your spam folder. The code expires in 15 minutes.")}</p>
            </form>
          </>
        )}
        <div className="auth-foot">
          {t("Уже есть аккаунт?", "Already have an account?")} <Link to={inviteHref("/login")}>{t("Войти", "Sign in")}</Link>
        </div>
      </div>
    </div>
  );
}
