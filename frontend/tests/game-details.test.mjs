import test from 'node:test';
import assert from 'node:assert/strict';
import {trackAssists,roundDetails} from '../src/games/gameDetails.js';
test('award assistance metadata survives undo but resets for a new run',()=>{
 let game={rating_run_id:'one',level:'hard',hints:0,shuffles:0,hammers:3,rerolls:3};
 game=trackAssists(game,{...game,hints:1,hammers:2});
 game=trackAssists(game,{...game,hints:0,hammers:3});
 assert.deepEqual(roundDetails(game),{level:'hard',hints:1,shuffles:0,hammers:2,rerolls:3});
 const fresh=trackAssists(game,{rating_run_id:'two',level:'easy',hints:0,hammers:3});
 assert.deepEqual(roundDetails(fresh),{level:'easy',hints:0,hammers:3});
 assert.deepEqual(roundDetails({draw:3}),{draw:3});
});
