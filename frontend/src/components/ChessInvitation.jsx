import {useCallback,useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {api} from '../api.js';
import {useAuth} from '../auth.jsx';
import {useRealtimeEvent} from '../hooks/useRealtimeEvent.js';
import './chessInvitation.css';

export default function ChessInvitation({matchId}) {
  const {me}=useAuth();
  const [game,setGame]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const load=useCallback(()=>api.chessMatch(matchId).then(g=>{setGame(g);setError('');}).catch(e=>setError(e.message)),[matchId]);
  useEffect(()=>{let live=true;api.chessMatch(matchId).then(g=>{if(live)setGame(g);}).catch(e=>{if(live)setError(e.message);});return()=>{live=false;};},[matchId]);
  useRealtimeEvent('chess',event=>{if(event.id===matchId)load();});
  const inviter=game&&(game.white.id===game.creator_id?game.white:game.black);
  const recipient=game&&(game.white.id===game.creator_id?game.black:game.white);
  const recipientColor=game&&(recipient.id===game.white.id?'white':'black');
  const canDecline=game?.status==='pending'&&game.creator_id!==me.id;
  const status={active:'Партия идёт',finished:'Партия завершена',declined:'Приглашение отклонено',cancelled:'Приглашение отменено',expired:'Приглашение истекло'}[game?.status];
  async function decline(){if(busy)return;setBusy(true);setError('');try{setGame(await api.chessAction(matchId,'decline'));}catch(e){await load();setError(e.message);}finally{setBusy(false);}}
  return <article className="chess-invitation" aria-label="Приглашение в шахматы" data-recipient-color={recipientColor||'unknown'}>
    <Link className="chess-invitation-main" to={`/games/chess/${matchId}`}>
      <span className={`chess-invitation-piece piece-${recipientColor||'unknown'}`} aria-label={recipientColor==='white'?'Получателю достались белые фигуры':recipientColor==='black'?'Получателю достались чёрные фигуры':'Шахматы'}>{recipientColor==='white'?'♔':'♚'}</span>
      <span className="chess-invitation-copy"><strong>Приглашаю вас сразиться со мной!</strong><span>{inviter?inviter.id===me.id?"Ваше приглашение в шахматы":`Шахматы · ${inviter.display_name}`:"Шахматы с другом"}</span>{recipientColor&&<small>{recipient?.id===me.id?'Вы играете':`${recipient.display_name} играет`} {recipientColor==='white'?'белыми':'чёрными'}</small>}</span>
    </Link>
    <footer className="chess-invitation-actions"><Link className="btn btn-soft btn-sm" to={`/games/chess/${matchId}`}>{game?.status==='pending'?'Открыть приглашение':'Открыть партию'}</Link>{canDecline&&<button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={decline}>{busy?'Отправляем отказ…':'Отказаться'}</button>}{status&&<span className="chess-invitation-status" role="status">{status}</span>}</footer>
    {error&&<p className="chess-invitation-error" role="alert">{error}</p>}
  </article>;
}
