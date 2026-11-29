import { useEffect,useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api.js";
import AchievementMedal from "./AchievementMedal.jsx";
export default function ProfileAchievementShowcase({username,own,cosmetics}){
  const [items,setItems]=useState([]),[loaded,setLoaded]=useState(false);
  useEffect(()=>{
    let alive=true;setItems([]);setLoaded(false);
    const refresh=()=>api.profileAchievements(username).then(r=>{if(alive){setItems(r.items||[]);setLoaded(true);}}).catch(()=>{if(alive)setLoaded(true);});
    refresh();window.addEventListener("roost:showcase-updated",refresh);
    return()=>{alive=false;window.removeEventListener("roost:showcase-updated",refresh);};
  },[username]);
  if(!loaded||(!items.length&&!own))return null;
  return <section className={`card profile-card profile-achievement-showcase cosmetic-profile-${cosmetics?.profile||"none"} profile-base-${cosmetics?.profile_base||"none"}`} aria-label="Витрина достижений">
    <div className="achievement-section-title"><h3>Достижения</h3>{own&&<Link className="small" to={`/u/${username}?tab=achievements`}>{items.length?"Изменить витрину":"Выбрать достижения"}</Link>}</div>
    <div className="profile-trophy-grid">{Array.from({length:3},(_,n)=>{
      const item=items[n];
      return <div className="profile-trophy" key={item?.code||`empty-${n}`}>
        {item?<><span className={`profile-trophy-art rarity-${item.rarity}`} title={`${item.name}: ${item.description}`}><AchievementMedal item={item} size={68}/></span><strong>{item.name}</strong></>:<>{own?<Link className="profile-trophy-art empty" to={`/u/${username}?tab=achievements`} aria-label={`Выбрать достижение ${n+1}`}><span aria-hidden="true">＋</span></Link>:<span className="profile-trophy-art empty" aria-hidden="true">✧</span>}<span className="muted small">{own?"Выбрать":"Свободно"}</span></>}
      </div>;
    })}</div>
  </section>;
}
