// Светлая / тёмная тема.
// Выбор хранится в аккаунте (синхронизируется между устройствами) и дублируется
// в localStorage — чтобы тема применялась мгновенно, ещё до входа и загрузки React
// (см. скрипт в index.html: так страница не «мигает» белым при открытии).
// Пока выбрано «как в системе», тема меняется вместе с настройкой системы.
import { useEffect, useState } from "react";

const KEY = "socnet_theme";
const systemDark = window.matchMedia("(prefers-color-scheme: dark)");

// Цвет панели браузера на телефонах — в тон верхней панели сайта
const THEME_COLORS = { light: "#ffffff", dark: "#152031" };

function readPref() {
  try {
    const value = localStorage.getItem(KEY);
    return value === "light" || value === "dark" ? value : "system";
  } catch {
    return "system";
  }
}

let pref = readPref(); // system | light | dark
const listeners = new Set();

function resolve(p = pref) {
  if (p === "system") return systemDark.matches ? "dark" : "light";
  return p;
}

export function applyStatusBar(theme = resolve()) {
  const root = document.documentElement;
  const enabled = root.dataset.statusTint !== "0";
  const surface = getComputedStyle(root).getPropertyValue("--surface").trim();
  const color = enabled ? surface || THEME_COLORS[theme] : THEME_COLORS.light;
  root.style.setProperty("--status-bar-bg", color);
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", color);
}

function apply() {
  const theme = resolve();
  document.documentElement.dataset.theme = theme;
  applyStatusBar(theme);
  listeners.forEach((fn) => fn());
}

// Установить выбор: "system" | "light" | "dark"
export function setThemePref(next) {
  pref = next === "light" || next === "dark" ? next : "system";
  try {
    if (pref === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, pref);
  } catch {
    /* приватный режим — просто не запоминаем в браузере */
  }
  apply();
}

systemDark.addEventListener("change", () => pref === "system" && apply());

export function useTheme() {
  const [, rerender] = useState(0);
  useEffect(() => {
    const fn = () => rerender((n) => n + 1);
    listeners.add(fn);
    return () => listeners.delete(fn);
  }, []);
  return { theme: resolve(), pref, setPref: setThemePref };
}
