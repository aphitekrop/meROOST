import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState } from 'react';
export const GameView = createContext({ zoom: 1, setZoom: () => {} });
export const clampZoom = n => Math.min(2.5, Math.max(.6, Math.round(n * 100) / 100));

export function useGameView(owner) {
  const key = `roost.games.view.v1.${owner}`;
  function read() {
    try {
      const raw = JSON.parse(localStorage.getItem(key) || '{}');
      return { theme: raw.theme === 'classic' ? 'classic' : 'roost', scales: Object.fromEntries(['mines', 'sudoku', 'solitaire'].map(id => [id, typeof raw.scales?.[id] === 'number' && Number.isFinite(raw.scales[id]) ? clampZoom(raw.scales[id]) : 1])) };
    } catch { return { theme: 'roost', scales: { mines: 1, sudoku: 1, solitaire: 1 } }; }
  }
  const [state, setState] = useState(() => ({ owner, ...read() }));
  useEffect(() => { if (state.owner !== owner) setState({ owner, ...read() }); }, [owner, state.owner]);
  useEffect(() => { if (state.owner === owner) try { localStorage.setItem(key, JSON.stringify(state)); } catch { /* Appearance remains usable without storage. */ } }, [key, owner, state]);
  return [state, setState];
}

export default function GameBoard({ children, className = '', label, onBackgroundDoubleTap }) {
  const { zoom, setZoom } = useContext(GameView);
  const view = useRef(null), content = useRef(null), current = useRef({ zoom, setZoom, onBackgroundDoubleTap });
  current.current = { zoom, setZoom, onBackgroundDoubleTap };
  const [size, setSize] = useState({ available: 0, width: 0, height: 0 });
  const suppressed = useRef(0), lastDouble = useRef(0);
  const positioned = useRef(false), previousZoom = useRef(zoom);
  useLayoutEffect(() => {
    const el = view.current;
    if (!size.width || !size.height || !el) return;
    if (!positioned.current) {
      positioned.current = true;
      if (zoom > 1) el.scrollLeft = Math.max(0, size.width * zoom / 2 - el.clientWidth / 2);
    } else if (previousZoom.current !== zoom) {
      const ratio = zoom / previousZoom.current;
      el.scrollLeft = Math.max(0, (el.scrollLeft + el.clientWidth / 2) * ratio - el.clientWidth / 2);
      el.scrollTop = Math.max(0, (el.scrollTop + el.clientHeight / 2) * ratio - el.clientHeight / 2);
    }
    previousZoom.current = zoom;
  }, [zoom, size.width, size.height]);
  useLayoutEffect(() => {
    const measure = () => {
      const viewport = view.current, child = content.current;
      if (!viewport || !child) return;
      const available = viewport.clientWidth;
      child.style.width = `${available}px`;
      const next = { available, width: Math.max(available, child.scrollWidth), height: child.offsetHeight };
      setSize(old => Object.keys(next).every(k => old[k] === next[k]) ? old : next);
    };
    const observer = typeof ResizeObserver === 'function' ? new ResizeObserver(measure) : null;
    observer?.observe(view.current); observer?.observe(content.current);
    const fallback = observer ? null : setInterval(measure, 500);
    measure(); window.addEventListener('resize', measure);
    return () => { observer?.disconnect(); if (fallback) clearInterval(fallback); window.removeEventListener('resize', measure); };
  }, []);
  useEffect(() => {
    const el = view.current; let pinch = null, tap = null, previousTap = null;
    const point = touches => ({ x: (touches[0].clientX + touches[1].clientX) / 2, y: (touches[0].clientY + touches[1].clientY) / 2 });
    const distance = touches => Math.hypot(touches[0].clientX - touches[1].clientX, touches[0].clientY - touches[1].clientY);
    const start = e => {
      if (e.touches.length === 2) {
        e.preventDefault(); tap = null; previousTap = null;
        const rect = el.getBoundingClientRect(), center = point(e.touches), scale = current.current.zoom;
        pinch = { distance: Math.max(1, distance(e.touches)), scale, x: (el.scrollLeft + center.x - rect.left) / scale, y: (el.scrollTop + center.y - rect.top) / scale };
        suppressed.current = Date.now() + 500;
      } else if (e.touches.length === 1) tap = { x: e.touches[0].clientX, y: e.touches[0].clientY, time: Date.now(), free: !e.target.closest('button, a, input, select, summary') };
    };
    const move = e => {
      if (pinch && e.touches.length === 2) {
        e.preventDefault(); suppressed.current = Date.now() + 500;
        const scale = clampZoom(pinch.scale * distance(e.touches) / pinch.distance), center = point(e.touches), rect = el.getBoundingClientRect();
        current.current.setZoom(scale);
        requestAnimationFrame(() => { el.scrollLeft = pinch ? pinch.x * scale - (center.x - rect.left) : el.scrollLeft; el.scrollTop = pinch ? pinch.y * scale - (center.y - rect.top) : el.scrollTop; });
      } else if (tap && e.touches.length === 1 && Math.hypot(e.touches[0].clientX - tap.x, e.touches[0].clientY - tap.y) > 10) tap = null;
    };
    const end = e => {
      if (pinch) { suppressed.current = Date.now() + 500; if (e.touches.length < 2) pinch = null; tap = null; return; }
      if (e.touches.length || !tap) return;
      if (tap.free && Date.now() - tap.time < 300) {
        if (previousTap && Date.now() - previousTap.time < 350 && Math.hypot(tap.x - previousTap.x, tap.y - previousTap.y) < 30) {
          e.preventDefault(); lastDouble.current = Date.now(); suppressed.current = Date.now() + 400;
          current.current.onBackgroundDoubleTap?.(); previousTap = null;
        } else previousTap = { ...tap, time: Date.now() };
      }
      tap = null;
    };
    const cancel = () => { pinch = null; tap = null; previousTap = null; suppressed.current = Date.now() + 400; };
    el.addEventListener('touchstart', start, { passive: false }); el.addEventListener('touchmove', move, { passive: false });
    el.addEventListener('touchend', end, { passive: false }); el.addEventListener('touchcancel', cancel);
    return () => { el.removeEventListener('touchstart', start); el.removeEventListener('touchmove', move); el.removeEventListener('touchend', end); el.removeEventListener('touchcancel', cancel); };
  }, []);
  return <div ref={view} className={`game-viewport ${className}`} tabIndex={0} aria-label={label}
    onClickCapture={e => { if (Date.now() < suppressed.current) { e.preventDefault(); e.stopPropagation(); } }}
    onDoubleClick={e => { if (Date.now() - lastDouble.current > 500 && Date.now() >= suppressed.current && !e.target.closest('button, a, input, select, summary')) onBackgroundDoubleTap?.(); }}>
    <div className="game-zoom-space" style={{ width: size.width ? size.width * zoom : '100%', height: size.height ? size.height * zoom : undefined }}>
      <div ref={content} className="game-zoom-content" style={{ transform: `scale(${zoom})`, width: size.available || '100%' }}>{children}</div>
    </div>
  </div>;
}
