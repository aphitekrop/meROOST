function spawn(board,random){const empty=board.flatMap((n,i)=>n?[]:[i]);if(!empty.length)return board;const next=[...board];next[empty[Math.floor(random()*empty.length)]]=random()<.9?2:4;return next;}
export function new2048(random=Math.random,target=2048){return {target,mode:target===4096?'2048_4096':'classic',board:spawn(spawn(Array(16).fill(0),random),random),score:0,history:[],moves:0,status:'playing',startedAt:null,finishedAt:null};}
export function canMove2048(board){return board.some(n=>!n)||board.some((n,i)=>(i%4<3&&n===board[i+1])||(i<12&&n===board[i+4]));}
export function move2048(g,direction,random=Math.random){
 if(g.status!=='playing'||!['left','right','up','down'].includes(direction))return g;
 const board=[...g.board];let gain=0;
 for(let line=0;line<4;line++){
  const ids=Array.from({length:4},(_,j)=>direction==='left'?line*4+j:direction==='right'?line*4+3-j:direction==='up'?j*4+line:(3-j)*4+line);
  const values=ids.map(i=>g.board[i]).filter(Boolean),merged=[];
  for(let j=0;j<values.length;j++){if(values[j]===values[j+1]){const n=values[j]*2;merged.push(n);gain+=n;j++;}else merged.push(values[j]);}
  ids.forEach((id,j)=>{board[id]=merged[j]||0;});
 }
 if(board.every((n,i)=>n===g.board[i]))return g;
 const next=spawn(board,random),won=next.includes(g.target||2048),status=won?'won':canMove2048(next)?'playing':'lost';
 return {...g,board:next,score:g.score+gain,moves:g.moves+1,history:[...g.history,{board:g.board,score:g.score}].slice(-20),startedAt:g.startedAt||Date.now(),finishedAt:status==='playing'?null:Date.now(),status};
}
export function undo2048(g){if(!g.history.length)return g;return {...g,...g.history.at(-1),history:g.history.slice(0,-1),moves:Math.max(0,g.moves-1),status:'playing',finishedAt:null};}
function validBoard(b){return Array.isArray(b)&&b.length===16&&b.every(n=>n===0||Number.isInteger(n)&&n>=2&&n<=4096&&(n&(n-1))===0);}
export function valid2048(g){return !!g&&(!g.target||[2048,4096].includes(g.target))&&validBoard(g.board)&&Number.isSafeInteger(g.score)&&g.score>=0&&['playing','won','lost'].includes(g.status)&&Array.isArray(g.history)&&g.history.length<=20&&g.history.every(h=>validBoard(h.board)&&Number.isSafeInteger(h.score)&&h.score>=0);}
