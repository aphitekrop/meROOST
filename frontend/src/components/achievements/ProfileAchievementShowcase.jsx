import { useEffect,useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api.js";
import AchievementMedal from "./AchievementMedal.jsx";
export default function ProfileAchievementShowcase({ username,own }) {
  const [items,setItems]=useState([]);
  useEffect(()=>{let alive=true;setItems([]);api.profileAchievements(username).then(r=>alive&&setItems(r.items||[])).catch(()=>{});return()=>{alive=false;};},[username]);
  if(!items.length)return own?<Link className="profile-showcase-link small" to="/settings/appearance/customization">Настроить витрину достижений</Link>:null;
  return <div className="profile-achievement-showcase" aria-label="Витрина достижений"><div>{items.map(item=><span className="profile-achievement" title={`${item.name}: ${item.description}`} key={item.code}><AchievementMedal item={item} size={36}/><span>{item.name}</span></span>)}</div>{own&&<Link className="small" to="/settings/appearance/customization">Изменить витрину</Link>}</div>;
}
