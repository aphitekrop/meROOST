export default function GameThemeSwitch({ theme, onChange, className = '' }) {
  return <div className={`game-style-switch ${className}`} role="group" aria-label="Оформление игр">
    <button type="button" aria-label="Оформление Roost" aria-pressed={theme === 'roost'} onClick={() => onChange('roost')}>Roost</button>
    <button type="button" aria-label="Стандартное оформление" aria-pressed={theme === 'classic'} onClick={() => onChange('classic')}>Классика</button>
  </div>;
}
