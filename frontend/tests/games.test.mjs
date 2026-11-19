import test from 'node:test';
import assert from 'node:assert/strict';
import { flagMine, neighbors, newMines, revealMine, validMines } from '../src/games/mines.js';
import { enterSudoku, newSudoku, solutionCount, sudokuConflicts, undoSudoku, validSudoku } from '../src/games/sudoku.js';
import { drawSolitaire, moveSolitaire, newSolitaire, solitaireCards, undoSolitaire, validSolitaire } from '../src/games/solitaire.js';
const random = seed => () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };

test('mines: safe first area, exact mine count, flood, flags, victory and defeat', () => {
  for (const level of ['easy', 'medium', 'hard']) for (let seed = 1; seed <= 12; seed++) {
    const fresh = newMines(level), first = seed % fresh.cells.length;
    let game = revealMine(fresh, first, random(seed));
    assert(validMines(game)); assert.equal(game.cells.filter(c => c.mine).length, game.mines);
    assert([first, ...neighbors(game, first)].every(i => !game.cells[i].mine));
    assert(fresh.cells.every(c => !c.mine && !c.open));
    for (let i = 0; i < game.cells.length; i++) if (!game.cells[i].mine) game = revealMine(game, i);
    assert.equal(game.status, 'won'); assert.equal(game.cells.filter(c => c.flag).length, game.mines);
    assert.equal(revealMine(game, 0), game);
  }
  let game = flagMine(newMines(), 0); assert.equal(revealMine(game, 0), game);
  game = revealMine(flagMine(game, 0), 0, random(9));
  const mine = game.cells.findIndex(c => c.mine);
  assert.equal(revealMine(game, mine).status, 'lost');
});

test('mines: a mistaken flag can lose a chord, matching flags open safely', () => {
  const base = { width: 3, height: 3, mines: 1, generated: true, status: 'playing', moves: 1, cells: Array.from({ length: 9 }, (_, i) => ({ mine: i === 0, open: i === 4, flag: false, near: 0 })) };
  base.cells.forEach((c, i) => { c.near = neighbors(base, i).filter(j => base.cells[j].mine).length; });
  assert.equal(revealMine(flagMine(base, 2), 4).status, 'lost');
  assert.equal(revealMine(flagMine(base, 0), 4).status, 'won');
});

test('sudoku: generated levels have a single solution, correct rows/boxes, immutable clues', () => {
  for (const level of ['easy', 'medium', 'hard']) for (let seed = 1; seed <= 3; seed++) {
    const game = newSudoku(level, random(seed)); assert(validSudoku(game));
    assert.equal(solutionCount(game.puzzle), 1); assert.equal(sudokuConflicts(game.solution).size, 0);
    const clue = game.puzzle.findIndex(Boolean); assert.equal(enterSudoku(game, clue, 0), game);
    const duplicate = [...game.solution]; duplicate[0] = duplicate[1]; assert.equal(solutionCount(duplicate), 0);
  }
});

test('sudoku: notes, erasing, undo, solving and undo after victory', () => {
  let game = newSudoku('easy', random(42)); const i = game.puzzle.findIndex(n => !n);
  const noted = enterSudoku(game, i, 3, true); assert.equal(noted.notes[i], 4); assert.equal(noted.board[i], 0);
  assert.deepEqual(undoSudoku(noted).board, game.board);
  const filled = enterSudoku(noted, i, game.solution[i]); assert.equal(filled.notes[i], 0);
  assert.equal(enterSudoku(filled, i, 0).board[i], 0);
  for (let n = 0; n < 81; n++) if (!game.puzzle[n]) game = enterSudoku(game, n, game.solution[n]);
  assert.equal(game.status, 'won'); assert.equal(undoSudoku(game).status, 'playing');
});

test('solitaire: deal, draw-one/draw-three, recycling order and undo preserve all 52 cards', () => {
  for (const draw of [1, 3]) {
    const fresh = newSolitaire(draw, random(7)); let game = fresh;
    assert(validSolitaire(game)); assert.deepEqual(game.columns.map(p => p.length), [1, 2, 3, 4, 5, 6, 7]);
    assert(game.columns.every(p => p.filter(c => c.up).length === 1 && p.at(-1).up));
    game = drawSolitaire(game); assert.equal(game.waste.length, draw);
    assert.deepEqual(undoSolitaire(game), fresh);
    while (game.stock.length) game = drawSolitaire(game);
    assert.equal(game.waste.length, 24); game = drawSolitaire(game);
    assert.deepEqual(game.stock.map(c => c.id), fresh.stock.map(c => c.id)); assert(validSolitaire(game));
  }
});

test('solitaire: descending alternating runs, kings, suit foundations, flip and undo', () => {
  const c = (suit, rank, up = true) => ({ id: suit * 13 + rank - 1, suit, rank, up });
  const fresh = newSolitaire(1, random(4));
  const game = { ...fresh, columns: [[c(2, 8, false), c(1, 7), c(0, 6)], [c(0, 8)], [], [], [], [], []], waste: [c(1, 1)], stock: [], foundations: [[], [], [], []] };
  const source = { pile: 'column', column: 0, index: 1 };
  assert.equal(solitaireCards(game, source).length, 2);
  const moved = moveSolitaire(game, source, { pile: 'column', column: 1 });
  assert.equal(moved.columns[1].length, 3); assert.equal(moved.columns[0][0].up, true);
  assert.equal(game.columns[0][0].up, false); assert.deepEqual(undoSolitaire(moved), game);
  assert.equal(moveSolitaire(game, source, { pile: 'column', column: 2 }), game);
  assert.equal(moveSolitaire(game, { pile: 'waste' }, { pile: 'foundation', column: 0 }), game);
  const ace = moveSolitaire(game, { pile: 'waste' }, { pile: 'foundation', column: 1 });
  assert.equal(ace.foundations[1][0].rank, 1);
  const king = { ...game, waste: [c(0, 13)] };
  assert.notEqual(moveSolitaire(king, { pile: 'waste' }, { pile: 'column', column: 2 }), king);
  assert.equal(moveSolitaire(game, { pile: 'column', column: 0, index: 0 }, { pile: 'column', column: 2 }), game);
});

test('solitaire: complete a deal and preserve conservation through random legal moves', () => {
  const card = (suit, rank) => ({ id: suit * 13 + rank - 1, suit, rank, up: true });
  const near = { ...newSolitaire(), stock: [], waste: [card(0, 13)], columns: Array.from({length:7},()=>[]), foundations: Array.from({length:4},(_,s)=>Array.from({length:s===0?12:13},(_,i)=>card(s,i+1))) };
  assert(validSolitaire(near));
  const won = moveSolitaire(near, {pile:'waste'}, {pile:'foundation',column:0});
  assert.equal(won.status,'won'); assert(validSolitaire(won)); assert.equal(undoSolitaire(won).status,'playing');
  for(let seed=1;seed<=3;seed++){
    const rng=random(seed);let g=newSolitaire(seed===1?1:3,rng);
    for(let step=0;step<150;step++){
      const sources=[...g.columns.flatMap((p,column)=>p.flatMap((c,index)=>c.up?[{pile:'column',column,index}]:[])),...(g.waste.length?[{pile:'waste'}]:[]),...g.foundations.flatMap((p,column)=>p.length?[{pile:'foundation',column}]:[])];
      const moves=[];
      for(const source of sources)for(const pile of ['column','foundation'])for(let column=0;column<(pile==='column'?7:4);column++){const next=moveSolitaire(g,source,{pile,column});if(next!==g)moves.push(next);}
      const previous=g;
      g=moves.length&&rng()>.3?moves[Math.floor(rng()*moves.length)]:drawSolitaire(g);
      assert(validSolitaire(g));
      if(g!==previous)assert.deepEqual(undoSolitaire(g),{...previous,history:previous.history.slice(-49)});
    }
  }
});

test('solitaire: collect exposed cards in order, leave stock intact, undo the whole collection', async () => {
  const {collectSolitaire}=await import('../src/games/solitaire.js');
  const c=(suit,rank,up=true)=>({id:suit*13+rank-1,suit,rank,up});
  const g={...newSolitaire(),columns:[[c(0,2,false),c(0,1)],[c(1,1)],[],[],[],[],[]],waste:[c(2,1)],foundations:[[],[],[],[]]};
  const result=collectSolitaire(g);
  assert.equal(result.foundations.flat().length,4);
  assert.deepEqual(result.stock,g.stock);
  assert.equal(result.columns[0].length,0);
  assert.deepEqual(undoSolitaire(result),g);
  assert.equal(collectSolitaire(result),result);
  const win={...newSolitaire(),stock:[],waste:[c(0,13)],columns:Array.from({length:7},()=>[]),foundations:Array.from({length:4},(_,s)=>Array.from({length:s===0?12:13},(_,i)=>c(s,i+1)))};
  assert.equal(collectSolitaire(win).status,'won');
});
