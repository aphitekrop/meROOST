import { useState } from "react";
import { useAuth } from "../auth.jsx";
import { api } from "../api.js";
import { useToast } from "./Toast.jsx";
const colors=[[null,"Обычный"],["sky","Небо"],["lavender","Лаванда"],["mint","Мята"],["peach","Персик"],["slate","Графит"],["rose","Роза"]];
export default function ProfileBasePicker() {
 const {me,setMe}=useAuth();const toast=useToast();const [busy,setBusy]=useState(false);
 async function choose(code){setBusy(true);try{const r=await api.selectReward({kind:"profile_base",code});setMe(old=>({...old,cosmetics:r.equipped}));toast("Заливка профиля сохранена");}catch(e){toast(e.message);}finally{setBusy(false);}}
 return <section className="profile-base-picker"><h4>Базовая заливка профиля</h4><p className="muted small">Бесплатные цвета, которые видят другие пользователи. Наградный фон отображается поверх заливки; снимите его в гардеробе, чтобы увидеть цвет.</p><div className="base-color-options">{colors.map(([code,label])=><button key={label} type="button" className={`btn profile-base-swatch profile-base-${code||"none"}`} disabled={busy} aria-pressed={(me.cosmetics?.profile_base||null)===code} onClick={()=>choose(code)}>{label}</button>)}</div></section>;
}
