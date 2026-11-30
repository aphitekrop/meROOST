import {getTestSession} from "./testMode.js";
import { EXTRA_PALETTES } from "./cosmeticCatalog.js";
// Кастомизация внешнего вида: цвет приложения, стиль-оформление, шрифт, размер текста,
// пузыри сообщений, углы, плотность, фон чатов.
// Хранится в localStorage устройства и применяется мгновенно (как тема).
import { useEffect, useState } from "react";
import { api, tokenStore } from "./api.js";
import { applyStatusBar } from "./theme.js";
import "./chatViewport.js"; // чат на весь экран: высота под клавиатуру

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
  { id: "space", label: "Космос", glyph: "☾" },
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
  tintStatus: true,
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
  s.hue = Math.round(Number(s.hue)) || BASE_HUE;
  if (!(s.hue >= HUE_MIN && s.hue <= HUE_MAX) && !EXTRA_PALETTES.some(p=>p.hue === s.hue)) s.hue = BASE_HUE;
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
  s.tintStatus = s.tintStatus !== false;
  s.bubbleGradient = !!s.bubbleGradient;
  s.deco = s.deco !== false;
  delete s.accent; // прежние настройки акцента заменены оттенком
  return Object.fromEntries(Object.keys(DEFAULT).map((key) => [key, s[key]]));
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
  space: (k) => ({
    w: 360, h: 300,
    body: STAR_DOTS.map(([x, y, r]) => dot(x, y, r, k)).join("") +
      sparkle(300, 100, 11, k) + sparkle(62, 190, 9, k) +
      ring(115, 72, 22) + '<ellipse cx="115" cy="72" rx="38" ry="9" transform="rotate(-25 115 72)"/>' +
      '<path d="M268 210a22 22 0 1 0 22 29 29 29 0 0 1-22-29ZM40 42l39 13m-28-2 19 7"/>',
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
  space: (k) => [ring(16, 13, 6) + sparkle(39, 10, 4, k), icon("moon", 20, 4, -15, 0.7) + dot(51, 13, 2, k)],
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
  // Earned palettes are complete themes; explicit photo/wallpaper choices stay intact.
  const palette=EXTRA_PALETTES.find(p=>p.hue===state.hue);
  if(palette){
    el.dataset.palette=palette.id;
    el.style.setProperty("--palette-pattern",`url("/cosmetics/palette-${palette.motif}.svg")`);
    el.style.setProperty("--palette-corner",`url("/cosmetics/palette-${palette.motif}-corner.svg")`);
    el.style.setProperty("--palette-emblem",`url("/cosmetics/palette-${palette.motif}-emblem.svg")`);
    if(state.deco){
      const motif={hearts:"heart",stars:"star",clouds:"cloud",sun:"star",waves:"drop",leaves:"leaf",paint:"drop"}[palette.motif];
      const k={c:`hsl(${palette.hue} 75% ${isDark()?80:45}%)`,a:"0.9"};
      el.dataset.deco="1";
      el.style.setProperty("--deco-a",svgUri(64,24,icon(motif,2,2,-12,.65)+icon(motif,34,8,15,.4),k,1.4));
      el.style.setProperty("--deco-b",svgUri(64,24,icon(motif,17,4,12,.55),k,1.4));
    }
  }else{
    delete el.dataset.palette;clear("--palette-pattern","--palette-emblem","--palette-corner");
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

  el.dataset.statusTint = state.tintStatus ? "1" : "0";
  applyStatusBar();
  applyArt();
  listeners.forEach((fn) => fn());
}

const OWNER_KEY = "socnet_appearance_owner";
let account = null;
let pending = null;
let inFlight = false;
let timer;

function queueSync() {
  if(getTestSession())return;
  if (!account || !tokenStore.get()) return;
  pending = { account, token: tokenStore.get(), appearance: { options: state, photo: readPhoto() } };
  clearTimeout(timer);
  timer = setTimeout(flush, 180);
}

async function flush() {
  if (inFlight || !pending) return;
  const job = pending;
  pending = null;
  if (job.account !== account || job.token !== tokenStore.get()) return;
  inFlight = true;
  try {
    await api.updateSettings({ appearance: job.appearance });
  } catch (e) {
    if (job.account === account && !pending) {
      window.dispatchEvent(new CustomEvent("roost:appearance-error", { detail: e.message }));
    }
  } finally {
    inFlight = false;
    if (pending) flush();
  }
}

function applyAccountAppearance(value) {
  state = sanitize(value?.options);
  photoCache = typeof value?.photo === "string" && /^data:image\/jpeg;base64,[A-Za-z0-9+/]+=*$/.test(value.photo)
    ? value.photo : null;
  try {
    localStorage.setItem(KEY, JSON.stringify(state));
    if (photoCache) localStorage.setItem(PHOTO_KEY, photoCache);
    else localStorage.removeItem(PHOTO_KEY);
  } catch {}
  applyAppearance();
}

export function startAppearanceSync(userId, value) {
  account = userId;
  let previous = null;
  try {
    previous = localStorage.getItem(OWNER_KEY);
    localStorage.setItem(OWNER_KEY, String(userId));
  } catch {}
  if (value) applyAccountAppearance(value);
  else if (previous && previous !== String(userId)) applyAccountAppearance(null);
  else queueSync();
}

export function stopAppearanceSync() {
  clearTimeout(timer);
  pending = null;
  account = null;
}

export function receiveAppearance(value) {
  if (account && value && !pending && !inFlight) applyAccountAppearance(value);
}

export function setAppearance(patch) {
  state = sanitize({ ...state, ...patch });
  try {
    localStorage.setItem(KEY, JSON.stringify(state));
  } catch {}
  applyAppearance();
  queueSync();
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
      const data = canvas.toDataURL("image/jpeg", 0.82);
      resolve(data.length <= 1_500_000 ? data : canvas.toDataURL("image/jpeg", 0.65));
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
  setAppearance(state.style === "photo" ? { style: "none" } : {});
}

export function resetAppearance() {
  try {
    localStorage.removeItem(KEY);
    localStorage.removeItem(PHOTO_KEY);
  } catch {}
  photoCache = null;
  state = sanitize({});
  applyAppearance();
  queueSync();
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
