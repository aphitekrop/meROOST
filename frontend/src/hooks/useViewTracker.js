// Учёт просмотров постов — сигнал для рекомендаций.
// Пост считается увиденным, если не меньше половины карточки побыло
// на экране хотя бы секунду. Отправляем пачками раз в несколько секунд.
import { useCallback, useEffect, useRef } from "react";
import { api } from "../api.js";

const VISIBLE_MS = 1000;
const FLUSH_MS = 4000;

export function useViewTracker(source) {
  const sent = useRef(new Set()); // уже отправленные в этой вкладке
  const pending = useRef(new Set());
  const timers = useRef(new Map()); // id → таймер «секунда на экране»
  const observer = useRef(null);

  const flush = useCallback(() => {
    if (!pending.current.size) return;
    const ids = [...pending.current];
    pending.current.clear();
    ids.forEach((id) => sent.current.add(id));
    api.recordViews(ids, source).catch(() => {});
  }, [source]);

  useEffect(() => {
    observer.current = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          const id = Number(entry.target.dataset.postId);
          if (!id || sent.current.has(id)) continue;
          if (entry.isIntersecting) {
            if (!timers.current.has(id)) {
              timers.current.set(
                id,
                setTimeout(() => {
                  timers.current.delete(id);
                  pending.current.add(id);
                }, VISIBLE_MS)
              );
            }
          } else {
            clearTimeout(timers.current.get(id));
            timers.current.delete(id);
          }
        }
      },
      { threshold: 0.5 }
    );
    const interval = setInterval(flush, FLUSH_MS);
    const allTimers = timers.current;
    return () => {
      observer.current.disconnect();
      clearInterval(interval);
      allTimers.forEach(clearTimeout);
      allTimers.clear();
      flush();
    };
  }, [flush]);

  // ref-функция для элемента с data-post-id
  return useCallback((el) => {
    if (el && observer.current) observer.current.observe(el);
  }, []);
}
