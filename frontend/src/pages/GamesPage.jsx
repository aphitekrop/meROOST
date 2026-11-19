import { Link, useParams } from 'react-router-dom';
import { useAuth } from '../auth.jsx';
import { ChevronRightIcon, GameIcon } from '../components/Icons.jsx';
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
  if (!chosen) return <section className="games-page">
    <header className="games-heading"><span className="games-heading-icon"><GameIcon size={26} /></span><div><h1>Игры</h1><p className="muted">Небольшой перерыв в ленте</p></div></header>
    <div className="games-catalog">{Object.entries(GAMES).map(([key, game]) => <Link to={`/games/${key}`} key={key} className={`card game-tile game-tile-${key}`}>
      <span className="game-tile-mark" aria-hidden="true">{game.mark}</span><div><h2>{game.title}</h2><p>{game.description}</p></div><span className="game-tile-arrow" aria-hidden="true"><ChevronRightIcon /></span>
    </Link>)}</div>
    <p className="muted small games-save-note">Партии сохраняются на этом устройстве. Можно вернуться к ним позже.</p>
  </section>;
  const Game = chosen.component;
  return <section className="games-page">
    <Link className="game-back" to="/games">← Все игры</Link>
    <div className="card game-panel"><header className="game-panel-title"><h1>{chosen.title}</h1><span className="game-title-mark" aria-hidden="true">{chosen.mark}</span></header>
      <Game key={`${me.id}-${id}`} />
    </div>
  </section>;
}
