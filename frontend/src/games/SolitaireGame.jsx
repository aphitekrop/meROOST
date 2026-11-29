import GameSetup from './GameSetup.jsx';
import GameBoard from './GameView.jsx';
import { useState } from 'react';
import { collectSolitaire, drawSolitaire, moveSolitaire, newSolitaire, rankLabel, redCard, solitaireCards, SUITS, undoSolitaire, validSolitaire } from './solitaire.js';
import { GameTime, useGame } from './useGame.jsx';

const cardName = c => `${({ 1: 'Туз', 11: 'Валет', 12: 'Дама', 13: 'Король' }[c.rank] || c.rank)} ${['пики', 'червы', 'трефы', 'бубны'][c.suit]}`;
function CardFace({ card }) {
  return <><span className="playing-card-corner">{rankLabel(card.rank)}<span>{SUITS[card.suit]}</span></span><span className="playing-card-suit" aria-hidden="true">{SUITS[card.suit]}</span></>;
}
export default function SolitaireGame() {
  const [game, setGame, saved] = useGame('solitaire', () => newSolitaire(), validSolitaire);
  const [choosing,setChoosing]=useState(true);
  const [selected, setSelected] = useState(null), [notice, setNotice] = useState('');
  function restart({draw}) {setGame(newSolitaire(Number(draw)));setSelected(null);setNotice('');setChoosing(false);}
  function attempt(target) {
    if (!selected) return false;
    const next = moveSolitaire(game, selected, target);
    if (next === game) { setNotice('Эта карта сюда не подходит'); return false; }
    setGame(next); setSelected(null); setNotice(''); return true;
  }
  function choose(source) {
    if (selected && source.pile === 'column' && attempt({ pile: 'column', column: source.column })) return;
    if (JSON.stringify(source) === JSON.stringify(selected)) { setSelected(null); setNotice(''); return; }
    if (solitaireCards(game, source).length) { setSelected(source); setNotice(''); }
  }
  function home(source = selected) {
    const cards = solitaireCards(game, source);
    if (cards.length !== 1) { setNotice('В дом можно перенести только одну верхнюю карту'); return; }
    const next = moveSolitaire(game, source, { pile: 'foundation', column: cards[0].suit });
    if (next === game) { setNotice('Сначала нужен туз, затем карты той же масти по порядку'); return; }
    setGame(next); setSelected(null); setNotice('');
  }
  function collect() {
    const next = collectSolitaire(game);
    setNotice(next === game ? 'Сейчас нет открытых карт для домов' : `Собрано карт: ${next.foundations.flat().length - game.foundations.flat().length}`);
    if (next !== game) { setGame(next); setSelected(null); }
  }
  const selection = solitaireCards(game, selected);
  if(choosing)return <GameSetup title="Косынка" game={game} initial={{draw:game.draw}} groups={[{key:'draw',label:'Раздача карт',kind:'solitaire',options:[{id:1,name:'По одной карте',detail:'Классическая раздача'},{id:3,name:'По три карты',detail:'Более сложный вариант'}]}]} onStart={restart} onContinue={()=>setChoosing(false)}/>;
  return <>
    <div className="game-toolbar">
      <span>Раздача по {game.draw===1?'одной карте':'три карты'}</span><button className="btn btn-soft" onClick={()=>setChoosing(true)}>Новая игра</button>
    </div>
    <div className="game-score"><span>В домах: <b>{game.foundations.flat().length}/52</b> · Ходов: {game.moves}</span><GameTime game={game} /></div>
    <div className="game-announcement" role="status">{game.status === 'won' ? 'Все карты собраны. Победа!' : notice || (selection.length ? `Выбрано: ${cardName(selection[0])}${selection.length > 1 ? ` и ещё ${selection.length - 1}` : ''}. Выберите место.` : 'Выберите карту, затем место для неё')}</div>
    <GameBoard fitToWidth className="solitaire-viewport" label="Поле косынки, масштабируется двумя пальцами" onBackgroundDoubleTap={collect}>
      <div className="solitaire-board">
        <div className="solitaire-top">
          <button className={`playing-card stock-card ${game.stock.length ? 'card-back' : 'card-slot'}`} onClick={() => { setGame(drawSolitaire); setSelected(null); setNotice(''); }} disabled={game.status === 'won' || !game.stock.length && !game.waste.length}
            aria-label={game.stock.length ? `Взять ${game.draw} ${game.draw === 1 ? 'карту' : 'карты'} из колоды. Осталось ${game.stock.length}` : 'Перевернуть сброс и повторить колоду'}><span>{game.stock.length ? '✦' : '↻'}</span></button>
          <div className="solitaire-waste">
            {game.waste.slice(-game.draw).map((c, i, shown) => <button key={c.id} data-card-id={c.id} type="button"
              className={`playing-card ${redCard(c) ? 'card-red' : ''} ${selected?.pile === 'waste' && i === shown.length - 1 ? 'card-selected' : ''}`}
              style={{ '--waste-offset': i, '--waste-count': shown.length }} disabled={i !== shown.length - 1 || game.status === 'won'}
              onClick={() => choose({ pile: 'waste' })} onDoubleClick={() => home({ pile: 'waste' })}
              aria-label={`${cardName(c)}${i !== shown.length - 1 ? ', пока недоступна' : ', сброс'}`}><CardFace card={c} /></button>)}
          </div>
          {game.foundations.map((pile, suit) => <button key={suit} className={`playing-card ${pile.length ? redCard(pile.at(-1)) ? 'card-red' : '' : 'card-slot'} ${selected?.pile === 'foundation' && selected.column === suit ? 'card-selected' : ''}`}
            aria-label={`Дом ${['пик', 'червей', 'треф', 'бубен'][suit]}: ${pile.length ? cardName(pile.at(-1)) : 'пусто'}`}
            onClick={() => { if (selected) attempt({ pile: 'foundation', column: suit }); else if (pile.length) choose({ pile: 'foundation', column: suit }); }}>
            {pile.length ? <CardFace card={pile.at(-1)} /> : <span>{SUITS[suit]}</span>}
          </button>)}
        </div>
        <div className="solitaire-columns">
          {game.columns.map((pile, column) => <div key={column} className="solitaire-column" style={{ height: `calc(var(--card-height) + ${Math.max(0, pile.length - 1)} * var(--card-step))` }}>
            <button className="playing-card card-slot" aria-label={`Пустой столбец ${column + 1}: можно положить короля`} onClick={() => attempt({ pile: 'column', column })} disabled={!!pile.length}>K</button>
            {pile.map((card, index) => <button key={card.id} data-card-id={card.id} type="button" className={`playing-card ${card.up ? redCard(card) ? 'card-red' : '' : 'card-back'} ${selected?.pile === 'column' && selected.column === column && selected.index <= index ? 'card-selected' : ''}`}
              style={{ top: `calc(${index} * var(--card-step))` }} disabled={!card.up || game.status === 'won'}
              aria-label={`${card.up ? cardName(card) : 'Закрытая карта'}, столбец ${column + 1}, карта ${index + 1}`}
              onClick={() => choose({ pile: 'column', column, index })} onDoubleClick={() => home({ pile: 'column', column, index })}>
              {card.up ? <CardFace card={card} /> : <span aria-hidden="true">✦</span>}
            </button>)}
          </div>)}
        </div>
      </div>
    </GameBoard>
    <div className="game-actions">
      <button className="btn btn-soft btn-sm" disabled={game.status === 'won'} onClick={collect}>Собрать в дома</button>
      <button className="btn btn-soft btn-sm" disabled={!game.history.length} onClick={() => { setGame(undoSolitaire); setSelected(null); setNotice(''); }}>Отменить ход</button>
      <button className="btn btn-soft btn-sm" disabled={!selected} onClick={() => home()}>В дом</button>
      <button className="btn btn-ghost btn-sm" disabled={!selected} onClick={() => { setSelected(null); setNotice(''); }}>Снять выбор</button>
    </div>
    <details className="game-help"><summary>Как играть</summary><p>Соберите четыре масти в домах от туза до короля. В столбцах карты кладутся по убыванию, чередуя красные и чёрные масти. В пустой столбец можно положить только короля или последовательность с королём. Нажмите карту, затем место назначения; переносить можно и открытую последовательность. Двойное нажатие на свободное поле или кнопка «Собрать в дома» переносит все доступные карты в дома; вся сборка отменяется одним ходом. Верхнюю карту отправляйте кнопкой «В дом» или двойным нажатием. Когда колода закончится, нажмите ↻ — число проходов не ограничено. Некоторые раздачи не имеют решения. На узком экране поле прокручивается вбок.</p></details>
    {!saved && <p className="alert alert-error">Хранилище устройства недоступно. Партия не сохранится после закрытия страницы.</p>}
  </>;
}
