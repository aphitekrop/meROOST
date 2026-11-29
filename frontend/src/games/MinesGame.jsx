import GameSetup, { LEVELS } from './GameSetup.jsx';
import GameBoard from './GameView.jsx';
import { useState } from 'react';
import { flagMine, newMines, revealMine, validMines } from './mines.js';
import { GameTime, useGame } from './useGame.jsx';

export default function MinesGame() {
  const [game, setGame, saved] = useGame('mines', () => newMines(), validMines);
  const [choosing,setChoosing]=useState(true);
  const [flags, setFlags] = useState(false);
  function restart({level}) {setGame(newMines(level));setFlags(false);setChoosing(false);}
  if(choosing)return <GameSetup title="Сапёр" game={game} initial={{level:game.level}} groups={[{key:'level',label:'Размер поля',kind:'mines',options:LEVELS.map((o,i)=>({...o,detail:['9 × 9 · 10 мин','16 × 16 · 40 мин','30 × 16 · 99 мин'][i]}))}]} onStart={restart} onContinue={()=>setChoosing(false)}/>;
  return <>
    <div className="game-toolbar">
      <span>{({easy:'9 × 9 · 10 мин',medium:'16 × 16 · 40 мин',hard:'30 × 16 · 99 мин'})[game.level]}</span>
      <button className="btn btn-soft" onClick={() => setChoosing(true)}>Новая игра</button>
    </div>
    <div className="game-score"><span>Мин осталось: <b>{game.mines - game.cells.filter(c => c.flag).length}</b></span><button className="mine-reset" aria-label="Начать сапёра заново" onClick={() => setChoosing(true)}>{game.status === "lost" ? "😵" : game.status === "won" ? "😎" : "🙂"}</button><GameTime game={game} />
      <button className={`btn btn-sm ${flags ? 'btn-primary' : 'btn-soft'}`} aria-pressed={flags} onClick={() => setFlags(v => !v)}>⚑ Флажки</button>
    </div>
    <div className="game-announcement" role="status">{game.status === 'won' ? 'Все мины найдены. Победа!' : game.status === 'lost' ? 'Здесь была мина. Попробуем ещё?' : flags ? 'Касание ставит или снимает флажок' : 'Откройте клетку. Первый ход безопасен'}</div>
    <GameBoard label="Поле сапёра, масштабируется двумя пальцами">
      <div className="mine-board" style={{ '--cols': game.width }} role="group" aria-label="Сапёр">
        {game.cells.map((cell, index) => {
          const showMine = cell.mine && game.status === 'lost';
          const label = cell.flag ? 'Флажок' : cell.open ? cell.mine ? 'Мина' : cell.near ? `Мин рядом: ${cell.near}` : 'Пусто' : 'Закрытая клетка';
          return <button type="button" key={index} className={`mine-cell ${cell.open ? 'is-open' : ''} ${index === game.exploded ? 'is-exploded' : ''} mine-number-${cell.near}`}
            aria-label={`Строка ${Math.floor(index / game.width) + 1}, столбец ${index % game.width + 1}: ${label}`}
            disabled={game.status === 'won' || game.status === 'lost'}
            onClick={() => setGame(g => flags ? flagMine(g, index) : revealMine(g, index))}
            onContextMenu={e => { e.preventDefault(); setGame(g => flagMine(g, index)); }}>
            {showMine ? '✹' : cell.flag ? game.status === 'lost' && !cell.mine ? '×' : '⚑' : cell.open && cell.near ? cell.near : ''}
          </button>;
        })}
      </div>
    </GameBoard>
    <details className="game-help"><summary>Как играть</summary><p>Откройте все клетки без мин. Число показывает количество мин в восьми соседних клетках. На телефоне включайте «Флажки», на ПК можно нажать правой кнопкой мыши. Повторное нажатие на число открывает соседние клетки, если вокруг уже стоит нужное количество флажков. Неверный флажок не защищает от мины.</p></details>
    {!saved && <p className="alert alert-error">Хранилище устройства недоступно. Партия не сохранится после закрытия страницы.</p>}
  </>;
}
