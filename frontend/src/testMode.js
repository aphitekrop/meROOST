const KEY='roost.admin-test.v1';
let finishing=null;
const APPEARANCE=['socnet_appearance','socnet_appearance_photo','socnet_appearance_owner'];
export function getTestSession(){if(finishing)return finishing;try{const s=JSON.parse(sessionStorage.getItem(KEY)||'null');if(!s?.token)return null;if(Date.parse(s.expires_at)<=Date.now()){clearTestSession(true);window.location.reload();return finishing;}return s;}catch{return null;}}
export function activateTestSession(data){const backup=Object.fromEntries(APPEARANCE.map(k=>[k,localStorage.getItem(k)]));sessionStorage.setItem(KEY,JSON.stringify({...data,appearance_backup:backup}));}
export function clearTestSession(hold=false){try{const s=JSON.parse(sessionStorage.getItem(KEY)||'null');finishing=hold?(s||finishing):null;for(const [k,v] of Object.entries(s?.appearance_backup||{})){if(v===null)localStorage.removeItem(k);else localStorage.setItem(k,v);}if(s?.token){const prefix=`roost.games.test.${s.user_id}.${s.token.slice(0,8)}.`;for(const k of Object.keys(localStorage))if(k.startsWith(prefix))localStorage.removeItem(k);}sessionStorage.removeItem(KEY);}catch{sessionStorage.removeItem(KEY);}}
export function gameStorageKey(owner,name){const s=getTestSession();return s?.user_id===owner?`roost.games.test.${owner}.${s.token.slice(0,8)}.${name}`:`roost.games.v1.${owner}.${name}`;}

export function isTestSessionEnding(){return !!finishing;}
