import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { isAndroidApp } from '../native.js';
import { canStartPull, refreshPage } from '../refreshPage.js';
import { RefreshIcon } from './Icons.jsx';

const THRESHOLD = 64;

export default function PullToRefresh() {
  const { pathname } = useLocation();
  const [distance, setDistance] = useState(0);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    setDistance(0);
    // Chats have their own scroll position; refresh remains available in the account menu.
    if (!isAndroidApp() || (pathname.startsWith('/messages') || pathname.startsWith('/games'))) return;
    let start = null;
    let pull = 0;
    let refreshing = false;
    const reset = () => { start = null; pull = 0; setDistance(0); };
    const begin = event => {
      if (refreshing || event.touches.length !== 1 || !canStartPull(event.target)) return reset();
      const touch = event.touches[0];
      start = { x: touch.clientX, y: touch.clientY };
    };
    const move = event => {
      if (!start) return;
      if (event.touches.length !== 1 || window.scrollY > 1) return reset();
      const touch = event.touches[0];
      const dy = touch.clientY - start.y;
      const dx = Math.abs(touch.clientX - start.x);
      if (dy < -8 || (dx > 12 && dx > dy)) return reset();
      if (dy <= 12 || dy < dx * 1.3) { pull = 0; setDistance(0); return; }
      if (!event.cancelable) return reset();
      event.preventDefault();
      pull = Math.min(96, dy * 0.45);
      setDistance(pull);
    };
    const end = event => {
      if (event.touches.length) return reset();
      const ready = pull >= THRESHOLD;
      reset();
      if (!ready || refreshing) return;
      refreshing = true;
      setLoading(true);
      if (!refreshPage()) { refreshing = false; setLoading(false); }
    };
    document.addEventListener('touchstart', begin, { passive: true });
    document.addEventListener('touchmove', move, { passive: false });
    document.addEventListener('touchend', end);
    document.addEventListener('touchcancel', reset);
    return () => {
      document.removeEventListener('touchstart', begin);
      document.removeEventListener('touchmove', move);
      document.removeEventListener('touchend', end);
      document.removeEventListener('touchcancel', reset);
    };
  }, [pathname]);

  if (!distance && !loading) return null;
  return <div className={`pull-refresh ${loading ? 'is-loading' : ''}`} role="status">
    <RefreshIcon size={18} />
    <span>{loading ? 'Обновляем…' : distance >= THRESHOLD ? 'Отпустите, чтобы обновить' : 'Потяните, чтобы обновить'}</span>
  </div>;
}
