import { useEffect, useRef, useState } from "react";
import { mediaUrl } from "../../config.js";
import { DownloadIcon } from "../Icons.jsx";
import ArchivedCover from "./ArchivedCover.jsx";
import { claimPlayback, formatDuration, useRestorable } from "./useRestorable.js";

// Видео в сообщении. Через 24 часа — в архиве; достать можно нажатием.
export default function ChatVideo({ media: initial }) {
  const { media, restore, loading, error, checkPlayback, retryPlayback } = useRestorable(initial);
  const [autoplay, setAutoplay] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (autoplay && ref.current) {
      claimPlayback(ref.current);
      ref.current.play().catch(() => {});
    }
  }, [autoplay, media.url]);

  if (media.archived) {
    return (
      <ArchivedCover
        media={media}
        loading={loading}
        error={error}
        onOpen={async () => (await restore()) && setAutoplay(true)}
      />
    );
  }
  const ratio = media.width && media.height ? `${media.width} / ${Math.min(media.height, media.width * 1.25)}` : "16 / 9";
  return (
    <div className="chat-video">
      <div className="video-box" style={{ aspectRatio: ratio }}>
        <video
          ref={ref}
          src={mediaUrl(media.url)}
          poster={mediaUrl(media.poster_url) || undefined}
          controls
          playsInline
          preload="metadata"
          onPlay={(e) => claimPlayback(e.currentTarget)}
          onError={checkPlayback}
        />
      </div>
      {error && <div className="archived-media-error" role="alert">
        {error} <button type="button" className="link-btn" onClick={retryPlayback}>Повторить</button>
      </div>}
      <a className="media-download" href={mediaUrl(media.url)} download title="Скачать видео">
        <DownloadIcon size={14} /> Скачать · {formatDuration(media.duration)}
      </a>
    </div>
  );
}
