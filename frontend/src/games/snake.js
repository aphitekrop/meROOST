export const SNAKE_SIZE=16;
const vectors={up:[0,-1],down:[0,1],left:[-1,0],right:[1,0]};
function food(body,random){const free=Array.from({length:256},(_,i)=>i).filter(i=>!body.includes(i));return free.length?free[Math.floor(random()*free.length)]:null;}
export function newSnake(random=Math.random){const body=[136,135,134];return {body,direction:'right',nextDirection:'right',food:food(body,random),score:0,moves:0,status:'ready',startedAt:null,finishedAt:null};}
export function turnSnake(g,direction){if(!Object.hasOwn(vectors,direction)||!['ready','playing'].includes(g.status)||g.nextDirection!==g.direction)return g;const [x,y]=vectors[direction],[a,b]=vectors[g.direction];return x+a===0&&y+b===0?g:{...g,nextDirection:direction};}
export function stepSnake(g,random=Math.random){
 if(!['ready','playing'].includes(g.status))return g;
 const [dx,dy]=vectors[g.nextDirection];let x=g.body[0]%16+dx,y=Math.floor(g.body[0]/16)+dy;if(g.mode==='snake_wrap'){x=(x+16)%16;y=(y+16)%16;}
 const head=y*16+x,eating=head===g.food,tail=eating?g.body:g.body.slice(0,-1);
 const base={...g,direction:g.nextDirection,moves:g.moves+1,startedAt:g.startedAt||Date.now()};
 if(x<0||x>=16||y<0||y>=16||tail.includes(head))return {...base,status:'lost',finishedAt:Date.now()};
 const body=[head,...g.body];if(!eating)body.pop();const score=g.score+Number(eating),won=score>=10||body.length===256;
 return {...base,body,score,food:eating?food(body,random):g.food,status:won?'won':'playing',finishedAt:won?Date.now():null};
}
export function validSnake(g){return !!g&&Array.isArray(g.body)&&g.body.length>=3&&g.body.length<=256&&new Set(g.body).size===g.body.length&&g.body.every(n=>Number.isInteger(n)&&n>=0&&n<256)&&g.body.length===3+g.score&&Number.isInteger(g.score)&&g.score>=0&&g.score<=10&&Object.hasOwn(vectors,g.direction)&&Object.hasOwn(vectors,g.nextDirection)&&['ready','playing','won','lost'].includes(g.status)&&(g.food===null||Number.isInteger(g.food)&&g.food>=0&&g.food<256&&!g.body.includes(g.food));}
