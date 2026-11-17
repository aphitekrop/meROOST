// Запись голосовых и «кружочков» прямо в браузере (MediaRecorder).
// Нужен HTTPS (на сайте он есть) и разрешение на микрофон/камеру.
import { useCallback, useEffect, useRef, useState } from "react";

export const MAX_SECONDS = { voice: 10 * 60, circle: 60 };

const TYPES = {
  voice: ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus", "audio/webm"],
  circle: ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/mp4", "video/webm"],
};

export function recordingSupported() {
  return typeof window !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined";
}

// onDone(blob, kind, seconds) вызывается, когда запись остановлена с «отправить»
export function useRecorder(onDone) {
  const [state, setState] = useState("idle"); // idle | starting | recording
  const [kind, setKind] = useState(null);
  const [seconds, setSeconds] = useState(0);
  const [stream, setStream] = useState(null);
  const [error, setError] = useState(null);
  const rec = useRef(null); // {recorder, chunks, startedAt, stream, intent}
  const onDoneRef = useRef(onDone);
  onDoneRef.current = onDone;

  const cleanup = useCallback(() => {
    const r = rec.current;
    r?.stream?.getTracks().forEach((t) => t.stop());
    clearInterval(r?.timer);
    rec.current = null;
    setStream(null);
    setState("idle");
    setKind(null);
    setSeconds(0);
  }, []);

  useEffect(() => () => {
    const r = rec.current;
    rec.current = null;
    clearInterval(r?.timer);
    if (r?.recorder?.state === "recording") {
      r.recorder.onstop = null;
      r.recorder.stop();
    }
    r?.stream?.getTracks().forEach((track) => track.stop());
  }, []);

  const stop = useCallback((send) => {
    const r = rec.current;
    if (!r) return;
    r.intent = send ? "send" : "cancel";
    // Если ещё ждём разрешения браузера — решение применится, когда запись начнётся
    if (r.recorder?.state === "recording") r.recorder.stop();
  }, []);

  const start = useCallback(async (what) => {
    if (rec.current) return false;
    setError(null);
    if (!recordingSupported()) {
      setError(window.isSecureContext
        ? "Этот браузер не поддерживает запись. Откройте Roost в актуальном Chrome, Edge или Safari."
        : "Для записи откройте Roost по HTTPS и разрешите доступ к микрофону и камере.");
      return false;
    }
    const r = { chunks: [], intent: null };
    rec.current = r;
    setKind(what);
    setState("starting");
    let media;
    try {
      media = await navigator.mediaDevices.getUserMedia(
        what === "circle"
          ? { audio: { echoCancellation: true, noiseSuppression: true }, video: { facingMode: "user", width: { ideal: 480 }, height: { ideal: 480 } } }
          : { audio: { echoCancellation: true, noiseSuppression: true } }
      );
    } catch (e) {
      if (rec.current !== r) return false;
      rec.current = null;
      setState("idle");
      setKind(null);
      setError(
        e?.name === "NotAllowedError"
          ? `Нет доступа к ${what === "circle" ? "камере" : "микрофону"}. Разрешите его в настройках браузера`
          : e?.name === "NotFoundError"
            ? "Браузер не нашёл нужный микрофон или камеру."
            : e?.name === "NotReadableError"
              ? "Не удалось открыть микрофон или камеру. Закройте приложения, которые их используют, и попробуйте снова."
              : `Не удалось включить ${what === "circle" ? "камеру" : "микрофон"}`
      );
      return false;
    }
    if (rec.current !== r || r.intent === "cancel") {
      media.getTracks().forEach((t) => t.stop());
      if (rec.current === r) cleanup();
      return false;
    }
    r.stream = media;
    const supported = TYPES[what].filter((type) => MediaRecorder.isTypeSupported?.(type));
    for (const type of [...supported, ""]) {
      try {
        const recorder = new MediaRecorder(media, type ? { mimeType: type } : undefined);
        recorder.ondataavailable = (e) => e.data.size && r.chunks.push(e.data);
        recorder.onstop = () => {
          if (rec.current !== r) return;
          const secs = (Date.now() - r.startedAt) / 1000;
          const blob = new Blob(r.chunks, {
            type: recorder.mimeType || r.chunks[0]?.type || type || (what === "circle" ? "video/webm" : "audio/webm"),
          });
          const send = r.intent === "send";
          cleanup();
          if (!send) return;
          if (secs < 0.7 || !blob.size) {
            setError("Запись слишком короткая. Удерживайте кнопку, пока говорите.");
            return;
          }
          onDoneRef.current?.(blob, what, secs);
        };
        recorder.onerror = () => {
          if (rec.current !== r) return;
          cleanup();
          setError("Браузер прервал запись. Проверьте микрофон и камеру, затем попробуйте снова.");
        };
        recorder.start();
        r.recorder = recorder;
        r.startedAt = Date.now();
        break;
      } catch {
        // Some browsers advertise a codec that is unavailable for this stream.
      }
    }
    if (!r.recorder) {
      cleanup();
      setError("Браузер не смог запустить запись ни в одном поддерживаемом формате.");
      return false;
    }
    r.timer = setInterval(() => {
      const secs = (Date.now() - r.startedAt) / 1000;
      setSeconds(secs);
      if (secs >= MAX_SECONDS[what]) {
        r.intent = "send"; // время вышло — отправляем то, что есть
        recorder.state === "recording" && recorder.stop();
      }
    }, 200);
    setStream(media);
    setState("recording");
    // Кнопку отпустили, пока браузер спрашивал разрешение, — пишем «без рук»
    const released = r.intent === "send";
    r.intent = null;
    return released ? "locked" : true;
  }, [cleanup]);

  return { state, kind, seconds, stream, error, setError, start, stop };
}
