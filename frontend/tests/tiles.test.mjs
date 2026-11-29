import test from 'node:test';
import assert from 'node:assert/strict';
import {newMahjong,mahjongPairs,freeTile,dealCandidates,removeMahjong,undoMahjong,shuffleMahjong,validMahjong} from '../src/games/mahjong.js';
import {newHexa,placeHexa,settleHexa,HEX_CELLS,hexNeighbors,undoHexa,hammerHexa,rerollHexa,validHexa} from '../src/games/hexa.js';
function seeded(seed){return()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296;};}
test('mahjong: all layouts and reshuffles have a constructive pair solution across 60 seeds',()=>{
 for(const level of ['easy','medium','hard'])for(let seed=1;seed<=60;seed++){
  let game=newMahjong(level,seeded(seed));assert(validMahjong(game));const original=game.tiles.length;
  // Recreate the removal-order geometry and pairing used by the deal.
  const rng=seeded(seed),plan=game.tiles.map(t=>({...t}));
  while(plan.some(t=>!t.removed)){const free=dealCandidates(plan),a=free.splice(Math.floor(rng()*free.length),1)[0],b=free[Math.floor(rng()*free.length)];assert.equal(a.face,b.face);game=removeMahjong(game,a.id,b.id);a.removed=b.removed=true;}
  assert.equal(game.status,'won');assert.equal(game.moves,original/2);
 }
 let game=newMahjong('medium',seeded(9)),[a,b]=mahjongPairs(game.tiles)[0],next=removeMahjong(game,a,b);assert.equal(next.tiles.filter(t=>t.removed).length,2);assert.equal(undoMahjong(next).tiles.filter(t=>t.removed).length,0);assert.equal(removeMahjong(game,a,a),game);assert(validMahjong(shuffleMahjong(next,seeded(4))));
 // Two remaining overlapping tiles cannot be freed by face reassignment alone.
 const deadlock={...newMahjong('medium'),tiles:newMahjong('medium').tiles.map(t=>({...t,removed:!(t.x===2&&t.y===2)}))};const flat=shuffleMahjong(deadlock,()=>0);assert(validMahjong(flat));assert.equal(mahjongPairs(flat.tiles).length,1);
});
test('hexa: adjacent stacks merge, tens clear, hidden colors remain; no non-adjacent merges',()=>{
 assert.equal(HEX_CELLS.length,19);for(let i=0;i<19;i++)for(const j of hexNeighbors(i))assert(hexNeighbors(j).includes(i));
 let board=HEX_CELLS.map(()=>[]),i=9,j=hexNeighbors(i)[0];board[i]=Array(4).fill(2);board[j]=Array(6).fill(2);let r=settleHexa(board);assert.equal(r.cleared,10);assert.equal(r.board.flat().length,0);assert.equal(board.flat().length,10);
 board=HEX_CELLS.map(()=>[]);board[i]=[1,1,2,2,2,2];board[j]=Array(6).fill(2);r=settleHexa(board);assert.equal(r.cleared,10);assert.deepEqual(r.board.flat(),[1,1]);
 board=HEX_CELLS.map(()=>[]);board[0]=Array(4).fill(1);board[18]=Array(6).fill(1);assert.equal(settleHexa(board).cleared,0);
});
test('hexa: placement, undo, tools, save validation, wins and full-board losses',()=>{
 let game=newHexa(seeded(8));assert(validHexa(game));let next=placeHexa(game,9,0,seeded(1));assert.equal(next.moves,1);assert(validHexa(next));assert.deepEqual(undoHexa(next).board,game.board);assert.equal(placeHexa(next,9,1),next);assert.equal(hammerHexa(next,9).hammers,2);assert.equal(rerollHexa(game,seeded(3)).rerolls,2);
 game={...newHexa(),score:90,board:HEX_CELLS.map(()=>[]),tray:[Array(5).fill(0),[1,1],[2,2]]};game.board[hexNeighbors(9)[0]]=Array(5).fill(0);assert.equal(placeHexa(game,9,0).status,'won');
 game={...newHexa(),board:HEX_CELLS.map(c=>[(c.q-c.r+6)%3]),tray:[[0],[1],[2]]};game.board[9]=[];assert.equal(placeHexa(game,9,0).status,'lost');
 for(let seed=1;seed<50;seed++){let g=newHexa(seeded(seed)),rng=seeded(seed);for(let n=0;n<40&&g.status==='playing';n++){const empty=g.board.map((s,i)=>s.length?-1:i).filter(i=>i>=0);g=placeHexa(g,empty[Math.floor(rng()*empty.length)],g.tray.findIndex(Boolean),rng);assert(validHexa(g));assert(g.board.every(s=>s.length<=30));}}
});

test('mahjong: turtle, butterfly and fortress all have legal solutions and valid saves',async()=>{
 const {MAHJONG_SHAPES,mahjongLayout}=await import('../src/games/mahjong.js');
 for(const shape of MAHJONG_SHAPES)for(const level of ['easy','medium','hard'])for(let seed=1;seed<=30;seed++){
  const layout=mahjongLayout(level,shape);assert.equal(layout.tiles.length%2,0);
  let game=newMahjong(level,seeded(seed),shape);assert(validMahjong(game),`${shape}/${level}`);
  const rng=seeded(seed),plan=game.tiles.map(t=>({...t}));
  while(plan.some(t=>!t.removed)){const free=dealCandidates(plan),a=free.splice(Math.floor(rng()*free.length),1)[0],b=free[Math.floor(rng()*free.length)];assert(a&&b);assert.equal(a.face,b.face);game=removeMahjong(game,a.id,b.id);a.removed=b.removed=true;}
  assert.equal(game.status,'won');assert(validMahjong(game));
 }
 // A version-1 rectangular save remains readable.
 const legacy=newMahjong('medium',seeded(5));legacy.version=1;delete legacy.shape;assert(validMahjong(legacy));
});
