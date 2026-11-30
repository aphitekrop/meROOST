import {useEffect,useLayoutEffect,useRef,useState} from 'react';
import {Link} from 'react-router-dom';
import {api} from '../../api.js';
import Avatar from '../Avatar.jsx';
import {HeartIcon,CommentIcon,CloseIcon,TrashIcon} from '../Icons.jsx';
import {timeAgo} from '../../utils.js';

export default function StorySocial({story,open,onOpenChange,onLeave,children}){
 const [state,setState]=useState(story),[items,setItems]=useState([]),[cursor,setCursor]=useState(null),[loading,setLoading]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[text,setText]=useState('');
 const footer=useRef(null),request=useRef(0);
 useEffect(()=>{let live=true;api.story(story.id).then(s=>{if(live)setState(s);}).catch(e=>{if(live)setError(e.message);});return()=>{live=false;request.current++;};},[story.id]);
 useLayoutEffect(()=>{const el=footer.current,stage=el?.closest('.story-stage');if(!el||!stage)return;const resize=()=>stage.style.setProperty('--story-foot-height',`${el.getBoundingClientRect().height}px`);const observer=typeof ResizeObserver==="function"?new ResizeObserver(resize):null;observer?.observe(el);window.addEventListener("resize",resize);resize();return()=>{observer?.disconnect();window.removeEventListener("resize",resize);stage.style.removeProperty('--story-foot-height');};},[]);
 useEffect(()=>{if(!open)return;let live=true;const id=++request.current;setLoading(true);setError('');api.storyComments(story.id).then(page=>{if(live&&id===request.current){setItems(page.items);setCursor(page.next_before);}}).catch(e=>{if(live)setError(e.message);}).finally(()=>{if(live)setLoading(false);});return()=>{live=false;};},[open,story.id]);
 const active=state.can_interact!==false&&new Date(state.expires_at).getTime()>Date.now();
 async function like(){if(busy||!active)return;setBusy(true);setError('');try{setState(await api.storyLike(story.id,!state.liked_by_me));}catch(e){setError(e.message);}finally{setBusy(false);}}
 async function send(e){e.preventDefault();if(!text.trim()||busy||!active)return;setBusy(true);setError('');try{const item=await api.storyComment(story.id,text.trim());setItems(old=>[item,...old]);setText('');setState(old=>({...old,comments_count:old.comments_count+1}));}catch(e){setError(e.message);}finally{setBusy(false);}}
 async function remove(id){setBusy(true);try{await api.deleteStoryComment(story.id,id);setItems(old=>old.filter(i=>i.id!==id));setState(old=>({...old,comments_count:Math.max(0,old.comments_count-1)}));}catch(e){setError(e.message);}finally{setBusy(false);}}
 async function more(){setLoading(true);try{const page=await api.storyComments(story.id,cursor);setItems(old=>[...old,...page.items]);setCursor(page.next_before);}catch(e){setError(e.message);}finally{setLoading(false);}}
 return <><div ref={footer} className="story-foot story-social-foot" data-story-interactions onPointerDown={e=>e.stopPropagation()} onPointerUp={e=>e.stopPropagation()}>
  <button type="button" className={`story-social-action ${state.liked_by_me?'is-liked':''}`} aria-label={state.liked_by_me?'Убрать лайк истории':'Поставить лайк истории'} aria-pressed={state.liked_by_me} disabled={busy||!active} onClick={like}><HeartIcon size={19}/><span>{state.likes_count}</span></button>
  <button type="button" className="story-social-action" aria-label="Комментарии к истории" aria-expanded={open} onClick={()=>onOpenChange(true)}><CommentIcon size={19}/><span>{state.comments_count}</span></button>
  {children}
  {!active&&<span className="story-archived-label">В архиве</span>}
  {error&&!open&&<span className="story-social-error" role="alert">{error}</span>}
 </div>
 {open&&<section className="story-comments-sheet" role="region" aria-label="Комментарии к истории" data-story-interactions onPointerDown={e=>e.stopPropagation()} onPointerUp={e=>e.stopPropagation()}>
  <header><strong>Комментарии · {state.comments_count}</strong><button type="button" aria-label="Закрыть комментарии" onClick={()=>onOpenChange(false)}><CloseIcon size={20}/></button></header>
  <p className="story-comments-hint">{active?'Комментарии видны зрителям этой истории.':'История в архиве. Обсуждение сохранено, новые комментарии закрыты.'}</p>
  {error&&<p className="error" role="alert">{error}</p>}
  <div className="story-comments-list">{!loading&&!items.length&&<p className="muted">Пока нет комментариев.</p>}{items.map(item=><article className="story-comment" key={item.id}><Link to={`/u/${item.author.username}`} onClick={onLeave}><Avatar user={item.author} size={30}/></Link><div><Link to={`/u/${item.author.username}`} onClick={onLeave}><b>{item.author.display_name}</b></Link><p>{item.text}</p><small className="muted">{timeAgo(item.created_at)}</small></div>{item.can_delete&&<button type="button" disabled={busy} onClick={()=>remove(item.id)} aria-label="Удалить комментарий"><TrashIcon size={15}/></button>}</article>)}{loading&&<p>Загружаем…</p>}{cursor!=null&&<button className="btn btn-soft btn-sm" disabled={loading} onClick={more}>Показать ещё</button>}</div>
  {active&&<form className="story-comment-form" onSubmit={send}><textarea className="textarea" rows={2} maxLength={1000} value={text} onChange={e=>setText(e.target.value)} aria-label="Комментарий к истории" placeholder="Ваш комментарий"/><button className="btn btn-primary btn-sm" disabled={busy||!text.trim()}>Отправить</button></form>}
 </section>}
 </>;
}
