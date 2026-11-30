import {AdminTestModeControl} from "../components/AdminTestMode.jsx";
import ProfileTimezonePicker from "../components/ProfileTimezonePicker.jsx";
import InviteCopyButton from "../components/InviteCopyButton.jsx";
import { isAndroidApp } from "../native.js";
import PrivacyRequests from "../components/PrivacyRequests.jsx";
import UsernameAvailability, { useUsernameAvailability } from "../components/UsernameAvailability.jsx";
import { useCallback, useEffect, useState } from "react";
import { Link, NavLink, Navigate, useNavigate, useParams } from "react-router-dom";
import { api, downloadMyData } from "../api.js";
import { useAuth } from "../auth.jsx";
import { CodeInput, DevCodeHint, NewPasswordField, PasswordInput } from "../components/AuthWidgets.jsx";
import Avatar from "../components/Avatar.jsx";
import { Choice, Switch } from "../components/Controls.jsx";
import {
  BellIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  DownloadIcon,
  IdCardIcon,
  LockIcon,
  PaletteIcon,
  ShieldIcon,
  SlashIcon,
  SparkIcon,
  UserIcon,
} from "../components/Icons.jsx";
import { useToast } from "../components/Toast.jsx";
import UserPicker from "../components/UserPicker.jsx";
import { passwordOk } from "../passwordRules.js";
import {
  currentSubscription,
  disablePush,
  enablePush,
  isIOS,
  isStandalone,
  pushSupported,
  useInstall,
} from "../pwa.js";
import { setThemePref } from "../theme.js";
import CustomizationPanel from "../components/CustomizationPanel.jsx";
import AppearancePanel from "../components/AppearancePanel.jsx";
import UserName from "../components/UserName.jsx";
import PolicyContent from "../components/PolicyContent.jsx";
import PrivacyCompare from "../components/PrivacyCompare.jsx";
import RecoveryCode from "../components/RecoveryCode.jsx";
import { ANON_PROMISE } from "../privacyText.js";

// Уровни доступа — как на сервере (services/audience.py)
export const AUDIENCE = [
  ["everyone", "Все"],
  ["followers", "Подписчики"],
  ["friends", "Друзья"],
  ["close", "Близкие"],
  ["nobody", "Только я"],
];
const AUDIENCE_HINT =
  "Друзья — те, с кем вы подписаны друг на друга. Близкие — ваш личный список ниже: им открыто всё, что открыто друзьям и подписчикам.";

const SECTIONS = [
  ["account", "Аккаунт", UserIcon],
  ["profile", "Анкета", IdCardIcon],
  ["privacy", "Приватность", LockIcon],
  ["notifications", "Уведомления", BellIcon],
  ["blocks", "Чёрный список", SlashIcon],
  ["recommendations", "Рекомендации", SparkIcon],
  ["appearance", "Внешний вид", PaletteIcon],
  ["security", "Безопасность", ShieldIcon],
  ["data", "Мои данные", DownloadIcon],
  ["policy", "Политика конфиденциальности", IdCardIcon], // всегда последняя
];

// Сохранение одной настройки сразу при изменении (без кнопки «Сохранить»)
function useSaveSetting() {
  const { settings, setSettings } = useAuth();
  const toast = useToast();
  return useCallback(
    async (patch) => {
      const before = settings;
      setSettings({ ...settings, ...patch }); // интерфейс меняется сразу
      try {
        setSettings(await api.updateSettings(patch));
        toast("Сохранено");
        return true;
      } catch (e) {
        setSettings(before);
        toast(e.message);
        return false;
      }
    },
    [settings, setSettings, toast]
  );
}

function Section({ title, hint, children }) {
  return (
    <section className="card settings-section">
      <h3>{title}</h3>
      {hint && <p className="muted small settings-hint">{hint}</p>}
      <div className="settings-rows">{children}</div>
    </section>
  );
}

// ---------- Аккаунт ----------

function SmallForm({ fields, submitLabel, onSubmit }) {
  const [values, setValues] = useState(() => Object.fromEntries(fields.map((f) => [f.name, f.initial || ""])));
  const usernameField = fields.find((field) => field.name === "username");
  const usernameCheck = useUsernameAvailability(values.username ?? "", usernameField?.initial);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    if (busy || usernameCheck.message) return;
    setBusy(true);
    setError(null);
    try {
      await onSubmit(values, () =>
        setValues(Object.fromEntries(fields.map((f) => [f.name, f.keep ? values[f.name] : ""])))
      );
    } catch (err) {
      if (!usernameCheck.showSubmitError(err)) setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="edit-form compact" onSubmit={submit}>
      {fields.map((f) => (
        <label key={f.name} className="field">
          <span className="field-label">{f.label}</span>
          <input
            className="input"
            type={f.type || "text"}
            required
            autoComplete={f.autoComplete}
            minLength={f.minLength}
            maxLength={f.maxLength}
            value={values[f.name]}
            onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}
            {...(f.name === "username" ? usernameCheck.inputProps : {})}
          />
          {f.name === "username" && <UsernameAvailability check={usernameCheck} />}
          {f.hint && <span className="field-hint">{f.hint}</span>}
        </label>
      ))}
      {error && <div className="alert alert-error">{error}</div>}
      <button className="btn btn-primary self-start" disabled={busy || Boolean(usernameCheck.message)}>
        {busy ? "Сохраняем…" : submitLabel}
      </button>
    </form>
  );
}

function AccountSection() {
  const { me, setMe, settings, setSettings } = useAuth();
  const toast = useToast();
  return (
    <>
      <AdminTestModeControl/>
      <ProfileTimezonePicker />
      <Section title="Язык интерфейса">
        <div className="language-demo" aria-label="Выбор языка (в разработке)">
          <button type="button" className="btn btn-soft">Русский</button>
          <button type="button" className="btn btn-soft">English</button>
        </div>
        <p className="muted small">Переключение языков в разработке, и может работать с ошибками. В случае, если у вас будут проблемы с переключением требуемых вам языков — просьба связаться с поддержкой для устранения проблемы.</p>
      </Section>
      <Section title="Профиль">
        <div className="settings-profile">
          <Avatar user={me} size={56} />
          <div className="grow">
            <div className="settings-profile-name">{me.display_name}</div>
            <div className="muted small">@{me.username}</div>
          </div>
          <Link className="btn btn-soft" to={`/u/${me.username}`}>
            Изменить имя и фото
          </Link>
        </div>
      </Section>
      <Section title="Имя пользователя" hint="Используется в адресе профиля и для входа. Старые ссылки на профиль перестанут работать.">
        <SmallForm
          key={settings.username}
          submitLabel="Сменить имя"
          fields={[{ name: "username", label: "Новое имя", initial: settings.username, keep: true, maxLength: 32, hint: "Латиница, цифры и _" }]}
          onSubmit={async ({ username }) => {
            const s = await api.changeUsername(username.trim());
            setSettings(s);
            setMe({ ...me, username: s.username });
            toast("Имя пользователя изменено");
          }}
        />
      </Section>
      <Section title="Почта" hint="На неё приходят коды для входа и восстановления пароля. Новую почту нужно подтвердить кодом из письма.">
        <EmailChange />
      </Section>
    </>
  );
}

function EmailChange() {
  const { me, setMe, settings, setSettings } = useAuth();
  const toast = useToast();
  const [email, setEmail] = useState(settings.email || "");
  const [password, setPassword] = useState("");
  const [sent, setSent] = useState(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function run(fn) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (!settings.has_password) {
    return (
      <p className="muted">
        Текущая почта: <b>{settings.email || "не указана"}</b>. Чтобы сменить её, сначала{" "}
        <Link to="/forgot">задайте пароль</Link> — вы входите через Google.
      </p>
    );
  }

  if (sent) {
    return (
      <form
        className="edit-form compact"
        onSubmit={(e) => {
          e.preventDefault();
          run(async () => {
            const s = await api.changeEmail(email.trim(), code);
            setSettings(s);
            setMe({ ...me, email: s.email });
            setSent(null);
            setPassword("");
            setCode("");
            toast("Почта изменена");
          });
        }}
      >
        <p className="muted small">
          Код отправлен на <b>{email}</b>.
        </p>
        <DevCodeHint code={sent.dev_code} onUse={setCode} />
        <CodeInput value={code} onChange={setCode} />
        {error && <div className="alert alert-error">{error}</div>}
        <div className="row-gap">
          <button className="btn btn-primary" disabled={busy || code.length !== 6}>
            Подтвердить
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => setSent(null)}>
            Отмена
          </button>
        </div>
      </form>
    );
  }

  return (
    <form
      className="edit-form compact"
      onSubmit={(e) => {
        e.preventDefault();
        run(async () => setSent(await api.changeEmailStart(email.trim(), password)));
      }}
    >
      <p className="muted small">
        {settings.email ? <>Сейчас указана: <b>{settings.email}</b>.</> : "Почта не указана — аккаунт анонимный."}{" "}
        Почта необязательна: она нужна только для входа и восстановления и никому не показывается.
      </p>
      <label className="field">
        <span className="field-label">{settings.email ? "Новая почта" : "Почта (по желанию)"}</span>
        <input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
      </label>
      <div className="field">
        <span className="field-label">Текущий пароль</span>
        <PasswordInput required value={password} onChange={setPassword} />
      </div>
      {error && <div className="alert alert-error">{error}</div>}
      <button className="btn btn-primary self-start" disabled={busy || email.trim() === settings.email}>
        Получить код
      </button>
      {settings.email && (
        <button
          type="button"
          className="btn btn-ghost self-start danger-text"
          disabled={busy || !password}
          onClick={() =>
            run(async () => {
              if (!window.confirm("Убрать почту? Восстановить пароль по почте будет нельзя — только по коду восстановления.")) return;
              const s = await api.removeEmail(password);
              setSettings(s);
              setMe({ ...me, email: null });
              setEmail("");
              setPassword("");
              toast("Почта удалена");
            })
          }
        >
          Убрать почту (нужен пароль)
        </button>
      )}
    </form>
  );
}

// ---------- Анкета ----------

function AudienceSelect({ value, onChange, label }) {
  return (
    <select className="input input-sm audience-select" value={value} aria-label={label} onChange={(e) => onChange(e.target.value)}>
      {AUDIENCE.map(([v, text]) => (
        <option key={v} value={v}>
          {v === "everyone" ? "Видят все" : v === "nobody" ? "Только я" : `Видят: ${text.toLowerCase()}`}
        </option>
      ))}
    </select>
  );
}

function ProfileFieldsSection() {
  const { me } = useAuth();
  const toast = useToast();
  const [schema, setSchema] = useState(null);
  const [values, setValues] = useState({}); // key → { value, visibility }
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    Promise.all([api.profileFieldsSchema(), api.profileFields()])
      .then(([defs, fields]) => {
        setSchema(defs);
        const filled = Object.fromEntries(fields.map((f) => [f.key, { value: f.value, visibility: f.visibility }]));
        setValues(
          Object.fromEntries(defs.map((d) => [d.key, filled[d.key] || { value: "", visibility: d.default_visibility }]))
        );
      })
      .catch((e) => toast(e.message));
  }, [toast]);

  const update = (key, patch) => {
    setValues((v) => ({ ...v, [key]: { ...v[key], ...patch } }));
    setDirty(true);
  };

  async function save(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.saveProfileFields(Object.entries(values).map(([key, f]) => ({ key, ...f })));
      setDirty(false);
      toast("Анкета сохранена");
    } catch (err) {
      toast(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!schema) return <div className="spinner" />;
  return (
    <Section
      title="Анкета"
      hint="Всё необязательно. Для каждого пункта выберите, кто его видит. Ответы хранятся на сервере в зашифрованном виде."
    >
      <form className="profile-fields" onSubmit={save}>
        {schema.map((d) => (
          <div key={d.key} className="profile-field">
            <label className="field-label" htmlFor={`pf-${d.key}`}>
              {d.label}
            </label>
            <div className="profile-field-row">
              <input
                id={`pf-${d.key}`}
                className="input"
                maxLength={d.max_length}
                placeholder={d.placeholder}
                value={values[d.key].value}
                onChange={(e) => update(d.key, { value: e.target.value })}
              />
              <AudienceSelect label={`Кто видит: ${d.label}`} value={values[d.key].visibility} onChange={(v) => update(d.key, { visibility: v })} />
            </div>
          </div>
        ))}
        <p className="muted small">
          Совет: ответы вроде клички питомца или любимой еды часто используют как «секретные вопросы» на других
          сайтах. Не открывайте их всем и не используйте такие ответы для восстановления паролей.
        </p>
        <div className="row-gap">
          <button className="btn btn-primary" disabled={busy || !dirty}>
            {busy ? "Сохраняем…" : "Сохранить анкету"}
          </button>
          <Link to={`/u/${me.username}`} className="btn btn-ghost">
            Посмотреть профиль
          </Link>
        </div>
      </form>
    </Section>
  );
}

// ---------- Приватность ----------

function CloseFriends() {
  const { me } = useAuth();
  const toast = useToast();
  const [list, setList] = useState(null);
  const [adding, setAdding] = useState([]);

  useEffect(() => {
    api.closeFriends().then(setList).catch((e) => toast(e.message));
  }, [toast]);

  async function add(users) {
    setAdding([]);
    for (const u of users) {
      try {
        await api.addCloseFriend(u.username);
        setList((l) => (l.some((x) => x.id === u.id) ? l : [u, ...l]));
      } catch (e) {
        toast(e.message);
      }
    }
  }

  async function remove(u) {
    try {
      await api.removeCloseFriend(u.username);
      setList((l) => l.filter((x) => x.id !== u.id));
    } catch (e) {
      toast(e.message);
    }
  }

  return (
    <Section
      title="Близкие"
      hint="Только вы видите этот список. Люди в нём не узнают, что их добавили, — им просто откроется то, что вы показываете близким."
    >
      <UserPicker selected={adding} onChange={(users) => add(users)} exclude={[me.id, ...(list || []).map((u) => u.id)]} />
      {list === null && <div className="spinner" />}
      {list?.length === 0 && <p className="muted">Пока никого.</p>}
      <ul className="member-list flush">
        {list?.map((u) => (
          <li key={u.id} className="member">
            <Link to={`/u/${u.username}`} className="member-user">
              <Avatar user={u} size={40} />
              <div>
                <div className="name"><UserName user={u} /></div>
                <div className="handle">@{u.username}</div>
              </div>
            </Link>
            <button className="btn btn-soft btn-sm" onClick={() => remove(u)}>
              Убрать
            </button>
          </li>
        ))}
      </ul>
    </Section>
  );
}

// Вверху «Приватности»: чем отличаются аккаунты и что о вас известно прямо сейчас
function PrivacyOverview() {
  const { me, setMe, settings, setSettings } = useAuth();
  const toast = useToast();
  const [summary, setSummary] = useState(null);
  const [busy, setBusy] = useState(false);
  const stamp = JSON.stringify([settings.profile_visibility, settings.posts_visibility, settings.achievements_visibility, settings.searchable, settings.show_online, settings.email]);

  useEffect(() => {
    api.privacySummary().then(setSummary).catch(() => {});
  }, [stamp]);

  async function pick(mode) {
    if (mode === summary?.mode) return;
    const text =
      mode === "private"
        ? "Сделать аккаунт приватным? Профиль, записи и анкета будут скрыты, вас не найдут в поиске."
        : "Сделать аккаунт публичным? Профиль, записи и «в сети» станут видны всем, вас смогут найти в поиске.";
    if (!window.confirm(text)) return;
    setBusy(true);
    try {
      const s = await api.setPrivacyMode({ mode });
      setSettings(s);
      toast(mode === "private" ? "Аккаунт стал приватным" : "Аккаунт стал публичным");
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  const modeText = { private: "Приватный", public: "Публичный", custom: "Свои настройки" }[summary?.mode] || "…";
  return (
    <Section title="Приватный и публичный аккаунт" hint={ANON_PROMISE}>
      <PrivacyCompare value={summary?.mode} onPick={busy ? undefined : pick} />
      {summary && (
        <div className="privacy-status">
          <div>
            Сейчас: <b>{modeText}</b>
            {summary.anonymous && <span className="chip chip-sm"> вы полностью анонимны</span>}
          </div>
          <div>
            <b>Вы указали:</b>{" "}
            {summary.provided.length ? summary.provided.join("; ") : "ничего — личных данных у нас нет"}
          </div>
          <div>
            <b>Видно всем:</b> {summary.public.join("; ")}
          </div>
          <Link to="/privacy-policy" className="small">Политика конфиденциальности</Link>
        </div>
      )}
    </Section>
  );
}

function PrivacySection() {
  const { settings } = useAuth();
  const save = useSaveSetting();
  return (
    <>
      <PrivacyOverview />
      <Section title="Кто что видит" hint={AUDIENCE_HINT}>
        <Choice
          label="Мой профиль"
          hint="Остальные увидят только имя, фото и надпись «Профиль закрыт» — без «О себе», анкеты, подписчиков и записей."
          value={settings.profile_visibility}
          options={AUDIENCE}
          onChange={(v) => save({ profile_visibility: v })}
        />
        <Choice
          label="Мои записи"
          hint="Записи на личной стене. Посты в сообществах видны всем."
          value={settings.posts_visibility}
          options={AUDIENCE}
          onChange={(v) => save({ posts_visibility: v })}
        />
        <Choice label="Достижения в профиле" hint="Кому видны закреплённые достижения активностей и игр. Полный журнал всегда личный." value={settings.achievements_visibility} options={AUDIENCE} onChange={v=>save({achievements_visibility:v})}/>
        <Switch
          label="Показывать «в сети»"
          hint="Если выключить, никто не увидит, что вы в сети и когда заходили."
          checked={settings.show_online}
          onChange={(v) => save({ show_online: v })}
        />
        <Switch
          label="Отчёты о прочтении"
          hint="Если выключить, собеседники не увидят «прочитано», а вы — их отметки."
          checked={settings.read_receipts}
          onChange={(v) => save({ read_receipts: v })}
        />
        <Switch
          label="Находить меня в поиске"
          hint="Если выключить, вас найдут только по точному @имени."
          checked={settings.searchable}
          onChange={(v) => save({ searchable: v })}
        />
        <Switch
          label="Показывать меня в «Возможно знакомы»"
          hint="Друзьям ваших друзей мы предложим познакомиться с вами. Выключено, пока вы сами не разрешите."
          checked={Boolean(settings.discoverable)}
          onChange={(v) => save({ discoverable: v })}
        />
      </Section>
      <Section title="Кто может со мной связаться">
        <Choice
          label="Личные сообщения"
          value={settings.messages_from}
          options={[["everyone", "Все"], ["following", "Мои подписки"], ["nobody", "Никто"]]}
          onChange={(v) => save({ messages_from: v })}
        />
        <Choice
          label="Кто может отмечать меня"
          hint="Отметки вида @имя в публикациях и обсуждениях."
          value={settings.mentions_from || "friends"}
          options={[["everyone", "Все"], ["friends", "Друзья"], ["nobody", "Никто"]]}
          onChange={(v) => save({ mentions_from: v })}
        />
        <Choice
          label="Комментарии к моим записям"
          value={settings.comments_from}
          options={[["everyone", "Все"], ["followers", "Подписчики"], ["nobody", "Никто"]]}
          onChange={(v) => save({ comments_from: v })}
        />
      </Section>
      <CloseFriends />
    </>
  );
}

// ---------- Уведомления ----------

function NotificationsSection() {
  const { settings } = useAuth();
  const save = useSaveSetting();
  const toast = useToast();
  const supported = "Notification" in window;
  const [permission, setPermission] = useState(supported ? Notification.permission : "denied");

  async function toggleDesktop(on) {
    if (on && supported && Notification.permission !== "granted") {
      const result = await Notification.requestPermission();
      setPermission(result);
      if (result !== "granted") {
        toast("Браузер не разрешил уведомления — включите их в настройках сайта");
        return;
      }
    }
    save({ desktop_notifications: on });
  }

  return (
    <>
      <DeviceSection />
      <Section title="В колокольчике" hint="О чём сообщать в уведомлениях сайта.">
        <Switch label="Оценки моих записей" checked={settings.notify_likes} onChange={(v) => save({ notify_likes: v })} />
        <Switch label="Комментарии" checked={settings.notify_comments} onChange={(v) => save({ notify_comments: v })} />
        <Switch label="Новые подписчики" checked={settings.notify_follows} onChange={(v) => save({ notify_follows: v })} />
        <Switch label="Репосты моих записей" checked={settings.notify_reposts} onChange={(v) => save({ notify_reposts: v })} />
      </Section>
      <Section title="Сообщения">
        <Switch
          label="Всплывающие уведомления, пока сайт открыт"
          hint={
            !supported
              ? "Этот браузер не поддерживает уведомления."
              : permission === "denied"
              ? "Браузер запретил уведомления для сайта — разрешите их в настройках сайта."
              : "О новых сообщениях, когда вкладка свёрнута. Чаты «без звука» не беспокоят."
          }
          checked={settings.desktop_notifications && permission === "granted"}
          disabled={!supported}
          onChange={toggleDesktop}
        />
      </Section>
    </>
  );
}

// ---------- Приложение и push на этом устройстве ----------

function DeviceSection() {
  const { settings } = useAuth();
  const save = useSaveSetting();
  const toast = useToast();
  const install = useInstall();
  const [subscribed, setSubscribed] = useState(null); // null — ещё проверяем
  const [busy, setBusy] = useState(false);
  const supported = pushSupported();
  const needsInstall = isIOS && !isStandalone();

  useEffect(() => {
    if (!supported) return setSubscribed(false);
    currentSubscription()
      .then((sub) => setSubscribed(Boolean(sub) && (isAndroidApp() || Notification.permission === "granted")))
      .catch(() => setSubscribed(false));
  }, [supported]);

  async function toggle(on) {
    setBusy(true);
    try {
      if (on) {
        await enablePush();
        toast("Уведомления включены на этом устройстве");
      } else {
        await disablePush();
        toast("Уведомления на этом устройстве выключены");
      }
      setSubscribed(on);
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  let pushHint = "О новых сообщениях и событиях, даже когда приложение закрыто. Чаты «без звука» не беспокоят.";
  if (isAndroidApp()) pushHint = "Android push сообщений, событий и обновлений Roost доставляются через Google Firebase. Требуются Google Play Services и разрешение Android. При включённом показе текста через Firebase передаются имя автора, фрагмент обычного сообщения или комментария и путь публичной аватарки. Секретные сообщения приходят без содержимого.";
  else if (!supported) pushHint = "Этот браузер не умеет получать push-уведомления. Попробуйте Chrome, Яндекс Браузер, Firefox или Safari.";
  else if (needsInstall) pushHint = "На iPhone уведомления работают только в установленном приложении — сначала добавьте его на экран «Домой» (см. выше).";
  else if (!isAndroidApp() && Notification.permission === "denied") pushHint = "Браузер запретил уведомления для этого сайта. Разрешите их в настройках сайта (значок замка в адресной строке).";

  return (
    <>
      <Section title="Приложение на телефоне" hint="Выберите веб-приложение PWA или отдельный установочный файл для Android.">
        {isAndroidApp() ? (
          <p className="muted">✓ Вы открыли Android-приложение Roost.</p>
        ) : install.installed ? (
          <p className="muted">✓ Вы открыли установленное приложение.</p>
        ) : install.canPrompt ? (
          <button
            className="btn btn-primary self-start"
            onClick={async () => (await install.prompt()) && toast("Приложение установлено")}
          >
            Установить веб-приложение (PWA)
          </button>
        ) : isIOS ? (
          <ol className="install-steps">
            <li>Откройте сайт в <b>Safari</b>.</li>
            <li>Нажмите «Поделиться» <span className="muted">(квадрат со стрелкой вверх)</span>.</li>
            <li>Выберите <b>«На экран „Домой“»</b> и нажмите «Добавить».</li>
          </ol>
        ) : (
          <p className="muted">
            Откройте меню браузера (⋮) и выберите «Установить приложение» или «Добавить на главный экран».
            На компьютере в Chrome и Яндекс Браузере — значок установки в адресной строке.
          </p>
        )}
        {!isAndroidApp() && (
          <>
            <a className="btn btn-soft self-start" href="/android/roost-beta.apk" download="Roost.beta.apk">Скачать для Android (.apk, beta)</a>
            <p className="muted small">Android 7+. Тестовая сборка использует тот же аккаунт и сервер. Вход выполняется отдельно. Push можно включить после входа. Android может попросить разрешить установку из браузера.</p>
          </>
        )}
      </Section>
      <Section title="Push-уведомления на этом устройстве">
        <Switch
          label="Получать уведомления"
          hint={pushHint}
          checked={Boolean(subscribed)}
          disabled={!supported || needsInstall || busy || subscribed === null}
          onChange={toggle}
        />
        <Switch
          label="Показывать текст сообщения"
          hint="Если выключить, на экране блокировки будет только «Новое сообщение». Действует на всех устройствах."
          checked={settings.push_preview}
          onChange={(v) => save({ push_preview: v })}
        />
        {subscribed && (
          <button
            className="btn btn-soft self-start"
            onClick={() =>
              api
                .pushTest()
                .then(() => toast("Отправили — уведомление появится через пару секунд"))
                .catch((e) => toast(e.message))
            }
          >
            Прислать проверочное уведомление
          </button>
        )}
      </Section>
    </>
  );
}

// ---------- Чёрный список ----------

function BlocksSection() {
  const toast = useToast();
  const [users, setUsers] = useState(null);
  useEffect(() => {
    api.blocks().then(setUsers).catch((e) => toast(e.message));
  }, [toast]);

  async function unblock(u) {
    try {
      await api.unblock(u.username);
      setUsers((list) => list.filter((x) => x.id !== u.id));
      toast(`${u.display_name} разблокирован(а)`);
    } catch (e) {
      toast(e.message);
    }
  }

  return (
    <Section
      title="Чёрный список"
      hint="Заблокированные не видят ваши записи, не могут писать, комментировать и подписываться. Заблокировать можно в профиле человека или в настройках чата."
    >
      {users === null && <div className="spinner" />}
      {users?.length === 0 && <p className="muted">Список пуст.</p>}
      <ul className="member-list flush">
        {users?.map((u) => (
          <li key={u.id} className="member">
            <Link to={`/u/${u.username}`} className="member-user">
              <Avatar user={u} size={40} />
              <div>
                <div className="name"><UserName user={u} /></div>
                <div className="handle">@{u.username}</div>
              </div>
            </Link>
            <button className="btn btn-soft btn-sm" onClick={() => unblock(u)}>
              Разблокировать
            </button>
          </li>
        ))}
      </ul>
    </Section>
  );
}

// ---------- Рекомендации ----------

function RecommendationsSection() {
  const { settings } = useAuth();
  const save = useSaveSetting();
  const toast = useToast();
  const [hidden, setHidden] = useState(null);

  const load = useCallback(() => {
    api.recHidden().then(setHidden).catch((e) => toast(e.message));
  }, [toast]);
  useEffect(load, [load]);

  async function unhide(item) {
    await api.recUnhide(item.id).catch((e) => toast(e.message));
    setHidden((list) => list.filter((x) => x.id !== item.id));
  }

  async function reset() {
    if (!window.confirm("Сбросить рекомендации? Забудем, что вы уже видели, отметки «Не интересно» и скрытых авторов.")) return;
    try {
      await api.recReset();
      setHidden([]);
      toast("Рекомендации начнутся с чистого листа");
    } catch (e) {
      toast(e.message);
    }
  }

  return (
    <>
      <Section
        title="Что рекомендовать"
        hint="Рекомендации подбираются по вашим лайкам и комментариям, по тому, что нравится людям, на которых вы подписаны, и по вашим отметкам «Не интересно»."
      >
        <Switch label="Записи людей" checked={settings.rec_people} onChange={(v) => save({ rec_people: v })} />
        <Switch label="Записи сообществ и каналов" checked={settings.rec_communities} onChange={(v) => save({ rec_communities: v })} />
      </Section>
      <Section title="Скрытые из рекомендаций" hint="Скрыть автора или сообщество можно в меню «⋯» у записи во вкладке «Рекомендации».">
        {hidden === null && <div className="spinner" />}
        {hidden?.length === 0 && <p className="muted">Никого не скрыто.</p>}
        <ul className="member-list flush">
          {hidden?.map((item) => {
            const who = item.author
              ? { user: item.author, link: `/u/${item.author.username}`, name: item.author.display_name }
              : { user: { avatar_url: item.community.avatar_url, display_name: item.community.name }, link: `/c/${item.community.slug}`, name: item.community.name };
            return (
              <li key={item.id} className="member">
                <Link to={who.link} className="member-user">
                  <Avatar user={who.user} size={40} />
                  <div className="name">{who.name}</div>
                </Link>
                <button className="btn btn-soft btn-sm" onClick={() => unhide(item)}>
                  Показывать снова
                </button>
              </li>
            );
          })}
        </ul>
      </Section>
      <Section title="Начать заново">
        <button className="btn btn-soft danger-text self-start" onClick={reset}>
          Сбросить историю рекомендаций
        </button>
      </Section>
    </>
  );
}

// ---------- Внешний вид ----------

function AppearanceSection() {
  const { settings } = useAuth();
  const { appearanceTab } = useParams();
  const save = useSaveSetting();
  const custom = appearanceTab === "customization";
  if (appearanceTab && !["general", "customization"].includes(appearanceTab)) return <Navigate to="/settings/appearance" replace />;
  return <>
    <nav className="tabs appearance-tabs" aria-label="Разделы внешнего вида">
      <NavLink to="/settings/appearance" end className={`tab ${!custom ? "active" : ""}`}>Оформление</NavLink>
      <NavLink to="/settings/appearance/customization" className={`tab ${custom ? "active" : ""}`}>Кастомизация</NavLink>
    </nav>
    {custom ? <CustomizationPanel /> : <><Section title="Тема" hint="Выбор сохраняется в аккаунте и применяется на всех ваших устройствах.">
      <Choice label="Оформление" value={settings.theme}
        options={[["system", "Как в системе"], ["light", "Светлая"], ["dark", "Тёмная"]]}
        onChange={async v => { setThemePref(v); await save({ theme: v }); }} />
    </Section><AppearancePanel /></>}
  </>;
}

// ---------- Безопасность ----------

function PasswordChange() {
  const { me, settings, replaceToken } = useAuth();
  const toast = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const who = { username: me.username, email: me.email || "", displayName: me.display_name };

  if (!settings.has_password) {
    return (
      <div className="edit-form compact">
        <p className="muted">У аккаунта нет пароля — вы входите через Google. Пароль нужен, чтобы входить без Google, менять почту и удалять аккаунт.</p>
        <Link to="/forgot" className="btn btn-primary self-start">
          Задать пароль
        </Link>
      </div>
    );
  }

  async function submit(e) {
    e.preventDefault();
    if (!passwordOk(next, who)) return setError("Новый пароль не подходит — посмотрите подсказки");
    setBusy(true);
    setError(null);
    try {
      const { access_token } = await api.changePassword(current, next);
      replaceToken(access_token);
      setCurrent("");
      setNext("");
      toast("Пароль изменён");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="edit-form compact" onSubmit={submit}>
      <div className="field">
        <span className="field-label">Текущий пароль</span>
        <PasswordInput required value={current} onChange={setCurrent} />
      </div>
      <NewPasswordField label="Новый пароль" value={next} onChange={setNext} who={who} />
      {error && <div className="alert alert-error">{error}</div>}
      <div className="row-gap">
        <button className="btn btn-primary" disabled={busy}>
          {busy ? "Сохраняем…" : "Сменить пароль"}
        </button>
        <Link to="/forgot" className="btn btn-ghost">
          Не помню текущий
        </Link>
      </div>
    </form>
  );
}

function RecoveryPanel() {
  const toast = useToast();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState(null);
  const [busy, setBusy] = useState(false);
  if (code) return <RecoveryCode code={code} doneLabel="Готово" onDone={() => setCode(null)} />;
  return (
    <form
      className="edit-form compact"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        try {
          setCode((await api.newRecoveryCode(password)).recovery_code);
          setPassword("");
        } catch (err) {
          toast(err.message);
        } finally {
          setBusy(false);
        }
      }}
    >
      <div className="field">
        <span className="field-label">Текущий пароль</span>
        <PasswordInput required value={password} onChange={setPassword} />
      </div>
      <button className="btn btn-soft self-start" disabled={busy}>Выпустить новый код</button>
    </form>
  );
}

function SecuritySection() {
  const { replaceToken, logout } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();

  return (
    <>
      <Section title="Пароль" hint="После смены пароля вы выйдете на всех других устройствах.">
        <PasswordChange />
      </Section>
      <Section title="Код восстановления" hint="Нужен, чтобы вернуть доступ, если вы забыли пароль, а почты в аккаунте нет. Новый код делает старый недействительным.">
        <RecoveryPanel />
      </Section>
      <Section title="Сеансы" hint="Если вы входили с чужого устройства или потеряли телефон.">
        <button
          className="btn btn-soft self-start"
          onClick={async () => {
            try {
              const { access_token } = await api.logoutAll();
              replaceToken(access_token);
              toast("Вы вышли на всех других устройствах");
            } catch (e) {
              toast(e.message);
            }
          }}
        >
          Выйти на всех других устройствах
        </button>
      </Section>
      <Section title="Удаление аккаунта" hint="Будут удалены профиль, записи, комментарии, сообщения и подписки. Это действие нельзя отменить.">
        <SmallForm
          submitLabel="Удалить аккаунт навсегда"
          fields={[{ name: "password", label: "Пароль для подтверждения", type: "password", autoComplete: "current-password" }]}
          onSubmit={async ({ password }) => {
            if (!window.confirm("Точно удалить аккаунт? Восстановить его будет невозможно.")) return;
            const result = await api.deleteAccount(password);
            if (result?.receipt) window.alert(`Аккаунт удалён. Сохраните номер квитанции: ${result.receipt}`);
            logout();
            navigate("/login", { replace: true });
          }}
        />
      </Section>
    </>
  );
}

function DataSection() {
  const toast = useToast();
  const [busy, setBusy] = useState(null);

  async function download(scope) {
    setBusy(scope);
    try {
      await downloadMyData(scope);
      toast("Файл скачан");
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <Section
        title="Скачать мои данные"
        hint="Файл JSON, который можно открыть любым текстовым редактором или перенести в другой сервис."
      >
        <div className="data-export">
          <div>
            <b>Всё, что мы о вас храним</b>
            <p className="muted small">
              Аккаунт и настройки, анкета, ваши записи и комментарии, ваши сообщения, подписки, чёрный список, личные
              заметки, напоминания и записи модерации по вашему аккаунту. Чужие данные не включаются: в переписке
              только то, что написали вы. Секретные чаты в файле не прочитать — сервер хранит их только в зашифрованном виде.
            </p>
            <button className="btn btn-primary" disabled={busy !== null} onClick={() => download("all")}>
              {busy === "all" ? "Готовим файл…" : "Скачать всё"}
            </button>
          </div>
          <div>
            <b>Только открытое</b>
            <p className="muted small">
              То, что видно всем пользователям: открытая часть профиля и записи, доступные каждому. Приватные данные не
              попадают в этот файл.
            </p>
            <button className="btn btn-soft" disabled={busy !== null} onClick={() => download("public")}>
              {busy === "public" ? "Готовим файл…" : "Скачать открытое"}
            </button>
          </div>
        </div>
      </Section>
      <Section title="Другие права на ваши данные" hint="Подробности — в политике конфиденциальности (последняя вкладка настроек).">
        <ul className="data-rights">
          <li>Исправить данные — «Профиль» и «Анкета».</li>
          <li>Убрать почту и отозвать согласие — «Аккаунт», «Анкета», «Уведомления».</li>
          <li>Удалить аккаунт — «Безопасность»; резервные копии очищаются отдельно по регламенту.</li>
          <li>Вопрос или возражение по обработке данных — чат поддержки Roost.</li>
        </ul>
      </Section>
      <PrivacyRequests />
    </>
  );
}

function PolicySection() {
  return (
    <section className="card settings-section">
      <PolicyContent embedded />
    </section>
  );
}

const CONTENT = {
  account: AccountSection,
  profile: ProfileFieldsSection,
  privacy: PrivacySection,
  notifications: NotificationsSection,
  blocks: BlocksSection,
  recommendations: RecommendationsSection,
  appearance: AppearanceSection,
  security: SecuritySection,
  data: DataSection,
  policy: PolicySection,
};

export default function SettingsPage() {
  const { section, appearanceTab } = useParams();
  const { settings } = useAuth();
  const current = section || "account"; // на компьютере без раздела — «Аккаунт»
  const Content = CONTENT[current];
  if (appearanceTab && current !== "appearance") return <Navigate to={`/settings/${current}`} replace />;
  if (!Content) return <Navigate to="/settings" replace />;
  const title = SECTIONS.find(([key]) => key === current)?.[1];

  // На телефоне: /settings — список разделов, /settings/раздел — только раздел с «Назад»
  return (
    <div className={`settings-layout ${section ? "has-section" : "no-section"}`}>
      <nav className="card settings-nav">
        <h2>Настройки</h2>
        {SECTIONS.map(([key, name, Icon]) => (
          <NavLink key={key} to={`/settings/${key}`} className={key === current ? "active" : ""}>
            <Icon size={18} /> <span className="grow">{name}</span>
            <ChevronRightIcon size={18} className="settings-nav-chevron" />
          </NavLink>
        ))}
      </nav>
      <div className="settings-content">
        <Link to="/settings" className="settings-back">
          <ChevronLeftIcon size={18} /> Настройки
        </Link>
        <h2 className="settings-title">{title}</h2>
        {settings ? <Content /> : <div className="spinner" />}
      </div>
      <footer className="settings-invite-footer"><p>Скопируйте ссылку приглашения, чтобы позвать друзей</p><InviteCopyButton label="Скопировать" /></footer>
    </div>
  );
}
