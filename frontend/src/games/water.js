export const WATER_LEVELS={easy:4,medium:6,hard:8};
export function waterSolved(tubes){return tubes.every(t=>!t.length||t.length===4&&t.every(c=>c===t[0]));}
// Reverse only pours that have a legal one-unit forward inverse: solvability is preserved.
export function scrambleWater(colors,random=Math.random){
 const tubes=Array.from({length:colors+2},(_,i)=>i<colors?Array(4).fill(i):[]),undo=[];let previous=null;
 for(let turn=0;turn<colors*30;turn++){
  const options=[];
  for(let a=0;a<tubes.length;a++)for(let b=0;b<tubes.length;b++){
   const source=tubes[a],dest=tubes[b];if(a===b||!source.length||dest.length===4||dest.at(-1)===source.at(-1))continue;
   if(source.length>1&&source.at(-2)!==source.at(-1))continue;
   if(previous&&previous[0]===b&&previous[1]===a)continue;
   options.push([a,b]);
  }
  if(!options.length)break;
  const [a,b]=options[Math.floor(random()*options.length)];tubes[b].push(tubes[a].pop());undo.unshift([b,a]);previous=[a,b];
 }
 return {tubes,solution:undo};
}
export function newWater(level='easy',random=Math.random){level=Object.hasOwn(WATER_LEVELS,level)?level:'easy';const {tubes}=scrambleWater(WATER_LEVELS[level],random);return {level,tubes,history:[],moves:0,status:'playing',startedAt:null,finishedAt:null};}
export function pourWater(g,from,to){
 if(g.status!=='playing'||from===to||!g.tubes[from]||!g.tubes[to])return g;
 const source=g.tubes[from],dest=g.tubes[to];if(!source.length||dest.length===4||(dest.length&&dest.at(-1)!==source.at(-1)))return g;
 const color=source.at(-1);let run=0;for(let i=source.length-1;i>=0&&source[i]===color;i--)run++;
 const amount=Math.min(run,4-dest.length),tubes=g.tubes.map(t=>[...t]);tubes[from].splice(-amount);tubes[to].push(...Array(amount).fill(color));const won=waterSolved(tubes);
 return {...g,tubes,history:[...g.history,g.tubes].slice(-50),moves:g.moves+1,startedAt:g.startedAt||Date.now(),status:won?'won':'playing',finishedAt:won?Date.now():null};
}
export function undoWater(g){return !g.history.length?g:{...g,tubes:g.history.at(-1),history:g.history.slice(0,-1),moves:Math.max(0,g.moves-1),status:'playing',finishedAt:null};}
export function validWater(g){if(!g||!Object.hasOwn(WATER_LEVELS,g.level)||!['playing','won'].includes(g.status))return false;const colors=WATER_LEVELS[g.level];function valid(tubes){return Array.isArray(tubes)&&tubes.length===colors+2&&tubes.every(t=>Array.isArray(t)&&t.length<=4&&t.every(c=>Number.isInteger(c)&&c>=0&&c<colors))&&Array.from({length:colors},(_,c)=>tubes.flat().filter(n=>n===c).length).every(n=>n===4);}return valid(g.tubes)&&Array.isArray(g.history)&&g.history.length<=50&&g.history.every(valid);}
