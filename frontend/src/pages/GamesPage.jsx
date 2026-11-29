import MahjongGame from "../games/MahjongGame.jsx";
import HexaGame from "../games/HexaGame.jsx";
import SnakeGame from "../games/SnakeGame.jsx";
import Game2048 from "../games/Game2048.jsx";
import WaterGame from "../games/WaterGame.jsx";
import GameRating from "../games/GameRating.jsx";
import { useLayoutEffect, useRef } from 'react';
import GameArtwork from '../games/GameArtwork.jsx';
import GameThemeSwitch from '../games/GameThemeSwitch.jsx';
import { GameView, clampZoom, useGameView } from '../games/GameView.jsx';
import { Link, useParams } from 'react-router-dom';
import { useAuth } from '../auth.jsx';
import { ChevronLeftIcon, GameIcon } from '../components/Icons.jsx';
import MinesGame from '../games/MinesGame.jsx';
import SudokuGame from '../games/SudokuGame.jsx';
import SolitaireGame from '../games/SolitaireGame.jsx';
import '../games/games.css';

const GAMES = {
  mahjong: { title:"Маджонг", description:"Соберите свободные пары плиток", component:MahjongGame },
  hexa: { title:"Плитка Hexa", description:"Цветные стопки и цепочки соединений", component:HexaGame },
  snake: { title:"Змейка", description:"Десять яблок — и победа", component:SnakeGame },
  "2048": { title:"2048", description:"Складывайте одинаковые числа", component:Game2048 },
  water: { title:"Колбы", description:"Перелейте и соберите цвета", component:WaterGame },
  mines: { title: 'Сапёр', description: 'Мины, числа и немного осторожности', component: MinesGame },
  sudoku: { title: 'Судоку', description: 'Девять цифр — одно решение', component: SudokuGame },
  solitaire: { title: 'Косынка', description: 'Классика по одной или три карты', component: SolitaireGame },
};
export default function GamesPage() {
  const { game: id } = useParams();
  const { me } = useAuth();
  const chosen = Object.prototype.hasOwnProperty.call(GAMES, id) ? GAMES[id] : null;
  const header = useRef(null), screen = useRef(null);
  const [view, setView] = useGameView(me.id);
  const zoom = view.scales[id] || 1;
  const setZoom = value => setView(old => ({ ...old, scales: { ...old.scales, [id]: clampZoom(value) } }));
  const setTheme = theme => setView(old => ({ ...old, theme }));
  useLayoutEffect(() => {
    if (!chosen) return;
    const update = () => {
      if (screen.current && header.current) screen.current.style.setProperty('--game-header-height', `${header.current.offsetHeight}px`);
    };
    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(update) : null;
    if (header.current) observer?.observe(header.current);
    update(); window.addEventListener('resize', update);
    return () => { observer?.disconnect(); window.removeEventListener('resize', update); };
  }, [id, chosen]);
  if (!chosen) return <section className="games-page" data-game-theme={view.theme}>
    <header className="games-heading"><div className="games-heading-copy"><span className="games-heading-icon"><GameIcon size={26} /></span><div><h1>Игры</h1><p className="muted">Небольшой перерыв в ленте</p></div></div><GameThemeSwitch theme={view.theme} onChange={setTheme} /></header>
    <GameRating me={me} />
    <div className="games-catalog">{['mines','sudoku','solitaire','snake','2048','water','mahjong','hexa'].map(key => { const game=GAMES[key]; return <Link to={`/games/${key}`} key={key} aria-label={game.title} className={`card game-tile game-tile-${key}`}>
      <GameArtwork game={key} /><div className="game-tile-copy"><h2>{game.title}</h2><p>{game.description}</p></div>
    </Link>; })}</div>
    <p className="muted small games-save-note">Партии сохраняются на этом устройстве. Можно вернуться к ним позже.</p>
    <p className="muted small games-expansion-note">Игры будут пополнятся по требованиям пользователей и возможностям разработчика</p>
  </section>;
  const Game = chosen.component;
  return <GameView.Provider value={{ zoom, setZoom }}>
    <section ref={screen} className={`game-screen game-${id}`} data-game-theme={view.theme}>
      <header ref={header} className="game-screen-header">
        <div className="game-header-top"><Link className="btn btn-ghost game-exit" to="/games" aria-label="Выйти из игры"><ChevronLeftIcon /><span>Игры</span></Link>
          <GameThemeSwitch theme={view.theme} onChange={setTheme} />
        </div>
        <div className="game-header-bottom"><h1><GameArtwork game={id} /><span>{chosen.title}</span></h1>
          <div className="game-zoom-buttons" role="group" aria-label="Масштаб игрового поля">
            <button className="btn btn-ghost" aria-label="Уменьшить поле" disabled={zoom <= .6} onClick={() => setZoom(zoom - .1)}>−</button>
            <button className="btn btn-ghost game-zoom-reset" aria-label="Сбросить масштаб" onClick={() => setZoom(1)}>{Math.round(zoom * 100)}%</button>
            <button className="btn btn-ghost" aria-label="Увеличить поле" disabled={zoom >= 2.5} onClick={() => setZoom(zoom + .1)}>+</button>
          </div>
        </div>
      </header>
      <main className="game-screen-main"><div className="game-panel">
        <Game key={`${me.id}-${id}`} />
      </div></main>
    </section>
  </GameView.Provider>;
}
