import { useEffect,useState } from 'react';
import GameBoard from './GameView.jsx';
import GameDirections,{useGameDirections} from './GameDirections.jsx';
import { useGame,GameTime } from './useGame.jsx';
import { newSnake,stepSnake,turnSnake,validSnake } from './snake.js';
export default function SnakeGame(){
 const [game,setGame,saved]=useGame('snake',newSnake,validSnake),[running,setRunning]=useState(false),[speed,setSpeed]=useState(170);
 function direction(d){setGame(g=>turnSnake(g,d));}
 const gestures=useGameDirections(direction);
 useEffect(()=>{if(!running||['won','lost'].includes(game.status))return;const tick=setInterval(()=>setGame(g=>stepSnake(g)),speed);return()=>clearInterval(tick);},[running,speed,game.status]);
 useEffect(()=>{function hide(){if(document.hidden)setRunning(false);}document.addEventListener('visibilitychange',hide);return()=>document.removeEventListener('visibilitychange',hide);},[]);
 function restart(){if(game.moves&&!['won','lost'].includes(game.status)&&!window.confirm('Начать новую змейку?'))return;setRunning(false);setGame(newSnake());}
 return <><div className="game-toolbar"><label>Скорость<select className="input" value={speed} onChange={e=>setSpeed(Number(e.target.value))}><option value={230}>Спокойно</option><option value={170}>Обычно</option><option value={115}>Быстро</option></select></label><button className="btn btn-soft" onClick={restart}>Новая игра</button></div><div className="game-score"><span>Яблоки: <b>{game.score}/10</b></span><GameTime game={game}/></div><div className="game-announcement" role="status">{game.status==='won'?'Собраны 10 яблок. Победа!':game.status==='lost'?'Столкновение. Попробуйте ещё раз.':running?'Соберите 10 яблок и не врезайтесь':game.moves?'Пауза. Продолжим?':'Нажмите «Старт»'}</div><GameBoard fitToWidth label="Поле змейки, масштабируется двумя пальцами"><div className="snake-board" {...gestures} role="img" aria-label={`Змейка: собрано ${game.score} яблок`}>{Array.from({length:256},(_,i)=><span key={i} className={`${game.body.includes(i)?'snake-part':''} ${game.body[0]===i?'snake-head':''} ${game.food===i?'snake-food':''}`}/>)}</div></GameBoard><div className="game-actions"><button className="btn btn-primary" disabled={['won','lost'].includes(game.status)} onClick={()=>setRunning(!running)}>{['won','lost'].includes(game.status)?'Партия завершена':running?'Пауза':game.moves?'Продолжить':'Старт'}</button></div><GameDirections onDirection={direction}/><p className="small muted">Стрелки, кнопки или свайпы — поворот. Два пальца — масштаб. При уходе из вкладки игра ставится на паузу.</p>{!saved&&<p className="error">Не удалось сохранить партию на устройстве.</p>}</>;
}
