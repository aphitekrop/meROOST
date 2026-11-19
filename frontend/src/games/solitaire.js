import { shuffled } from './sudoku.js';
export const SUITS = ['♠', '♥', '♣', '♦'];
export const rankLabel = n => ({ 1: 'A', 11: 'J', 12: 'Q', 13: 'K' }[n] || String(n));
export const redCard = card => card.suit === 1 || card.suit === 3;
export function newSolitaire(draw = 1, random = Math.random) {
  const deck = shuffled(Array.from({ length: 52 }, (_, id) => ({ id, suit: Math.floor(id / 13), rank: id % 13 + 1, up: false })), random);
  const columns = Array.from({ length: 7 }, (_, col) => Array.from({ length: col + 1 }, (_, i) => ({ ...deck.pop(), up: i === col })));
  return { draw: draw === 3 ? 3 : 1, columns, stock: deck, waste: [], foundations: [[], [], [], []], history: [], moves: 0, passes: 0, status: 'playing', startedAt: null, finishedAt: null };
}
function snapshot(g) { const { history, ...state } = g; return state; }
function save(game, patch) {
  const next = { ...game, ...patch, history: [...game.history, snapshot(game)].slice(-50), moves: game.moves + 1, startedAt: game.startedAt || Date.now() };
  if (next.foundations.every(p => p.length === 13)) { next.status = 'won'; next.finishedAt = Date.now(); }
  return next;
}
export function drawSolitaire(game) {
  if (game.status === 'won') return game;
  if (!game.stock.length) {
    if (!game.waste.length) return game;
    return save(game, { stock: [...game.waste].reverse().map(c => ({ ...c, up: false })), waste: [], passes: game.passes + 1 });
  }
  const stock = [...game.stock], waste = [...game.waste];
  for (let n = 0; n < game.draw && stock.length; n++) waste.push({ ...stock.pop(), up: true });
  return save(game, { stock, waste });
}
export function solitaireCards(game, source) {
  if (!source) return [];
  if (source.pile === 'waste') return game.waste.length ? [game.waste.at(-1)] : [];
  if (source.pile === 'foundation') return game.foundations[source.column]?.length ? [game.foundations[source.column].at(-1)] : [];
  if (source.pile !== 'column' || !Number.isInteger(source.index) || source.index < 0) return [];
  const cards = game.columns[source.column]?.slice(source.index) || [];
  if (!cards.length || cards.some(c => !c.up)) return [];
  return cards.every((c, i) => !i || (cards[i - 1].rank === c.rank + 1 && redCard(cards[i - 1]) !== redCard(c))) ? cards : [];
}
export function moveSolitaire(game, source, target) {
  if (game.status === 'won' || !source || !target || source.pile === target.pile && source.column === target.column) return game;
  const cards = solitaireCards(game, source), card = cards[0];
  if (!card || !Number.isInteger(target.column)) return game;
  if (target.pile === 'foundation') {
    const pile = game.foundations[target.column];
    if (!pile || cards.length !== 1 || card.suit !== target.column || card.rank !== pile.length + 1) return game;
  } else if (target.pile === 'column') {
    const pile = game.columns[target.column];
    if (!pile || (pile.length ? !pile.at(-1).up || pile.at(-1).rank !== card.rank + 1 || redCard(pile.at(-1)) === redCard(card) : card.rank !== 13)) return game;
  } else return game;
  const columns = game.columns.map(p => [...p]), foundations = game.foundations.map(p => [...p]);
  let waste = [...game.waste];
  if (source.pile === 'column') {
    columns[source.column] = columns[source.column].slice(0, source.index);
    const last = columns[source.column].at(-1);
    if (last && !last.up) columns[source.column][columns[source.column].length - 1] = { ...last, up: true };
  } else if (source.pile === 'waste') waste.pop();
  else foundations[source.column].pop();
  (target.pile === 'column' ? columns : foundations)[target.column].push(...cards);
  return save(game, { columns, foundations, waste });
}
export function undoSolitaire(game) {
  if (!game.history.length) return game;
  return { ...game.history.at(-1), history: game.history.slice(0, -1) };
}
export function validSolitaire(g) {
  if (!g || ![1, 3].includes(g.draw) || !Array.isArray(g.columns) || g.columns.length !== 7 || !Array.isArray(g.foundations) || g.foundations.length !== 4 || !Array.isArray(g.history) || g.history.length > 50) return false;
  const valid = state => {
    const piles = [state.stock, state.waste, ...state.columns, ...state.foundations];
    if (piles.some(p => !Array.isArray(p))) return false;
    const cards = piles.flat();
    if (cards.length !== 52 || new Set(cards.map(c => c?.id)).size !== 52 || !cards.every(c => c && Number.isInteger(c.id) && c.id >= 0 && c.id < 52 && c.suit === Math.floor(c.id / 13) && c.rank === c.id % 13 + 1 && typeof c.up === 'boolean')) return false;
    return state.stock.every(c => !c.up) && state.waste.every(c => c.up) && state.foundations.every((pile, suit) => pile.every((c, i) => c.up && c.suit === suit && c.rank === i + 1)) && state.columns.every(pile => {
      const first = pile.findIndex(c => c.up);
      return !pile.length || first >= 0 && pile.slice(first).every((c, i, run) => c.up && (!i || run[i - 1].rank === c.rank + 1 && redCard(run[i - 1]) !== redCard(c)));
    });
  };
  return ['playing', 'won'].includes(g.status) && valid(g) && g.history.every(h => Array.isArray(h.columns) && h.columns.length === 7 && Array.isArray(h.foundations) && h.foundations.length === 4 && valid(h));
}

// Move only exposed cards that already fit a foundation; never draw the stock.
export function collectSolitaire(game) {
  let next = game;
  for (let count = 0; count < 52 && next.status !== 'won'; count++) {
    const sources = [...(next.waste.length ? [{ pile: 'waste' }] : []), ...next.columns.flatMap((pile, column) => pile.length && pile.at(-1).up ? [{ pile: 'column', column, index: pile.length - 1 }] : [])];
    let moved = false;
    for (const source of sources) {
      const card = solitaireCards(next, source)[0];
      const candidate = moveSolitaire(next, source, { pile: 'foundation', column: card.suit });
      if (candidate !== next) { next = candidate; moved = true; break; }
    }
    if (!moved) break;
  }
  if (next === game) return game;
  return { ...next, history: [...game.history, snapshot(game)].slice(-50) };
}
