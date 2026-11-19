import { normalizePhotoForEditor } from "../photoOrientation.js";
// Редактор фото: сдвиг, приближение, поворот, рамка нужного формата, свет и цвет.
// Открывается из любого места одной строкой:
//     const file = await openPhotoEditor(file, EDIT_AVATAR);   // File или null (отмена)
// Сам монтируется поверх страницы, поэтому подключать его в приложении не нужно.
import { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";

export const ASPECTS = {
  original: { id: "original", label: "Оригинал", ratio: null },
  square: { id: "square", label: "1:1", ratio: 1 },
  portrait: { id: "portrait", label: "4:5", ratio: 4 / 5 },
  story: { id: "story", label: "9:16", ratio: 9 / 16 },
  wide: { id: "wide", label: "16:9", ratio: 16 / 9 },
  cover: { id: "cover", label: "3:1", ratio: 3 },
};

// Готовые наборы параметров
export const EDIT_AVATAR = { title: "Фото профиля", aspects: [ASPECTS.square], circle: true, out: { w: 800, h: 800 }, skip: false };
export const EDIT_COVER = { title: "Шапка профиля", aspects: [ASPECTS.cover], out: { w: 1800, h: 600 }, skip: false };
export const EDIT_STORY = { title: "История", aspects: [ASPECTS.original, ASPECTS.story, ASPECTS.square], maxSide: 1920, skip: false };
export const EDIT_POST = { title: "Фото", aspects: [ASPECTS.original, ASPECTS.square, ASPECTS.portrait, ASPECTS.wide], maxSide: 2000, skip: true };

const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));
const MAX_ZOOM = 6;
const SUPPORTS_FILTER = typeof CanvasRenderingContext2D !== "undefined" && "filter" in CanvasRenderingContext2D.prototype;

// Есть ли у картинки прозрачные места (тогда сохраняем PNG, а не JPEG)
function detectAlpha(el, type) {
  if (type === "image/jpeg") return false;
  try {
    const c = document.createElement("canvas");
    c.width = c.height = 48;
    const ctx = c.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(el, 0, 0, 48, 48);
    const d = ctx.getImageData(0, 0, 48, 48).data;
    for (let i = 3; i < d.length; i += 4) if (d[i] < 253) return true;
  } catch {
    /* не получилось проверить: считаем, что прозрачности нет */
  }
  return false;
}

function Editor({ file, opts, onDone }) {
  const aspects = opts.aspects;
  const [url] = useState(() => URL.createObjectURL(file));
  const [img, setImg] = useState(null); // {el, w, h}
  const [alpha, setAlpha] = useState(false);
  const [aspectId, setAspectId] = useState(aspects[0].id);
  const [rot, setRot] = useState(0);
  const [view, setView] = useState({ zoom: 1, ox: 0, oy: 0 });
  const [adj, setAdj] = useState({ b: 100, c: 100, s: 100 });
  const [stage, setStage] = useState({ w: 0, h: 0 });
  const [busy, setBusy] = useState(false);
  const stageRef = useRef(null);
  const pointers = useRef(new Map());
  const pinch = useRef(null);
  const live = useRef({});

  useEffect(() => () => URL.revokeObjectURL(url), [url]);

  useEffect(() => {
    const el = new Image();
    el.onload = () => {
      setImg({ el, w: el.naturalWidth, h: el.naturalHeight });
      setAlpha(opts.preserveAlpha || detectAlpha(el, file.type));
    };
    el.onerror = () => onDone(file); // формат, который браузер не открывает (например, HEIC): не мешаем
    el.src = url;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url]);

  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onDone(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const el = stageRef.current;
    if (!el) return undefined;
    const measure = () => setStage({ w: el.clientWidth, h: el.clientHeight });
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const aspect = aspects.find((a) => a.id === aspectId) || aspects[0];

  const geo = useMemo(() => {
    if (!img || !stage.w) return null;
    const swap = rot % 180 !== 0;
    const rw = swap ? img.h : img.w;
    const rh = swap ? img.w : img.h;
    const ratio = aspect.ratio ?? rw / rh;
    const maxW = Math.max(60, stage.w - 32);
    const maxH = Math.max(60, stage.h - 32);
    const fw = Math.min(maxW, maxH * ratio);
    const fh = fw / ratio;
    return { rw, rh, fw, fh, smin: Math.max(fw / rw, fh / rh) };
  }, [img, stage, rot, aspect]);

  const s = geo ? geo.smin * view.zoom : 1;
  const limit = geo
    ? { x: Math.max(0, (geo.rw * s - geo.fw) / 2), y: Math.max(0, (geo.rh * s - geo.fh) / 2) }
    : { x: 0, y: 0 };
  const ox = clamp(view.ox, -limit.x, limit.x);
  const oy = clamp(view.oy, -limit.y, limit.y);
  live.current = { limit, view };

  const resetView = () => setView({ zoom: 1, ox: 0, oy: 0 });

  // --- жесты: один палец двигает, два приближают ---
  const onDown = (e) => {
    e.currentTarget.setPointerCapture?.(e.pointerId);
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pointers.current.size === 2) {
      const [a, b] = [...pointers.current.values()];
      pinch.current = { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, zoom: live.current.view.zoom };
    }
  };
  const onMove = (e) => {
    const p = pointers.current.get(e.pointerId);
    if (!p) return;
    const dx = e.clientX - p.x;
    const dy = e.clientY - p.y;
    p.x = e.clientX;
    p.y = e.clientY;
    if (pointers.current.size >= 2 && pinch.current) {
      const [a, b] = [...pointers.current.values()];
      const d = Math.hypot(a.x - b.x, a.y - b.y) || 1;
      const zoom = clamp((pinch.current.zoom * d) / pinch.current.d, 1, MAX_ZOOM);
      setView((v) => ({ ...v, zoom }));
    } else {
      const lim = live.current.limit;
      setView((v) => ({
        ...v,
        ox: clamp(clamp(v.ox, -lim.x, lim.x) + dx, -lim.x, lim.x),
        oy: clamp(clamp(v.oy, -lim.y, lim.y) + dy, -lim.y, lim.y),
      }));
    }
  };
  const onUp = (e) => {
    pointers.current.delete(e.pointerId);
    if (pointers.current.size < 2) pinch.current = null;
  };
  const onWheel = (e) => setView((v) => ({ ...v, zoom: clamp(v.zoom * Math.exp(-e.deltaY * 0.0015), 1, MAX_ZOOM) }));

  const rotate = (delta) => {
    setRot((r) => (r + delta + 360) % 360);
    resetView();
  };
  const pickAspect = (id) => {
    setAspectId(id);
    resetView();
  };

  const adjusted = adj.b !== 100 || adj.c !== 100 || adj.s !== 100;

  async function finish() {
    if (!img || !geo || busy) return;
    // Ничего не меняли: отдаём исходный файл, чтобы не терять качество
    if (!opts.out && aspect.ratio == null && rot === 0 && view.zoom === 1 && !adjusted) return onDone(file);
    setBusy(true);
    try {
      let ow;
      let oh;
      if (opts.out) {
        ow = opts.out.w;
        oh = opts.out.h;
      } else {
        const vw = geo.fw / s;
        const vh = geo.fh / s;
        const k = Math.min(1, (opts.maxSide || 2000) / Math.max(vw, vh));
        ow = Math.max(1, Math.round(vw * k));
        oh = Math.max(1, Math.round(vh * k));
      }
      const kk = ow / geo.fw;
      const canvas = document.createElement("canvas");
      canvas.width = ow;
      canvas.height = oh;
      const ctx = canvas.getContext("2d");
      if (!alpha) {
        ctx.fillStyle = "#fff";
        ctx.fillRect(0, 0, ow, oh);
      }
      if (SUPPORTS_FILTER && adjusted) ctx.filter = `brightness(${adj.b}%) contrast(${adj.c}%) saturate(${adj.s}%)`;
      ctx.imageSmoothingQuality = "high";
      ctx.translate(ow / 2 + ox * kk, oh / 2 + oy * kk);
      ctx.rotate((rot * Math.PI) / 180);
      ctx.scale(s * kk, s * kk);
      ctx.drawImage(img.el, -img.w / 2, -img.h / 2);
      const type = alpha ? "image/png" : "image/jpeg";
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, type, 0.92));
      if (!blob) return onDone(file);
      const base = (file.name || "photo").replace(/\.[^.]+$/, "") || "photo";
      onDone(new File([blob], `${base}.${alpha ? "png" : "jpg"}`, { type }));
    } catch {
      onDone(file); // что-то пошло не так в браузере: загружаем как было
    }
  }

  const pos = opts.position && opts.position[1] > 1 ? ` · ${opts.position[0]} из ${opts.position[1]}` : "";
  const imgStyle =
    geo && img
      ? {
          width: img.w * s,
          height: img.h * s,
          transform: `translate(-50%, -50%) translate(${ox}px, ${oy}px) rotate(${rot}deg)`,
          filter: SUPPORTS_FILTER && adjusted ? `brightness(${adj.b}%) contrast(${adj.c}%) saturate(${adj.s}%)` : undefined,
        }
      : null;

  return (
    <div className="pe-overlay" role="dialog" aria-modal="true" aria-label={opts.title}>
      <div className="pe-top">
        <strong>
          {opts.title}
          {pos}
        </strong>
      </div>

      <div
        ref={stageRef}
        className="pe-stage"
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerCancel={onUp}
        onWheel={onWheel}
      >
        {imgStyle && <img className="pe-img" src={url} alt="" draggable={false} style={imgStyle} />}
        {geo && <div className={`pe-frame ${opts.circle ? "pe-round" : ""}`} style={{ width: geo.fw, height: geo.fh }} />}
        {!img && <div className="pe-loading">Загружаем…</div>}
      </div>

      <div className="pe-panel">
        {aspects.length > 1 && (
          <div className="pe-chips">
            {aspects.map((a) => (
              <button key={a.id} type="button" className={`pe-chip ${a.id === aspectId ? "on" : ""}`} onClick={() => pickAspect(a.id)}>
                {a.label}
              </button>
            ))}
          </div>
        )}

        <div className="pe-row">
          <button type="button" className="pe-icon" onClick={() => rotate(-90)} title="Повернуть влево" aria-label="Повернуть влево">
            ⟲
          </button>
          <button type="button" className="pe-icon" onClick={() => rotate(90)} title="Повернуть вправо" aria-label="Повернуть вправо">
            ⟳
          </button>
          <span className="pe-sign">−</span>
          <input
            className="pe-range"
            type="range"
            min="1"
            max={MAX_ZOOM}
            step="0.01"
            value={view.zoom}
            aria-label="Масштаб"
            onChange={(e) => setView((v) => ({ ...v, zoom: Number(e.target.value) }))}
          />
          <span className="pe-sign">+</span>
        </div>

        {SUPPORTS_FILTER && (
          <details className="pe-adjust">
            <summary>Свет и цвет{adjusted ? " (изменено)" : ""}</summary>
            {[
              ["b", "Яркость"],
              ["c", "Контраст"],
              ["s", "Насыщенность"],
            ].map(([key, label]) => (
              <label key={key} className="pe-adjust-row">
                <span>{label}</span>
                <input
                  className="pe-range"
                  type="range"
                  min="50"
                  max="150"
                  value={adj[key]}
                  onChange={(e) => setAdj((a) => ({ ...a, [key]: Number(e.target.value) }))}
                />
              </label>
            ))}
            <button type="button" className="pe-link" onClick={() => setAdj({ b: 100, c: 100, s: 100 })}>
              Сбросить свет и цвет
            </button>
          </details>
        )}

        <p className="pe-hint">Двигайте фото пальцем, приближайте двумя пальцами или колёсиком мыши.</p>

        <div className="pe-actions">
          <button type="button" className="pe-btn" onClick={() => onDone(null)}>
            Отмена
          </button>
          {opts.skip && (
            <button type="button" className="pe-btn" onClick={() => onDone(file)}>
              Без изменений
            </button>
          )}
          <button type="button" className="pe-btn main" disabled={!geo || busy} onClick={finish}>
            {busy ? "Готовим…" : "Готово"}
          </button>
        </div>
      </div>
    </div>
  );
}

let chain = Promise.resolve();

function show(file, opts) {
  return new Promise((resolve) => {
    const host = document.createElement("div");
    document.body.appendChild(host);
    const root = createRoot(host);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    let closed = false;
    const done = (result) => {
      if (closed) return;
      closed = true;
      root.unmount();
      host.remove();
      document.body.style.overflow = prevOverflow;
      resolve(result);
    };
    root.render(<Editor file={file} opts={opts} onDone={done} />);
  });
}

// Открыть редактор. Вернёт File (готовое фото) или null, если человек отменил.
// Не картинки и GIF возвращаются как есть: GIF при правке потерял бы анимацию.
export function openPhotoEditor(file, opts = EDIT_POST) {
  const type = file?.type || "";
  if (!type.startsWith("image/") || type === "image/gif" || type === "image/svg+xml") return Promise.resolve(file);
  const run = chain.then(async () => show(await normalizePhotoForEditor(file), opts));
  chain = run.catch(() => {});
  return run;
}
