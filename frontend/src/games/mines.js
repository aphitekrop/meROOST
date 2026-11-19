export const MINE_LEVELS = { easy: [9, 9, 10], medium: [16, 16, 40], hard: [30, 16, 99] };
export function newMines(level = 'easy') {
  const [width, height, mines] = MINE_LEVELS[level] || MINE_LEVELS.easy;
  return { level, width, height, mines, generated: false, cells: Array.from({ length: width * height }, () => ({ mine: false, open: false, flag: false, near: 0 })), status: 'ready', moves: 0, startedAt: null, finishedAt: null };
}
export function neighbors(game, index) {
  const x = index % game.width, y = Math.floor(index / game.width), result = [];
  for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
    if ((!dx && !dy) || x + dx < 0 || x + dx >= game.width || y + dy < 0 || y + dy >= game.height) continue;
    result.push((y + dy) * game.width + x + dx);
  }
  return result;
}
function plant(game, first, random) {
  const safe = new Set([first, ...neighbors(game, first)]);
  const slots = game.cells.map((_, i) => i).filter(i => !safe.has(i));
  for (let i = slots.length - 1; i > 0; i--) { const j = Math.floor(random() * (i + 1)); [slots[i], slots[j]] = [slots[j], slots[i]]; }
  for (const i of slots.slice(0, game.mines)) game.cells[i].mine = true;
  game.cells.forEach((cell, i) => { cell.near = neighbors(game, i).filter(n => game.cells[n].mine).length; });
  game.generated = true; game.status = 'playing'; game.startedAt = Date.now();
}
export function flagMine(game, index) {
  if (!game.cells[index] || game.cells[index].open || ['won', 'lost'].includes(game.status)) return game;
  if (!game.cells[index].flag && game.cells.filter(c => c.flag).length >= game.mines) return game;
  return { ...game, cells: game.cells.map((c, i) => i === index ? { ...c, flag: !c.flag } : c) };
}
export function revealMine(game, index, random = Math.random) {
  if (!game.cells[index] || game.cells[index].flag || ['won', 'lost'].includes(game.status)) return game;
  const next = { ...game, cells: game.cells.map(c => ({ ...c })) };
  if (!next.generated) plant(next, index, random);
  let stack = [index];
  if (next.cells[index].open) {
    const around = neighbors(next, index);
    if (!next.cells[index].near || around.filter(i => next.cells[i].flag).length !== next.cells[index].near) return game;
    stack = around.filter(i => !next.cells[i].flag && !next.cells[i].open);
  }
  let changed = false;
  while (stack.length) {
    const i = stack.pop(), cell = next.cells[i];
    if (cell.open || cell.flag) continue;
    cell.open = true; changed = true;
    if (cell.mine) { next.status = 'lost'; next.exploded = i; break; }
    if (!cell.near) stack.push(...neighbors(next, i));
  }
  if (!changed) return game;
  next.moves++;
  if (next.status !== 'lost' && next.cells.every(c => c.mine || c.open)) {
    next.status = 'won'; next.cells.forEach(c => { if (c.mine) c.flag = true; });
  }
  if (['lost', 'won'].includes(next.status)) next.finishedAt = Date.now();
  return next;
}
export function validMines(g) {
  const spec = MINE_LEVELS[g?.level];
  return !!spec && g.width === spec[0] && g.height === spec[1] && g.mines === spec[2] && Array.isArray(g.cells) && g.cells.length === g.width * g.height && g.cells.every(c => c && ['mine', 'open', 'flag'].every(k => typeof c[k] === 'boolean') && Number.isInteger(c.near) && c.near >= 0 && c.near <= 8) && ['ready', 'playing', 'won', 'lost'].includes(g.status) && typeof g.generated === 'boolean' && g.cells.filter(c => c.mine).length === (g.generated ? g.mines : 0);
}
