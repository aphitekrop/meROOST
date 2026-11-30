import {useId} from 'react';
import {topRun} from './hexa.js';

// Original vector artwork: raised, flat-top hexagons and embossed color marks.
const PALETTE=[
 {base:'#28b5ed',light:'#8ee5ff',dark:'#157fb7',deep:'#0b547f',ink:'#087aa9'},
 {base:'#f447a2',light:'#ffabd9',dark:'#be246f',deep:'#83194e',ink:'#b51a69'},
 {base:'#98df38',light:'#d9ff8c',dark:'#60a924',deep:'#39751a',ink:'#58931d'},
 {base:'#ac6af4',light:'#dec0ff',dark:'#7838b6',deep:'#4d257f',ink:'#7437ab'},
 {base:'#28d7be',light:'#9bf8e3',dark:'#159e8c',deep:'#0b6b61',ink:'#0a8d7d'},
 {base:'#ffbf37',light:'#ffeaa1',dark:'#d58b1d',deep:'#9a5911',ink:'#bd7714'},
];
const face=y=>`28,${44-y} 76,${44-y} 100,${84-y} 76,${124-y} 28,${124-y} 4,${84-y}`;
const inner=y=>`32,${53-y} 72,${53-y} 90,${84-y} 72,${115-y} 32,${115-y} 14,${84-y}`;

function Mark({color}){
 if(color===0)return <><path d="M0-12C-13-23-26-10-19 6c4 13 12 17 19 12 8 5 16 0 20-13C27-12 12-24 0-12Z"/><path d="M0-13c-2-9 3-13 9-15M3-20c3-10 13-11 18-8-4 8-11 11-18 8Z" fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round"/></>;
 if(color===1)return <><circle cx="-11" cy="8" r="12"/><circle cx="13" cy="5" r="12"/><path d="M-11-4c2-10 8-17 15-22M13-7C12-16 8-22 4-26M4-25c8-3 15-1 18 4-8 4-15 2-18-4" fill="none" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round"/></>;
 if(color===2)return <><path d="M-23 14C-26-12-8-26 24-24c1 28-14 46-39 42Z"/><path d="M-24 23 13-13M-7 6-7-10M3-4h14" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" opacity=".45" style={{mixBlendMode:'screen'}}/></>;
 if(color===3)return <>{[[-11,-7],[11,-7],[-20,8],[0,8],[20,8],[-10,23],[10,23],[0,37]].map(([x,y],i)=><circle key={i} cx={x*.78} cy={y*.78-7} r="8.4"/>)}<path d="M1-19c0-7 3-11 9-13M5-22c4-9 15-9 21-4-7 8-15 9-21 4" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round"/></>;
 if(color===4)return <><path d="M0-27C-5-17-23-2-23 10a23 23 0 0 0 46 0C23-2 5-17 0-27Z"/><path d="M-12 3c-5 9-3 15 4 18" fill="none" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" opacity=".45" style={{mixBlendMode:'screen'}}/></>;
 return <><circle r="14"/>{Array.from({length:8},(_,i)=><path key={i} d="M0-21v-7" transform={`rotate(${i*45})`} fill="none" stroke="currentColor" strokeWidth="4.5" strokeLinecap="round"/>)}</>;
}

export default function HexaStack({stack}){
 const id='hexa-'+useId().replace(/[^a-zA-Z0-9_-]/g,'');
 const top=stack.at(-1),palette=PALETTE[top]||PALETTE[0];
 // Preserve every color band; very tall piles compress their spacing, not their contents.
 const step=stack.length>1?Math.min(3.8,35/(stack.length-1)):0,depth=Math.max(0,stack.length-1)*step;
 return <svg className={`hexa-stack-art ${stack.length?'has-tiles':'is-empty'}`} viewBox="0 0 104 140" aria-hidden="true" data-stack-size={stack.length}>
  <defs><linearGradient id={id+'-rim'} x1="0" y1="0" x2="1" y2="1"><stop stopColor={palette.light}/><stop offset=".45" stopColor={palette.base}/><stop offset="1" stopColor={palette.dark}/></linearGradient><linearGradient id={id+'-face'} x1="0" y1="0" x2=".25" y2="1"><stop stopColor={palette.dark}/><stop offset=".18" stopColor={palette.base}/><stop offset="1" stopColor={palette.base}/></linearGradient></defs>
  <ellipse cx="52" cy="128" rx="45" ry="7" fill="#061424" opacity={stack.length?'.22':'.08'} pointerEvents="none"/>
  {!stack.length?<><polygon className="hexa-slot" points={face(0)} fill="currentColor" fillOpacity=".075" stroke="currentColor" strokeOpacity=".28" strokeWidth="1.5"/><polygon points={inner(0)} fill="none" stroke="currentColor" strokeOpacity=".12" strokeWidth="1.5"/><path d="M43 84h18M52 75v18" stroke="currentColor" strokeOpacity=".5" strokeWidth="3" strokeLinecap="round"/></>:<>
   {stack.map((color,i)=>{const y=i*step,c=PALETTE[color];return <g key={i} className="hexa-layer" data-color={color}>
    <path d={`M4 ${84-y} 28 ${124-y}v5L4 ${89-y}Z`} fill={c.dark}/>
    <path d={`M28 ${124-y}h48v5H28Z`} fill={c.deep}/>
    <path d={`m76 ${124-y} 24-40v5l-24 40Z`} fill={c.dark}/>
    <polygon points={face(y)} fill={c.base} stroke={c.deep} strokeWidth=".9"/>
    <path d={`M5 ${85-y} 28 ${124-y}h48l23-39M29 ${127-y}h46`} fill="none" stroke={c.light} strokeWidth=".8" strokeOpacity=".48"/>
   </g>;})}
   <polygon points={face(depth)} fill={`url(#${id}-rim)`} stroke={palette.deep} strokeWidth="1.4" strokeLinejoin="round"/>
   <polygon points={inner(depth)} fill={`url(#${id}-face)`} stroke={palette.dark} strokeWidth="2" strokeLinejoin="round"/>
   <path d={`M8 ${83-depth} 30 ${47-depth}h44l21 35M29 ${121-depth}h46`} fill="none" stroke={palette.light} strokeWidth="2" strokeOpacity=".72" strokeLinecap="round"/>
   <g transform={`translate(52 ${94-depth}) scale(.78)`} color={palette.light} fill="currentColor" opacity=".75"><g transform="translate(0 2.2)"><Mark color={top}/></g></g>
   <g transform={`translate(52 ${94-depth}) scale(.78)`} color={palette.ink} fill="currentColor"><Mark color={top}/></g>
   <rect x="30" y={51-depth} width="44" height="17" rx="8.5" fill={palette.deep} fillOpacity=".88" stroke={palette.light} strokeOpacity=".35" strokeWidth=".8"/>
   <text x="52" y={64-depth} textAnchor="middle" fontFamily="system-ui,sans-serif" fontSize="11.5" fontWeight="800" fill="#fff">{topRun(stack)} / 10</text>
  </>}
 </svg>;
}
