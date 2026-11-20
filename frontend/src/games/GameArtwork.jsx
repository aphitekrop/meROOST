// Small self-contained drawings: no emoji fonts or remote icon packs.
export default function GameArtwork({ game, className = '' }) {
  const frame = <rect x="1" y="1" width="94" height="94" rx="5" fill={game === 'solitaire' ? '#28733f' : game === 'mines' ? '#bdbdbd' : '#f9fbff'} stroke={game === 'solitaire' ? '#1b542e' : '#b8c5d5'} strokeWidth="2" />;
  return <svg className={`game-app-icon ${className}`} data-game-icon={game} viewBox="0 0 96 96" width="96" height="96" fill="none" aria-hidden="true" focusable="false">
    {frame}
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
