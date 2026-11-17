import { useEffect, useRef } from "react";
import { subscribe } from "../realtime.js";

// Подписка компонента на событие реального времени.
// useRealtimeEvent("message", (event) => { ... })
// Обработчик всегда видит свежие props/state, переподписки не происходит.
export function useRealtimeEvent(type, handler) {
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => subscribe(type, (data) => ref.current(data)), [type]);
}
