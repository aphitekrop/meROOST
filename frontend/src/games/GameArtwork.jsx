// Small self-contained drawings: no emoji fonts or remote icon packs.
export default function GameArtwork({ game, className = '' }) {
  const frame = <rect x="1" y="1" width="94" height="94" rx="5" fill={game === 'solitaire' ? '#28733f' : game === 'mines' ? '#bdbdbd' : '#f9fbff'} stroke={game === 'solitaire' ? '#1b542e' : '#b8c5d5'} strokeWidth="2" />;
  return <svg className={`game-app-icon ${className}`} data-game-icon={game} viewBox="0 0 96 96" width="96" height="96" fill="none" aria-hidden="true" focusable="false">
    {frame}
    {game==='mahjong'&&<><rect x="8" y="9" width="80" height="78" rx="7" fill="#215d50"/>{[[-10,0,35],[14,4,61]].map(([r,y,x])=><g key={x} transform={`rotate(${r} ${x} 48)`}><rect x={x-17} y={22+y} width="34" height="53" rx="5" fill="#d2b77b"/><rect x={x-17} y={18+y} width="34" height="53" rx="5" fill="#fffae5" stroke="#bfa774"/><text x={x} y={41+y} fontSize="17" fill="#c1444d" textAnchor="middle">✦</text><text x={x} y={61+y} fontSize="16" fill="#25745d" textAnchor="middle">3</text></g>)}</>}
    {game==='hexa'&&<><rect x="7" y="7" width="82" height="82" rx="5" fill="#263950"/>{[[31,32,'#ea5da4','♥'],[65,32,'#40c8dc','●'],[48,62,'#8ed15b','✿']].map(([x,y,c,t])=><g key={t}><path d={`M${x} ${y-18}l16 9v18l-16 9-16-9V${y-9}Z`} fill="#152539" transform="translate(0 4)"/><path d={`M${x} ${y-18}l16 9v18l-16 9-16-9V${y-9}Z`} fill={c} stroke="#ffffff66" strokeWidth="2"/><text x={x} y={y+7} textAnchor="middle" fontSize="20" fill="#183344">{t}</text></g>)}</>}

    {game === 'snake' && <><rect x="7" y="7" width="82" height="82" rx="4" fill="#173b24"/><path d="M22 65h29V44H31V25h31" stroke="#9de87a" strokeWidth="12" strokeLinejoin="round" strokeLinecap="round"/><circle cx="65" cy="25" r="8" fill="#b5f594"/><circle cx="68" cy="22" r="2" fill="#10291a"/><circle cx="71" cy="68" r="7" fill="#ef5b6c"/><path d="m71 59 4-5" stroke="#9ad37d" strokeWidth="3"/></>}
    {game === '2048' && <><rect x="7" y="7" width="82" height="82" rx="5" fill="#bbada0"/>{[[12,12,'2','#eee4da'],[50,12,'4','#ede0c8'],[12,50,'8','#f2b179'],[50,50,'16','#f59563']].map(([x,y,n,c])=><g key={n}><rect x={x} y={y} width="34" height="34" rx="3" fill={c}/><text x={x+17} y={y+24} fontSize="21" fontFamily="Arial,sans-serif" fontWeight="bold" fill="#6d5746" textAnchor="middle">{n}</text></g>)}</>}
    {game === 'water' && <><rect x="7" y="7" width="82" height="82" rx="5" fill="#18263f"/>{[18,41,64].map((x,i)=><g key={x}>{['#f479bb','#72d5e8','#b1e36c'].map((c,j)=><rect key={c} x={x+2} y={32+j*13} width="14" height="13" fill={['#f479bb','#72d5e8','#b1e36c'][(i+j)%3]}/>)}<path d={`M${x} 22v47q0 8 9 8t9-8V22M${x-1} 22h20`} stroke="#dfebff" strokeWidth="2"/></g>)}</>}

    {game === 'mines' && <>
      {[0, 1, 2, 3, 4, 5, 6, 7, 8].map(i => {
        const x = 9 + i % 3 * 26, y = 9 + Math.floor(i / 3) * 26;
        return <g key={i}><rect x={x} y={y} width="25" height="25" fill="#c7c7c7" stroke="#858585" /><path d={`M${x} ${y + 24}V${y}h24`} stroke="#fff" strokeWidth="3" /><path d={`M${x + 24} ${y}v24H${x}`} stroke="#858585" strokeWidth="3" /></g>;
      })}
      <g stroke="#151515" strokeWidth="3"><path d="M48 36v24M36 48h24M39 39l18 18M39 57l18-18" /><circle cx="48" cy="48" r="8" fill="#151515" /></g>
      <rect x="44" y="43" width="3" height="3" fill="#fff" />
      <text x="22" y="29" textAnchor="middle" fill="#164bc0" fontSize="19" fontWeight="700" fontFamily="Arial, sans-serif">1</text>
      <text x="74" y="81" textAnchor="middle" fill="#147532" fontSize="19" fontWeight="700" fontFamily="Arial, sans-serif">2</text>
    </>}
    {game === 'sudoku' && <>
      <rect x="9" y="9" width="78" height="78" fill="#fff" stroke="#405878" strokeWidth="2" />
      {Array.from({ length: 8 }, (_, i) => <g key={i} stroke={(i + 1) % 3 ? '#d0d9e5' : '#405878'} strokeWidth={(i + 1) % 3 ? .8 : 1.8}>
        <path d={`M${9 + (i + 1) * 78 / 9} 9v78M9 ${9 + (i + 1) * 78 / 9}h78`} />
      </g>)}
      {[[0, 0, 8], [3, 0, 2], [7, 1, 4], [1, 3, 6], [4, 4, 9], [8, 4, 3], [2, 6, 5], [5, 7, 1], [7, 8, 7]].map(([x, y, n]) => <text key={`${x}-${y}`} x={13.4 + x * 78 / 9} y={16.3 + y * 78 / 9} textAnchor="middle" fontFamily="Arial, sans-serif" fontSize="8.7" fontWeight="600" fill="#305b99">{n}</text>)}
    </>}
    {game === 'solitaire' && <>
      <rect x="14" y="17" width="40" height="59" rx="3" fill="#e7efe8" stroke="#c3d4c5" transform="rotate(-12 34 47)" />
      <rect x="32" y="16" width="43" height="64" rx="3" fill="#fffdf7" stroke="#c3d4c5" transform="rotate(9 53 48)" />
      <g transform="rotate(9 53 48)"><text x="37" y="30" fill="#bd2942" fontSize="13" fontWeight="700" fontFamily="Georgia, serif">A</text>
        <path d="M54 62C49 57 41 51 43 45c2-6 8-6 11-1 3-5 9-5 11 1 2 6-6 12-11 17Z" fill="#c82c45" />
      </g>
      <path d="M24 40c-3 4-7 6-7 9 0 4 5 5 7 1l-2 6h5l-2-6c3 4 8 3 8-1 0-3-5-6-9-9Z" fill="#26372e" />
    </>}
  </svg>;
}
