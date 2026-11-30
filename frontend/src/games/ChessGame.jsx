import {useCallback,useEffect,useRef,useState} from 'react';
import {Link,useNavigate,useParams} from 'react-router-dom';
import {api} from '../api.js';
import {useAuth} from '../auth.jsx';
import {useRealtimeEvent} from '../hooks/useRealtimeEvent.js';
import Avatar from '../components/Avatar.jsx';
import {GameRewardsProvider,useGameRewards,GameRewardCollection,GameVictoryEffect} from './GameRewards.jsx';
import ScreenDialog from '../components/ScreenDialog.jsx';
import './games.css';
import './chess.css';
const PIECES={K:'♔',Q:'♕',R:'♖',B:'♗',N:'♘',P:'♙',k:'♚',q:'♛',r:'♜',b:'♝',n:'♞',p:'♟'};
const EMOJIS=['👋','😊','🤔','😮','👏','🔥','🤝','👍','❤️','😂'];
function position(fen){const result={};fen.split(' ')[0].split('/').forEach((row,r)=>{let c=0;for(const p of row){if(/\d/.test(p))c+=Number(p);else{result['abcdefgh'[c]+(8-r)]=p;c++;}}});return result;}
export default function ChessGame(){return <GameRewardsProvider><ChessContent/></GameRewardsProvider>;}
function ChessContent(){
 const {matchId}=useParams(),{me}=useAuth(),navigate=useNavigate(),rewards=useGameRewards();
 const [game,setGame]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[stage,setStage]=useState('color'),[color,setColor]=useState('white'),[friends,setFriends]=useState([]),[q,setQ]=useState(''),[more,setMore]=useState(false),[recent,setRecent]=useState([]),[selected,setSelected]=useState(null),[promotion,setPromotion]=useState(null),[emojis,setEmojis]=useState(false),[settings,setSettings]=useState(false),[confirm,setConfirm]=useState(null),[notice,setNotice]=useState(null);
 const requestId=useRef(0);
 const load=useCallback(async()=>{if(!matchId)return;const seq=++requestId.current;try{const g=await api.chessMatch(matchId);if(seq===requestId.current){setGame(g);setError('');}}catch(e){if(seq===requestId.current)setError(e.message);}},[matchId]);
 useEffect(()=>{setNotice(null);setGame(null);setSelected(null);setError('');load();if(!matchId){api.chessMatches().then(setRecent).catch(e=>setError(e.message));return;}const t=setInterval(()=>{if(!document.hidden)load();},3000);return()=>{requestId.current++;clearInterval(t);};},[load,matchId]);
 useRealtimeEvent('chess',event=>{if(event.id===matchId)load();});
 useEffect(()=>{if(stage!=='friends'||matchId)return;let live=true;const t=setTimeout(()=>api.connections('friends',q,0).then(r=>{if(live){setFriends(r.items.map(i=>i.user));setMore(r.next_offset != null);}}).catch(e=>{if(live)setError(e.message);}),200);return()=>{live=false;clearTimeout(t);};},[stage,q,matchId]);
 async function act(fn){if(busy)return;setBusy(true);setError('');try{const next=await fn();requestId.current++;setGame(next);setSelected(null);setPromotion(null);setConfirm(null);}catch(e){setError(e.message);await load();}finally{setBusy(false);}}
 async function invite(friend){setBusy(true);setError('');try{const g=await api.chessInvite({username:friend.username,color});navigate(`/games/chess/${g.id}`);}catch(e){setError(e.message);}finally{setBusy(false);}}
 const mine=game&&(game.white.id===me.id?'white':'black'),self=game?.[mine],opponent=game?.[mine==='white'?'black':'white'];
 const won=game?.status==='finished'&&((mine==='white'&&game.result==='1-0')||(mine==='black'&&game.result==='0-1'));
 const previousGame=useRef(null);
 useEffect(()=>{
   if(!game)return;
   const previous=previousGame.current?.id===game.id?previousGame.current:null;
   previousGame.current=game;
   function show(value){setEmojis(false);setSettings(false);setPromotion(null);setConfirm(null);setNotice(value);}
   if(game.status==='finished'&&previous?.status!=='finished'){
     if(game.result==='1/2-1/2')show({kind:'result',title:previous?.draw_by===me.id?'Соперник принял ничью':'Ничья',text:'Партия завершилась вничью.'});
     else if(game.termination==='resignation')show({kind:'result',title:won?'Соперник сдался':'Вы сдались',text:won?'Поздравляем с победой!':'Партия завершена. Победил соперник.'});
     else show({kind:'result',title:won?'Победа!':'Мат',text:won?'Вы поставили мат сопернику.':'Соперник поставил вам мат.'});
   } else if(game.status==='active'&&game.draw_by&&game.draw_by!==me.id&&previous?.draw_by!==game.draw_by){
     show({kind:'draw',title:'Соперник предлагает ничью',text:'Завершить партию вничью или продолжить игру?'});
   } else if(game.status==='active'&&previous?.draw_by===me.id&&!game.draw_by&&previous.version===game.version){
     show({kind:'info',title:'Соперник отклонил ничью',text:'Партия продолжается.'});
   } else if(game.status==='declined'&&previous?.status!==game.status&&game.creator_id===me.id){
     show({kind:'info',title:'Соперник отказался',text:'Приглашение в шахматы отклонено.'});
   } else if(game.status==='cancelled'&&previous?.status!==game.status&&game.creator_id!==me.id){
     show({kind:'info',title:'Приглашение отменено',text:'Друг отменил приглашение в шахматы.'});
   }
 },[game,me.id,won]);
 const completed=useRef(null);useEffect(()=>{if(won&&completed.current!==matchId){completed.current=matchId;rewards.setResult({game:'chess',status:'won',moves:game.moves.length});rewards.reload();}},[won,matchId]);
 const squares=Array.from({length:64},(_,i)=>'abcdefgh'[mine==='black'?7-i%8:i%8]+(mine==='black'?1+Math.floor(i/8):8-Math.floor(i/8)));
 const board=game?position(game.fen):{},myTurn=game?.status==='active'&&game.turn===mine;
 async function tap(square){if(!myTurn||busy)return;const candidates=game.legal_moves.filter(m=>m.startsWith((selected||'')+square));if(selected&&candidates.length){if(candidates.some(m=>m.length===5)){setPromotion(candidates);return;}await act(()=>api.chessMove(matchId,{uci:candidates[0],version:game.version}));return;}const piece=board[square],own=piece&&(mine==='white'?piece===piece.toUpperCase():piece===piece.toLowerCase());setSelected(own?square:null);}
 const labels={pending:game?.creator_id===me.id?'Приглашение отправлено. Ждём друга.':'Вас приглашают сразиться в шахматы!',declined:'Приглашение отклонено',cancelled:'Приглашение отменено',expired:'Приглашение истекло',finished:game?.result==='1/2-1/2'?'Ничья':won?'Победа!':'Партия завершена. Победил соперник.'};
 return <section className="chess-game" data-game-skin={rewards.active('chess_skin')?.value||'default'}>
 {!matchId?<div className="chess-lobby"><Link to="/games" className="btn btn-soft">← К играм</Link><h1>♟ Шахматы с другом</h1>{error&&<p role="alert" className="alert alert-error">{error}</p>}{stage==='color'?<><h2>За кого будете играть?</h2><div className="chess-colors">{[['white','♔','Белые','Первый ход за вами'],['black','♚','Чёрные','Первый ход за другом']].map(([c,piece,name,hint])=><button key={c} className={`chess-color choose-${c}`} onClick={()=>{setColor(c);setStage('friends');}}><span>{piece}</span><b>{name}</b><small>{hint}</small></button>)}</div><h2>Ваши партии</h2>{recent.length?recent.map(g=><Link className="chess-recent" to={`/games/chess/${g.id}`} key={g.id}><b>{g.white.display_name} — {g.black.display_name}</b><span>{({active:'Игра идёт',pending:'Приглашение',finished:'Завершена',declined:'Отклонено',cancelled:'Отменено',expired:'Истекло'})[g.status]}</span></Link>):<p>Здесь появятся приглашения и партии.</p>}</>:<><button className="btn btn-ghost" onClick={()=>setStage('color')}>← Изменить цвет</button><h2>Какому другу хотите отправить приглашение?</h2><p>Вы играете {color==='white'?'белыми':'чёрными'}. Друг получит сообщение и уведомление.</p><input className="input" value={q} onChange={e=>setQ(e.target.value)} placeholder="Найти друга" aria-label="Найти друга"/>{friends.map(f=><button key={f.id} className="chess-friend" disabled={busy} onClick={()=>invite(f)}><Avatar user={f} size={44}/><span><b>{f.display_name}</b><small>@{f.username}</small></span><span>Пригласить →</span></button>)}{!friends.length&&<p>Друзья не найдены. Для приглашения нужны взаимные подписки.</p>}{more&&<button className="btn btn-soft" disabled={busy} onClick={async()=>{const r=await api.connections('friends',q,friends.length);setFriends([...friends,...r.items.map(i=>i.user)]);setMore(r.next_offset != null);}}>Показать ещё</button>}</>}</div>:
 !game?<div className="chess-lobby"><Link to="/games/chess" className="btn btn-soft">← К шахматам</Link><p>{error||'Загружаем партию…'}</p></div>:<div className="chess-active">
 <header className="chess-player"><Link to="/games/chess" className="btn btn-soft icon-btn" aria-label="Вернуться к партиям">←</Link><div className="chess-opponent-avatar"><Avatar user={opponent} size={42}/>{game.emoji?.user_id===opponent.id&&<span className="chess-avatar-reaction" key={game.emoji.at} role="img" aria-label={`Эмодзи соперника: ${game.emoji.emoji}`}>{game.emoji.emoji}</span>}</div><div className="chess-player-name"><b>{opponent.display_name}</b><small>{mine==='white'?'Чёрные':'Белые'}</small></div><button className="btn btn-soft icon-btn" aria-label="Награды и оформление шахмат" onClick={()=>setSettings(true)}>⚙</button></header>
 <div className={`chess-status ${won?'chess-won':''}`} role="status">{labels[game.status]||(myTurn?'Ваш ход':'Ход соперника')}{game.status==='active'&&game.check?' · Шах!':''}</div>
 {error&&<p className="chess-error" role="alert">{error}</p>}
 <div className="chess-board-space"><div className="chess-board" role="group" aria-label="Шахматная доска">{squares.map(square=>{const p=board[square],legal=selected&&game.legal_moves.some(m=>m.startsWith(selected+square));return <button key={square} className={`chess-square ${(square.charCodeAt(0)+Number(square[1]))%2?'light':'dark'} ${selected===square?'selected':''} ${legal?'legal':''} ${p&&p===p.toUpperCase()?'white-piece':'black-piece'}`} disabled={!myTurn||busy} aria-label={`${square}${p?' '+p:''}`} aria-pressed={selected===square} onClick={()=>tap(square)}><span>{PIECES[p]||''}</span><small>{square}</small></button>;})}</div></div>
 <footer className="chess-player"><button className="chess-avatar-button" disabled={game.status!=='active'||busy} onClick={()=>setEmojis(!emojis)} aria-label="Отправить эмодзи сопернику"><Avatar user={self} size={46}/><small>☺</small>{game.emoji?.user_id===me.id&&<span className="chess-avatar-reaction" key={game.emoji.at} aria-hidden="true">{game.emoji.emoji}</span>}</button><div className="chess-player-name"><b>{self.display_name}</b><small>Вы · {mine==='white'?'белые':'чёрные'}</small></div><span className="small muted">Ходов: {game.moves.length}</span></footer>
 <nav className="chess-actions">{game.status==='pending'?(game.creator_id===me.id?<button className="btn btn-soft" disabled={busy} onClick={()=>act(()=>api.chessAction(matchId,'cancel'))}>Отменить приглашение</button>:<><button className="btn btn-primary" disabled={busy} onClick={()=>act(()=>api.chessAction(matchId,'accept'))}>Принять вызов</button><button className="btn btn-soft" disabled={busy} onClick={()=>act(()=>api.chessAction(matchId,'decline'))}>Отказаться</button></>):game.status==='active'?<>{game.draw_by&&game.draw_by!==me.id?<><button className="btn btn-soft" disabled={busy} onClick={()=>act(()=>api.chessAction(matchId,'accept_draw'))}>Принять ничью</button><button className="btn btn-soft" disabled={busy} onClick={()=>act(()=>api.chessAction(matchId,'reject_draw'))}>Продолжить</button></>:<button className="btn btn-soft" disabled={busy||Boolean(game.draw_by)} onClick={()=>setConfirm('offer_draw')}>{game.draw_by?'Ничья предложена':'Предложить ничью'}</button>}{game.can_claim_draw&&<button className="btn btn-soft" disabled={busy} onClick={()=>act(()=>api.chessAction(matchId,'claim_draw'))}>Заявить ничью</button>}<button className="btn btn-ghost" disabled={busy} onClick={()=>setConfirm('resign')}>Сдаться</button></>:<Link to="/games/chess" className="btn btn-primary">Новая партия</Link>}</nav>
 </div>}
 {won&&<GameVictoryEffect value={(rewards.active('chess_effect')||rewards.active('effect'))?.value||'stars'}/>}
 {promotion&&<ScreenDialog title="Превратить пешку" onClose={()=>setPromotion(null)}><div className="chess-promotions">{promotion.map(m=><button className="btn btn-soft" key={m} disabled={busy} onClick={()=>act(()=>api.chessMove(matchId,{uci:m,version:game.version}))}>{PIECES[mine==='white'?m[4].toUpperCase():m[4]]}</button>)}</div></ScreenDialog>}
 {emojis&&<ScreenDialog title="Эмодзи сопернику" onClose={()=>setEmojis(false)}><div className="chess-emojis">{EMOJIS.map(emoji=><button key={emoji} onClick={()=>{setEmojis(false);act(()=>api.chessEmoji(matchId,emoji));}} aria-label={`Отправить ${emoji}`}>{emoji}</button>)}</div></ScreenDialog>}
 {settings&&<ScreenDialog title="Шахматные награды" onClose={()=>setSettings(false)}><GameRewardCollection game="chess"/><p className="small muted">Партия без часов. Закройте страницу и вернитесь позже — позиция сохранится.</p></ScreenDialog>}
 {confirm&&<ScreenDialog title={confirm==='resign'?'Сдаться?':'Предложить ничью?'} onClose={()=>setConfirm(null)}><p>{confirm==='resign'?'Соперник получит победу.':'Друг сможет принять или отклонить предложение.'}</p><button className="btn btn-primary" disabled={busy} onClick={()=>act(()=>api.chessAction(matchId,confirm))}>Подтвердить</button></ScreenDialog>}
 {notice&&<ScreenDialog title={notice.title} onClose={()=>setNotice(null)}><p>{notice.text}</p><div className="screen-dialog-actions">{notice.kind==='draw'&&game?.status==='active'&&game.draw_by!==me.id?<><button className="btn btn-primary" disabled={busy} onClick={()=>act(()=>api.chessAction(matchId,'accept_draw'))}>Принять ничью</button><button className="btn btn-soft" disabled={busy} onClick={async()=>{await act(()=>api.chessAction(matchId,'reject_draw'));setNotice(null);}}>Продолжить игру</button></>:<button className="btn btn-primary" onClick={()=>setNotice(null)}>Понятно</button>}</div></ScreenDialog>}
 </section>;
}
