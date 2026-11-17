import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { NewPasswordField } from "../components/AuthWidgets.jsx";
import { Logo } from "../components/Layout.jsx";
import RecoveryCode from "../components/RecoveryCode.jsx";
import ThemeToggle from "../components/ThemeToggle.jsx";
import { passwordOk } from "../passwordRules.js";

// Восстановление доступа по коду (для аккаунтов без почты). Код одноразовый: взамен выдаётся новый.
export default function RecoverPage() {
  const { loginWithToken } = useAuth();
  const [form, setForm] = useState({ username: "", recovery_code: "", password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);

  async function submit(e) {
    e.preventDefault();
    if (!passwordOk(form.password, { username: form.username, email: "", displayName: "" }))
      return setError("Новый пароль не подходит — посмотрите подсказки под полем");
    setBusy(true);
    setError(null);
    try {
      setDone(
        await api.recoverPassword({
          username: form.username.trim(),
          recovery_code: form.recovery_code.trim(),
          new_password: form.password,
        })
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <ThemeToggle className="auth-theme-toggle" />
      <div className="card auth-card">
        <Logo />
        {done ? (
          <>
            <h1>Пароль изменён</h1>
            <p className="auth-sub">Старый код больше не действует. Вот новый — сохраните его.</p>
            <RecoveryCode code={done.recovery_code} onDone={() => loginWithToken(done.access_token, "/")} doneLabel="Войти" />
          </>
        ) : (
          <>
            <h1>Восстановить доступ по коду</h1>
            <p className="auth-sub">Для аккаунтов без почты. Нужен код восстановления, который показали при регистрации.</p>
            <form className="auth-form" onSubmit={submit}>
              <label className="field">
                <span className="field-label">Имя пользователя</span>
                <input className="input" required autoFocus value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} />
              </label>
              <label className="field">
                <span className="field-label">Код восстановления</span>
                <input className="input" required placeholder="ABCDE-FGHJK-LMNPQ-RSTUV" value={form.recovery_code} onChange={(e) => setForm({ ...form, recovery_code: e.target.value })} />
              </label>
              <NewPasswordField value={form.password} onChange={(v) => setForm({ ...form, password: v })} who={{ username: form.username, email: "", displayName: "" }} />
              {error && <div className="alert alert-error">{error}</div>}
              <button className="btn btn-primary btn-block" disabled={busy}>
                {busy ? "Проверяем…" : "Задать новый пароль"}
              </button>
            </form>
            <p className="muted small">Есть почта в аккаунте? Тогда используйте <Link to="/forgot">восстановление по почте</Link>.</p>
          </>
        )}
        <div className="auth-foot">
          <Link to="/login">Назад ко входу</Link>
        </div>
      </div>
    </div>
  );
}
