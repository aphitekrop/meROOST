import { mediaUrl } from "../config.js";

// Видео в записи: обложка сразу, само видео подгружается только по нажатию.
// Вертикальные видео не растягиваем на весь экран — максимум 4:5, как на фото.
export default function VideoPlayer({ media }) {
  if (media.status && media.status !== "ready") {
    return <div className="video-box video-pending muted small">Видео ещё обрабатывается…</div>;
  }
  const ratio = media.width && media.height ? `${media.width} / ${Math.min(media.height, media.width * 1.25)}` : "16 / 9";
  return (
    <div className="video-box" style={{ aspectRatio: ratio }}>
      <video
        src={mediaUrl(media.url)}
        poster={mediaUrl(media.poster_url) || undefined}
        controls
        playsInline
        preload="none"
        controlsList="nodownload"
      />
    </div>
  );
}
