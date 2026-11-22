import { useEffect } from "react";
import { api } from "../../api.js";
import { useToast } from "../Toast.jsx";
export default function AchievementWatcher({ userId }) {
  const toast=useToast();
  useEffect(()=>{
    let alive=true,checking=false,timer;
    async function check(){
      if(!alive||checking||document.hidden)return;
      checking=true;
      try {
        const result=await api.achievementUpdates();
        if(alive&&result.items?.length){
          toast(result.items.length===1?`Достижение открыто: ${result.items[0].name}`:`Открыто достижений: ${result.items.length}. Посмотрите коллекцию в «Кастомизации».`);
          await api.achievementsSeen(result.items.map(i=>i.code));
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
