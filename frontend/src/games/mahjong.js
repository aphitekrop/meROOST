// Original small Mahjong solitaire engine. Faces are assigned in a legal
// removal order, so every new deal (and reshuffle) has a constructive solution.
export const MAHJONG_LEVELS={easy:[6,4,0,0],medium:[8,6,4,2],hard:[10,6,6,4]};
export function freeTile(tile,tiles){return !tile.removed&&!tiles.some(t=>!t.removed&&t.z>tile.z&&t.x===tile.x&&t.y===tile.y)&&(!tiles.some(t=>!t.removed&&t.z===tile.z&&t.y===tile.y&&t.x===tile.x-1)||!tiles.some(t=>!t.removed&&t.z===tile.z&&t.y===tile.y&&t.x===tile.x+1));}
export function mahjongPairs(tiles){const free=tiles.filter(t=>freeTile(t,tiles)),pairs=[];for(let i=0;i<free.length;i++)for(let j=i+1;j<free.length;j++)if(free[i].face===free[j].face)pairs.push([free[i].id,free[j].id]);return pairs;}
export function dealCandidates(tiles){const free=tiles.filter(t=>freeTile(t,tiles)),top=Math.max(...free.map(t=>t.z)),upper=free.filter(t=>t.z===top);return upper.length>=2?upper:free;}
export function assignFaces(tiles,rng=Math.random){const result=tiles.map(t=>({...t})),left=result.filter(t=>!t.removed).map(t=>({...t}));let pair=0;while(left.some(t=>!t.removed)){const free=dealCandidates(left);if(free.length<2)throw Error('Invalid solitaire layout');const a=free.splice(Math.floor(rng()*free.length),1)[0],b=free[Math.floor(rng()*free.length)],face=pair++%18;result.find(t=>t.id===a.id).face=face;result.find(t=>t.id===b.id).face=face;a.removed=b.removed=true;}return result;}
export const MAHJONG_SHAPES=['rectangle','turtle','butterfly','fortress','dragon'];
export function mahjongLayout(level='medium',shape='rectangle'){
 const key=level in MAHJONG_LEVELS?level:'medium',form=MAHJONG_SHAPES.includes(shape)?shape:'rectangle';
 let [width,height,uw,uh]=MAHJONG_LEVELS[key],tiles=[];
 const add=(x,y,z=0)=>tiles.push({id:tiles.length,x,y,z,face:0,removed:false});
 if(form==='dragon'){width=12;height=8;for(let y=0;y<8;y++)for(let x=0;x<12;x++){if(y<2&&(x<4||x>=8)||y>=2&&y<4&&(x===2||x===3||x===8||x===9)||y>=4&&y<6&&x>=2&&x<10||y>=6&&(x===8||x===9))add(x,y);}if(key!=='easy')for(let y=4;y<6;y++)for(let x=4;x<(key==='hard'?8:6);x++)add(x,y,1);}
 else if(form==='rectangle'){
  for(let y=0;y<height;y++)for(let x=0;x<width;x++)add(x,y);
  for(let y=0;y<uh;y++)for(let x=0;x<uw;x++)add(x+(width-uw)/2,y+(height-uh)/2,1);
 }else{
  width={easy:8,medium:10,hard:12}[key];height={easy:4,medium:6,hard:8}[key];
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
   const edge=Math.min(y,height-1-y);
   if(form==='turtle'){const rowWidth=Math.min(width,4+edge*4);if(x>=(width-rowWidth)/2&&x<(width+rowWidth)/2)add(x,y);}
   if(form==='butterfly'){const outside=edge===0?(x>0&&x<width-1):true,split=edge<height/2-1&&(x===width/2-1||x===width/2);if(outside&&!split)add(x,y);}
   if(form==='fortress'){if(y>=2||x<2||x>=width-2)add(x,y);}
  }
  if(key!=='easy')for(let y=height/2-1;y<height/2+1;y++)for(let x=width/2-2;x<width/2+2;x++)if(tiles.some(t=>t.x===x&&t.y===y))add(x,y,1);
 }
 return {width,height,tiles,shape:form};
}
export function newMahjong(level='medium',rng=Math.random,shape='rectangle'){
 const key=level in MAHJONG_LEVELS?level:'medium',layout=mahjongLayout(key,shape);
 return {version:2,level:key,...layout,tiles:assignFaces(layout.tiles,rng),status:'playing',moves:0,startedAt:null,finishedAt:null,history:[],hints:0,shuffles:0};
}
export function removeMahjong(game,a,b){if(game.status!=='playing'||a===b)return game;const one=game.tiles.find(t=>t.id===a),two=game.tiles.find(t=>t.id===b);if(!one||!two||one.face!==two.face||!freeTile(one,game.tiles)||!freeTile(two,game.tiles))return game;const tiles=game.tiles.map(t=>t.id===a||t.id===b?{...t,removed:true}:t),won=tiles.every(t=>t.removed);return {...game,tiles,moves:game.moves+1,startedAt:game.startedAt||Date.now(),status:won?'won':'playing',finishedAt:won?Date.now():null,history:[...game.history,[a,b]].slice(-60)};}
export function undoMahjong(game){if(game.status!=='playing'||!game.history.length)return game;const ids=game.history.at(-1);return {...game,tiles:game.tiles.map(t=>ids.includes(t.id)?{...t,removed:false}:t),history:game.history.slice(0,-1),moves:game.moves+1};}
export function shuffleMahjong(game,rng=Math.random){if(game.status!=='playing')return game;let tiles,height=game.height;try{tiles=assignFaces(game.tiles,rng);}catch{let n=0;tiles=game.tiles.map(t=>t.removed?t:{...t,x:n%game.width,y:Math.floor(n++/game.width),z:0});height=Math.max(height,Math.ceil(n/game.width));tiles=assignFaces(tiles,rng);}return {...game,tiles,height,history:[],shuffles:game.shuffles+1,moves:game.moves+1,startedAt:game.startedAt||Date.now()};}
export function validMahjong(g){
 if(!g||![1,2].includes(g.version)||!(g.level in MAHJONG_LEVELS)||!['playing','won'].includes(g.status))return false;
 const layout=mahjongLayout(g.level,g.version===1?'rectangle':g.shape),w=layout.width,h=layout.height,count=layout.tiles.length;
 if(g.version===2&&!MAHJONG_SHAPES.includes(g.shape))return false;
 return g.width===w&&Number.isInteger(g.height)&&g.height>=h&&g.height<=Math.max(h,Math.ceil(count/w))&&Array.isArray(g.tiles)&&g.tiles.length===count&&new Set(g.tiles.map(t=>t?.id)).size===count&&new Set(g.tiles.filter(t=>!t?.removed).map(t=>`${t?.x}/${t?.y}/${t?.z}`)).size===g.tiles.filter(t=>!t?.removed).length&&g.tiles.every(t=>t&&Number.isInteger(t.id)&&t.id>=0&&t.id<count&&Number.isInteger(t.face)&&t.face>=0&&t.face<18&&Number.isInteger(t.x)&&t.x>=0&&t.x<w&&Number.isInteger(t.y)&&t.y>=0&&t.y<g.height&&[0,1].includes(t.z)&&typeof t.removed==='boolean')&&Array.isArray(g.history)&&g.history.length<=60&&g.history.every(ids=>Array.isArray(ids)&&ids.length===2&&ids[0]!==ids[1]&&ids.every(id=>Number.isInteger(id)&&id>=0&&id<count))&&Number.isInteger(g.hints)&&g.hints>=0&&Number.isInteger(g.shuffles)&&g.shuffles>=0;
}
