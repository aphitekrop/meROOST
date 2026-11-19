// Список постов с подгрузкой страниц (курсор start_from → next_from).
// loader(startFrom) должен вернуть {items, next_from}.
import { useCallback, useEffect, useRef, useState } from "react";

export function usePostList(loader, deps) {
  const [items, setItems] = useState([]);
  const [nextFrom, setNextFrom] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loaderRef = useRef(loader);
  loaderRef.current = loader;
  // Номер последнего запроса: ответы на устаревшие запросы игнорируем
  // (например, если пользователь быстро перешёл в другой профиль).
  const requestId = useRef(0);

  const load = useCallback(async (startFrom) => {
    const id = ++requestId.current;
    setLoading(true);
    setError(null);
    try {
      const page = await loaderRef.current(startFrom);
      if (id !== requestId.current) return;
      setItems((prev) => {
        if (startFrom == null) return page.items;
        const seen = new Set(prev.map((p) => p.id));
        return [...prev, ...page.items.filter((p) => !seen.has(p.id))];
      });
      setNextFrom(page.next_from);
    } catch (e) {
      if (id === requestId.current) setError(e.message);
    } finally {
      if (id === requestId.current) setLoading(false);
    }
  }, []);

  const reload = useCallback(() => load(undefined), [load]);

  const loadMore = useCallback(() => {
    if (!loading && nextFrom != null) load(nextFrom);
  }, [load, loading, nextFrom]);

  useEffect(() => {
    setItems([]);
    setNextFrom(null);
    reload();
    return () => { requestId.current++; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { items, setItems, loading, error, hasMore: nextFrom != null, loadMore, reload };
}
