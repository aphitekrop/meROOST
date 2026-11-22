import { useEffect, useState } from "react";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import Avatar from "./Avatar.jsx";
import UserName from "./UserName.jsx";
import { useToast } from "./Toast.jsx";

const groups = [["frame", "Рамки аватара"], ["profile", "Оформление профиля"], ["name", "Цвет имени и @никнейма"], ["badge", "Значки"]];
const colorNames = { gold: "Золотой", rose: "Розовый", sky: "Голубой", mint: "Мятный", violet: "Фиолетовый", ruby: "Рубиновый" };
const stars = ["", "✦", "✦ ✦", "✦ ✦ ✦", "✧ LIMITED ✧"];

export default function CustomizationPanel() {
  const { me, setMe } = useAuth();
  const toast = useToast();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [grant, setGrant] = useState({ username: "", code: "helper_3", reason: "" });
  const load = () => api.rewards().then(setData).catch(e => setError(e.message));
  useEffect(() => { load(); }, []);
  async function run(fn) {
    if (busy) return;
    setBusy(true); setError("");
    try { await fn(); await load(); } catch (e) { setError(e.message); await load(); }
    finally { setBusy(false); }
  }
  async function copyInvite() {
    try {
      if (!navigator.clipboard) throw new Error("Clipboard unavailable");
      await navigator.clipboard.writeText(invite);
      toast("Ссылка скопирована");
    } catch { toast("Выделите и скопируйте ссылку"); }
  }
  async function choose(kind, code) {
    await run(async () => {
      const result = await api.selectReward({ kind, code });
      setMe(old => ({ ...old, cosmetics: result.equipped }));
    });
  }
  if (!data) return <div className="card">{error || "Загружаем награды…"}{error && <button className="btn" onClick={load}>Повторить</button>}</div>;
  const invite = `${window.location.origin}/register?invite=${encodeURIComponent(data.invite_code)}`;
  return <div className="customization-panel">
    <p className="muted">Награды для вашего профиля. Закрытые можно рассмотреть, полученные — применить или снять.</p>
    {me.role === "admin" && <p className="reward-preview-note">Режим администратора: можно примерить все украшения на своём профиле. Примерка не выдаёт награду и не открывает её другим пользователям.</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {data.can_moderator_badge && <section className="card reward-moderator">
      <h3>Знак модератора</h3>
      <div className="reward-preview"><UserName user={{ ...me, cosmetics: { moderator: "shield" } }} /></div>
      <label className="reward-check"><input type="checkbox" checked={data.equipped.moderator === "shield"} disabled={busy} onChange={e => { const code = e.target.checked ? "shield" : null; setData(old => ({ ...old, equipped: { ...old.equipped, moderator: code } })); choose("moderator", code); }} />Показывать знак рядом с именем</label>
      <p className="muted small">По умолчанию скрыт. На права модерации этот переключатель не влияет.</p>
    </section>}
    <section className="card reward-invites">
      <h3>Приглашения</h3>
      <label>Ваша ссылка<input className="input" value={invite} readOnly onFocus={e => e.target.select()} /></label>
      <button className="btn btn-soft" onClick={copyInvite}>Копировать ссылку</button>
      <p><strong>{data.progress.score}</strong> очков · напрямую: {data.progress.direct} · второй круг: {data.progress.second}</p>
      <p className="muted small">Регистрация по вашей ссылке: +1. Приглашение этим участником: +0,5. Дальнейшая цепочка не считается. Повторный вход существующего аккаунта очков не даёт.</p>
      <label className="reward-check"><input type="checkbox" checked={data.show_invite_score} disabled={busy} onChange={e => run(() => api.rewardVisibility(e.target.checked))} />Показывать очки в открытом профиле</label>
      <p className="muted small">Активных дней с {data.activity_start?.split("-").reverse().join(".")}: {data.progress.days}. Пропуски не обнуляют прогресс.</p>
    </section>
    {groups.map(([kind, title]) => <section key={kind} className="reward-section">
      <div className="reward-section-head"><h3>{title}</h3><button className="link-btn" disabled={busy || !data.equipped[kind]} onClick={() => choose(kind, null)}>Снять</button></div>
      <div className="reward-grid">{data.items.filter(i => i.kind === kind).map(item => {
        const demo = { ...me, display_name: "Ваше имя", username: "nickname", cosmetics: { [kind]: item.code, ...(kind === "badge" ? { badge_color: data.equipped.badge_color || "gold" } : {}) } };
        const selected = data.equipped[kind] === item.code;
        return <article className={`card reward-card ${selected ? "selected" : ""} ${item.limited ? "limited" : ""}`} key={item.code}>
          <div className={`reward-preview cosmetic-profile-${kind === "profile" ? item.code : "none"}`} aria-hidden="true">
            <Avatar user={demo} size={64} />
            {kind === "profile" ? <div><b>Ваше имя</b><br /><span className="small">@nickname</span><div className="reward-demo-line" /></div> : kind === "name" || kind === "badge" ? <div><UserName user={demo} /><br /><UserName user={demo} name="@nickname" /></div> : null}
          </div>
          <span className="reward-rarity">{stars[item.tier]}</span>
          <h4>{item.name}</h4>
          {item.description && <p className="muted small">{item.description}</p>}
          {item.reason && <p className="small">За помощь: {item.reason}</p>}
          <button className={`btn ${selected ? "btn-primary" : "btn-soft"}`} disabled={busy || !(item.unlocked || item.can_preview) || selected} onClick={() => choose(kind, item.code)}>{selected ? "Применено" : item.unlocked ? "Применить" : item.can_preview ? "Примерить" : "Закрыто"}</button>
        </article>;
      })}</div>
    </section>)}
    {(data.items.some(i => i.code === "invite_badge" && i.unlocked) || me.role === "admin") && <section className="card reward-color-picker">
      <h3>Цвет вашей звезды</h3>
      <div className="star-color-options">{data.badge_colors.map(color => <button key={color} className={`star-color-option badge-color-${color} ${data.equipped.badge_color === color ? "selected" : ""}`} aria-label={colorNames[color]} aria-pressed={data.equipped.badge_color === color} title={colorNames[color]} disabled={busy} onClick={() => choose("badge_color", color)}>✦</button>)}</div>
      <p className="muted small">Цвет сохраняется отдельно от рамки. Чтобы звезда была видна, примените значок «Своё окружение».</p>
    </section>}
    {me.role === "admin" && <section className="card reward-admin">
      <h3>Выдача наград · администратор</h3>
      <form onSubmit={e => { e.preventDefault(); run(async () => { await api.grantReward(grant); toast("Награда выдана"); }); }}>
        <label>Логин получателя<input className="input" required value={grant.username} maxLength={32} onChange={e => setGrant({ ...grant, username: e.target.value.replace(/^@/, "") })} /></label>
        <label>Награда<select className="input" value={grant.code} onChange={e => setGrant({ ...grant, code: e.target.value })}>{data.items.filter(i => i.manual).map(i => <option key={i.code} value={i.code} disabled={["beta_founder", "beta_profile"].includes(i.code) && data.beta_closed}>{i.name} · {i.kind === "profile" ? "профиль" : i.kind === "frame" ? "рамка" : "имя"}</option>)}</select></label>
        <label>За что выдаётся<textarea className="input" value={grant.reason} maxLength={500} required={!["beta_founder", "beta_profile"].includes(grant.code)} onChange={e => setGrant({ ...grant, reason: e.target.value })} /></label>
        <button className="btn btn-primary" disabled={busy || (["beta_founder", "beta_profile"].includes(grant.code) && data.beta_closed)}>Выдать</button>
      </form>
      <p className="muted small">Коллекция «Первый свет» выдаётся вручную участникам beta. Полученная рамка также открывает золотой профиль. Сначала выдайте всем участникам, затем навсегда закройте выдачу. Повторно открыть её из интерфейса или API нельзя.</p>
      <button className="btn btn-soft" disabled={busy || data.beta_closed} onClick={() => { if (window.confirm("Навсегда закрыть выдачу коллекции «Первый свет» (рамка и профиль)? Сначала убедитесь, что она выдана всем участникам. Отменить это действие нельзя.")) run(() => api.closeBetaRewards()); }}>{data.beta_closed ? "Выдача beta закрыта" : "Навсегда закрыть выдачу beta"}</button>
    </section>}
  </div>;
}
