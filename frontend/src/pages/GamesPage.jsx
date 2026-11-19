import { GameView, clampZoom, useGameView } from '../games/GameView.jsx';
import { Link, useParams } from 'react-router-dom';
import { useAuth } from '../auth.jsx';
import { ChevronRightIcon, GameIcon, SunIcon } from '../components/Icons.jsx';
import MinesGame from '../games/MinesGame.jsx';
import SudokuGame from '../games/SudokuGame.jsx';
import SolitaireGame from '../games/SolitaireGame.jsx';
import '../games/games.css';

const GAMES = {
  mines: { title: 'Сапёр', mark: '✹', description: 'Мины, числа и немного осторожности', component: MinesGame },
  sudoku: { title: 'Судоку', mark: '9', description: 'Девять цифр — одно решение', component: SudokuGame },
  solitaire: { title: 'Косынка', mark: '♠', description: 'Классика по одной или три карты', component: SolitaireGame },
};
export default function GamesPage() {
  const { game: id } = useParams();
  const { me } = useAuth();
  const chosen = GAMES[id];
  const [view, setView] = useGameView(me.id);
  const zoom = view.scales[id] || 1;
  const setZoom = value => setView(old => ({ ...old, scales: { ...old.scales, [id]: clampZoom(value) } }));
  if (!chosen) return <section className="games-page">
    <header className="games-heading"><span className="games-heading-icon"><GameIcon size={26} /></span><div><h1>Игры</h1><p className="muted">Небольшой перерыв в ленте</p></div></header>
    <div className="games-catalog">{Object.entries(GAMES).map(([key, game]) => <Link to={`/games/${key}`} key={key} className={`card game-tile game-tile-${key}`}>
      <span className="game-tile-mark" aria-hidden="true">{game.mark}</span><div><h2>{game.title}</h2><p>{game.description}</p></div><span className="game-tile-arrow" aria-hidden="true"><ChevronRightIcon /></span>
    </Link>)}</div>
    <p className="muted small games-save-note">Партии сохраняются на этом устройстве. Можно вернуться к ним позже.</p>
  </section>;
  const Game = chosen.component;
  return <GameView.Provider value={{ zoom, setZoom }}>
    <section className={`game-screen game-${id}`} data-game-theme={view.theme}>
      <header className="game-screen-header">
        <Link className="btn btn-ghost game-exit" to="/games" aria-label="Выйти из игры">← Игры</Link>
        <h1>{chosen.title}</h1>
        <div className="game-view-controls">
          <div className="game-zoom-buttons" role="group" aria-label="Масштаб игрового поля">
            <button className="btn btn-ghost" aria-label="Уменьшить поле" disabled={zoom <= .6} onClick={() => setZoom(zoom - .1)}>−</button>
            <button className="btn btn-ghost game-zoom-reset" aria-label="Сбросить масштаб" onClick={() => setZoom(1)}>{Math.round(zoom * 100)}%</button>
            <button className="btn btn-ghost" aria-label="Увеличить поле" disabled={zoom >= 2.5} onClick={() => setZoom(zoom + .1)}>+</button>
          </div>
          <button className="btn btn-soft game-theme-toggle" aria-label="Классическая тема" aria-pressed={view.theme === 'classic'}
            onClick={() => setView(old => ({ ...old, theme: old.theme === 'classic' ? 'roost' : 'classic' }))}>
            <SunIcon size={16} />{view.theme === 'classic' ? 'Классика' : 'Roost'}
          </button>
        </div>
      </header>
      <main className="game-screen-main"><div className="game-panel">
        <Game key={`${me.id}-${id}`} />
      </div></main>
    </section>
  </GameView.Provider>;
}
