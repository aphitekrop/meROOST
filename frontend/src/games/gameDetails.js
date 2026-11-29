// Assistance counters belong to a run, not to an undoable board snapshot.
export function trackAssists(previous,next){
 const prior=previous.rating_run_id===next.rating_run_id?previous:{};
 const assists={};
 for(const key of ['hints','shuffles','hammers','rerolls']){
  const values=[prior.rating_assists?.[key],prior[key],next.rating_assists?.[key],next[key]].filter(n=>Number.isSafeInteger(n)&&n>=0);
  if(values.length)assists[key]=['hammers','rerolls'].includes(key)?Math.min(...values):Math.max(...values);
 }
 return {...next,rating_assists:assists};
}
export function roundDetails(game){
 const details=Object.fromEntries(['level','draw','speed','mode'].filter(k=>game[k]!==undefined).map(k=>[k,game[k]]));
 for(const key of ['hints','shuffles','hammers','rerolls'])if(game.rating_assists?.[key]!==undefined||game[key]!==undefined)details[key]=game.rating_assists?.[key]??game[key];
 return details;
}
