import { useState } from "react";
import Avatar from "../Avatar.jsx";
import UserName from "../UserName.jsx";

export default function CosmeticSets({data,me}) {
  const sets=[...new Set(data.items.map(i=>i.set_id).filter(Boolean))];
  const [picked,setPicked]=useState(sets[0]);
  const core=data.items.find(i=>i.set_id===picked);
  const parts=data.items.filter(i=>core?.set_parts?.includes(i.code)||i.set_id===picked);
  const cosmetics=Object.fromEntries(parts.map(i=>[i.kind,i.code]));
  const demo={...me,cosmetics};
  return <div className="cosmetic-sets"><p className="muted small">Так выглядят полные комбинации. Каждый предмет открывается отдельно; просмотр набора не выдаёт награды.</p><div className="achievement-filter-pills">{sets.map(id=><button key={id} className={`btn btn-sm ${picked===id?"btn-primary":"btn-soft"}`} aria-pressed={picked===id} onClick={()=>setPicked(id)}>{data.items.find(i=>i.set_id===id).set_name}</button>)}</div><section className={`card profile-card set-profile-preview cosmetic-profile-${cosmetics.profile||"none"}`}><div className="profile-cover"/><div className="profile-body"><div className="profile-top"><Avatar user={demo} size={88}/></div><div className="profile-copy"><h3><UserName user={demo}/></h3><UserName user={demo} name={`@${me.username}`}/><p>Место для ваших мыслей и историй.</p></div></div></section><div className="card set-parts">{parts.map(i=><div key={i.code}><b>{{frame:"Рамка",profile:"Фон",name:"Имя",badge:"Символ",palette:"Палитра"}[i.kind]} · {i.name}</b><span className="muted small">{i.unlocked?"Получено":i.limited?"limited":i.achievement?`${i.achievement.name}: ${i.achievement.description}`:"Скрытая награда"}</span></div>)}</div></div>;
}
