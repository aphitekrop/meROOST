// Загрузка одного видео до минуты: файл уходит на сервер, сервер пережимает его
// в фоне (обычно несколько секунд), а мы ждём события «media» по WebSocket.
// Если связи нет — раз в 3 секунды спрашиваем сами.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { subscribe } from "../realtime.js";

export const MAX_VIDEO_MB = 100;
export const MAX_VIDEO_SECONDS = 60;
const POLL_MS = 3000;

// Длительность — ещё до загрузки, чтобы не гонять по сети слишком длинное видео
function readDuration(file) {
  return new Promise((resolve) => {
    const el = document.createElement("video");
    const url = URL.createObjectURL(file);
    let settled = false;
    const done = (value) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      el.onloadedmetadata = el.onerror = null;
      el.removeAttribute("src");
      el.load();
      URL.revokeObjectURL(url);
      resolve(value);
    };
    // Some Android formats never emit loadedmetadata; the server can probe them.
    const timer = setTimeout(() => done(null), 15000);
    el.preload = "metadata";
    el.onloadedmetadata = () => done(el.duration);
    el.onerror = () => done(null); // браузер не умеет этот формат — пусть решит сервер
    el.src = url;
  });
}

export function useVideoUpload() {
  // {preview, status: uploading|processing|done|error, media, progress}
  const [video, setVideo] = useState(null);
  const [error, setError] = useState(null);
  const current = useRef(null);
  const generation = useRef(0);
  current.current = video;

  useEffect(() => () => {
    generation.current += 1;
    if (current.current) URL.revokeObjectURL(current.current.preview);
  }, []);

  const finish = useCallback((media) => {
    setVideo((v) => {
      if (!v || v.media?.id !== media.id) return v;
      if (media.status === "failed") {
        setError("Не получилось обработать видео. Попробуйте другой файл");
        return { ...v, status: "error", media };
      }
      return media.status === "ready" ? { ...v, status: "done", media } : v;
    });
  }, []);

  // Ждём готовности
  const waitingId = video?.status === "processing" ? video.media.id : null;
  useEffect(() => {
    if (!waitingId) return;
    const off = subscribe("media", (e) => e.media?.id === waitingId && finish(e.media));
    const timer = setInterval(() => {
      api.getMedia(waitingId).then(finish).catch(() => {});
    }, POLL_MS);
    return () => {
      off();
      clearInterval(timer);
    };
  }, [waitingId, finish]);

  const add = useCallback(async (file) => {
    setError(null);
    if (!file) return;
    if (!file.type.startsWith("video/")) return setError("Это не видео");
    if (file.size > MAX_VIDEO_MB * 1024 * 1024) return setError(`Видео больше ${MAX_VIDEO_MB} МБ`);
    const key = ++generation.current;
    if (current.current) URL.revokeObjectURL(current.current.preview);
    const item = { key, preview: URL.createObjectURL(file), status: "uploading" };
    current.current = item;
    setVideo(item);
    const duration = await readDuration(file);
    if (key !== generation.current) return;
    if (Number.isFinite(duration) && duration > MAX_VIDEO_SECONDS + 0.5) {
      setVideo((v) => v?.key === key ? { ...v, status: "error" } : v);
      setError(`Видео длиннее минуты (${Math.round(duration)} с). Обрежьте его до ${MAX_VIDEO_SECONDS} секунд`);
      return;
    }
    try {
      const media = await api.uploadVideo(file);
      if (key !== generation.current) return;
      if (media.status === "failed") setError("Не получилось обработать видео. Попробуйте другой файл");
      setVideo((v) => (v?.key === item.key ? { ...v, status: media.status === "ready" ? "done" : media.status === "failed" ? "error" : "processing", media } : v));
    } catch (e) {
      if (key !== generation.current) return;
      setVideo((v) => (v?.key === item.key ? { ...v, status: "error" } : v));
      setError(e.message);
    }
  }, []);

  const clear = useCallback(() => {
    generation.current += 1;
    if (current.current) URL.revokeObjectURL(current.current.preview);
    current.current = null;
    setVideo(null);
    setError(null);
  }, []);

  return {
    video,
    add,
    clear,
    error,
    busy: video?.status === "uploading" || video?.status === "processing",
    mediaId: video?.status === "done" ? video.media.id : null,
  };
}

// Дождаться, пока сервер обработает видео (для «кружочков»): событие media или опрос.
export function waitUntilReady(media, timeoutMs = 5 * 60 * 1000) {
  if (media.status !== "processing") {
    return media.status === "ready" ? Promise.resolve(media) : Promise.reject(new Error("Не получилось обработать видео"));
  }
  return new Promise((resolve, reject) => {
    let done = false;
    const finish = (m) => {
      if (done || m.id !== media.id || m.status === "processing") return;
      done = true;
      off();
      clearInterval(timer);
      clearTimeout(limit);
      if (m.status === "ready") resolve(m);
      else reject(new Error("Не получилось обработать видео"));
    };
    const off = subscribe("media", (e) => e.media && finish(e.media));
    const timer = setInterval(() => api.getMedia(media.id).then(finish).catch(() => {}), POLL_MS);
    const limit = setTimeout(() => {
      done = true;
      off();
      clearInterval(timer);
      reject(new Error("Видео обрабатывается слишком долго"));
    }, timeoutMs);
  });
}
