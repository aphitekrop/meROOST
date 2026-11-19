import GameBoard from './GameView.jsx';
import { useState } from 'react';
import { enterSudoku, newSudoku, sudokuConflicts, sudokuPeers, undoSudoku, validSudoku } from './sudoku.js';
import { GameTime, useGame } from './useGame.jsx';

export default function SudokuGame() {
  const [game, setGame, saved] = useGame('sudoku', () => newSudoku(), validSudoku);
  const [selected, setSelected] = useState(null), [notes, setNotes] = useState(false), [check, setCheck] = useState(false);
  const conflicts = sudokuConflicts(game.board);
  const peers = new Set(selected === null ? [] : sudokuPeers(selected));
  function enter(value) { if (selected !== null) { setGame(g => enterSudoku(g, selected, value, notes)); setCheck(false); } }
  function restart(level = game.level) {
    if (game.moves && game.status !== 'won' && !window.confirm('Начать новое судоку? Текущая партия заменится.')) return;
    setGame(newSudoku(level)); setSelected(null); setCheck(false);
  }
  function key(event) {
    if (event.ctrlKey || event.metaKey || event.altKey || event.nativeEvent.isComposing) return;
    if (/^[1-9]$/.test(event.key)) { event.preventDefault(); enter(Number(event.key)); }
    if (['Backspace', 'Delete', '0'].includes(event.key)) { event.preventDefault(); enter(0); }
    const shift = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -9, ArrowDown: 9 }[event.key];
    if (shift) {
      event.preventDefault(); const next = Math.max(0, Math.min(80, (selected ?? 0) + shift));
      setSelected(next); document.getElementById(`sudoku-${next}`)?.focus();
    }
  }
  const wrong = check ? game.board.filter((n, i) => n && n !== game.solution[i]).length : 0;
  return <>
    <div className="game-toolbar">
      <label>Сложность <select className="input" value={game.level} onChange={e => restart(e.target.value)}><option value="easy">Легко</option><option value="medium">Средне</option><option value="hard">Сложно</option></select></label>
      <button className="btn btn-soft" onClick={() => restart()}>Новая игра</button>
    </div>
    <div className="game-score"><span>Заполнено: <b>{game.board.filter(Boolean).length}/81</b></span><GameTime game={game} /></div>
    <div className="game-announcement" role="status">{game.status === 'won' ? 'Судоку решено. Отличная работа!' : check ? wrong ? `Проверьте выделенные клетки: ${wrong}` : 'В заполненных клетках ошибок нет' : selected === null ? 'Выберите клетку и число' : notes ? 'Режим заметок' : game.puzzle[selected] ? 'Это число задано в условии' : 'Введите число или выберите его внизу'}</div>
    <div className="sudoku-play-layout"><GameBoard label="Поле судоку, масштабируется двумя пальцами">
    <div className="sudoku-board" role="group" aria-label="Поле судоку" onKeyDown={key}>
      {game.board.map((n, i) => <button type="button" id={`sudoku-${i}`} key={i}
        className={`sudoku-cell ${game.puzzle[i] ? 'is-given' : ''} ${i === selected ? 'is-selected' : peers.has(i) ? 'is-peer' : ''} ${selected !== null && n && n === game.board[selected] ? 'is-same' : ''} ${conflicts.has(i) || check && n && n !== game.solution[i] ? 'is-error' : ''} ${i % 9 === 2 || i % 9 === 5 ? 'box-right' : ''} ${Math.floor(i / 9) === 2 || Math.floor(i / 9) === 5 ? 'box-bottom' : ''}`}
        aria-label={`Строка ${Math.floor(i / 9) + 1}, столбец ${i % 9 + 1}: ${n || 'пусто'}${game.puzzle[i] ? ', задано' : ''}`}
        aria-invalid={conflicts.has(i) || !!(check && n && n !== game.solution[i])} aria-pressed={i === selected} onClick={() => setSelected(i)}>
        {n || <span className="sudoku-notes" aria-label="Заметки">{Array.from({ length: 9 }, (_, d) => <span key={d}>{game.notes[i] & (1 << d) ? d + 1 : ''}</span>)}</span>}
      </button>)}
    </div>
    </GameBoard><div className="sudoku-controls">
    <div className="sudoku-pad" aria-label="Выбор числа">{Array.from({ length: 9 }, (_, n) => <button className="btn btn-soft" key={n} onClick={() => enter(n + 1)} disabled={selected === null || !!game.puzzle[selected] || game.status === 'won'}>{n + 1}</button>)}</div>
    <div className="game-actions">
      <button className={`btn btn-sm ${notes ? 'btn-primary' : 'btn-soft'}`} aria-pressed={notes} onClick={() => setNotes(n => !n)}>Заметки</button>
      <button className="btn btn-soft btn-sm" onClick={() => enter(0)} disabled={selected === null || !!game.puzzle[selected] || game.status === 'won'}>Стереть</button>
      <button className="btn btn-soft btn-sm" disabled={!game.history.length} onClick={() => { setGame(undoSudoku); setCheck(false); }}>Отменить ход</button>
      <button className="btn btn-soft btn-sm" onClick={() => setCheck(v => !v)}>Проверить</button>
      <button className="btn btn-ghost btn-sm" disabled={selected === null || !!game.puzzle[selected] || game.status === 'won'} onClick={() => { setGame(g => enterSudoku(g, selected, g.solution[selected], false, true)); setCheck(false); }}>Подсказка</button>
    </div>
    </div></div>
    <details className="game-help"><summary>Как играть</summary><p>В каждой строке, столбце и квадрате 3 × 3 должны быть все числа от 1 до 9 без повторений. Каждая задача имеет единственное решение. Заметки помогают записать возможные варианты. На ПК можно вводить цифры с клавиатуры, перемещаться стрелками и стирать клавишей Delete.</p></details>
    {!saved && <p className="alert alert-error">Хранилище устройства недоступно. Партия не сохранится после закрытия страницы.</p>}
  </>;
}
