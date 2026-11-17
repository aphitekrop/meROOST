import { useEffect, useRef, useState } from "react";
import { mediaUrl } from "../../config.js";
import { DownloadIcon, PlayIcon } from "../Icons.jsx";
import ArchivedCover from "./ArchivedCover.jsx";
import { claimPlayback, formatDuration, useRestorable } from "./useRestorable.js";

const R = 48; // радиус кольца прогресса в единицах viewBox (0..100)
const CIRC = 2 * Math.PI * R;

// «Кружочек»: нажать — играет со звуком, ещё раз — пауза. Кольцо показывает прогресс.
export default function CirclePlayer({ media: initial }) {
  const { media, restore, loading, error, checkPlayback, retryPlayback } = useRestorable(initial);
  const video = useRef(null);
  const [playing, setPlaying] = useState(false);
  const [progress, setProgress] = useState(0);
  const [startAfterRestore, setStartAfterRestore] = useState(false);

  function play() {
    const el = video.current;
    if (!el) return;
    claimPlayback(el);
    el.muted = false;
    el.play().catch(() => {});
  }

  useEffect(() => {
    if (startAfterRestore && !media.archived) {
      setStartAfterRestore(false);
      play();
    }
  }, [startAfterRestore, media.archived]);

  if (media.archived) {
    return (
      <ArchivedCover
        round
        media={media}
        loading={loading}
        error={error}
        onOpen={async () => (await restore()) && setStartAfterRestore(true)}
      />
    );
  }

  return (
    <div className="circle-wrap">
      <button
        type="button"
        className={`circle ${playing ? "playing" : ""}`}
        onClick={() => (video.current?.paused ? play() : video.current?.pause())}
        aria-label={playing ? "Пауза" : "Смотреть видеосообщение"}
      >
        <video
          ref={video}
          src={mediaUrl(media.url)}
          poster={mediaUrl(media.poster_url) || undefined}
          playsInline
          preload="none"
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onTimeUpdate={(e) => {
            const v = e.currentTarget;
            setProgress(v.duration ? v.currentTime / v.duration : 0);
          }}
          onEnded={(e) => {
            setPlaying(false);
            setProgress(0);
            e.currentTarget.currentTime = 0;
          }}
          onError={checkPlayback}
        />
        <svg className="circle-ring" viewBox="0 0 100 100" aria-hidden="true">
          <circle cx="50" cy="50" r={R} strokeDasharray={CIRC} strokeDashoffset={CIRC * (1 - progress)} />
        </svg>
        {!playing && (
          <span className="circle-time">
            <PlayIcon size={10} /> {formatDuration(media.duration)}
          </span>
        )}
      </button>
      {error && <div className="archived-media-error" role="alert">
        {error} <button type="button" className="link-btn" onClick={retryPlayback}>Повторить</button>
      </div>}
      <a className="media-download" href={mediaUrl(media.url)} download title="Скачать видеосообщение">
        <DownloadIcon size={14} />
      </a>
    </div>
  );
}
