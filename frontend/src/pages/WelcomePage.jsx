import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import PrivacyCompare from "../components/PrivacyCompare.jsx";
import { useToast } from "../components/Toast.jsx";
import { ANON_PROMISE } from "../privacyText.js";

// Стартовая анкета нового аккаунта: выбор приватности + необязательные данные.
// Потом человек попадает в настройки приватности, где всё можно уточнить.
export default function WelcomePage() {
  const language = localStorage.getItem("roost-auth-language") || "ru";
  const t = (ru, en) => language === "en" ? en : ru;
  const { me, setMe, setSettings } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [mode, setMode] = useState(null);
  const [name, setName] = useState(me.display_name === me.username ? "" : me.display_name);
  const [bio, setBio] = useState("");
  const [busy, setBusy] = useState(false);
  const [acceptedPrivacy, setAcceptedPrivacy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    if (!acceptedPrivacy) {
      toast(t("Подтвердите ознакомление с политикой конфиденциальности", "Please confirm that you have read the Privacy Policy"));
      return;
    }
    if (!mode || busy) return;
    setBusy(true);
    try {
      const body = { mode, accepted_policy: acceptedPrivacy };
      if (name.trim()) body.display_name = name.trim();
      if (bio.trim()) body.bio = bio.trim();
      const s = await api.setPrivacyMode(body);
      setSettings(s);
      setMe({ ...me, privacy_chosen: s.privacy_chosen, display_name: body.display_name || me.display_name, bio: body.bio ?? me.bio });
      navigate("/settings/privacy", { replace: true });
    } catch (err) {
      toast(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card card-pad welcome">
      <h1>{t("Добро пожаловать", "Welcome")}, @{me.username}</h1>
      <p className="muted">{ANON_PROMISE}</p>
      <form className="edit-form" onSubmit={submit}>
        <section className="privacy-onboarding-notice" aria-live="polite">
          <h2>Ваши данные закрыты по умолчанию</h2>
          <p>До вашего выбора профиль и публикации скрыты от других пользователей. Вы можете выбрать, какие сведения
            и записи будут видны. Данные, необходимые для работы Roost, могут обрабатываться поставщиками хостинга
            и почты, указанными в политике конфиденциальности. Необязательная обработка требует отдельного согласия.</p>
          <p><Link to="/privacy-policy" target="_blank" rel="noopener noreferrer">Открыть политику конфиденциальности</Link></p>
          <label className="check-row">
            <input
              type="checkbox"
              required
              checked={acceptedPrivacy}
              onChange={(e) => setAcceptedPrivacy(e.target.checked)}
            />
            <span>
              {t("Я ознакомился(ась) с ", "I have read the ")}
              <Link to="/privacy-policy" target="_blank" rel="noopener noreferrer">
                {t("политикой конфиденциальности", "Privacy Policy")}
              </Link>
            </span>
          </label>
        </section>
        <h3>{t("1. Выберите тип аккаунта", "1. Choose an account type")}</h3>
        <PrivacyCompare value={mode} onPick={setMode} />
        <h3>2. О себе — только если хотите</h3>
        <p className="muted small">
          Всё необязательно. Чем меньше вы укажете, тем меньше о вас известно. Почту, фото и анкету можно добавить
          позже в «Настройках»; приватный аккаунт держит это в закрытом виде.
        </p>
        <label className="field">
          <span className="field-label">Отображаемое имя</span>
          <input className="input" maxLength={64} value={name} onChange={(e) => setName(e.target.value)} placeholder={me.username} />
        </label>
        <label className="field">
          <span className="field-label">О себе</span>
          <textarea className="input" rows={3} maxLength={500} value={bio} onChange={(e) => setBio(e.target.value)} />
        </label>

        <button className="btn btn-primary self-start" disabled={busy || !mode || !acceptedPrivacy}>
          {busy ? t("Сохраняем…", "Saving…") : t("Продолжить к настройкам приватности", "Continue to privacy settings")}
        </button>
      </form>
    </div>
  );
}
