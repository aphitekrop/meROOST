import {getTestSession} from "./testMode.js";
// Постоянное соединение с сервером (WebSocket) для событий в реальном времени:
// новые сообщения, «печатает…», «прочитано», «в сети».
//
// Компоненты подписываются на события через useRealtimeEvent("message", handler).
// При обрыве связи клиент переподключается сам: через 1, 2, 4, 8… (до 30) секунд.
// После переподключения приходит событие "connected" — по нему экраны
// догружают то, что могли пропустить, пока связи не было.
import { isAndroidApp } from "./native.js";
import { API_URL } from "./config.js";

const PING_INTERVAL_MS = 25_000;
const MAX_RETRY_DELAY_MS = 30_000;

const listeners = new Map(); // тип события → набор обработчиков
let socket = null;
let token = null;
let stopped = true;
let retry = 0;
let pingTimer = null;
let reconnectTimer = null;

function wsUrl() {
  const url = new URL(API_URL + "/ws", window.location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:"; // http → ws, https → wss
  return url.toString();
}

function emit(type, data) {
  listeners.get(type)?.forEach((fn) => {
    try {
      fn(data);
    } catch (e) {
      console.error(e);
    }
  });
}

function open() {
  if (stopped || !token) return;
  const ws = new WebSocket(wsUrl());
  socket = ws;

  // Токен отправляем первым сообщением, а не в адресе: адреса попадают в логи
  ws.onopen = () => ws.send(JSON.stringify({ type: "auth", token, client: isAndroidApp() ? "android" : "web" }));

  ws.onmessage = (event) => {
    let data;
    try {
      data = JSON.parse(event.data);
    } catch {
      return;
    }
    if (data.type === "ready") {
      retry = 0;
      clearInterval(pingTimer);
      pingTimer = setInterval(() => send({ type: "ping" }), PING_INTERVAL_MS);
      emit("connected", data);
      return;
    }
    emit(data.type, data);
  };

  ws.onclose = () => {
    clearInterval(pingTimer);
    if (socket === ws) socket = null;
    emit("disconnected", {});
    if (!stopped) {
      const delay = Math.min(MAX_RETRY_DELAY_MS, 1000 * 2 ** retry);
      retry += 1;
      reconnectTimer = setTimeout(open, delay);
    }
  };
}

export function startRealtime(authToken) {
  if(getTestSession()){stopRealtime();return;}
  if (!stopped && token === authToken) return;
  stopRealtime();
  token = authToken;
  stopped = false;
  retry = 0;
  open();
}

export function stopRealtime() {
  stopped = true;
  clearTimeout(reconnectTimer);
  clearInterval(pingTimer);
  if (socket) {
    socket.onclose = null;
    socket.close();
    socket = null;
  }
}

export function send(event) {
  if (socket?.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify(event));
    return true;
  }
  return false;
}

export function subscribe(type, fn) {
  if (!listeners.has(type)) listeners.set(type, new Set());
  listeners.get(type).add(fn);
  return () => listeners.get(type)?.delete(fn);
}
