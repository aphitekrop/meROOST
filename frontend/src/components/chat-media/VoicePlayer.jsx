import { useEffect, useRef, useState } from "react";
import { mediaUrl } from "../../config.js";
import { PauseIcon, PlayIcon } from "../Icons.jsx";
import { claimPlayback, formatDuration } from "./useRestorable.js";

const SPEEDS = [1, 1.5, 2];

// Голосовое: кнопка, «волна» (по ней можно перематывать), время и скорость
export default function VoicePlayer({ media }) {
  const audio = useRef(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [speed, setSpeed] = useState(1);
  const duration = media.duration || 0;
  const wave = media.waveform?.length ? media.waveform : Array(48).fill(30);
  const progress = duration ? time / duration : 0;

  useEffect(() => {
    if (audio.current) audio.current.playbackRate = speed;
  }, [speed]);

  function toggle() {
    const el = audio.current;
    if (!el) return;
    if (el.paused) {
      claimPlayback(el);
      el.playbackRate = speed;
      el.play().catch(() => {});
    } else el.pause();
  }

  function seek(e) {
    const el = audio.current;
    if (!el || !duration) return;
    const rect = e.currentTarget.getBoundingClientRect();
    el.currentTime = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width)) * duration;
    setTime(el.currentTime);
    if (el.paused) toggle();
  }

  return (
    <div className="voice">
      <audio
        ref={audio}
        src={mediaUrl(media.url)}
        preload="none"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
        onEnded={() => {
          setPlaying(false);
          setTime(0);
        }}
      />
      <button type="button" className="voice-play" onClick={toggle} aria-label={playing ? "Пауза" : "Слушать"}>
        {playing ? <PauseIcon size={18} /> : <PlayIcon size={18} />}
      </button>
      <div className="voice-body">
        <div className="voice-wave" onClick={seek} role="slider" aria-label="Перемотка" aria-valuemin={0}
          aria-valuemax={Math.round(duration)} aria-valuenow={Math.round(time)} tabIndex={-1}>
          {wave.map((v, i) => (
            <span
              key={i}
              className={i / wave.length < progress ? "on" : ""}
              style={{ height: `${Math.max(12, v)}%` }}
            />
          ))}
        </div>
        <div className="voice-info">
          <span>{formatDuration(playing || time ? time : duration)}</span>
          <button
            type="button"
            className="voice-speed"
            onClick={() => setSpeed((s) => SPEEDS[(SPEEDS.indexOf(s) + 1) % SPEEDS.length])}
            title="Скорость"
          >
            {speed}×
          </button>
        </div>
      </div>
    </div>
  );
}
