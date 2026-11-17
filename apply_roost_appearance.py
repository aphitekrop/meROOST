#!/usr/bin/env python3
"""Roost: большое обновление «Оформление».

Запуск из корня проекта (папка, где лежат backend и frontend):
    python apply_roost_appearance.py

Что появится в настройках (всё хранится на устройстве, как и раньше):
  * цвет ВСЕГО приложения в оттенках синего и голубого: готовые схемы и ползунок оттенка;
  * стили оформления: снег, рисунки, звёзды, волны, пузырьки, геометрия, своё фото.
    Стиль рисует узор на фоне чатов (или всего сайта) и ставит неподвижные украшения у логотипа;
  * шрифт, размер текста всего интерфейса и отдельно в сообщениях;
  * форма пузырей, градиент своих сообщений;
  * «Плотность» наконец работает (раньше в стилях для неё не было ни одного правила);
  * предпросмотр и кнопка «Сбросить всё».

Затрагивает файлы: frontend/src/appearance.js, frontend/src/components/AppearancePanel.jsx
(заменяются целиком) и frontend/src/styles.css (размеры шрифтов становятся масштабируемыми,
в конец добавляются правила). Перед правкой styles.css рядом сохраняется копия
styles.css.bak-appearance. Повторный запуск безопасен.
"""
import re
import sys
from pathlib import Path

ROOT = Path.cwd()
if not (ROOT / "frontend" / "src").is_dir():
    sys.exit("Запустите скрипт из корня проекта (там, где лежат папки backend и frontend).")

errors: list[str] = []
report: list[str] = []
SRC = ROOT / "frontend" / "src"

# ---------------------------------------------------------------- проверки
APPEARANCE = SRC / "appearance.js"
PANEL = SRC / "components" / "AppearancePanel.jsx"
CSS = SRC / "styles.css"
for p in (APPEARANCE, PANEL, CSS):
    if not p.exists():
        errors.append(f"нет файла {p.relative_to(ROOT)}")
if APPEARANCE.exists() and "socnet_appearance" not in APPEARANCE.read_text(encoding="utf-8-sig"):
    errors.append("frontend/src/appearance.js не похож на ваш файл (нет socnet_appearance): остановился, чтобы ничего не затереть.")
if PANEL.exists() and "useAppearance" not in PANEL.read_text(encoding="utf-8-sig"):
    errors.append("AppearancePanel.jsx не похож на ваш файл (нет useAppearance): остановился, чтобы ничего не затереть.")

# ============================================================ appearance.js
APPEARANCE_JS = r'''
// Кастомизация внешнего вида: цвет приложения, стиль-оформление, шрифт, размер текста,
// пузыри сообщений, углы, плотность, фон чатов.
// Хранится в localStorage устройства и применяется мгновенно (как тема).
import { useEffect, useState } from "react";

const KEY = "socnet_appearance";
const PHOTO_KEY = "socnet_appearance_photo";

// ---------- что можно выбирать ----------
export const BASE_HUE = 211; // «Небо»: при этом оттенке сайт выглядит так же, как раньше
export const HUE_MIN = 180; // бирюза
export const HUE_MAX = 245; // индиго-синий

export const SCHEMES = [
  { id: "turquoise", label: "Бирюза", hue: 184 },
  { id: "lagoon", label: "Лагуна", hue: 196 },
  { id: "sky", label: "Небо", hue: 211 },
  { id: "ocean", label: "Океан", hue: 224 },
  { id: "sapphire", label: "Сапфир", hue: 234 },
  { id: "dusk", label: "Сумерки", hue: 244 },
];
export const ACCENTS = SCHEMES.map(({ id, label }) => ({ id, label })); // для совместимости
export const RADII = [
  { id: "soft", label: "Мягкие" },
  { id: "medium", label: "Средние" },
  { id: "sharp", label: "Строгие" },
];
export const DENSITIES = [
  { id: "cozy", label: "Просторно" },
  { id: "compact", label: "Компактно" },
];
export const CHAT_BGS = [
  { id: "default", label: "Стандарт" },
  { id: "plain", label: "Как страница" },
  { id: "sand", label: "Песок" },
  { id: "night", label: "Ночь" },
];
export const FONTS = [
  { id: "system", label: "Привычный" },
  { id: "soft", label: "Мягкий" },
  { id: "rounded", label: "Округлый" },
  { id: "serif", label: "С засечками" },
  { id: "reading", label: "Для чтения" },
  { id: "mono", label: "Моно" },
];
export const BUBBLES = [
  { id: "classic", label: "Обычные" },
  { id: "round", label: "Круглые" },
  { id: "sharp", label: "Строгие" },
];
export const STYLES = [
  { id: "none", label: "Без стиля", glyph: "—" },
  { id: "snow", label: "Снег", glyph: "❄" },
  { id: "doodles", label: "Рисунки", glyph: "✎" },
  { id: "stars", label: "Звёзды", glyph: "✦" },
  { id: "waves", label: "Волны", glyph: "≈" },
  { id: "bubbles", label: "Пузырьки", glyph: "○" },
  { id: "geometry", label: "Геометрия", glyph: "△" },
  { id: "photo", label: "Своё фото", glyph: "▣" },
];
export const SCOPES = [
  { id: "chat", label: "Только чаты" },
  { id: "app", label: "Весь сайт" },
];
export const POWERS = [
  { id: 1, label: "Слабо" },
  { id: 2, label: "Средне" },
  { id: 3, label: "Ярко" },
];
export const SCALES = [
  { id: 0.8, label: "Мелкий" },
  { id: 1, label: "Средний" },
  { id: 1.35, label: "Крупный" },
];
export const DIMS = [
  { id: 0, label: "Нет" },
  { id: 0.25, label: "Слабо" },
  { id: 0.45, label: "Средне" },
  { id: 0.65, label: "Сильно" },
];

const DEFAULT = {
  hue: BASE_HUE,
  tintApp: true, // красить весь интерфейс (иначе только акценты: кнопки, ссылки, иконки)
  radius: "medium",
  density: "compact",
  chatBg: "default",
  font: "system",
  textSize: 100,
  msgSize: 100,
  bubble: "classic",
  bubbleGradient: false,
  style: "none",
  scope: "chat",
  power: 2,
  scale: 1,
  dim: 0.25,
  deco: true,
};

const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));
const oneOf = (list, v, fallback) => (list.some((o) => o.id === v) ? v : fallback);

function sanitize(raw) {
  const s = { ...DEFAULT, ...(raw && typeof raw === "object" ? raw : {}) };
  s.hue = clamp(Math.round(Number(s.hue)) || BASE_HUE, HUE_MIN, HUE_MAX);
  s.textSize = clamp(Math.round(Number(s.textSize)) || 100, 85, 130);
  s.msgSize = clamp(Math.round(Number(s.msgSize)) || 100, 85, 140);
  s.radius = oneOf(RADII, s.radius, DEFAULT.radius);
  s.density = oneOf(DENSITIES, s.density, DEFAULT.density);
  s.chatBg = oneOf(CHAT_BGS, s.chatBg, DEFAULT.chatBg);
  s.font = oneOf(FONTS, s.font, DEFAULT.font);
  s.bubble = oneOf(BUBBLES, s.bubble, DEFAULT.bubble);
  s.style = oneOf(STYLES, s.style, DEFAULT.style);
  s.scope = oneOf(SCOPES, s.scope, DEFAULT.scope);
  s.power = oneOf(POWERS, Number(s.power), DEFAULT.power);
  s.scale = oneOf(SCALES, Number(s.scale), DEFAULT.scale);
  s.dim = oneOf(DIMS, Number(s.dim), DEFAULT.dim);
  s.tintApp = s.tintApp !== false;
  s.bubbleGradient = !!s.bubbleGradient;
  s.deco = s.deco !== false;
  delete s.accent; // старое поле (зелёный, коралловый… в сине-голубой схеме не нужны)
  return s;
}

function read() {
  try {
    return sanitize(JSON.parse(localStorage.getItem(KEY) || "{}"));
  } catch {
    return sanitize({});
  }
}

let state = read();
let photoCache; // undefined = ещё не читали
const listeners = new Set();

function readPhoto() {
  if (photoCache === undefined) {
    try {
      photoCache = localStorage.getItem(PHOTO_KEY) || null;
    } catch {
      photoCache = null;
    }
  }
  return photoCache;
}

// ---------- рисование узоров (SVG, цвет подбирается под оттенок и тему) ----------
const isDark = () => document.documentElement.dataset.theme === "dark";
const r1 = (n) => Math.round(n * 10) / 10;

function ink() {
  const dark = isDark();
  const base = dark ? 0.13 : 0.16;
  const k = { 1: 0.6, 2: 1, 3: 1.7 }[state.power] ?? 1;
  return { c: `hsl(${state.hue},${dark ? 75 : 60}%,${dark ? 80 : 38}%)`, a: Math.min(0.55, base * k).toFixed(3) };
}

function svgUri(w, h, body, k, width = 1.6) {
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">` +
    `<g fill="none" stroke="${k.c}" stroke-opacity="${k.a}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round">${body}</g></svg>`;
  return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
}

const ICONS = {
  star: "M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z",
  heart: "M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.6-7 10-7 10z",
  cloud: "M7 18a4 4 0 0 1-.6-8 5.5 5.5 0 0 1 10.6 1.2A3.4 3.4 0 0 1 17 18z",
  moon: "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z",
  note: "M9 18V6l10-2v12M9 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM19 16a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z",
  plane: "M3 11l18-8-8 18-2-8zM11 13l10-10",
  leaf: "M5 19C5 10 10 5 20 4c0 10-5 15-14 15zM5 19l8-8",
  cup: "M5 9h11v6a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4zM16 10h2a2.5 2.5 0 0 1 0 5h-2M8 3v3M12 3v3",
  flower:
    "M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM12 8.5C10 5 12 3 12 3s2 2 0 5.5M12 15.5C10 19 12 21 12 21s2-2 0-5.5M8.5 12C5 10 3 12 3 12s2 2 5.5 0M15.5 12C19 10 21 12 21 12s-2 2-5.5 0",
  fish: "M3 12c3-5 8-6 13-3l4-3v12l-4-3c-5 3-10 2-13-3zM7 11.5v.01",
  bolt: "M13 2L4 14h7l-1 8 9-12h-7z",
  drop: "M12 3C8 8 6 11 6 14a6 6 0 0 0 12 0c0-3-2-6-6-11z",
};

const icon = (name, x, y, rot, s) =>
  `<g transform="translate(${x} ${y}) scale(${s}) rotate(${rot} 12 12)"><path d="${ICONS[name]}"/></g>`;

function flakePath(x, y, r) {
  let d = "";
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI) / 3;
    d += `M${r1(x)} ${r1(y)}L${r1(x + r * Math.cos(a))} ${r1(y + r * Math.sin(a))}`;
    const bx = x + 0.62 * r * Math.cos(a);
    const by = y + 0.62 * r * Math.sin(a);
    for (const side of [-1, 1]) {
      const b = a + side * 0.75;
      d += `M${r1(bx)} ${r1(by)}L${r1(bx + 0.32 * r * Math.cos(b))} ${r1(by + 0.32 * r * Math.sin(b))}`;
    }
  }
  return d;
}
const flake = (x, y, r) => `<path d="${flakePath(x, y, r)}"/>`;
const dot = (x, y, r, k) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${k.c}" fill-opacity="${k.a}" stroke="none"/>`;
const sparkle = (x, y, r, k) =>
  `<path d="M${x} ${y - r}Q${x} ${y} ${x + r} ${y}Q${x} ${y} ${x} ${y + r}Q${x} ${y} ${x - r} ${y}Q${x} ${y} ${x} ${y - r}z" fill="${k.c}" fill-opacity="${k.a}" stroke="none"/>`;
const ring = (x, y, r) => `<circle cx="${x}" cy="${y}" r="${r}"/>`;
const plus = (x, y, r) => `<path d="M${x - r} ${y}h${2 * r}M${x} ${y - r}v${2 * r}"/>`;
const tri = (x, y, r) => `<path d="M${x} ${y - r}L${r1(x + r * 0.87)} ${r1(y + r * 0.5)}L${r1(x - r * 0.87)} ${r1(y + r * 0.5)}z"/>`;
const rhomb = (x, y, r) => `<path d="M${x} ${y - r}L${x + r} ${y}L${x} ${y + r}L${x - r} ${y}z"/>`;
const wave = (x, y, n, amp = 6, len = 12) => {
  let d = `M${x} ${y}q${len / 2} ${-amp} ${len} 0`;
  for (let i = 1; i < n; i++) d += `t${len} 0`;
  return `<path d="${d}"/>`;
};

const SNOW = [[30,30,11],[110,18,6],[200,45,14],[270,20,7],[60,95,6],[150,110,12],[245,120,8],[20,170,9],[95,190,15],[190,185,7],[275,200,12],[50,255,12],[140,265,7],[225,260,10]];
const SNOW_DOTS = [[80,55,2],[165,70,2.4],[260,75,2],[130,150,2.2],[215,155,2],[60,215,2.4],[175,230,2],[285,260,2.2],[15,120,2],[240,10,2]];
const STARS = [[40,40,9],[150,25,5],[250,60,11],[90,110,6],[200,130,8],[30,190,7],[120,215,11],[260,225,6],[180,280,5],[60,270,8]];
const STAR_DOTS = [[100,60,1.6],[210,20,1.6],[20,100,1.8],[170,95,1.6],[285,130,1.8],[75,165,1.6],[225,185,1.8],[150,150,1.6],[15,250,1.6],[210,255,1.8],[290,285,1.6]];
const BUBBLES_POS = [[40,50,16],[120,30,8],[210,70,22],[280,25,9],[70,140,10],[160,150,18],[250,170,12],[35,230,20],[130,250,10],[220,265,15],[285,120,6]];
const DOODLES = [
  ["star", 24, 18, -15, 1.2], ["heart", 120, 30, 12, 1.1], ["cloud", 215, 12, 0, 1.4], ["moon", 262, 78, 20, 1.1],
  ["note", 18, 95, -10, 1.2], ["plane", 95, 100, 10, 1.3], ["leaf", 180, 92, -25, 1.2], ["cup", 240, 150, 0, 1.2],
  ["flower", 30, 170, 0, 1.3], ["fish", 100, 180, -8, 1.4], ["bolt", 190, 175, 15, 1.1], ["drop", 262, 225, 0, 1.1],
  ["heart", 20, 245, 20, 0.9], ["star", 95, 255, 5, 1.0], ["cloud", 160, 250, 0, 1.2], ["note", 225, 262, 10, 1.0],
];

const TILES = {
  snow: (k) => ({
    w: 300, h: 300,
    body: SNOW.map(([x, y, r]) => flake(x, y, r)).join("") + SNOW_DOTS.map(([x, y, r]) => dot(x, y, r, k)).join(""),
  }),
  stars: (k) => ({
    w: 300, h: 300,
    body: STARS.map(([x, y, r]) => sparkle(x, y, r, k)).join("") + STAR_DOTS.map(([x, y, r]) => dot(x, y, r, k)).join(""),
  }),
  bubbles: () => ({
    w: 300, h: 300,
    body: BUBBLES_POS.map(([x, y, r]) =>
      ring(x, y, r) + (r >= 15 ? `<path d="M${r1(x - r * 0.55)} ${r1(y - r * 0.1)}A${r1(r * 0.6)} ${r1(r * 0.6)} 0 0 1 ${r1(x - r * 0.1)} ${r1(y - r * 0.55)}"/>` : "")
    ).join(""),
  }),
  geometry: () => ({
    w: 300, h: 300,
    body:
      [[40,40],[210,35],[140,140],[260,250],[50,200]].map(([x, y]) => plus(x, y, 7)).join("") +
      [[120,40],[250,120],[60,120],[190,230]].map(([x, y]) => tri(x, y, 10)).join("") +
      [[110,210],[285,60],[20,270]].map(([x, y]) => rhomb(x, y, 7)).join("") +
      [[180,90],[90,270],[280,180],[30,110]].map(([x, y]) => ring(x, y, 5)).join(""),
  }),
  waves: () => ({
    w: 160, h: 60,
    body: wave(-20, 16, 14, 8, 20) + wave(-40, 46, 14, 8, 20),
  }),
  doodles: () => ({ w: 300, h: 300, body: DOODLES.map((d) => icon(...d)).join("") }),
};

// Украшения у логотипа: две небольшие картинки (слева сверху и справа снизу). Не двигаются.
const DECO = {
  snow: (k) => [flake(10, 13, 6) + flake(29, 7, 4) + flake(46, 15, 5.5) + dot(56, 6, 1.4, k), flake(16, 11, 5) + flake(38, 16, 6.5) + flake(56, 8, 3.5) + dot(6, 19, 1.4, k)],
  stars: (k) => [sparkle(10, 13, 6, k) + sparkle(28, 6, 3.5, k) + sparkle(46, 15, 5, k) + dot(57, 7, 1.3, k), sparkle(14, 10, 4, k) + sparkle(32, 16, 6, k) + sparkle(52, 8, 3.5, k) + dot(5, 19, 1.3, k)],
  doodles: () => [icon("star", 2, 2, -15, 0.75) + icon("heart", 26, 3, 8, 0.7), icon("note", 4, 3, 0, 0.7) + icon("leaf", 32, 2, 20, 0.75)],
  bubbles: () => [ring(10, 14, 5) + ring(24, 7, 3) + ring(40, 15, 4), ring(14, 9, 3.5) + ring(30, 15, 5) + ring(50, 8, 3)],
  waves: () => [wave(2, 9, 4, 5, 12) + wave(10, 18, 3, 5, 12), wave(6, 8, 4, 5, 12) + wave(2, 17, 4, 5, 12)],
  geometry: () => [plus(10, 12, 4) + tri(30, 11, 5) + ring(48, 14, 3), rhomb(12, 10, 4) + plus(32, 15, 4) + tri(52, 10, 4)],
};

function applyArt() {
  const el = document.documentElement;
  const st = state.style;
  const clear = (...names) => names.forEach((n) => el.style.removeProperty(n));

  // фон
  if (st === "none" || (st === "photo" && !readPhoto())) {
    delete el.dataset.style;
    delete el.dataset.wpscope;
    clear("--wallpaper", "--wp-size", "--wp-repeat", "--wp-pos");
  } else {
    el.dataset.style = st;
    el.dataset.wpscope = state.scope;
    if (st === "photo") {
      const d = state.dim;
      el.style.setProperty("--wallpaper", `linear-gradient(rgba(0,0,0,${d}),rgba(0,0,0,${d})),url("${readPhoto()}")`);
      el.style.setProperty("--wp-size", "cover");
      el.style.setProperty("--wp-repeat", "no-repeat");
      el.style.setProperty("--wp-pos", "center");
    } else {
      const k = ink();
      const tile = TILES[st](k);
      el.style.setProperty("--wallpaper", svgUri(tile.w, tile.h, tile.body, k));
      el.style.setProperty("--wp-size", `${Math.round(tile.w * state.scale)}px ${Math.round(tile.h * state.scale)}px`);
      el.style.setProperty("--wp-repeat", "repeat");
      el.style.setProperty("--wp-pos", "0 0");
    }
  }

  // украшения у логотипа
  if (state.deco && DECO[st]) {
    const dark = isDark();
    const k = { c: `hsl(${state.hue},${dark ? 80 : 65}%,${dark ? 82 : 48}%)`, a: "0.9" };
    const [a, b] = DECO[st](k);
    el.style.setProperty("--deco-a", svgUri(64, 24, a, k, 1.3));
    el.style.setProperty("--deco-b", svgUri(64, 24, b, k, 1.3));
    el.dataset.deco = "1";
  } else {
    delete el.dataset.deco;
    clear("--deco-a", "--deco-b");
  }
}

// Тема переключается отдельно (theme.js): перерисовываем узор под новую тему
new MutationObserver(applyArt).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

// ---------- применение настроек ----------
export function applyAppearance() {
  const el = document.documentElement;
  el.dataset.accent = "blue"; // прежний механизм акцентов отключён: цвет задаёт оттенок
  el.dataset.radius = state.radius;
  el.dataset.density = state.density;
  if (state.chatBg === "default") delete el.dataset.chatbg;
  else el.dataset.chatbg = state.chatBg;

  // цвет: при оттенке «Небо» ничего не переопределяем, сайт остаётся как был
  if (state.hue !== BASE_HUE) {
    el.dataset.hue = String(state.hue);
    if (state.tintApp) el.dataset.tint = "1";
    else delete el.dataset.tint;
    el.style.setProperty("--h", String(state.hue));
    // на бирюзовых оттенках тёмнее подписи и кнопки, чтобы белый текст читался
    el.style.setProperty("--dk", state.hue <= 205 ? `${Math.min(10, Math.round((205 - state.hue) * 0.5))}%` : "0%");
  } else {
    delete el.dataset.hue;
    delete el.dataset.tint;
    el.style.removeProperty("--h");
    el.style.removeProperty("--dk");
  }

  if (state.font === "system") delete el.dataset.font;
  else el.dataset.font = state.font;

  if (state.textSize !== 100) el.style.setProperty("--ts", String(state.textSize / 100));
  else el.style.removeProperty("--ts");
  if (state.msgSize !== 100) {
    el.dataset.msgsize = "1";
    el.style.setProperty("--ms", String(state.msgSize / 100));
  } else {
    delete el.dataset.msgsize;
    el.style.removeProperty("--ms");
  }

  if (state.bubble === "classic") delete el.dataset.bubble;
  else el.dataset.bubble = state.bubble;
  if (state.bubbleGradient) el.dataset.bubblegrad = "1";
  else delete el.dataset.bubblegrad;

  applyArt();
  listeners.forEach((fn) => fn());
}

export function setAppearance(patch) {
  state = sanitize({ ...state, ...patch });
  try {
    localStorage.setItem(KEY, JSON.stringify(state));
  } catch {}
  applyAppearance();
}

// ---------- своё фото ----------
function downscale(file, max = 1280) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      const k = Math.min(1, max / Math.max(img.width, img.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(img.width * k));
      canvas.height = Math.max(1, Math.round(img.height * k));
      canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL("image/jpeg", 0.82));
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Не получилось открыть картинку"));
    };
    img.src = url;
  });
}

export async function setPhoto(file) {
  if (!file || !file.type.startsWith("image/")) throw new Error("Выберите картинку");
  const data = await downscale(file);
  try {
    localStorage.setItem(PHOTO_KEY, data);
  } catch {
    throw new Error("В браузере не хватило места. Попробуйте картинку поменьше.");
  }
  photoCache = data;
  setAppearance({ style: "photo" });
}

export function removePhoto() {
  try {
    localStorage.removeItem(PHOTO_KEY);
  } catch {}
  photoCache = null;
  if (state.style === "photo") setAppearance({ style: "none" });
  else applyAppearance();
}

export function resetAppearance() {
  try {
    localStorage.removeItem(KEY);
    localStorage.removeItem(PHOTO_KEY);
  } catch {}
  photoCache = null;
  state = sanitize({});
  applyAppearance();
}

export function useAppearance() {
  const [, rerender] = useState(0);
  useEffect(() => {
    const fn = () => rerender((n) => n + 1);
    listeners.add(fn);
    return () => listeners.delete(fn);
  }, []);
  return { ...state, hasPhoto: !!readPhoto(), set: setAppearance, setPhoto, removePhoto, reset: resetAppearance };
}

applyAppearance(); // применяем сразу при импорте
'''

# ============================================================ AppearancePanel.jsx
PANEL_JSX = r'''
import { useRef } from "react";
import {
  BUBBLES, CHAT_BGS, DENSITIES, DIMS, FONTS, HUE_MAX, HUE_MIN, POWERS, RADII, SCALES, SCHEMES, SCOPES, STYLES,
  useAppearance,
} from "../appearance.js";
import { useToast } from "./Toast.jsx";

function Segmented({ options, value, onChange }) {
  return (
    <div className="segmented">
      {options.map((o) => (
        <button key={String(o.id)} type="button" className={o.id === value ? "active" : ""} onClick={() => onChange(o.id)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

function Row({ label, hint, children }) {
  return (
    <div className="choice-row ap-row">
      <span className="switch-label">
        {label}
        {hint && <span className="muted small ap-hint">{hint}</span>}
      </span>
      {children}
    </div>
  );
}

function Slider({ label, value, min, max, step = 5, onChange }) {
  return (
    <div className="choice-row ap-row">
      <span className="switch-label">{label}</span>
      <div className="ap-slider">
        <input className="ap-range" type="range" min={min} max={max} step={step} value={value}
          onChange={(e) => onChange(Number(e.target.value))} />
        <output>{value}%</output>
      </div>
    </div>
  );
}

function Group({ title, children }) {
  return (
    <>
      <h4 className="ap-group">{title}</h4>
      <div className="settings-rows">{children}</div>
    </>
  );
}

const YES_NO = (yes, no) => [
  { id: true, label: yes },
  { id: false, label: no },
];

export default function AppearancePanel() {
  const app = useAppearance();
  const toast = useToast();
  const fileRef = useRef(null);
  const pattern = app.style !== "none" && app.style !== "photo";

  async function onPhoto(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      await app.setPhoto(file);
      toast("Фон установлен");
    } catch (err) {
      toast(err.message);
    }
  }

  return (
    <div className="card settings-section">
      <h3>Оформление</h3>
      <p className="settings-hint muted">Применяется на этом устройстве мгновенно и запоминается.</p>

      <div className="ap-preview" aria-hidden="true">
        <div className="ap-bubble theirs">Привет! Как тебе новый вид?</div>
        <div className="ap-bubble mine">Очень нравится 🙂</div>
      </div>

      <Group title="Цвет приложения">
        <div className="choice-row ap-row">
          <span className="switch-label">Оттенок</span>
          <div className="ap-swatches">
            {SCHEMES.map((s) => (
              <button key={s.id} type="button" className={`ap-scheme ${app.hue === s.hue ? "active" : ""}`}
                onClick={() => app.set({ hue: s.hue })}>
                <i style={{ background: `hsl(${s.hue} 70% 58%)` }} />
                {s.label}
              </button>
            ))}
          </div>
        </div>
        <div className="choice-row ap-row">
          <span className="switch-label">Свой оттенок</span>
          <input className="ap-range ap-hue" type="range" min={HUE_MIN} max={HUE_MAX} value={app.hue}
            aria-label="Оттенок" onChange={(e) => app.set({ hue: Number(e.target.value) })} />
        </div>
        <Row label="Что красить" hint="Только синий и голубой">
          <Segmented options={YES_NO("Весь интерфейс", "Только акценты")} value={app.tintApp}
            onChange={(v) => app.set({ tintApp: v })} />
        </Row>
      </Group>

      <Group title="Стиль и фон">
        <div className="ap-styles">
          {STYLES.map((s) => (
            <button key={s.id} type="button" className={`ap-style ${app.style === s.id ? "active" : ""}`}
              onClick={() => (s.id === "photo" && !app.hasPhoto ? fileRef.current?.click() : app.set({ style: s.id }))}>
              <span className="glyph">{s.glyph}</span>
              {s.label}
            </button>
          ))}
        </div>
        <input ref={fileRef} type="file" accept="image/*" hidden onChange={onPhoto} />
        {app.style !== "none" && (
          <>
            <Row label="Где показывать">
              <Segmented options={SCOPES} value={app.scope} onChange={(v) => app.set({ scope: v })} />
            </Row>
            {pattern && (
              <>
                <Row label="Яркость рисунка">
                  <Segmented options={POWERS} value={app.power} onChange={(v) => app.set({ power: v })} />
                </Row>
                <Row label="Размер рисунка">
                  <Segmented options={SCALES} value={app.scale} onChange={(v) => app.set({ scale: v })} />
                </Row>
              </>
            )}
            {app.style === "photo" && (
              <>
                <Row label="Затемнение фото">
                  <Segmented options={DIMS} value={app.dim} onChange={(v) => app.set({ dim: v })} />
                </Row>
                <Row label="Своё фото" hint="Остаётся только на этом устройстве">
                  <div className="ap-buttons">
                    <button type="button" className="btn btn-soft btn-sm" onClick={() => fileRef.current?.click()}>
                      Выбрать другое
                    </button>
                    <button type="button" className="btn btn-soft btn-sm danger-text" onClick={() => app.removePhoto()}>
                      Убрать
                    </button>
                  </div>
                </Row>
              </>
            )}
            {app.style !== "photo" && (
              <Row label="Украшения у логотипа" hint="Неподвижные">
                <Segmented options={YES_NO("Да", "Нет")} value={app.deco} onChange={(v) => app.set({ deco: v })} />
              </Row>
            )}
          </>
        )}
        <Row label="Цвет фона чатов">
          <Segmented options={CHAT_BGS} value={app.chatBg} onChange={(v) => app.set({ chatBg: v })} />
        </Row>
      </Group>

      <Group title="Текст">
        <Row label="Шрифт" hint="Берётся из шрифтов вашего устройства">
          <Segmented options={FONTS} value={app.font} onChange={(v) => app.set({ font: v })} />
        </Row>
        <Slider label="Размер текста" value={app.textSize} min={85} max={130} onChange={(v) => app.set({ textSize: v })} />
        <Slider label="Текст в сообщениях" value={app.msgSize} min={85} max={140} onChange={(v) => app.set({ msgSize: v })} />
      </Group>

      <Group title="Сообщения и блоки">
        <Row label="Форма пузырей">
          <Segmented options={BUBBLES} value={app.bubble} onChange={(v) => app.set({ bubble: v })} />
        </Row>
        <Row label="Мои сообщения">
          <Segmented options={YES_NO("Градиент", "Однотонные")} value={app.bubbleGradient}
            onChange={(v) => app.set({ bubbleGradient: v })} />
        </Row>
        <Row label="Углы блоков">
          <Segmented options={RADII} value={app.radius} onChange={(v) => app.set({ radius: v })} />
        </Row>
        <Row label="Плотность">
          <Segmented options={DENSITIES} value={app.density} onChange={(v) => app.set({ density: v })} />
        </Row>
      </Group>

      <div className="ap-footer">
        <button type="button" className="btn btn-soft btn-sm" onClick={() => app.reset()}>
          Сбросить всё
        </button>
      </div>
    </div>
  );
}
'''

# ============================================================ стили
TINT_CSS = r'''/* светлая: акценты */
:root[data-hue]:not([data-theme="dark"]) {
  --primary: hsl(var(--h) 65% calc(57% - var(--dk)));
  --primary-strong: hsl(calc(var(--h) + 2) 57% calc(48% - var(--dk)));
  --primary-hover: hsl(calc(var(--h) + 2) 59% calc(43% - var(--dk)));
  --primary-soft: hsl(var(--h) 79% 92%);
  --primary-soft-hover: hsl(var(--h) 75% 89%);
  --primary-soft-text: hsl(calc(var(--h) + 2) 57% calc(48% - var(--dk)));
  --primary-softer: hsl(calc(var(--h) + 3) 89% 96%);
  --link: hsl(calc(var(--h) + 2) 57% calc(48% - var(--dk)));
  --bubble-mine: hsl(calc(var(--h) + 2) 57% calc(48% - var(--dk)));
  --accent-shadow: hsl(calc(var(--h) + 2) 57% 48% / 0.3);
  --logo-gradient: linear-gradient(135deg, hsl(calc(var(--h) - 1) 72% 70%), hsl(calc(var(--h) + 2) 57% calc(48% - var(--dk))));
}
/* тёмная: акценты */
:root[data-hue][data-theme="dark"] {
  --primary: hsl(calc(var(--h) - 1) 72% 70%);
  --primary-strong: hsl(calc(var(--h) + 1) 62% 54%);
  --primary-hover: hsl(calc(var(--h) + 1) 69% 59%);
  --primary-soft: hsl(calc(var(--h) + 3) 52% 21%);
  --primary-soft-hover: hsl(calc(var(--h) + 4) 51% 27%);
  --primary-soft-text: hsl(calc(var(--h) - 2) 79% 81%);
  --primary-softer: hsl(calc(var(--h) + 4) 52% 16%);
  --link: hsl(calc(var(--h) - 2) 80% 78%);
  --bubble-mine: hsl(calc(var(--h) + 2) 57% 48%);
  --logo-gradient: linear-gradient(135deg, hsl(calc(var(--h) - 2) 79% 81%), hsl(var(--h) 65% 57%));
}
/* светлая: фон и поверхности */
:root[data-tint]:not([data-theme="dark"]) {
  --bg: hsl(calc(var(--h) + 1) 57% 95%);
  --surface-soft: hsl(calc(var(--h) + 2) 85% 97%);
  --border: hsl(var(--h) 55% 90%);
  --border-strong: hsl(var(--h) 54% 82%);
  --text: hsl(calc(var(--h) + 1) 32% 17%);
  --text-muted: hsl(var(--h) 17% 50%);
  --toast-bg: hsl(calc(var(--h) + 1) 32% 17%);
  --auth-glow-1: hsl(var(--h) 83% 91%);
  --auth-glow-2: hsl(calc(var(--h) + 1) 71% 89%);
  --cover-gradient: linear-gradient(120deg, hsl(var(--h) 75% 89%) 0%, hsl(calc(var(--h) - 1) 74% 81%) 55%, hsl(calc(var(--h) - 1) 72% 70%) 100%);
  --shadow: 0 1px 2px hsl(calc(var(--h) + 2) 60% 29% / 0.05), 0 6px 20px hsl(calc(var(--h) + 2) 60% 29% / 0.06);
}
:root[data-tint]:not([data-theme="dark"]):not([data-chatbg]) { --chat-bg: hsl(calc(var(--h) - 1) 65% 93%); }
/* тёмная: фон и поверхности */
:root[data-tint][data-theme="dark"] {
  --bg: hsl(calc(var(--h) + 4) 52% 8%);
  --surface: hsl(calc(var(--h) + 5) 48% 13%);
  --surface-soft: hsl(calc(var(--h) + 4) 47% 16%);
  --border: hsl(calc(var(--h) + 3) 44% 21%);
  --border-strong: hsl(calc(var(--h) + 3) 42% 28%);
  --text: hsl(calc(var(--h) + 2) 56% 94%);
  --text-muted: hsl(calc(var(--h) + 2) 26% 65%);
  --toast-bg: hsl(calc(var(--h) + 2) 56% 94%);
  --toast-text: hsl(calc(var(--h) + 4) 52% 8%);
  --bubble-theirs: hsl(calc(var(--h) + 4) 47% 18%);
  --topbar-bg: hsl(calc(var(--h) + 4) 52% 8% / 0.82);
  --cover-gradient: linear-gradient(120deg, hsl(calc(var(--h) + 4) 51% 15%) 0%, hsl(calc(var(--h) + 4) 51% 25%) 55%, hsl(calc(var(--h) + 1) 50% 42%) 100%);
  --auth-glow-1: hsl(var(--h) 65% 57% / 0.2);
  --auth-glow-2: hsl(calc(var(--h) + 4) 51% 25% / 0.55);
}
:root[data-tint][data-theme="dark"]:not([data-chatbg]) { --chat-bg: hsl(calc(var(--h) + 4) 52% 10%); }'''

STYLE_CSS = r'''
/* ========== Оформление (часть 6): frontend/src/appearance.js ========== */

/* ---- цвет всего приложения: один оттенок --h (180..245), только синий и голубой ---- */
@@TINT@@

/* ---- шрифты (из шрифтов устройства) ---- */
:root[data-font="soft"]    { --font: "Trebuchet MS", "Candara", "Avenir Next", Avenir, Ubuntu, "Noto Sans", sans-serif; }
:root[data-font="rounded"] { --font: ui-rounded, "SF Pro Rounded", "Varela Round", Nunito, "Century Gothic", "Trebuchet MS", sans-serif; }
:root[data-font="serif"]   { --font: Georgia, "Iowan Old Style", "Palatino Linotype", "Noto Serif", serif; }
:root[data-font="reading"] { --font: Verdana, "Atkinson Hyperlegible", "DejaVu Sans", Tahoma, sans-serif; }
:root[data-font="mono"]    { --font: "Cascadia Mono", "SF Mono", Consolas, "DejaVu Sans Mono", monospace; }
:root[data-font] button,
:root[data-font] input,
:root[data-font] textarea,
:root[data-font] select { font-family: inherit; }

/* ---- размер текста сообщений ---- */
:root[data-msgsize] .bubble { font-size: calc(15px * var(--ts, 1) * var(--ms, 1)); }

/* ---- пузыри ---- */
:root[data-bubble="round"] .bubble { border-radius: 22px; }
:root[data-bubble="sharp"] .bubble { border-radius: 6px; }
:root[data-bubblegrad] .msg.mine .bubble {
  background: linear-gradient(135deg, color-mix(in srgb, var(--bubble-mine) 74%, white), var(--bubble-mine));
}

/* ---- плотность ("Просторно"; "Компактно" это прежний вид) ---- */
@media (min-width: 721px) {
  :root[data-density="cozy"] .card-pad { padding: 20px 22px; }
}
@media (max-width: 720px) {
  :root[data-density="cozy"] .card-pad { padding: 18px; }
}
:root[data-density="cozy"] .content { gap: 18px; }
:root[data-density="cozy"] .page { gap: 24px; }
:root[data-density="cozy"] .member { padding-top: 11px; padding-bottom: 11px; }
:root[data-density="cozy"] .chat-scroll { gap: 9px; padding: 14px 18px; }
:root[data-density="cozy"] .bubble { padding: 9px 13px 8px; }

/* ---- фон: узор или фото ---- */
:root[data-style] .chat-pane {
  background-image: var(--wallpaper);
  background-size: var(--wp-size, auto);
  background-repeat: var(--wp-repeat, repeat);
  background-position: var(--wp-pos, 0 0);
}
:root[data-style][data-wpscope="app"] body {
  background-image: var(--wallpaper);
  background-size: var(--wp-size, auto);
  background-repeat: var(--wp-repeat, repeat);
  background-position: var(--wp-pos, 0 0);
  background-attachment: fixed;
}

/* ---- украшения у логотипа (неподвижные) ---- */
:root[data-deco] .logo { position: relative; }
:root[data-deco] .logo::before,
:root[data-deco] .logo::after {
  content: "";
  position: absolute;
  width: 64px;
  height: 24px;
  background-repeat: no-repeat;
  background-size: 100% 100%;
  pointer-events: none;
}
:root[data-deco] .logo::before { left: -10px; top: -10px; background-image: var(--deco-a); }
:root[data-deco] .logo::after { right: -14px; bottom: -10px; background-image: var(--deco-b); }

/* ---- панель настроек оформления ---- */
.ap-group { margin: 22px 0 0; font-size: 13px; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-muted); }
.ap-hint { display: block; font-weight: 400; }
.ap-row .segmented { max-width: 100%; }
.ap-buttons { display: flex; flex-wrap: wrap; gap: 8px; }
.ap-footer { margin-top: 20px; display: flex; justify-content: flex-end; }
.ap-swatches { display: flex; flex-wrap: wrap; gap: 10px; }
.ap-scheme {
  display: flex; flex-direction: column; align-items: center; gap: 4px;
  padding: 0; border: 0; background: none; cursor: pointer;
  color: var(--text-muted); font: inherit; font-size: 12px;
}
.ap-scheme i { width: 34px; height: 34px; border-radius: 50%; border: 2px solid transparent; box-shadow: inset 0 0 0 2px var(--surface); }
.ap-scheme.active { color: var(--text); }
.ap-scheme.active i { border-color: var(--text); }
.ap-slider { display: flex; align-items: center; gap: 12px; width: min(100%, 300px); }
.ap-slider output { min-width: 46px; text-align: right; color: var(--text-muted); }
.ap-range { width: 100%; max-width: 300px; accent-color: var(--primary-strong); }
.ap-hue {
  height: 8px; border-radius: 999px; appearance: none; -webkit-appearance: none;
  background: linear-gradient(90deg, hsl(180 70% 55%), hsl(211 70% 58%), hsl(245 70% 62%));
}
.ap-hue::-webkit-slider-thumb {
  -webkit-appearance: none; appearance: none; width: 22px; height: 22px; border-radius: 50%;
  background: #fff; border: 3px solid var(--text); cursor: pointer;
}
.ap-hue::-moz-range-thumb { width: 18px; height: 18px; border-radius: 50%; background: #fff; border: 3px solid var(--text); cursor: pointer; }
.ap-styles { display: grid; grid-template-columns: repeat(auto-fill, minmax(96px, 1fr)); gap: 8px; padding: 12px 0; }
.ap-style {
  display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 10px 6px;
  border-radius: var(--radius-sm); border: 1px solid var(--border); background: var(--surface-soft);
  color: var(--text); cursor: pointer; font: inherit; font-size: 13px;
}
.ap-style .glyph { font-size: 22px; line-height: 1; color: var(--primary); }
.ap-style.active { border-color: var(--primary); background: var(--primary-soft); }

.ap-preview {
  display: flex; flex-direction: column; justify-content: flex-end; gap: 6px;
  min-height: 150px; margin: 12px 0 0; padding: 12px; overflow: hidden;
  border-radius: var(--radius-sm); border: 1px solid var(--border);
  background-color: var(--chat-bg);
  background-image: var(--wallpaper, none);
  background-size: var(--wp-size, auto);
  background-repeat: var(--wp-repeat, repeat);
  background-position: var(--wp-pos, 0 0);
}
.ap-bubble {
  max-width: 78%; padding: 7px 11px; border-radius: 16px;
  font-size: calc(15px * var(--ts, 1) * var(--ms, 1));
  box-shadow: 0 1px 1px rgba(20, 50, 90, 0.08);
}
.ap-bubble.theirs { align-self: flex-start; background: var(--bubble-theirs); color: var(--text); }
.ap-bubble.mine { align-self: flex-end; background: var(--bubble-mine); color: var(--bubble-mine-text); }
:root[data-bubble="round"] .ap-bubble { border-radius: 22px; }
:root[data-bubble="sharp"] .ap-bubble { border-radius: 6px; }
:root[data-bubble] .ap-bubble.theirs { border-bottom-left-radius: 4px; }
:root[data-bubble] .ap-bubble.mine { border-bottom-right-radius: 4px; }
:root[data-bubblegrad] .ap-bubble.mine {
  background: linear-gradient(135deg, color-mix(in srgb, var(--bubble-mine) 74%, white), var(--bubble-mine));
}
'''
STYLE_CSS = STYLE_CSS.replace("@@TINT@@", TINT_CSS.strip())

# ============================================================ подготовка styles.css
css_raw = CSS.read_bytes() if CSS.exists() else b""
css_text = css_raw.decode("utf-8-sig").replace("\r\n", "\n") if css_raw else ""
css_crlf = b"\r\n" in css_raw
css_new = css_text
if css_text:
    if "var(--ts, 1)" in css_text:
        report.append("уже есть:  styles.css  (масштабируемые размеры шрифтов)")
    else:
        css_new, n = re.subn(
            r"font-size:\s*(\d+(?:\.\d+)?)px",
            lambda m: f"font-size: calc({m.group(1)}px * var(--ts, 1))",
            css_new,
        )
        report.append(f"изменён:   styles.css  (размеров шрифтов сделано масштабируемыми: {n})")
    if "Оформление (часть 6)" in css_new:
        report.append("уже есть:  styles.css  (правила оформления)")
    else:
        css_new = css_new.rstrip("\n") + "\n" + STYLE_CSS
        report.append("изменён:   styles.css  (добавлены правила оформления)")

# ============================================================ запись
if errors:
    print("\nНИЧЕГО НЕ ИЗМЕНЕНО. Нашлись проблемы:\n")
    for e in errors:
        print("  -", e)
    print("\nПришлите этот текст целиком, я подскажу, что поправить.")
    sys.exit(1)

APPEARANCE.write_bytes(APPEARANCE_JS.lstrip("\n").encode("utf-8"))
report.append("обновлён:  frontend/src/appearance.js")
PANEL.write_bytes(PANEL_JSX.lstrip("\n").encode("utf-8"))
report.append("обновлён:  frontend/src/components/AppearancePanel.jsx")
if css_new != css_text:
    backup = CSS.with_name("styles.css.bak-appearance")
    if not backup.exists():
        backup.write_bytes(css_raw)
        report.append("копия:     frontend/src/styles.css.bak-appearance (на случай, если захотите откатить)")
    out = css_new.replace("\n", "\r\n") if css_crlf else css_new
    CSS.write_bytes(out.encode("utf-8"))

print("\nГотово. Что сделано:\n")
for line in report:
    print(" ", line)
print("\nДальше: закройте оба окна, запустите start.bat и обновите страницу (Ctrl+F5). Настройки: Настройки → Оформление.")