import { useSearchParams } from "react-router-dom";
import CosmeticSets from "./achievements/CosmeticSets.jsx";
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
  const [params]=useSearchParams();
  const rewardLink=params.get("reward"),setLink=params.get("set"),achievementLink=params.get("achievement");
  const [data,setData]=useState(null),[journal,setJournal]=useState(null);
  const [view,setView]=useState(achievementLink?"achievements":setLink?"sets":"wardrobe"),[requested,setRequested]=useState(rewardLink);
  const [error,setError]=useState(""),[busy,setBusy]=useState(false);
  const [grant,setGrant]=useState({username:"",code:"helper_3",reason:""});
  async function load() {
    try {
      const [rewards,achievements]=await Promise.all([api.rewards(),api.achievements()]);
      setData(rewards);setJournal(achievements);
    } catch(e) {setError(e.message);}
  }
  useEffect(()=>{load();},[]);
  useEffect(()=>{if(achievementLink)setView("achievements");else if(setLink)setView("sets");else if(rewardLink){setRequested(rewardLink);setView("wardrobe");}},[achievementLink,setLink,rewardLink]);
  async function run(fn) {
    if(busy)return;
    setBusy(true);setError("");
    try {await fn();await load();} catch(e){setError(e.message);await load();}
    finally {setBusy(false);}
  }
  async function choose(kind,code) {
    await run(async()=>{const result=await api.selectReward({kind,code});setMe(old=>({...old,cosmetics:result.equipped}));if(result.appearance){setAppearance({hue:result.appearance.options.hue});setSettings(old=>({...old,appearance:result.appearance}));}});
  }
  if(!data||!journal)return <div className="card achievement-loading">{error||"Открываем коллекцию…"}{error&&<button className="btn" onClick={load}>Повторить</button>}</div>;
  const tools=data.can_moderator_badge||me.role==="admin";
  return <div className="customization-panel achievement-hub">
    <header className="achievement-hub-header"><div><h2>Оформление профиля</h2><p className="muted small">Выберите украшение и нажмите «Применить». Новые украшения открываются за достижения или приходят в подарок.</p></div><button className="link-btn" disabled={busy} onClick={()=>run(async()=>{})} aria-label="Обновить достижения">↻</button></header>
    <nav className="collection-tabs" data-tools={tools?"true":"false"} style={{"--collection-count":tools?5:4}} aria-label="Разделы коллекции">{[["wardrobe","Мои украшения"],["achievements","Достижения"],["sets","Готовые наборы"],["invites","Приглашения"],...(tools?[["tools",me.role==="admin"?"Управление":"Модерация"]]:[])].map(([id,label])=><button key={id} className={view===id?"active":""} aria-current={view===id?"page":undefined} onClick={()=>setView(id)}>{label}</button>)}</nav>
    {error&&<p className="error" role="alert">{error}</p>}
    {view==="achievements"&&<AchievementJournal journal={journal} rewards={data} busy={busy} onPin={codes=>run(()=>api.achievementShowcase(codes))} onWardrobe={code=>{setRequested(code);setView("wardrobe");}}/>}
    {view==="wardrobe"&&<Wardrobe data={data} me={me} busy={busy} choose={choose} requested={requested} onAchievements={()=>setView("achievements")}/>}
    {view==="sets"&&<CosmeticSets data={data} me={me} requested={setLink} onChoose={code=>{setRequested(code);setView("wardrobe");}}/>}
    {view==="invites"&&<>
    <section className="card reward-invites">
      <h3>Приглашения</h3>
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
        <label>Награда<select className="input" value={grant.code} onChange={e => setGrant({ ...grant, code: e.target.value })}>{data.items.filter(i => i.manual).map(i => <option key={i.code} value={i.code} disabled={["beta_founder", "beta_profile"].includes(i.code) && data.beta_closed}>{i.name} · {({profile:"профиль",frame:"рамка",name:"имя",palette:"палитра",badge:"символ"})[i.kind]}</option>)}</select></label>
        <label>Внутренняя заметка<textarea className="input" value={grant.reason} maxLength={500} required={grant.code === "helper_3"} onChange={e => setGrant({ ...grant, reason: e.target.value })} /></label>
        <button type="button" className="btn btn-soft" disabled={busy||grant.username.trim().length<3} onClick={()=>run(async()=>{await api.grantRewardSet({username:grant.username,set_id:"artist",reason:grant.reason});toast("Полный набор Художник выдан");})}>Выдать весь набор «Художник» · 5 предметов</button>
        <button className="btn btn-primary" disabled={busy || (["beta_founder", "beta_profile"].includes(grant.code) && data.beta_closed)}>Выдать</button>
      </form>
      <p className="muted small">Золотые limited выдаются отдельно только администратором. Для исходных рамки и фона beta сохранено окончательное закрытие выдачи.</p>
      <button className="btn btn-soft" disabled={busy || data.beta_closed} onClick={() => { if (window.confirm("Навсегда закрыть выдачу исходных limited (рамка и профиль)? Сначала убедитесь, что она выдана всем участникам. Отменить это действие нельзя.")) run(() => api.closeBetaRewards()); }}>{data.beta_closed ? "Выдача beta закрыта" : "Навсегда закрыть выдачу beta"}</button>
    </section>}    </>}
  </div>;
}
