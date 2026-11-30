import {gameStorageKey,isTestSessionEnding} from '../testMode.js';
import {useGameRewards,playRewardSound} from './GameRewards.jsx';
import {trackAssists,roundDetails} from './gameDetails.js';
import { api } from "../api.js";
import { useCallback, useEffect, useState, useRef } from 'react';
import { useAuth } from '../auth.jsx';

function newRunId() {
  if(globalThis.crypto?.randomUUID)return globalThis.crypto.randomUUID();
  const bytes=new Uint8Array(16);
  if(globalThis.crypto?.getRandomValues)globalThis.crypto.getRandomValues(bytes);
  else for(let n=0;n<16;n++)bytes[n]=Math.floor(Math.random()*256);
  bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
  const hex=Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
  return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;
}
export function useGame(name, create, validate) {
  const { me } = useAuth();
  const key = gameStorageKey(me.id,name);
  const [game, updateGame] = useState(() => {
    try {
      const raw = localStorage.getItem(key);
      if (raw && raw.length < 1_000_000) {
        const value = JSON.parse(raw);
        if (validate(value) && Number.isSafeInteger(value.moves) && value.moves >= 0) return value.rating_run_id||['won','lost'].includes(value.status)?value:{...value,rating_run_id:newRunId()};
      }
    } catch { /* A damaged save must not prevent playing. */ }
    return {...create(),rating_run_id:newRunId()};
  });
  const setGame=useCallback(value=>updateGame(old=>{
    const next=typeof value==='function'?value(old):value;
    return trackAssists(old,next.rating_run_id?next:{...next,rating_run_id:newRunId()});
  }),[]);
  useEffect(()=>{
    if(!game.rating_run_id||game.rating_recorded||!['won','lost'].includes(game.status)||!game.moves)return;
    api.gameResult({run_id:game.rating_run_id,game:name,outcome:game.status,moves:game.moves,details:roundDetails(game)}).then(()=>{
      updateGame(old=>old.rating_run_id===game.rating_run_id?{...old,rating_recorded:true}:old);window.dispatchEvent(new Event("roost:game-rewards-updated"));
    }).catch(()=>{});
  },[game,name]);
  const rewards=useGameRewards(),previousStatus=useRef(game.status);
  useEffect(()=>{rewards?.setResult(['won','lost'].includes(game.status)?{game:name,status:game.status,moves:game.moves,score:game.score}:null);if(game.status==='won'&&previousStatus.current!=='won'){const sound=rewards?.active('sound');if(sound)playRewardSound(sound.value);}previousStatus.current=game.status;},[game.status,game.rating_run_id]);
  const [saved, setSaved] = useState(true);
  useEffect(() => {
    if(isTestSessionEnding())return;
    try { localStorage.setItem(key, JSON.stringify(game)); setSaved(true); }
    catch { setSaved(false); }
  }, [key, game]);
  return [game, setGame, saved];
}

export function GameTime({ game }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!game.startedAt || game.finishedAt) return;
    const timer = setInterval(() => { if (!document.hidden) setNow(Date.now()); }, 1000);
    return () => clearInterval(timer);
  }, [game.startedAt, game.finishedAt]);
  const seconds = Math.max(0, Math.floor(((game.finishedAt || now) - (game.startedAt || now)) / 1000)) || 0;
  return <span aria-label="Время с начала партии">{Math.floor(seconds / 60).toString().padStart(2, '0')}:{(seconds % 60).toString().padStart(2, '0')}</span>;
}
