import { useEffect,useRef,useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import Avatar from "../components/Avatar.jsx";
import UserName from "../components/UserName.jsx";
import InviteCopyButton from "../components/InviteCopyButton.jsx";
import { useToast } from "../components/Toast.jsx";

const labels={frame:"Рамка",profile:"Фон",name:"Никнейм"};
function SetPreview({set}){
 const cosmetics=Object.fromEntries(set.parts.map(p=>[p.kind,p.code]));
 const demo={username:"roost",display_name:set.name,cosmetics};
 return <article className={`card profile-card contest-set cosmetic-profile-${cosmetics.profile}`}><div className="profile-cover contest-set-cover" aria-hidden="true"/><div className="contest-set-identity"><Avatar user={demo} size={42}/><span className="contest-set-name"><UserName user={demo}/></span><small>Фон · рамка · никнейм · символ</small>{set.parts.find(p=>p.kind==="palette")&&<span className="contest-set-palette"><i style={{background:`hsl(${set.parts.find(p=>p.kind==="palette").hue} 80% 55%)`}} aria-hidden="true"/>Палитра «{set.parts.find(p=>p.kind==="palette").name}»</span>}</div></article>;
}
function RankRow({row,ownerId}){
 const self=row.user.id===ownerId;
 return <li className={`${row.place<=3?"contest-top":""} ${self?"contest-is-me":""}`} aria-current={self?"true":undefined}><strong className="contest-place">{row.place}</strong><Link to={`/u/${row.user.username}`} className="contest-person"><Avatar user={row.user} size={44}/><span className="contest-identity"><span className="contest-display-name" title={row.user.display_name||row.user.username}><UserName user={row.user}/></span><small className="contest-handle">@{row.user.username}{self&&<b className="contest-you">Вы</b>}</small></span></Link><span className="contest-points"><b>{row.score}</b><small>очков</small></span>{row.direct!==undefined&&<span className="contest-breakdown"><span>Напрямую: <b>{row.direct}</b></span><span>Второй круг: <b>{row.second}</b></span></span>}</li>;
}
export default function ContestPage(){
 const {me}=useAuth(),toast=useToast();
 const [data,setData]=useState(null),[error,setError]=useState(""),[busy,setBusy]=useState(false),[clock,setClock]=useState(Date.now());
 const [rankingOpen,setRankingOpen]=useState(false),[rulesOpen,setRulesOpen]=useState(false),[loadingAll,setLoadingAll]=useState(false);
 const shown=useRef(50);
 const offset=useRef(0),endRef=useRef(false),loading=useRef(false);
 const [setId,setSetId]=useState(""),[choices,setChoices]=useState({frame:"",profile:"",name:""});
 const [review,setReview]=useState({username:"",reason:"",exclude:true});
 async function load(append=false){
  if(loading.current)return false;
  loading.current=true;
  try{const start=Date.now();const pages=append?[await api.contest(offset.current)]:await Promise.all(Array.from({length:Math.max(1,Math.ceil(shown.current/50))},(_,n)=>api.contest(n*50)));const r={...pages[0],items:[...new Map(pages.flatMap(p=>p.items).map(i=>[i.user.id,i])).values()].sort((a,b)=>a.place-b.place),next_offset:pages.at(-1).next_offset};r.clockOffset=Date.parse(r.server_now)-(start+Date.now())/2;offset.current=r.next_offset;setData(old=>{const next=append?{...r,items:[...old.items,...r.items.filter(i=>!old.items.some(o=>o.user.id===i.user.id))]}:r;shown.current=Math.max(50,next.items.length);return next;});setError("");return true;}
  catch(e){setError(e.message);return false;}finally{loading.current=false;}
 }
 useEffect(()=>{load();const timer=setInterval(()=>setClock(Date.now()),1000);const poll=setInterval(()=>load(),30000);return()=>{clearInterval(timer);clearInterval(poll);};},[]);
 const seconds=data?Math.max(0,Math.ceil((Date.parse(data.deadline)-clock-data.clockOffset)/1000)):0;
 useEffect(()=>{if(data&&!data.ended&&seconds===0&&!endRef.current){endRef.current=true;load();}},[seconds,data?.ended]);
 async function revealRanking(){
  setRankingOpen(true);setLoadingAll(true);
  try{while(offset.current!==null){if(!await load(true))break;}}finally{setLoadingAll(false);}
 }
 async function action(fn,message){if(busy)return;setBusy(true);try{await fn();toast(message);await load();}catch(e){setError(e.message);}finally{setBusy(false);}}
 if(!data)return <section className="card contest-loading">{error||"Открываем конкурс…"}{error&&<button className="btn" onClick={()=>load()}>Повторить</button>}</section>;
 const own=data.me,place=own.place;
 const canClaim=data.ended&&place&&place<=3&&!own.choice&&own.participating&&!own.excluded;
 function prizeCodes(){return place===1?data.sets.find(s=>s.id===setId)?.parts.map(p=>p.code)||[]:(place===3?[choices.frame,choices.name]:[choices.frame,choices.profile,choices.name]);}
 const time=[Math.floor(seconds/86400),Math.floor(seconds/3600)%24,Math.floor(seconds/60)%60,seconds%60];
 return <div className="contest-page">
  <header className="card contest-banner"><span className="contest-eyebrow">КОНКУРС ПРИГЛАШЕНИЙ</span><h1>{data.ended?"Конкурс завершён":"Собирай своих в Roost"}</h1><div className="contest-countdown" role="timer" aria-label="Время до завершения конкурса">{time.map((n,i)=><div key={i}><b>{String(n).padStart(2,"0")}</b><span>{["дней","часов","минут","секунд"][i]}</span></div>)}</div><p>До 7 декабря 2026, 00:00 МСК</p>{data.ended&&<p>Итоги зафиксированы. Призёры могут выбрать награды ниже.</p>}</header>
  {error&&<p className="error" role="alert">{error}</p>}
  <section className="card contest-leaderboard"><div className="achievement-section-title"><h2>{data.ended?"Итоги":"Рейтинг участников"}</h2><button className="link-btn" onClick={()=>load()} aria-label="Обновить рейтинг">↻</button></div><p className="contest-own-status">{own.excluded?`Участие приостановлено: ${own.reason}`:!own.participating?"Вы не участвуете в конкурсе":place?`Ваше место: ${place} · ${own.score} очков`:"Пригласите первого друга, чтобы попасть в рейтинг"}</p>
   {data.items.length?<>
    <ol className="contest-ranks contest-top-five">{data.items.slice(0,5).map(row=><RankRow row={row} ownerId={me.id} key={row.user.id}/>)}</ol>
    {(data.total>5||data.items.length>5)&&<><button className="btn btn-soft contest-expand-ranking" aria-expanded={rankingOpen} aria-controls="contest-rest-ranking" disabled={loadingAll} onClick={()=>rankingOpen?setRankingOpen(false):revealRanking()}>{loadingAll?"Загружаем рейтинг…":rankingOpen?"Свернуть рейтинг":"Показать весь рейтинг"}</button><div className={`contest-rank-fold ${rankingOpen?"is-open":""}`} id="contest-rest-ranking" inert={!rankingOpen} aria-hidden={!rankingOpen}><div className="contest-fold-inner"><ol className="contest-ranks">{data.items.slice(5).map(row=><RankRow row={row} ownerId={me.id} key={row.user.id}/>)}</ol>{data.next_offset!==null&&<button className="btn btn-soft" disabled={loadingAll} onClick={revealRanking}>Загрузить оставшихся</button>}</div></div></>}
    {place&&!(rankingOpen?data.items:data.items.slice(0,5)).some(row=>row.user.id===me.id)&&<div className="contest-own-pinned"><span className="small">Ваше место</span><ol className="contest-ranks"><RankRow row={{user:me,place,score:own.score}} ownerId={me.id}/></ol></div>}
   </>:<p className="muted">Пока нет участников с приглашениями. Можно стать первым!</p>}
   <p className="small muted">Всего участников: {data.total}. Счёт обновляется каждые 30 секунд.</p>
  </section>
  <section className="card contest-rules"><h2>Правила и призы</h2><div className="contest-prizes"><article><b>1 место</b><p>Любой полный набор: фон, рамка, никнейм, символ и палитра из одной коллекции.</p></article><article><b>2 место</b><p>Фон, рамка и никнейм на выбор по отдельности, не один полный набор.</p></article><article><b>3 место</b><p>Рамка и никнейм на выбор.</p></article></div><p>За друга по личной ссылке — <b>+1 очко</b>. За друга, приглашённого им, — <b>+0,5 очка</b>. Третий круг не учитывается. Призы выдаются отдельно от достижений; limited и подарочный набор «Художник» недоступны.</p><button type="button" className="btn btn-soft contest-expand-rules" aria-expanded={rulesOpen} aria-controls="contest-full-rules" onClick={()=>setRulesOpen(!rulesOpen)}>{rulesOpen?"Свернуть правила":"Читать правила дальше"}</button><div id="contest-full-rules" className={`contest-rule-fold ${rulesOpen?"is-open":""}`} inert={!rulesOpen} aria-hidden={!rulesOpen}><div className="contest-fold-inner"><ul><li>Участвуют аккаунты Roost с приглашениями, включая сделанные до объявления конкурса. Повторный вход не считается регистрацией.</li><li>Учитываются регистрации до 7 декабря 2026, 00:00 МСК. Таймер синхронизирован со временем сервера.</li><li>При равенстве очков выше участник с большим числом прямых приглашений, затем — раньше пригласивший первого друга; при полном совпадении — раньше созданный аккаунт.</li><li>Дубли, самоприглашения и искусственные регистрации запрещены. Заблокированные аккаунты не засчитываются; администратор может исключить участника до завершения конкурса.</li><li>Публичны ваш никнейм, аватар, оформление, место и счёт. Имена приглашённых не раскрываются. Настройка скрытого счётчика в профиле не скрывает участие здесь.</li><li>«Не участвовать» скрывает вас из рейтинга, но не удаляет приглашения и достижения. До конца конкурса можно вернуться. После завершения выход не передаёт зафиксированное место другому участнику.</li><li>Приз выбирается один раз после завершения. Уже имеющиеся предметы не заменяются другим призом. Новых достижений за конкурс нет.</li></ul></div></div>{!rulesOpen&&<div className="contest-rule-preview" aria-hidden="true"><p>Участвуют аккаунты Roost с приглашениями, включая сделанные до объявления конкурса. Повторный вход не считается регистрацией.</p><p>Учитываются регистрации до 7 декабря 2026, 00:00 МСК. Таймер синхронизирован со временем сервера.</p></div>}
  <div className="contest-share"><p>Пригласите друзей по своей индивидуальной ссылке</p><InviteCopyButton label="Скопировать приглашение"/></div>
  <div className="contest-participation">{own.participating?<button className="btn btn-soft" disabled={busy} onClick={()=>{if(window.confirm("Не участвовать в конкурсе и скрыть себя из рейтинга?"))action(()=>api.contestParticipation(false),"Вы скрыты из рейтинга");}}>Не участвовать</button>:!data.ended?<button className="btn btn-primary" disabled={busy} onClick={()=>action(()=>api.contestParticipation(true),"Вы снова участвуете")}>Участвовать</button>:<span>Участие отключено</span>}</div></section>
  <section className="contest-set-section"><h2>Наборы оформления</h2><p className="muted small">Можно собрать такой вид профиля. Limited и «Художник» не участвуют.</p><div className="contest-set-grid">{data.sets.map(set=><SetPreview set={set} key={set.id}/>)}</div></section>
  {canClaim&&<section className="card contest-claim"><h2>Ваш приз за {place} место</h2>{place===1?<label>Полный набор<select className="input" value={setId} onChange={e=>setSetId(e.target.value)}><option value="">Выберите набор</option>{data.sets.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>:(place===3?["frame","name"]:["frame","profile","name"]).map(kind=><label key={kind}>{labels[kind]}<select className="input" value={choices[kind]} onChange={e=>setChoices({...choices,[kind]:e.target.value})}><option value="">Выберите предмет</option>{data.prizes.filter(i=>i.kind===kind).map(i=><option key={i.code} value={i.code}>{i.name}</option>)}</select></label>)}<button className="btn btn-primary" disabled={busy||prizeCodes().length<2||prizeCodes().some(c=>!c)} onClick={()=>{if(window.confirm("Получить выбранный приз? Изменить выбор после выдачи нельзя."))action(()=>api.contestPrize(prizeCodes()),"Приз добавлен в гардероб");}}>Получить приз</button></section>}
  {own.choice&&<section className="card contest-claim"><h2>Приз получен</h2><p>Предметы доступны в <Link to="/settings/appearance/customization">кастомизации</Link>.</p></section>}
  {data.can_admin&&!data.ended&&<section className="card contest-admin"><h2>Проверка участников · администратор</h2><form onSubmit={e=>{e.preventDefault();action(()=>api.contestExclusion(review),"Участие обновлено");}}><label>Логин<input className="input" required value={review.username} onChange={e=>setReview({...review,username:e.target.value.replace(/^@/,"")})}/></label><label>Причина<input className="input" required minLength={3} maxLength={500} value={review.reason} onChange={e=>setReview({...review,reason:e.target.value})}/></label><label><input type="checkbox" checked={review.exclude} onChange={e=>setReview({...review,exclude:e.target.checked})}/>Исключить из конкурса</label><button className="btn btn-soft" disabled={busy}>Сохранить</button></form></section>}
 </div>;
}
