import { useEffect } from "react";
import { api } from "../../api.js";
import { useToast } from "../Toast.jsx";
const shownByUser=new Map();
export default function AchievementWatcher({ userId }) {
  const toast=useToast();
  useEffect(()=>{
    let alive=true,checking=false,timer;
    if(!shownByUser.has(userId))shownByUser.set(userId,new Set());
    const shown=shownByUser.get(userId);
    async function check(){
      if(!alive||checking||document.hidden)return;
      checking=true;
      try {
        const result=await api.achievementUpdates();
        if(alive&&result.items?.length){
          const fresh=result.items.filter(i=>!shown.has(i.code));
          await api.achievementsSeen(result.items.map(i=>i.code));
          if(alive&&fresh.length){fresh.forEach(i=>shown.add(i.code));toast(fresh.length===1?`Достижение открыто: ${fresh[0].name}`:`Открыто достижений: ${fresh.length}. Посмотрите раздел «Достижения» в профиле.`);}
        }
      } catch { /* Недоступность сервера не мешает пользоваться лентой. */ }
      finally {checking=false;}
    }
    const changed=()=>{clearTimeout(timer);timer=setTimeout(check,1800);};
    const visible=()=>{if(!document.hidden)changed();};
    changed();const interval=setInterval(check,60_000);
    window.addEventListener("roost:achievement-check",changed);document.addEventListener("visibilitychange",visible);
    return()=>{alive=false;clearInterval(interval);clearTimeout(timer);window.removeEventListener("roost:achievement-check",changed);document.removeEventListener("visibilitychange",visible);};
  },[userId,toast]);
  return null;
}
