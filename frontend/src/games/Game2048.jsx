import {useState} from 'react';
import GameSetup from './GameSetup.jsx';
import {useGameModes} from './GameRewards.jsx';
import GameBoard from './GameView.jsx';
import GameDirections,{useGameDirections} from './GameDirections.jsx';
import { useGame,GameTime } from './useGame.jsx';
import { new2048,move2048,undo2048,valid2048 } from './game2048.js';
export default function Game2048(){
 const [game,setGame,saved]=useGame('2048',new2048,valid2048);
 const modes=useGameModes('2048'),[choosing,setChoosing]=useState(true);
 const direction=d=>{if(!choosing)setGame(g=>move2048(g,d));};const gestures=useGameDirections(direction);
 function restart({mode}){setGame(new2048(Math.random,mode==='2048_4096'?4096:2048));setChoosing(false);}
 if(choosing)return <GameSetup title="2048" game={game} initial={{mode:game.mode||'classic'}} groups={[{key:'mode',label:'Цель игры',kind:'2048',options:modes}]} onStart={restart} onContinue={()=>setChoosing(false)}/>;
 return <><div className="game-toolbar"><span>Соберите плитку {game.target||2048}</span><button className="btn btn-soft" onClick={()=>setChoosing(true)}>Новая игра</button></div><div className="game-score"><span>Счёт: <b>{game.score}</b></span><GameTime game={game}/></div><div className="game-announcement" role="status">{game.status==='won'?`${game.target||2048}! Победа!`:game.status==='lost'?'Ходов больше нет. Можно отменить последний.':'Сдвигайте плитки — одинаковые числа складываются'}</div><GameBoard fitToWidth label="Поле 2048, масштабируется двумя пальцами"><div className="tiles2048-board" {...gestures} role="img" aria-label={`Поле 2048. Счёт ${game.score}`}>{game.board.map((n,i)=><span key={i} className={`tile2048 tile2048-${n}`} aria-label={n?String(n):'Пусто'}>{n||''}</span>)}</div></GameBoard><GameDirections onDirection={direction}/><button className="btn btn-soft" disabled={!game.history.length} onClick={()=>setGame(undo2048)}>Отменить ход</button><p className="muted small">Свайпы, стрелки на клавиатуре или кнопки. За один ход плитка объединяется только один раз.</p>{!saved&&<p className="error">Не удалось сохранить партию на устройстве.</p>}</>;
}
