import GameSetup, { LEVELS } from './GameSetup.jsx';
import GameBoard from './GameView.jsx';
import { useEffect, useState } from 'react';
import { enterSudoku, newSudoku, sudokuConflicts, sudokuPeers, undoSudoku, validSudoku } from './sudoku.js';
import { GameTime, useGame } from './useGame.jsx';

export default function SudokuGame() {
  const [game, setGame, saved] = useGame('sudoku', () => newSudoku(), validSudoku);
  const [selected, setSelected] = useState(null), [notes, setNotes] = useState(false), [check, setCheck] = useState(false);
  const [choosing,setChoosing]=useState(true),[digitFirst,setDigitFirst]=useState(true),[brush,setBrush]=useState(null);
  const conflicts = sudokuConflicts(game.board);
  const peers = new Set(selected === null ? [] : sudokuPeers(selected));
  function enter(value) { if (selected !== null) { setGame(g => enterSudoku(g, selected, value, notes)); setCheck(false); } }
  function restart({level}) {setGame(newSudoku(level));setSelected(null);setBrush(null);setCheck(false);setNotes(false);setChoosing(false);}
  function pickCell(index){setSelected(index);if(digitFirst&&brush!==null&&!game.puzzle[index]){setGame(g=>enterSudoku(g,index,brush,notes));setCheck(false);}}
  function pickNumber(value){if(digitFirst)setBrush(value);else enter(value);}
  function key(event) {
    if (event.ctrlKey || event.metaKey || event.altKey || (event.isComposing||event.nativeEvent?.isComposing)) return;
    if (/^[1-9]$/.test(event.key)) { event.preventDefault(); pickNumber(Number(event.key)); }
    if (['Backspace', 'Delete', '0'].includes(event.key)) { event.preventDefault(); pickNumber(0); }
    const shift = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -9, ArrowDown: 9 }[event.key];
    if (shift) {
      event.preventDefault(); const next = Math.max(0, Math.min(80, (selected ?? 0) + shift));
      setSelected(next); document.getElementById(`sudoku-${next}`)?.focus();
    }
  }
  useEffect(()=>{if(choosing)return;const handle=event=>{if(event.target.closest?.('input,select,textarea'))return;key(event);};window.addEventListener('keydown',handle);return()=>window.removeEventListener('keydown',handle);},[choosing,game,selected,digitFirst,notes,brush]);
  const wrong = check ? game.board.filter((n, i) => n && n !== game.solution[i]).length : 0;
  const matching=digitFirst?brush:game.board[selected];
  const counts=Array.from({length:9},(_,n)=>game.board.filter(v=>v===n+1).length);
  if(choosing)return <GameSetup title="Судоку" game={game} initial={{level:game.level}} groups={[{key:'level',label:'Сложность',kind:'sudoku',options:LEVELS.map((o,i)=>({...o,detail:['Больше открытых чисел','Классическая задача','Меньше открытых чисел'][i]}))}]} onStart={restart} onContinue={()=>setChoosing(false)}/>;
  return <>
    <div className="game-toolbar">
      <span>Сложность: {LEVELS.find(o=>o.id===game.level)?.name}</span><button className="btn btn-soft" onClick={()=>setChoosing(true)}>Новая игра</button>
    </div>
    <div className="game-score"><span>Заполнено: <b>{game.board.filter(Boolean).length}/81</b></span><GameTime game={game} /></div>
    <div className="game-announcement" role="status">{game.status === 'won' ? 'Судоку решено. Отличная работа!' : check ? wrong ? `Проверьте выделенные клетки: ${wrong}` : 'В заполненных клетках ошибок нет' : digitFirst ? brush===null?'Выберите цифру внизу, затем заполняйте ею клетки':brush===0?'Ластик: нажимайте на клетки, чтобы стереть':`Выбрана цифра ${brush}${notes?' · заметки':''}. Нажимайте на клетки` : selected === null ? 'Выберите клетку и число' : notes ? 'Режим заметок' : game.puzzle[selected] ? 'Это число задано в условии' : 'Введите число или выберите его внизу'}</div>
    <div className="sudoku-input-mode" role="group" aria-label="Порядок ввода"><button type="button" className={`btn btn-sm ${digitFirst?'btn-primary':'btn-soft'}`} aria-pressed={digitFirst} onClick={()=>setDigitFirst(true)}>Сначала цифра</button><button type="button" className={`btn btn-sm ${!digitFirst?'btn-primary':'btn-soft'}`} aria-pressed={!digitFirst} onClick={()=>setDigitFirst(false)}>Сначала клетка</button></div>
    <div className="sudoku-play-layout"><GameBoard label="Поле судоку, масштабируется двумя пальцами">
    <div className="sudoku-board" role="group" aria-label="Поле судоку">
      {game.board.map((n, i) => <button type="button" id={`sudoku-${i}`} key={i}
        className={`sudoku-cell ${game.puzzle[i] ? 'is-given' : ''} ${i === selected ? 'is-selected' : peers.has(i) ? 'is-peer' : ''} ${n && n === matching ? 'is-same' : ''} ${conflicts.has(i) || check && n && n !== game.solution[i] ? 'is-error' : ''} ${i % 9 === 2 || i % 9 === 5 ? 'box-right' : ''} ${Math.floor(i / 9) === 2 || Math.floor(i / 9) === 5 ? 'box-bottom' : ''}`}
        aria-label={`Строка ${Math.floor(i / 9) + 1}, столбец ${i % 9 + 1}: ${n || 'пусто'}${game.puzzle[i] ? ', задано' : ''}`}
        aria-invalid={conflicts.has(i) || !!(check && n && n !== game.solution[i])} aria-pressed={i === selected} onClick={() => pickCell(i)}>
        {n || <span className="sudoku-notes" aria-label="Заметки">{Array.from({ length: 9 }, (_, d) => <span key={d}>{game.notes[i] & (1 << d) ? d + 1 : ''}</span>)}</span>}
      </button>)}
    </div>
    </GameBoard><div className="sudoku-controls">
    <div className="sudoku-pad" aria-label="Выбор числа">{Array.from({length:9},(_,i)=>{const n=i+1,complete=counts[i]===9&&!game.board.some((v,cell)=>v===n&&conflicts.has(cell));return <button type="button" className={`btn btn-soft ${brush===n&&digitFirst?'is-brush':''} ${complete?'is-complete':''}`} key={n} aria-label={`Цифра ${n}, на поле ${counts[i]} из 9${complete?', расставлена':''}`} aria-pressed={digitFirst&&brush===n} onClick={()=>pickNumber(n)} disabled={game.status==='won'||!digitFirst&&(selected===null||!!game.puzzle[selected])}><b>{n}</b><small>{complete?'✓':`${counts[i]}/9`}</small></button>;})}</div>
    <div className="game-actions">
      <button className={`btn btn-sm ${notes ? 'btn-primary' : 'btn-soft'}`} aria-pressed={notes} onClick={() => setNotes(n => !n)}>Заметки</button>
      <button className={`btn btn-sm ${digitFirst&&brush===0?'btn-primary':'btn-soft'}`} aria-pressed={digitFirst&&brush===0} onClick={()=>pickNumber(0)} disabled={game.status==='won'||!digitFirst&&(selected===null||!!game.puzzle[selected])}>{digitFirst?'Ластик':'Стереть'}</button>
      <button className="btn btn-soft btn-sm" disabled={!game.history.length} onClick={() => { setGame(undoSudoku); setCheck(false); }}>Отменить ход</button>
      <button className="btn btn-soft btn-sm" onClick={() => setCheck(v => !v)}>Проверить</button>
      <button className="btn btn-ghost btn-sm" disabled={selected === null || !!game.puzzle[selected] || game.status === 'won'} onClick={() => { setGame(g => enterSudoku(g, selected, g.solution[selected], false, true)); setCheck(false); }}>Подсказка</button>
    </div>
    </div></div>
    <details className="game-help"><summary>Как играть</summary><p>В каждой строке, столбце и квадрате 3 × 3 должны быть все числа от 1 до 9 без повторений. Каждая задача имеет единственное решение. В режиме «Сначала цифра» выберите число и нажимайте на несколько клеток подряд. Его повторы подсвечиваются. Зелёная отметка в меню означает, что все девять экземпляров расставлены без конфликтов. Заметки помогают записать возможные варианты. На ПК можно вводить цифры с клавиатуры, перемещаться стрелками и стирать клавишей Delete.</p></details>
    {!saved && <p className="alert alert-error">Хранилище устройства недоступно. Партия не сохранится после закрытия страницы.</p>}
  </>;
}
