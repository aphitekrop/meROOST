import test from 'node:test';
import assert from 'node:assert/strict';
import {newSnake,stepSnake} from '../src/games/snake.js';
import {new2048,move2048,valid2048} from '../src/games/game2048.js';
import {newHexa,placeHexa,rerollHexa,hammerHexa,hexNeighbors} from '../src/games/hexa.js';
test('reward modes: snake wraps across edges, classic still collides',()=>{
 const game={...newSnake(),body:[15,14,13],direction:'right',nextDirection:'right',food:50};
 assert.equal(stepSnake(game).status,'lost');const wrapped=stepSnake({...game,mode:'snake_wrap'});assert.equal(wrapped.body[0],0);assert.equal(wrapped.status,'playing');
});
test('reward modes: 4096 target does not finish early at 2048',()=>{
 const game={...new2048(()=>.2,4096),board:[1024,1024,...Array(14).fill(0)]};const next=move2048(game,'left',()=>.1);assert.equal(next.status,'playing');assert(next.board.includes(2048));assert(valid2048(next));const won=move2048({...game,board:[2048,2048,...Array(14).fill(0)]},'left',()=>.1);assert.equal(won.status,'won');assert(won.board.includes(4096));assert(valid2048(won));
});
test('reward modes: Hexa challenge ends at 35 moves, including tools; last move can win',()=>{
 const game={...newHexa(),mode:'hexa_sprint',moves:34,tray:[[0],[1],[2]]};assert.equal(placeHexa(game,9,0).status,'lost');assert.equal(rerollHexa(game).status,'lost');const occupied={...game,board:game.board.map((s,i)=>i===9?[1]:s)};assert.equal(hammerHexa(occupied,9).status,'lost');const win={...game,score:90,tray:[Array(5).fill(0),[1],[2]]};win.board[hexNeighbors(9)[0]]=Array(5).fill(0);assert.equal(placeHexa(win,9,0).status,'won');
});
