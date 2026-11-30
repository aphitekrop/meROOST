import {GameRewardsProvider,useGameRewards,GameRewardCollection,GameVictoryEffect,saveResultCard} from '../games/GameRewards.jsx';
import "../games/chess.css";
import SnakeGame from '../games/SnakeGame.jsx';
import Game2048 from '../games/Game2048.jsx';
import WaterGame from '../games/WaterGame.jsx';
import MahjongGame from '../games/MahjongGame.jsx';
import HexaGame from '../games/HexaGame.jsx';
import GameRating from '../games/GameRating.jsx';
import {useState} from 'react';
import GameArtwork from '../games/GameArtwork.jsx';
import GameThemeSwitch from '../games/GameThemeSwitch.jsx';
import {GameView,clampZoom,useGameView} from '../games/GameView.jsx';
import {Link,useParams,useSearchParams} from 'react-router-dom';
import {useAuth} from '../auth.jsx';
import {ChevronLeftIcon,SettingsIcon} from '../components/Icons.jsx';
import ScreenDialog from '../components/ScreenDialog.jsx';
import AchievementHub from '../components/achievements/AchievementHub.jsx';
import MinesGame from '../games/MinesGame.jsx';
import SudokuGame from '../games/SudokuGame.jsx';
import SolitaireGame from '../games/SolitaireGame.jsx';
import '../games/games.css';
const GAMES={mines:{title:'Сапёр',component:MinesGame},sudoku:{title:'Судоку',component:SudokuGame},solitaire:{title:'Косынка',component:SolitaireGame},snake:{title:'Змейка',component:SnakeGame},'2048':{title:'2048',component:Game2048},water:{title:'Колбы',component:WaterGame},mahjong:{title:'Маджонг',component:MahjongGame},hexa:{title:'Плитка Hexa',component:HexaGame}};
export default function GamesPage(){return <GameRewardsProvider><GamesContent/></GameRewardsProvider>;}
function GamesContent(){
 const rewards=useGameRewards();
 const {game:id}=useParams(),{me}=useAuth(),[params,setParams]=useSearchParams();
 const chosen=Object.prototype.hasOwnProperty.call(GAMES,id)?GAMES[id]:null;
 const [view,setView]=useGameView(me.id),[tools,setTools]=useState(false);
 const zoom=view.scales[id]||1,setZoom=value=>setView(old=>({...old,scales:{...old.scales,[id]:clampZoom(value)}})),setTheme=theme=>setView(old=>({...old,theme}));
 const achievements=params.get('section')==='achievements';
 function section(value){const next=new URLSearchParams();if(value==='achievements')next.set('section',value);setParams(next);}
 if(!chosen)return <section className="games-page" data-game-theme={view.theme}>
  <nav className="games-section-tabs" aria-label="Разделы игр"><button type="button" aria-pressed={!achievements} className={!achievements?'active':''} onClick={()=>section('games')}>Игры</button><button type="button" aria-pressed={achievements} className={achievements?'active':''} onClick={()=>section('achievements')}>Достижения</button></nav>
  {achievements?<div className="games-achievement-content"><AchievementHub username={me.username} gamesOnly/></div>:<>
   <GameRating me={me}/>
   <div className="games-catalog-heading"><h1>Мини-игры</h1><GameThemeSwitch theme={view.theme} onChange={setTheme}/></div>
   <div className="games-catalog">{['mines','sudoku','solitaire','snake','2048','water','mahjong','hexa'].map(key=>{const game=GAMES[key];return <Link to={`/games/${key}`} key={key} aria-label={game.title} className={`card game-tile game-tile-${key}`}><GameArtwork game={key}/><div className="game-tile-copy"><h2>{game.title}</h2></div></Link>;})}</div>
   <h2 className="cooperative-games">Коопные игры</h2><div className="games-catalog"><Link to="/games/chess" className="card game-tile"><span className="chess-coop-icon" aria-hidden="true">♞</span><div className="game-tile-copy"><h2>Шахматы</h2><p className="muted small">Пригласите друга на партию</p></div></Link></div>
   <p className="muted small games-expansion-note">Игры будут пополнятся по требованиям пользователей и возможностям разработчика</p>
  </>}
 </section>;
 const Game=chosen.component;
 return <GameView.Provider value={{zoom,setZoom}}><section className={`game-screen game-${id}`} data-game-theme={view.theme} data-game-skin={rewards.active(`${id}_skin`)?.value||"default"} style={{'--game-header-height':'0px'}}><h1 className="sr-only">{chosen.title}</h1><main className="game-screen-main"><div className="game-panel"><Game key={`${me.id}-${id}`}/></div></main><GameVictoryEffect value={rewards.result?.game===id&&rewards.result?.status==='won'?(rewards.active(`${id}_effect`)||rewards.active('effect'))?.value:null}/><nav className="game-floating-tools" aria-label="Управление игрой"><Link className="btn btn-soft icon-btn" to="/games" aria-label="Выйти из игры"><ChevronLeftIcon/></Link><button type="button" className="btn btn-soft icon-btn" aria-label="Настройки игры" onClick={()=>setTools(true)}><SettingsIcon size={22}/></button></nav>{tools&&<ScreenDialog title={chosen.title} onClose={()=>setTools(false)}><GameRewardCollection game={id}/>{rewards.result?.game===id&&rewards.active("share")&&<button className="btn btn-soft" onClick={()=>saveResultCard({...rewards.result,title:chosen.title},me,rewards.active("share"))}>Сохранить карточку результата</button>}<p className="small">Оформление</p><GameThemeSwitch theme={view.theme} onChange={setTheme}/><p className="small">Масштаб игрового поля</p><div className="game-zoom-buttons"><button className="btn btn-soft" aria-label="Уменьшить поле" disabled={zoom<=.6} onClick={()=>setZoom(zoom-.1)}>−</button><button className="btn btn-soft" aria-label="Сбросить масштаб" onClick={()=>setZoom(1)}>{Math.round(zoom*100)}%</button><button className="btn btn-soft" aria-label="Увеличить поле" disabled={zoom>=2.5} onClick={()=>setZoom(zoom+.1)}>+</button></div></ScreenDialog>}</section></GameView.Provider>;
}
