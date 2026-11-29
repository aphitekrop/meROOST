import { useSearchParams } from "react-router-dom";
import { useEffect, useMemo, useRef, useState } from "react";
import AchievementMedal from "./AchievementMedal.jsx";

export default function AchievementJournal({ journal, rewards, busy, onPin, onWardrobe, kind="activity", showcaseItems=[] }) {
  const [params,setParams]=useSearchParams();
  const requested=params.get("achievement");
  useEffect(()=>{if(requested){const item=journal.items.find(i=>i.code===requested&&i.unlocked);if(item){setDetail(item);setCategory("all");setStatus("all");setQuery("");setPage(Math.floor(journal.items.indexOf(item)/12));const next=new URLSearchParams(params);next.delete("achievement");setParams(next,{replace:true});}}},[requested,journal.items,params,setParams]);
  const [category,setCategory]=useState("all");
  const [status,setStatus]=useState("all");
  const [query,setQuery]=useState("");
  const [detail,setDetail]=useState(null);
  const [page,setPage]=useState(0);
  useEffect(()=>setPage(0),[category,status,query]);
  const trigger=useRef(null),listRef=useRef(null);
  function changePage(value){
    setPage(value);
    requestAnimationFrame(()=>listRef.current?.scrollIntoView({block:"start",behavior:window.matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"}));
  }
  useEffect(()=>{
    if(!detail)return;
    const old=document.body.style.overflow;document.body.style.overflow="hidden";
    return()=>{document.body.style.overflow=old;trigger.current?.focus();};
  },[detail]);
  const owned=journal.items.filter(i=>i.unlocked);
  const items=useMemo(()=>journal.items.filter(i=>(category==="all"||i.category===category) &&
    (status==="all"||status==="earned"&&i.unlocked||status==="progress"&&!i.unlocked&&!i.secret||status==="secret"&&i.secret) &&
    `${i.name} ${i.description}`.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())),[journal,category,status,query]);
  const pages=Math.max(1,Math.ceil(items.length/12));
  const currentPage=Math.min(page,pages-1);
  const visible=items.slice(currentPage*12,currentPage*12+12);
  const rewardName=code=>{
    const item=rewards.items.find(r=>r.code===code);
    return item?`${{frame:"Рамка",profile:"Фон",name:"Имя",badge:"Символ",palette:"Палитра"}[item.kind]||"Украшение"}: ${item.name}`:"Украшение";
  };
  const pin = item => onPin(journal.showcase.includes(item.code) ? journal.showcase.filter(c=>c!==item.code) : [...journal.showcase,item.code]);
  return <div className="achievement-journal">
    {kind==="activity"&&<p className="card card-pad small">Дни активности для достижений отсчитываются с 22.11.2026 — с момента введения достижений. Ранее зафиксированные дни не засчитываются.</p>}
    <section className={`achievement-summary card profile-card cosmetic-profile-${rewards.equipped.profile||"none"} profile-base-${rewards.equipped.profile_base||"none"}`}>
      <div><span className="muted small">{kind==="games"?"Игровые достижения":"Основные достижения"}</span><strong>{journal.main_earned}<small> / {journal.main_total}</small></strong><progress value={journal.main_earned} max={journal.main_total} aria-label="Полученные основные достижения" /></div>
      {journal.secret_total>0&&<div><span className="muted small">Секретные открытия</span><strong>{journal.secret_earned}<small> / {journal.secret_total}</small></strong><span className="muted small">Условия откроются вместе с наградой</span></div>}
    </section>
    <section className="achievement-showcase-editor card">
      <div className="achievement-section-title"><h3>Витрина профиля</h3><span className="muted small">{journal.showcase.length} / 3</span></div>
      <div className="achievement-slots">{Array.from({length:3},(_,n)=>{
        const item=[...owned,...showcaseItems.filter(i=>i.unlocked)].find(i=>i.code===journal.showcase[n]);
        return item ? <button className="achievement-slot filled" key={n} disabled={busy} title="Убрать из витрины" onClick={()=>pin(item)}><AchievementMedal item={item}/><span>{item.name}</span><span aria-hidden="true">×</span></button> : <button className="achievement-slot" key={n} onClick={()=>{setStatus("earned");setCategory("all");setQuery("");}}><span aria-hidden="true">＋</span><span>Выбрать</span></button>;
      })}</div>
      <p className="muted small">В профиле видны только выбранные вами достижения. Полный журнал и прогресс доступны только вам. Три места общие для активностей и игр.</p>
    </section>
    <div className="achievement-filters">
      <input className="input" type="search" aria-label="Найти достижение" placeholder="Найти достижение" value={query} onChange={e=>setQuery(e.target.value)}/>
      <select className="input" aria-label="Категория достижений" value={category} onChange={e=>setCategory(e.target.value)}><option value="all">Все категории</option>{Object.entries(journal.categories).map(([id,label])=><option value={id} key={id}>{label}</option>)}</select>
    </div>
    <div className="achievement-filter-pills" role="group" aria-label="Статус достижений">{[["all","Все"],["progress","В процессе"],["earned","Получены"],["secret","Секретные"]].filter(([id])=>id!=="secret"||journal.secret_total>0).map(([id,label])=><button className={`btn btn-sm ${status===id?"btn-primary":"btn-soft"}`} key={id} aria-pressed={status===id} onClick={()=>setStatus(id)}>{label}</button>)}</div>
    <div className="achievement-list" ref={listRef}>{visible.map(item=><article className={`card achievement-card ${item.unlocked?"unlocked":""}`} key={item.code}>
      <AchievementMedal item={item}/>
      <div className="achievement-card-body"><div className="achievement-card-title"><h4>{item.name}</h4><span className={`achievement-rarity rarity-${item.rarity||"unknown"}`}>{item.rarity?journal.rarities[item.rarity]:"Секретное"}</span></div>
        {item.admin_visible&&<span className="achievement-admin-note">Видно администратору до получения</span>}<p className="muted small">{item.description}</p>
        {item.target!=null && <div className="achievement-progress"><progress value={item.current} max={item.target} aria-label={`Прогресс: ${item.name}`}/><span>{item.unlocked&&!item.reward_pending?"Получено":`${item.current} / ${item.target}`}</span></div>}
        {item.reward_text&&<span className="achievement-reward-caption">{item.unlocked?"Получено: ":"Получите: "}{item.reward_text}</span>}{!!item.rewards.length && <span className="achievement-reward-caption">{item.unlocked&&!item.reward_pending?"Получено: ":"Получите: "}{item.rewards.map(rewardName).join(", ")}</span>}
        {item.reward_pending&&<p className="muted small">Ранее открытое достижение сохранено. Дополнительные награды требуют выполнения текущего условия.</p>}
        <div className="achievement-actions"><button className="link-btn" onClick={e=>{trigger.current=e.currentTarget;setDetail(item);}}>Подробнее</button>{item.unlocked && <button className="link-btn" disabled={busy||(!journal.showcase.includes(item.code)&&journal.showcase.length>=3)} onClick={()=>pin(item)}>{journal.showcase.includes(item.code)?"Убрать из витрины":"В витрину"}</button>}</div>
      </div>
    </article>)}</div>
    {items.length>12 && <nav className="achievement-pages" aria-label="Страницы достижений"><button className="btn btn-soft btn-sm" disabled={currentPage===0} onClick={()=>changePage(currentPage-1)}>Назад</button><span className="muted small" aria-live="polite">{currentPage*12+1}–{Math.min((currentPage+1)*12,items.length)} из {items.length}</span><button className="btn btn-soft btn-sm" disabled={currentPage===pages-1} onClick={()=>changePage(currentPage+1)}>Следующие</button></nav>}
    {!items.length && <p className="card muted achievement-empty">Ничего не найдено. Попробуйте другую категорию или фильтр.</p>}
    {detail && <div className="achievement-modal-backdrop" onClick={()=>setDetail(null)}><section className="card achievement-dialog" role="dialog" aria-modal="true" aria-label={detail.name} onClick={e=>e.stopPropagation()} onKeyDown={e=>{
        if(e.key==="Escape")setDetail(null);
        if(e.key==="Tab"){
          const nodes=e.currentTarget.querySelectorAll("button:not([disabled]),a[href]");
          const first=nodes[0],last=nodes[nodes.length-1];
          if(e.shiftKey&&document.activeElement===first){e.preventDefault();last?.focus();}
          else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus();}
        }
      }}>
      <button className="link-btn achievement-dialog-close" autoFocus onClick={()=>setDetail(null)} aria-label="Закрыть">×</button><AchievementMedal item={detail} size={84}/><h3>{detail.name}</h3><p>{detail.description}</p>
      {detail.earned_at && <p className="muted small">Получено {new Date(detail.earned_at).toLocaleDateString("ru-RU")}</p>}
      {detail.rewards.map(code=><button className="btn btn-soft" key={code} onClick={()=>{setDetail(null);onWardrobe(code);}}>Посмотреть: {rewardName(code)}</button>)}
      {detail.reward&&<div className="achievement-detail-reward"><h4>{detail.unlocked?'Ваша награда':'Награда за достижение'}: {detail.reward.name}</h4><p>{detail.reward.description}</p>{detail.unlocked&&<button className="btn btn-soft" onClick={()=>{const code=detail.reward.code;setDetail(null);setTimeout(()=>window.dispatchEvent(new CustomEvent('roost:open-game-rewards',{detail:{code}})),0);}}>Открыть награду</button>}</div>}
      {!detail.reward&&!detail.rewards.length && detail.unlocked && <p className="muted small">Коллекционный знак можно закрепить в витрине профиля.</p>}
    </section></div>}
  </div>;
}
