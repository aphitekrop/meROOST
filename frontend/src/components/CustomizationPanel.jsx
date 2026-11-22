import { setAppearance } from "../appearance.js";
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import UserName from "./UserName.jsx";
import AchievementJournal from "./achievements/AchievementJournal.jsx";
import Wardrobe from "./achievements/Wardrobe.jsx";
import { useToast } from "./Toast.jsx";

export default function CustomizationPanel() {
  const { me,setMe,setSettings }=useAuth();
  const toast=useToast();
  const [data,setData]=useState(null),[journal,setJournal]=useState(null);
  const [view,setView]=useState("achievements"),[requested,setRequested]=useState(null);
  const [error,setError]=useState(""),[busy,setBusy]=useState(false);
  const [grant,setGrant]=useState({username:"",code:"helper_3",reason:""});
  async function load() {
    try {
      const [rewards,achievements]=await Promise.all([api.rewards(),api.achievements()]);
      setData(rewards);setJournal(achievements);
    } catch(e) {setError(e.message);}
  }
  useEffect(()=>{load();},[]);
  async function run(fn) {
    if(busy)return;
    setBusy(true);setError("");
    try {await fn();await load();} catch(e){setError(e.message);await load();}
    finally {setBusy(false);}
  }
  async function choose(kind,code) {
    await run(async()=>{const result=await api.selectReward({kind,code});setMe(old=>({...old,cosmetics:result.equipped}));if(result.appearance){setAppearance({hue:result.appearance.options.hue});setSettings(old=>({...old,appearance:result.appearance}));}});
  }
  async function copyInvite() {
    try {if(!navigator.clipboard)throw new Error();await navigator.clipboard.writeText(invite);toast("Ссылка скопирована");}
    catch {toast("Выделите и скопируйте ссылку");}
  }
  if(!data||!journal)return <div className="card achievement-loading">{error||"Открываем коллекцию…"}{error&&<button className="btn" onClick={load}>Повторить</button>}</div>;
  const invite=`${window.location.origin}/register?invite=${encodeURIComponent(data.invite_code)}`;
  const tools=data.can_moderator_badge||me.role==="admin";
  return <div className="customization-panel achievement-hub">
    <header className="achievement-hub-header"><div><h2>Ваша коллекция</h2><p className="muted small">Открывайте достижения, выбирайте украшения, собирайте своих.</p></div><button className="link-btn" disabled={busy} onClick={()=>run(async()=>{})} aria-label="Обновить достижения">↻</button></header>
    <nav className="collection-tabs" data-tools={tools?"true":"false"} style={{"--collection-count":tools?4:3}} aria-label="Разделы коллекции">{[["achievements","Достижения"],["wardrobe","Гардероб"],["invites","Приглашения"],...(tools?[["tools",me.role==="admin"?"Управление":"Модерация"]]:[])].map(([id,label])=><button key={id} className={view===id?"active":""} aria-current={view===id?"page":undefined} onClick={()=>setView(id)}>{label}</button>)}</nav>
    {error&&<p className="error" role="alert">{error}</p>}
    {view==="achievements"&&<AchievementJournal journal={journal} rewards={data} busy={busy} onPin={codes=>run(()=>api.achievementShowcase(codes))} onWardrobe={code=>{setRequested(code);setView("wardrobe");}}/>}
    {view==="wardrobe"&&<Wardrobe data={data} me={me} busy={busy} choose={choose} requested={requested}/>}
    {view==="invites"&&<>
    <section className="card reward-invites">
      <h3>Приглашения</h3>
      <label>Ваша ссылка<input className="input" value={invite} readOnly onFocus={e => e.target.select()} /></label>
      <button className="btn btn-soft" onClick={copyInvite}>Копировать ссылку</button>
      <p><strong>{data.progress.score}</strong> очков · напрямую: {data.progress.direct} · второй круг: {data.progress.second}</p>
      <p className="muted small">Регистрация по вашей ссылке: +1. Приглашение этим участником: +0,5. Дальнейшая цепочка не считается. Повторный вход существующего аккаунта очков не даёт.</p>
      <label className="reward-check"><input type="checkbox" checked={data.show_invite_score} disabled={busy} onChange={e => run(() => api.rewardVisibility(e.target.checked))} />Показывать очки в открытом профиле</label>
      <p className="muted small">Активных дней с {data.activity_start?.split("-").reverse().join(".")}: {data.progress.days}. Пропуски не обнуляют прогресс.</p>
    </section>
    </>}
    {view==="tools"&&<>
    {data.can_moderator_badge && <section className="card reward-moderator">
      <h3>Знак модератора</h3>
      <div className="reward-preview"><UserName user={{ ...me, cosmetics: { moderator: "shield" } }} /></div>
      <label className="reward-check"><input type="checkbox" checked={data.equipped.moderator === "shield"} disabled={busy} onChange={e => { const code = e.target.checked ? "shield" : null; setData(old => ({ ...old, equipped: { ...old.equipped, moderator: code } })); choose("moderator", code); }} />Показывать знак рядом с именем</label>
      <p className="muted small">По умолчанию скрыт. На права модерации этот переключатель не влияет.</p>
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
    </section>}    </>}
  </div>;
}
