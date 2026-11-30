import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";

export function localDate(value) {
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0,16);
}
export default function ScheduledPosts({communityId=null}) {
  const {me}=useAuth();
  const [items,setItems]=useState(null),[error,setError]=useState(""),[busy,setBusy]=useState(false),[edit,setEdit]=useState(null);
  const load=useCallback(()=>api.scheduledPosts(communityId).then(setItems).catch(e=>setError(e.message)),[communityId]);
  useEffect(()=>{load();const timer=setInterval(load,30000);return ()=>clearInterval(timer);},[load]);
  async function action(fn){setBusy(true);setError("");try{await fn();setEdit(null);await load();}catch(e){setError(e.message);}finally{setBusy(false);}}
  return <section className="card card-pad scheduled-posts"><h2>Отложенные записи</h2><p className="muted">Время показано в часовом поясе этого устройства. Запись опубликуется с сервера, даже если приложение закрыто. При потере прав публикация остановится.</p>
    {error&&<p className="alert alert-error">{error}</p>}
    {items===null?<p>Загружаем…</p>:items.length===0?<p>В очереди пока пусто. Выберите «Отложить» при создании записи.</p>:items.map(item=><article className="scheduled-item" key={item.id}>
      <b>{new Date(item.publish_at).toLocaleString("ru-RU")}</b><h3>{item.post.title||"Без названия"}</h3><p className="pre-wrap">{item.post.text}</p>
      <p className="muted small">Вложений: {item.post.media_ids.length}{item.post.poll?" · С опросом":""}</p>
      {item.error&&<p className="alert alert-error">Не опубликовано: {item.error}</p>}
      {edit?.id===item.id?<form onSubmit={e=>{e.preventDefault();action(()=>api.updateScheduledPost(item.id,{publish_at:new Date(edit.when).toISOString(),post:{...item.post,title:edit.title,text:edit.text}}));}}>
        <label className="field">Название<input className="input" maxLength={120} value={edit.title} onChange={e=>setEdit({...edit,title:e.target.value})}/></label>
        <label className="field">Текст<textarea className="textarea" maxLength={4000} value={edit.text} onChange={e=>setEdit({...edit,text:e.target.value})}/></label>
        <label className="field">Когда опубликовать<input className="input" type="datetime-local" required value={edit.when} onChange={e=>setEdit({...edit,when:e.target.value})}/></label>
        <button className="btn btn-primary" disabled={busy}>Сохранить и запланировать</button><button type="button" className="btn btn-ghost" onClick={()=>setEdit(null)}>Отмена</button>
      </form>:<div className="row-gap">{item.author_id===me.id&&<button className="btn btn-soft" disabled={busy} onClick={()=>setEdit({id:item.id,title:item.post.title,text:item.post.text,when:localDate(item.publish_at)})}>Изменить</button>}<button className="btn btn-ghost" disabled={busy} onClick={()=>action(()=>api.cancelScheduledPost(item.id))}>Отменить публикацию</button></div>}
    </article>)}
  </section>;
}
