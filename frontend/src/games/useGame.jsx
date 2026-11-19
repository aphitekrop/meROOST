import { useEffect, useState } from 'react';
import { useAuth } from '../auth.jsx';

export function useGame(name, create, validate) {
  const { me } = useAuth();
  const key = `roost.games.v1.${me.id}.${name}`;
  const [game, setGame] = useState(() => {
    try {
      const raw = localStorage.getItem(key);
      if (raw && raw.length < 1_000_000) {
        const value = JSON.parse(raw);
        if (validate(value) && Number.isSafeInteger(value.moves) && value.moves >= 0) return value;
      }
    } catch { /* A damaged save must not prevent playing. */ }
    return create();
  });
  const [saved, setSaved] = useState(true);
  useEffect(() => {
    try { localStorage.setItem(key, JSON.stringify(game)); setSaved(true); }
    catch { setSaved(false); }
  }, [key, game]);
  return [game, setGame, saved];
}

export function GameTime({ game }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!game.startedAt || game.finishedAt) return;
    const timer = setInterval(() => { if (!document.hidden) setNow(Date.now()); }, 1000);
    return () => clearInterval(timer);
  }, [game.startedAt, game.finishedAt]);
  const seconds = Math.max(0, Math.floor(((game.finishedAt || now) - (game.startedAt || now)) / 1000)) || 0;
  return <span aria-label="Время с начала партии">{Math.floor(seconds / 60).toString().padStart(2, '0')}:{(seconds % 60).toString().padStart(2, '0')}</span>;
}
