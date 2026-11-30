import { useEffect, useState } from "react";
import { api } from "../api.js";
export default function CommunityDevelopment({slug}) {
  const [data,setData]=useState(null),[error,setError]=useState("");
  useEffect(()=>{let live=true;api.communityDevelopment(slug).then(d=>{if(live)setData(d);}).catch(e=>{if(live)setError(e.message);});return ()=>{live=false;};},[slug]);
  return <section className="card card-pad"><h2>Развитие пространства</h2><p className="muted">Сводка для владельца и администраторов. Достижения личных аккаунтов не переносятся в сообщество.</p>{error&&<p className="alert alert-error">{error}</p>}{data?<><div className="space-metrics">{[["Участников",data.members],["Публикаций",data.posts],["Лайков",data.likes],["Комментариев",data.comments]].map(([label,count])=><div key={label}><b>{count}</b><span>{label}</span></div>)}</div><h3>За последние 7 дней</h3><p>Вступили: <b>{data.joined_last_7_days}</b> · Опубликовано: <b>{data.posts_last_7_days}</b></p><p className="muted small">Вступления — текущие участники, присоединившиеся за этот срок. Удалённые записи не учитываются.</p></>:!error&&<p>Загружаем статистику…</p>}</section>;
}
