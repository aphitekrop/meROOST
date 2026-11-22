import { useEffect, useRef, useState } from "react";
import Avatar from "../Avatar.jsx";
import UserName from "../UserName.jsx";
const groups=[["frame","Рамки"],["profile","Профили"],["name","Имена"],["badge","Символы"],["palette","Палитры"]];
const colors={gold:"Золотой",rose:"Розовый",sky:"Голубой",mint:"Мятный",violet:"Фиолетовый",ruby:"Рубиновый"};
export default function Wardrobe({ data, me, busy, choose, requested }) {
  const [kind,setKind]=useState("frame");
  const navRef=useRef(null);
  useEffect(()=>{navRef.current?.querySelector('[aria-pressed="true"]')?.scrollIntoView({block:"nearest",inline:"center",behavior:"auto"});},[kind]);
  const [picked,setPicked]=useState(null);
  const [wholeSet,setWholeSet]=useState(false);
  useEffect(()=>{if(requested){const item=data.items.find(i=>i.code===requested);if(item){setKind(item.kind);setPicked(item.code);}}},[requested]);
  const list=data.items.filter(i=>i.kind===kind);
  const selected=list.find(i=>i.code===picked)||list.find(i=>i.code===data.equipped[kind])||list[0];
  const demo={...me,cosmetics:{...data.equipped,[kind]:selected?.code}};
  if(wholeSet&&selected?.set_id)for(const type of ['frame','profile','name'])demo.cosmetics[type]=`${selected.set_id}_${type}`;
  const parts=selected?.set_id?data.items.filter(i=>i.set_id===selected.set_id):[];
  const applied=selected?.code===(kind==="palette"?data.palette:data.equipped[kind]);
  return <div className="wardrobe">
    <div ref={navRef} className="achievement-filter-pills" role="group" aria-label="Тип украшения">{groups.map(([id,label])=><button className={`btn btn-sm ${kind===id?"btn-primary":"btn-soft"}`} key={id} aria-pressed={kind===id} onClick={()=>{setKind(id);setPicked(null);setWholeSet(false);}}>{label}</button>)}</div>
    {selected && <section className="card wardrobe-fitting">
      <div style={kind==="palette"?{background:`linear-gradient(135deg,hsl(${selected.hue} 80% 25%),hsl(${selected.hue} 75% 42%))`,color:"white"}:undefined} className={`reward-preview wardrobe-stage cosmetic-profile-${demo.cosmetics.profile||"none"}`}><Avatar user={demo} size={88}/><div><UserName user={demo}/><br/><UserName user={demo} name={`@${me.username}`}/></div><span className="wardrobe-preview-label">Примерка</span></div>
      <div className="wardrobe-details"><div className="achievement-section-title"><h3>{selected.name}</h3><span className={`wardrobe-status ${selected.unlocked?"owned":""}`}>{selected.unlocked?"В коллекции":selected.limited?"Особое":"Закрыто"}</span></div>
        {selected.description && <p className="muted small">{selected.description}</p>}{selected.reason && <p className="small">За помощь: {selected.reason}</p>}
        {selected.achievement&&<p className="wardrobe-unlock-hint"><b>{selected.achievement.name}</b> · {selected.achievement.description}</p>}
        {!!parts.length&&<div className="wardrobe-set-info"><b>Набор «{selected.set_name}»</b><span>{parts.filter(i=>i.unlocked).length} / 3 получено · каждая часть открывается отдельно</span><label><input type="checkbox" checked={wholeSet} onChange={e=>setWholeSet(e.target.checked)}/>Примерить весь набор</label></div>}
        {wholeSet&&selected.set_id&&<p className="small">Применится выбранный предмет: {selected.name} · {{frame:"рамка",profile:"фон",name:"цвет имени"}[kind]}.</p>}<div className="wardrobe-buttons"><button className="btn btn-primary" disabled={busy||applied||!(selected.unlocked||selected.can_preview)} onClick={()=>choose(kind,selected.code)}>{applied?"Применено":selected.unlocked?"Применить":selected.can_preview?"Применить для примерки":"Пока недоступно"}</button><button className="btn btn-soft" disabled={busy||!(kind==="palette"?data.palette:data.equipped[kind])} onClick={()=>choose(kind,null)}>Снять {groups.find(g=>g[0]===kind)?.[1].toLocaleLowerCase()}</button></div>
      </div>
    </section>}
    <div className="wardrobe-grid">{list.map(item=>{
      const one={...me,display_name:"Ваше имя",username:"nickname",cosmetics:{[kind]:item.code}};
      return <button className={`card wardrobe-tile ${selected?.code===item.code?"selected":""} ${item.limited?"limited":""}`} aria-pressed={selected?.code===item.code} key={item.code} onClick={()=>{setPicked(item.code);setWholeSet(false);}}>
        <span className={`reward-preview wardrobe-mini cosmetic-profile-${kind==="profile"?item.code:"none"}`}>{kind==="frame"?<Avatar user={one} size={48}/>:kind==="profile"?<span>▰</span>:kind==="palette"?<span className="palette-preview-dot" style={{background:`hsl(${item.hue} 85% 55%)`}}>◈</span>:<UserName user={one} name={kind==="badge"?"Имя":"@nickname"}/>}</span>
        <strong>{item.name}</strong><small>{(kind==="palette"?data.palette:data.equipped[kind])===item.code?"Применено":item.unlocked?"Получено":item.limited?"Особое":"Закрыто"}</small>
      </button>;
    })}</div>
    {kind==="badge"&&(data.items.some(i=>i.code==="invite_badge"&&i.unlocked)||me.role==="admin")&&<section className="card reward-color-picker"><h3>Цвет звезды</h3><div className="star-color-options">{data.badge_colors.map(color=><button key={color} className={`star-color-option badge-color-${color} ${data.equipped.badge_color===color?"selected":""}`} aria-label={colors[color]} aria-pressed={data.equipped.badge_color===color} disabled={busy} onClick={()=>choose("badge_color",color)}>✦</button>)}</div></section>}
    {me.role==="admin"&&<p className="muted small">Администратору доступна примерка закрытых украшений на своём профиле. Она не выдаёт награду.</p>}
  </div>;
}
