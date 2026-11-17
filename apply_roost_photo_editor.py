#!/usr/bin/env python3
"""Roost: редактор фото + шапка профиля.

Запуск из корня проекта (папка, где лежат backend и frontend):
    python apply_roost_photo_editor.py

Что появится:
  * редактор фото: сдвиг, приближение (щипком, колёсиком, ползунком), поворот,
    рамка нужного формата, яркость / контраст / насыщенность. Открывается перед
    загрузкой аватарки (с кружком, как вы описали), шапки профиля, фото в истории,
    в посте и в сообщении. Работает в браузере, на сервер уходит уже готовый снимок;
  * шапка профиля: загрузка, замена и удаление на своей странице, показ у всех,
    кто может видеть профиль (у закрытого профиля шапка скрыта вместе с «О себе»).

Сначала скрипт проверяет ВСЕ правки в памяти. Если хоть одно место не нашлось или
получился неверный Python-код, ничего не записывается. Повторный запуск безопасен.
Больше ничего вне этого списка не меняется.
"""
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path.cwd()
if not (ROOT / "backend" / "app").is_dir() or not (ROOT / "frontend" / "src").is_dir():
    sys.exit("Запустите скрипт из корня проекта (там, где лежат папки backend и frontend).")

errors: list[str] = []
texts: dict[Path, str] = {}
crlf: dict[Path, bool] = {}
new_files: dict[Path, str] = {}
report: list[str] = []


# ---------------------------------------------------------------- помощники
def load(rel: str) -> Path:
    p = ROOT / rel
    if p not in texts:
        if not p.exists():
            errors.append(f"нет файла {rel}")
            texts[p], crlf[p] = "", False
        else:
            raw = p.read_bytes().decode("utf-8-sig")
            crlf[p] = "\r\n" in raw
            texts[p] = raw.replace("\r\n", "\n")
    return p


def patch_text(rel, old, new, *, marker):
    p = load(rel)
    if marker in texts[p]:
        report.append(f"уже есть:  {rel}  ({marker[:40]})")
        return
    n = texts[p].count(old)
    if n != 1:
        errors.append(f"{rel}: фрагмент «{old.strip()[:70]}» найден {n} раз (нужно ровно 1)")
        return
    texts[p] = texts[p].replace(old, new)
    report.append(f"изменён:   {rel}")


def insert_after(rel, key, new_lines, *, marker):
    """Вставляет блок после РОВНО одной строки (сравнение без отступа)."""
    p = load(rel)
    if marker in texts[p]:
        report.append(f"уже есть:  {rel}  ({marker[:40]})")
        return
    lines = texts[p].split("\n")
    hits = [i for i, l in enumerate(lines) if l.strip() == key]
    if len(hits) != 1:
        errors.append(f"{rel}: строка «{key[:70]}» найдена {len(hits)} раз (нужно ровно 1)")
        return
    i = hits[0]
    indent = lines[i][: len(lines[i]) - len(lines[i].lstrip())]
    lines[i + 1 : i + 1] = [(indent + l) if l else l for l in new_lines]
    texts[p] = "\n".join(lines)
    report.append(f"изменён:   {rel}")


def append_text(rel, block, *, marker):
    p = load(rel)
    if marker in texts[p]:
        report.append(f"уже есть:  {rel}  ({marker[:40]})")
        return
    texts[p] = texts[p].rstrip("\n") + "\n" + block
    report.append(f"изменён:   {rel}")


def need(rel, fragment, hint):
    p = load(rel)
    if fragment not in texts[p]:
        errors.append(f"{rel}: не найдено «{fragment}». {hint}")


def write_new(rel, content):
    p = ROOT / rel
    existed = p.exists()
    content = content.lstrip("\n")
    if p in texts:
        texts[p] = content  # файл уже прочитан для проверки: иначе при записи он вернулся бы к старому тексту
    else:
        new_files[p] = content
    report.append(("обновлён:  " if existed else "создан:    ") + rel)


# ============================================================ ФРОНТЕНД: редактор
write_new("frontend/src/components/PhotoEditor.jsx", r'''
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
      setAlpha(detectAlpha(el, file.type));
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
  const run = chain.then(() => show(file, opts));
  chain = run.catch(() => {});
  return run;
}
''')

write_new("frontend/src/components/CoverEditor.jsx", r'''
import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { mediaUrl } from "../config.js";
import { CameraIcon } from "./Icons.jsx";
import { EDIT_COVER, openPhotoEditor } from "./PhotoEditor.jsx";
import { useToast } from "./Toast.jsx";

// Картинка шапки. Если не загрузилась, владельцу показываем причину (ответ сервера и адрес).
export function CoverImage({ src, debug }) {
  const [problem, setProblem] = useState(null);
  useEffect(() => setProblem(null), [src]);
  const url = mediaUrl(src); // так же, как у аватарок: к пути добавляется адрес сервера

  async function failed() {
    if (!debug) return;
    try {
      const r = await fetch(url, { cache: "no-store" });
      setProblem(`сервер ответил ${r.status} (${r.headers.get("content-type") || "без типа"})`);
    } catch (e) {
      setProblem(`файл недоступен: ${e.message}`);
    }
  }

  return (
    <>
      <img className="cover-img" src={url} alt="" onError={failed} />
      {problem && (
        <div className="cover-problem">
          Шапка не загрузилась: {problem}
          <br />
          {url}
        </div>
      )}
    </>
  );
}

// Кнопки на шапке своего профиля: добавить, заменить, убрать.
export default function CoverEditor({ hasCover, onChanged }) {
  const toast = useToast();
  const input = useRef(null);
  const [busy, setBusy] = useState(false);

  async function pick(file) {
    if (!file) return;
    const edited = await openPhotoEditor(file, EDIT_COVER);
    if (!edited) return;
    setBusy(true);
    try {
      onChanged(await api.uploadCover(edited));
      toast("Шапка обновлена");
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm("Убрать шапку профиля?")) return;
    setBusy(true);
    try {
      onChanged(await api.deleteCover());
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="cover-actions">
      <button type="button" className="btn btn-soft btn-sm" disabled={busy} onClick={() => input.current.click()}>
        <CameraIcon size={16} /> {hasCover ? "Изменить шапку" : "Добавить шапку"}
      </button>
      {hasCover && (
        <button type="button" className="btn btn-soft btn-sm danger-text" disabled={busy} onClick={remove}>
          Убрать
        </button>
      )}
      <input
        ref={input}
        type="file"
        accept="image/*"
        hidden
        onChange={(e) => {
          pick(e.target.files[0]);
          e.target.value = "";
        }}
      />
    </div>
  );
}
''')

need("frontend/src/config.js", "mediaUrl", "В config.js нет mediaUrl (его использует Avatar.jsx).")

# ============================================================ ФРОНТЕНД: подключение редактора
# --- аватарка (общий компонент: профиль, сообщества, групповые чаты)
AVATAR = "frontend/src/components/AvatarUploader.jsx"
need(AVATAR, "avatar-upload", "Это не тот AvatarUploader.jsx, который я видел.")
need(AVATAR, "export default function AvatarUploader", "Это не тот AvatarUploader.jsx, который я видел.")
write_new(
    AVATAR,
    r'''
import { useRef, useState } from "react";
import Avatar from "./Avatar.jsx";
import { CameraIcon } from "./Icons.jsx";
import { EDIT_AVATAR, openPhotoEditor } from "./PhotoEditor.jsx";
import { useToast } from "./Toast.jsx";

// Аватар, по клику на который выбирается новое фото.
// Перед загрузкой открывается редактор: фото двигается и приближается под круглую рамку.
// upload(file) должен вернуть обновлённый объект (пользователь, сообщество, чат).
export default function AvatarUploader({ user, upload, onUploaded, size = 96, disabled = false }) {
  const toast = useToast();
  const input = useRef(null);
  const [busy, setBusy] = useState(false);

  if (disabled) return <Avatar user={user} size={size} />;

  async function onFile(file) {
    if (!file) return;
    const edited = await openPhotoEditor(file, EDIT_AVATAR);
    if (!edited) return;
    setBusy(true);
    try {
      onUploaded(await upload(edited));
      toast("Фото обновлено");
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      className={`avatar-upload ${busy ? "busy" : ""}`}
      onClick={() => input.current.click()}
      disabled={busy}
      title="Сменить фото"
    >
      <Avatar user={user} size={size} />
      <span className="avatar-upload-overlay">
        {busy ? <span className="attach-spinner" /> : <CameraIcon size={Math.round(size / 4)} />}
      </span>
      <input
        ref={input}
        type="file"
        accept="image/*"
        hidden
        onChange={(e) => {
          onFile(e.target.files[0]);
          e.target.value = "";
        }}
      />
    </button>
  );
}
''',
)

# --- посты и сообщения (один общий хук на оба места)
PHOTOS = "frontend/src/hooks/usePhotoUploads.js"
need(PHOTOS, "const MAX_FILE_MB = 10;", "Это не тот usePhotoUploads.js, который я видел.")
need(PHOTOS, "api\n          .uploadMedia(file)", "Это не тот usePhotoUploads.js, который я видел.")
write_new(
    PHOTOS,
    r'''
// Прикрепление фото: файлы загружаются сразу после выбора, пока человек
// пишет текст. Используется в поле нового поста и в поле сообщения.
// Перед загрузкой каждое фото открывается в редакторе (можно нажать «Без изменений»).
// Второй параметр отключает редактор: usePhotoUploads(10, null).
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { EDIT_POST, openPhotoEditor } from "../components/PhotoEditor.jsx";

const MAX_FILE_MB = 10;
let nextKey = 1;

export function usePhotoUploads(max = 10, editOpts = EDIT_POST) {
  const [photos, setPhotos] = useState([]); // {key, preview, status: uploading|done|error, media}
  const [error, setError] = useState(null);
  const photosRef = useRef(photos);
  photosRef.current = photos;

  // Освобождаем память превью при уходе со страницы
  useEffect(() => () => photosRef.current.forEach((p) => URL.revokeObjectURL(p.preview)), []);

  const update = (key, patch) =>
    setPhotos((prev) => prev.map((p) => (p.key === key ? { ...p, ...patch } : p)));

  const addFiles = useCallback(
    async (fileList) => {
      setError(null);
      const files = [...fileList].filter((f) => f.type.startsWith("image/"));
      const room = max - photosRef.current.length;
      if (files.length > room) setError(`Можно прикрепить не больше ${max} фото`);
      const queue = files.slice(0, Math.max(0, room));

      for (let i = 0; i < queue.length; i++) {
        let file = queue[i];
        if (editOpts) {
          const edited = await openPhotoEditor(file, { ...editOpts, position: [i + 1, queue.length] });
          if (!edited) continue; // человек отменил: это фото не прикрепляем
          file = edited;
        }
        if (file.size > MAX_FILE_MB * 1024 * 1024) {
          setError(`Файл «${file.name}» больше ${MAX_FILE_MB} МБ`);
          continue;
        }
        const item = { key: nextKey++, preview: URL.createObjectURL(file), status: "uploading" };
        setPhotos((prev) => [...prev, item]);
        api
          .uploadMedia(file)
          .then((media) => update(item.key, { status: "done", media }))
          .catch((e) => {
            update(item.key, { status: "error" });
            setError(e.message);
          });
      }
    },
    [max, editOpts]
  );

  const remove = useCallback((key) => {
    setPhotos((prev) => {
      const item = prev.find((p) => p.key === key);
      if (item) URL.revokeObjectURL(item.preview);
      return prev.filter((p) => p.key !== key);
    });
  }, []);

  const clear = useCallback(() => {
    photosRef.current.forEach((p) => URL.revokeObjectURL(p.preview));
    setPhotos([]);
    setError(null);
  }, []);

  const ready = photos.filter((p) => p.status === "done");
  return {
    photos,
    addFiles,
    remove,
    clear,
    error,
    setError,
    uploading: photos.some((p) => p.status === "uploading"),
    mediaIds: ready.map((p) => p.media.id),
    full: photos.length >= max,
  };
}
''',
)

# --- история
STORY = "frontend/src/components/stories/StoryCreator.jsx"
insert_after(
    STORY,
    'import { useVideoUpload } from "../../hooks/useVideoUpload.js";',
    ['import { EDIT_STORY, openPhotoEditor } from "../PhotoEditor.jsx";'],
    marker="openPhotoEditor }",
)
patch_text(STORY, "  function pick(file) {", "  async function pick(file) {", marker="async function pick(file)")
insert_after(
    STORY,
    'if (!file.type.startsWith("image/")) return setPhotoError("Подойдёт фото или видео");',
    [
        "const edited = await openPhotoEditor(file, EDIT_STORY);",
        "if (!edited) return;",
        "file = edited;",
    ],
    marker="openPhotoEditor(file, EDIT_STORY)",
)

# --- профиль: шапка
PROFILE = "frontend/src/pages/ProfilePage.jsx"
_old_imp = 'import CoverEditor from "../components/CoverEditor.jsx";\n'
_new_imp = 'import CoverEditor, { CoverImage } from "../components/CoverEditor.jsx";'
_pf = load(PROFILE)
if _old_imp in texts[_pf] and _new_imp in texts[_pf]:
    texts[_pf] = texts[_pf].replace(_old_imp, "", 1)
    report.append("исправлено: " + PROFILE + "  (убран повторный импорт CoverEditor)")
insert_after(
    PROFILE,
    'import AvatarUploader from "../components/AvatarUploader.jsx";',
    ['import CoverEditor from "../components/CoverEditor.jsx";'],
    marker="import CoverEditor",
)
patch_text(
    PROFILE,
    "  async function removeAvatar() {",
    "  function onCoverChanged(updated) {\n"
    "    setMe(updated);\n"
    "    setProfile((p) => ({ ...p, cover_url: updated.cover_url }));\n"
    "  }\n"
    "\n"
    "  async function removeAvatar() {",
    marker="function onCoverChanged",
)
patch_text(
    PROFILE,
    'import CoverEditor from "../components/CoverEditor.jsx";',
    'import CoverEditor, { CoverImage } from "../components/CoverEditor.jsx";',
    marker="{ CoverImage }",
)
COVER_NEW = (
    '<div className={`profile-cover ${profile.cover_url ? "has-img" : ""}`}>\n'
    '          {profile.cover_url && <CoverImage src={profile.cover_url} debug={isMe} />}\n'
    '          {isMe && !editing && <CoverEditor hasCover={!!profile.cover_url} onChanged={onCoverChanged} />}\n'
    '        </div>'
)
COVER_V1 = (
    '<div\n'
    '          className={`profile-cover ${profile.cover_url ? "has-img" : ""}`}\n'
    '          style={profile.cover_url ? { backgroundImage: `url("${profile.cover_url}")` } : undefined}\n'
    '        >\n'
    '          {isMe && !editing && <CoverEditor hasCover={!!profile.cover_url} onChanged={onCoverChanged} />}\n'
    '        </div>'
)
COVER_V2 = COVER_NEW.replace(
    "<CoverImage src={profile.cover_url} debug={isMe} />", '<img className="cover-img" src={profile.cover_url} alt="" />'
)
_pp = load(PROFILE)
if "<CoverImage" in texts[_pp]:
    report.append("уже есть:  " + PROFILE + "  (шапка через img)")
elif COVER_V2 in texts[_pp] or COVER_V1 in texts[_pp]:
    texts[_pp] = texts[_pp].replace(COVER_V2, COVER_NEW).replace(COVER_V1, COVER_NEW)
    report.append("изменён:   " + PROFILE + "  (шапка теперь через img с диагностикой)")
elif texts[_pp].count('<div className="profile-cover" />') == 1:
    texts[_pp] = texts[_pp].replace('<div className="profile-cover" />', COVER_NEW)
    report.append("изменён:   " + PROFILE)
else:
    errors.append(PROFILE + ": не нашёл место шапки профиля (profile-cover)")

# --- api.js
insert_after(
    "frontend/src/api.js",
    'deleteAvatar: () => request("/users/me/avatar", { method: "DELETE" }),',
    [
        'uploadCover: (file) => request("/users/me/cover", { method: "POST", formData: fileForm(file) }),',
        'deleteCover: () => request("/users/me/cover", { method: "DELETE" }),',
    ],
    marker="uploadCover:",
)

# --- стили
append_text(
    "frontend/src/styles.css",
    r'''
/* ---------- Редактор фото и шапка профиля ---------- */
.pe-overlay {
  position: fixed; inset: 0; z-index: 2000;
  display: flex; flex-direction: column;
  background: #0b0f16; color: #e9eef6;
  overscroll-behavior: contain;
}
.pe-top {
  display: flex; align-items: center; justify-content: center;
  padding: max(12px, env(safe-area-inset-top)) 14px 10px;
  font-size: 16px;
}
.pe-stage {
  position: relative; flex: 1; min-height: 0; overflow: hidden;
  touch-action: none; cursor: grab; user-select: none; -webkit-user-select: none;
}
.pe-stage:active { cursor: grabbing; }
.pe-img {
  position: absolute; left: 50%; top: 50%; max-width: none;
  pointer-events: none; user-select: none; -webkit-user-drag: none; will-change: transform;
}
.pe-frame {
  position: absolute !important; background-color: transparent; left: 50%; top: 50%; transform: translate(-50%, -50%);
  box-sizing: border-box; border: 2px solid rgba(255, 255, 255, 0.92);
  box-shadow: 0 0 0 9999px rgba(6, 10, 16, 0.66);
  pointer-events: none;
  background-image:
    linear-gradient(to right, transparent calc(33.33% - 0.5px), rgba(255, 255, 255, 0.22) calc(33.33% - 0.5px) calc(33.33% + 0.5px), transparent calc(33.33% + 0.5px) calc(66.66% - 0.5px), rgba(255, 255, 255, 0.22) calc(66.66% - 0.5px) calc(66.66% + 0.5px), transparent calc(66.66% + 0.5px)),
    linear-gradient(to bottom, transparent calc(33.33% - 0.5px), rgba(255, 255, 255, 0.22) calc(33.33% - 0.5px) calc(33.33% + 0.5px), transparent calc(33.33% + 0.5px) calc(66.66% - 0.5px), rgba(255, 255, 255, 0.22) calc(66.66% - 0.5px) calc(66.66% + 0.5px), transparent calc(66.66% + 0.5px));
}
.pe-frame.pe-round { border-radius: 50%; background-image: none; background-color: transparent; }
.pe-loading { position: absolute; inset: 0; display: grid; place-items: center; color: #9fb0c6; }
.pe-panel {
  display: flex; flex-direction: column; gap: 10px;
  padding: 12px 14px calc(12px + env(safe-area-inset-bottom));
  background: #121923; border-top: 1px solid #1f2a3a;
}
.pe-chips { display: flex; flex-wrap: wrap; gap: 6px; justify-content: center; }
.pe-chip {
  padding: 6px 14px; border-radius: 999px; border: 1px solid #2a384c; background: transparent;
  color: #c9d5e4; font: inherit; font-size: 14px; cursor: pointer;
}
.pe-chip.on { background: #e9eef6; color: #0b0f16; border-color: #e9eef6; }
.pe-row { display: flex; align-items: center; gap: 10px; }
.pe-icon {
  width: 40px; height: 40px; flex: none; border-radius: 50%; border: 1px solid #2a384c;
  background: transparent; color: #e9eef6; font-size: 20px; cursor: pointer;
}
.pe-sign { color: #9fb0c6; font-size: 20px; width: 14px; text-align: center; }
.pe-range { flex: 1; min-width: 0; accent-color: #6fb0f0; }
.pe-adjust { color: #c9d5e4; font-size: 14px; }
.pe-adjust summary { cursor: pointer; padding: 4px 0; }
.pe-adjust-row { display: flex; align-items: center; gap: 12px; margin-top: 6px; }
.pe-adjust-row span { width: 108px; flex: none; }
.pe-link { margin-top: 8px; background: none; border: 0; padding: 0; color: #6fb0f0; font: inherit; cursor: pointer; }
.pe-hint { margin: 0; text-align: center; color: #7f90a8; font-size: 12.5px; }
.pe-actions { display: flex; gap: 8px; justify-content: flex-end; flex-wrap: wrap; }
.pe-btn {
  padding: 10px 18px; border-radius: 12px; border: 1px solid #2a384c; background: transparent;
  color: #e9eef6; font: inherit; font-weight: 600; cursor: pointer;
}
.pe-btn.main { background: var(--primary-strong, #3474c0); border-color: transparent; color: #fff; }
.pe-btn:disabled { opacity: 0.55; cursor: default; }
@media (max-width: 520px) {
  .pe-actions .pe-btn { flex: 1; }
}

/* шапка профиля */
.profile-cover { position: relative; }
.profile-cover.has-img {
  height: auto; aspect-ratio: 3 / 1;
  background-size: cover; background-position: center; background-repeat: no-repeat;
}
.cover-actions { position: absolute; right: 10px; bottom: 10px; display: flex; flex-wrap: wrap; gap: 6px; justify-content: flex-end; }
.cover-actions .btn { background: color-mix(in srgb, var(--surface) 84%, transparent); backdrop-filter: blur(6px); }
''',
    marker="/* ---------- Редактор фото и шапка профиля ---------- */",
)

append_text(
    "frontend/src/styles.css",
    r'''
/* ---------- Шапка профиля: картинка ---------- */
.profile-cover.has-img { overflow: hidden; background: var(--surface-soft); }
.cover-img {
  position: absolute; inset: 0; width: 100%; height: 100%;
  object-fit: cover; display: block; border-radius: inherit;
}
.cover-actions { z-index: 1; }
''',
    marker="/* ---------- Шапка профиля: картинка ---------- */",
)

append_text(
    "frontend/src/styles.css",
    r'''
/* ---------- Шапка профиля: диагностика ---------- */
.cover-problem {
  position: absolute; left: 10px; right: 10px; top: 10px; z-index: 1; padding: 6px 10px;
  border-radius: 8px; font-size: 12px; line-height: 1.35; overflow-wrap: anywhere;
  color: var(--text); background: color-mix(in srgb, var(--surface) 90%, transparent);
}
''',
    marker="/* ---------- Шапка профиля: диагностика ---------- */",
)

# Если в styles.css уже лежит прежний блок редактора, обновляем в нём имена классов
# (circle / active / primary совпадали с классами сайта и ломали вид)
patch_text("frontend/src/styles.css", ".pe-frame.circle { border-radius: 50%; background-image: none; }",
           ".pe-frame.pe-round { border-radius: 50%; background-image: none; background-color: transparent; }",
           marker=".pe-frame.pe-round")
patch_text("frontend/src/styles.css", ".pe-chip.active {", ".pe-chip.on {", marker=".pe-chip.on {")
patch_text("frontend/src/styles.css", ".pe-btn.primary {", ".pe-btn.main {", marker=".pe-btn.main {")
patch_text("frontend/src/styles.css", ".pe-frame {\n  position: absolute; left: 50%;",
           ".pe-frame {\n  position: absolute !important; background-color: transparent; left: 50%;",
           marker="position: absolute !important; background-color: transparent;")

# ============================================================ БЭКЕНД
# --- обработка картинки шапки
append_text(
    "backend/app/services/images.py",
    '''

COVER_SIZE = (1500, 500)


def process_cover(data: bytes) -> bytes:
    """Шапка профиля: 3:1, обрезка по центру (редактор на сайте уже подогнал кадр)."""
    img = _open(data)
    img = ImageOps.fit(img, COVER_SIZE, Image.Resampling.LANCZOS)
    return _to_webp(img)
''',
    marker="def process_cover",
)

# --- модель
patch_text(
    "backend/app/models.py",
    '    avatar_url: Mapped[str | None] = mapped_column(String(500), default=None)\n'
    '    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)\n',
    '    avatar_url: Mapped[str | None] = mapped_column(String(500), default=None)\n'
    '    cover_url: Mapped[str | None] = mapped_column(String(500), default=None)  # шапка профиля\n'
    '    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)\n',
    marker="cover_url: Mapped",
)

# --- схема: шапка видна везде, где виден пользователь (у закрытого профиля её прячет users.py)
patch_text(
    "backend/app/schemas.py",
    "    bio: str\n    avatar_url: str | None\n",
    "    bio: str\n    avatar_url: str | None\n    cover_url: str | None = None\n",
    marker="cover_url: str | None = None",
)

# --- закрытый профиль: шапка скрыта вместе с «О себе»
patch_text(
    "backend/app/routers/users.py",
    '    if closed:\n        public["bio"] = ""\n',
    '    if closed:\n        public["bio"] = ""\n        public["cover_url"] = None  # шапка закрытого профиля тоже скрыта\n',
    marker='public["cover_url"] = None',
)

# --- загрузка и удаление шапки
patch_text(
    "backend/app/routers/media.py",
    '@router.get("/gifs/config", response_model=GifConfig, tags=["GIF"])',
    '''@router.post("/users/me/cover", response_model=UserMe)
async def upload_cover(file: UploadFile, me: CurrentUser, db: DB):
    """Шапка профиля: картинка приводится к формату 3:1."""
    data = await read_upload(file)
    webp = await process_image(images.process_cover, data)
    path = await run_in_threadpool(storage.save_file, webp)
    new_url = storage.PUBLIC_PREFIX + path
    old_url = me.cover_url
    me.cover_url = new_url
    await db.commit()
    await db.refresh(me)
    await run_in_threadpool(storage.delete_by_url, old_url)
    return me


@router.delete("/users/me/cover", response_model=UserMe)
async def delete_cover(me: CurrentUser, db: DB):
    old_url = me.cover_url
    me.cover_url = None
    await db.commit()
    await db.refresh(me)
    await run_in_threadpool(storage.delete_by_url, old_url)
    return me


@router.get("/gifs/config", response_model=GifConfig, tags=["GIF"])''',
    marker='"/users/me/cover"',
)

# --- миграция базы: новый столбец (следующий номер находим по уже имеющимся)
versions = ROOT / "backend" / "migrations" / "versions"
if not versions.is_dir():
    errors.append("нет папки backend/migrations/versions")
else:
    revs, downs, has_cover = set(), set(), False
    for f in versions.glob("*.py"):
        src = f.read_text(encoding="utf-8", errors="ignore")
        if '"cover_url"' in src:
            has_cover = True
        m = re.search(r'^revision(?::\s*str)?\s*=\s*["\']([^"\']+)["\']', src, re.M)
        d = re.search(r'^down_revision[^=\n]*=\s*(?:["\']([^"\']+)["\']|None)', src, re.M)
        if m:
            revs.add(m.group(1))
        if d and d.group(1):
            downs.add(d.group(1))
    heads = revs - downs
    if has_cover:
        report.append("уже есть:  миграция столбца cover_url")
    elif len(heads) != 1 or not next(iter(heads)).isdigit():
        errors.append(f"не смог определить последнюю миграцию (концов цепочки: {sorted(heads)}). Пришлите список файлов из backend/migrations/versions.")
    else:
        head = next(iter(heads))
        rev = f"{int(head) + 1:0{len(head)}d}"
        name = f"{date.today():%Y%m%d}_{rev}_profile_cover.py"
        write_new(
            f"backend/migrations/versions/{name}",
            f'''
"""profile cover

Revision ID: {rev}
Revises: {head}
Create Date: {date.today():%Y-%m-%d}
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "{rev}"
down_revision: str | None = "{head}"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("cover_url", sa.String(500), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("cover_url")
''',
        )

# ============================================================ ПРОВЕРКА И ЗАПИСЬ
for p, content in list(new_files.items()) + list(texts.items()):
    if p.suffix == ".py":
        try:
            compile(content, str(p), "exec")
        except SyntaxError as e:
            errors.append(f"{p.relative_to(ROOT)}: после правки получился неверный Python (строка {e.lineno}): {e.msg}")

if errors:
    print("\nНИЧЕГО НЕ ИЗМЕНЕНО. Нашлись проблемы:\n")
    for e in errors:
        print("  -", e)
    print("\nПришлите этот текст целиком, я подскажу, что поправить.")
    sys.exit(1)

for p, content in new_files.items():
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content.encode("utf-8"))
for p, content in texts.items():
    out = content.replace("\n", "\r\n") if crlf.get(p) else content
    p.write_bytes(out.encode("utf-8"))

print("\nГотово. Что сделано:\n")
for line in report:
    print(" ", line)
print("\nДальше: закройте оба окна, запустите start.bat и обновите страницу (Ctrl+F5).")