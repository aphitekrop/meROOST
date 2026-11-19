const DIGITS = [1, 2, 3, 4, 5, 6, 7, 8, 9];
export function shuffled(items, random = Math.random) {
  const result = [...items];
  for (let i = result.length - 1; i > 0; i--) { const j = Math.floor(random() * (i + 1)); [result[i], result[j]] = [result[j], result[i]]; }
  return result;
}
export function sudokuPeers(index) {
  const row = Math.floor(index / 9), col = index % 9;
  return Array.from({ length: 81 }, (_, i) => i).filter(i => i !== index && (Math.floor(i / 9) === row || i % 9 === col || (Math.floor(i / 27) === Math.floor(row / 3) && Math.floor((i % 9) / 3) === Math.floor(col / 3))));
}
const PEERS = Array.from({ length: 81 }, (_, i) => sudokuPeers(i));
export function solutionCount(input, limit = 2) {
  const board = [...input]; let count = 0;
  if (board.some((n, i) => n && PEERS[i].some(j => board[j] === n))) return 0;
  function visit() {
    if (count >= limit) return;
    let at = -1, choices = DIGITS;
    for (let i = 0; i < 81; i++) if (!board[i]) {
      const available = DIGITS.filter(n => !PEERS[i].some(j => board[j] === n));
      if (!available.length) return;
      if (at === -1 || available.length < choices.length) { at = i; choices = available; }
      if (available.length === 1) break;
    }
    if (at === -1) { count++; return; }
    for (const n of choices) { board[at] = n; visit(); if (count >= limit) break; }
    board[at] = 0;
  }
  visit(); return count;
}
export function newSudoku(level = 'easy', random = Math.random) {
  if (!['easy', 'medium', 'hard'].includes(level)) level = 'easy';
  const order = () => shuffled([0, 1, 2], random).flatMap(b => shuffled([0, 1, 2], random).map(n => b * 3 + n));
  const rows = order(), cols = order(), digits = shuffled(DIGITS, random);
  const solution = rows.flatMap(row => cols.map(col => digits[(row * 3 + Math.floor(row / 3) + col) % 9]));
  const puzzle = [...solution], target = { easy: 36, medium: 45, hard: 52 }[level]; let removed = 0;
  for (const i of shuffled(Array.from({ length: 81 }, (_, n) => n), random)) {
    const old = puzzle[i]; puzzle[i] = 0;
    if (solutionCount(puzzle) !== 1) puzzle[i] = old;
    else if (++removed >= target) break;
  }
  return { level, puzzle, solution, board: [...puzzle], notes: Array(81).fill(0), history: [], moves: 0, hints: 0, status: 'playing', startedAt: Date.now(), finishedAt: null };
}
export function enterSudoku(game, index, value, note = false, hint = false) {
  if (game.status === 'won' || !Number.isInteger(index) || index < 0 || index >= 81 || game.puzzle[index] || !Number.isInteger(value) || value < 0 || value > 9) return game;
  if (note && value && game.board[index]) return game;
  const board = [...game.board], notes = [...game.notes];
  if (note && value && !board[index]) notes[index] ^= 1 << (value - 1);
  else {
    board[index] = value; notes[index] = 0;
    if (value) for (const p of PEERS[index]) notes[p] &= ~(1 << (value - 1));
  }
  if (board.every((n, i) => n === game.board[i]) && notes.every((n, i) => n === game.notes[i])) return game;
  const won = board.every((n, i) => n === game.solution[i]);
  return { ...game, board, notes, history: [...game.history, { board: game.board, notes: game.notes, hints: game.hints }].slice(-50), moves: game.moves + 1, hints: game.hints + Number(hint), status: won ? 'won' : 'playing', finishedAt: won ? Date.now() : null };
}
export function undoSudoku(game) {
  if (!game.history.length) return game;
  return { ...game, ...game.history.at(-1), history: game.history.slice(0, -1), moves: Math.max(0, game.moves - 1), status: 'playing', finishedAt: null };
}
export function sudokuConflicts(board) {
  return new Set(board.map((n, i) => n && PEERS[i].some(j => board[j] === n) ? i : -1).filter(i => i >= 0));
}
export function validSudoku(g) {
  const row = a => Array.isArray(a) && a.length === 81 && a.every(n => Number.isInteger(n) && n >= 0 && n <= 9);
  const notes = a => Array.isArray(a) && a.length === 81 && a.every(n => Number.isInteger(n) && n >= 0 && n <= 511);
  return !!g && row(g.puzzle) && row(g.solution) && row(g.board) && notes(g.notes) && !g.solution.includes(0) && sudokuConflicts(g.solution).size === 0 && g.puzzle.every((n, i) => !n || (n === g.solution[i] && n === g.board[i])) && Array.isArray(g.history) && g.history.length <= 50 && g.history.every(h => row(h.board) && notes(h.notes) && g.puzzle.every((n, i) => !n || h.board[i] === n)) && ['playing', 'won'].includes(g.status) && Number.isSafeInteger(g.hints) && g.hints >= 0 && (g.status !== 'won' || g.board.every((n, i) => n === g.solution[i]));
}
