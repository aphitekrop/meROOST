import test from 'node:test';
import assert from 'node:assert/strict';
import {newSnake,stepSnake,turnSnake,validSnake} from '../src/games/snake.js';
import {new2048,move2048,undo2048,canMove2048,valid2048} from '../src/games/game2048.js';
import {newWater,scrambleWater,pourWater,undoWater,waterSolved,validWater,WATER_LEVELS} from '../src/games/water.js';
function rng(seed){return ()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296;};}
test('snake: no reversal or two queued turns; collisions and departing tail',()=>{
 const g=newSnake(()=>0);assert(validSnake(g));assert.equal(turnSnake(g,'left'),g);
 const up=turnSnake(g,'up');assert.equal(turnSnake(up,'left'),up);
 assert.equal(stepSnake({...g,body:[15,14,13]}).status,'lost');
 const tail={...g,body:[17,18,34,33],score:1,direction:'left',nextDirection:'down',food:0};assert.notEqual(stepSnake(tail).status,'lost');
 assert.equal(stepSnake({...g,body:[17,16,32,33,34],score:2,nextDirection:'down'}).status,'lost');
 assert.equal(validSnake({...g,direction:'__proto__'}),false);
});
test('snake: ten apples finish once and food never overlaps body',()=>{
 let g=newSnake(()=>0);
 for(let n=0;n<10;n++){
  if(n===7)g=turnSnake(g,'down');
  g=stepSnake({...g,food:g.body[0]+(n<7?1:16)},()=>0);
  assert(validSnake(g));assert(!g.body.includes(g.food));
 }
 assert.equal(g.status,'won');assert.equal(g.score,10);assert.equal(stepSnake(g),g);
});
test('2048: one merge per tile, score, unchanged moves and undo',()=>{
 const g={...new2048(()=>0),board:[2,2,2,2,...Array(12).fill(0)]};
 const next=move2048(g,'left',()=>0);assert.deepEqual(next.board.slice(0,4),[4,4,2,0]);assert.equal(next.score,8);assert(valid2048(next));
 assert.deepEqual(undo2048(next).board,g.board);
 const still={...g,board:[2,0,0,0,...Array(12).fill(0)]};assert.equal(move2048(still,'left'),still);
 assert.deepEqual(move2048(g,'right',()=>0).board.slice(0,4),[2,0,4,4]);
});
test('2048: win, blocked board and vertical movement',()=>{
 const base=new2048(()=>0);assert.equal(move2048({...base,board:[1024,1024,...Array(14).fill(0)]},'left',()=>0).status,'won');
 const blocked=[2,4,2,4,4,2,4,2,2,4,2,4,4,2,4,2];assert.equal(canMove2048(blocked),false);
 assert.equal(move2048({...base,board:[2,0,0,0,2,0,0,0,...Array(8).fill(0)]},'up',()=>0).board[0],4);
});
test('water: pour only matching colors, maximal group and undo',()=>{
 const base=newWater('easy',rng(1));const g={...base,tubes:[[0,1,1],[1],[2,2,2,2],[3,3,3,3],[0,0,0,1],[]]};assert(validWater(g));
 assert.equal(pourWater(g,0,2),g);assert.equal(pourWater(g,0,0),g);
 const next=pourWater(g,0,1);assert.deepEqual(next.tubes[0],[0]);assert.deepEqual(next.tubes[1],[1,1,1]);assert(validWater(next));assert.deepEqual(undoWater(next).tubes,g.tubes);
});
test('water: every difficulty has correct counts and a constructive solution, across 60 seeds',()=>{
 for(const [level,colors] of Object.entries(WATER_LEVELS))for(let seed=1;seed<=20;seed++){
  const puzzle=scrambleWater(colors,rng(seed));let g={...newWater(level,rng(1)),tubes:puzzle.tubes};assert(validWater(g));assert(!waterSolved(g.tubes));
  for(const [from,to] of puzzle.solution){if(g.status==='won')break;const next=pourWater(g,from,to);assert.notEqual(next,g,`${level}/${seed}: inverse must be legal`);g=next;}
  assert.equal(g.status,'won',`${level}/${seed}`);assert(waterSolved(g.tubes));assert(validWater(g));
 }
 assert.equal(validWater({...newWater(),tubes:[]}),false);
});
