// Видео в чате через 24 часа уходит в архив. По нажатию его можно достать
// обратно ещё на 24 часа — посмотреть и скачать.
import { useCallback, useState } from "react";
import { api } from "../../api.js";

export function useRestorable(initial) {
  const [media, setMedia] = useState(initial);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  // Сообщение пришло заново (например, после переподключения) — берём свежие данные
  const [last, setLast] = useState(initial);
  if (initial !== last) {
    setLast(initial);
    setMedia(initial);
  }

  const restore = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const fresh = await api.restoreMedia(media.id);
      setMedia(fresh);
      return fresh;
    } catch (e) {
      setError(e.message);
      return null;
    } finally {
      setLoading(false);
    }
  }, [media.id]);

  const checkPlayback = useCallback(async () => {
    try {
      const fresh = await api.getMedia(media.id);
      if (fresh.archived) {
        setError(null);
        setMedia(fresh);
      } else {
        setError("Видео пока не удалось воспроизвести. Можно скачать файл или повторить.");
      }
    } catch (e) { setError(e.message); }
  }, [media.id]);

  function retryPlayback() {
    setError(null);
    setMedia((current) => {
      const url = current.url.split("?")[0];
      return { ...current, url: `${url}?playback=${Date.now()}` };
    });
  }

  return { media, restore, loading, error, checkPlayback, retryPlayback };
}

export function formatDuration(sec) {
  const s = Math.max(0, Math.round(sec || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

// Играет только что-то одно: голосовое или кружочек
let current = null;
export function claimPlayback(el) {
  if (current && current !== el && !current.paused) current.pause();
  current = el;
}
