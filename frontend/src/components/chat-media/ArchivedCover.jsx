import { mediaUrl } from "../../config.js";
import { ArchiveIcon } from "../Icons.jsx";

// Обложка видео, которое лежит в архиве: нажать — достать
export default function ArchivedCover({ media, loading, error, onOpen, round = false }) {
  return (
    <div className="archived-media">
    <button
      type="button"
      className={`archived-cover ${round ? "round" : ""}`}
      style={round ? undefined : { aspectRatio: media.width && media.height ? `${media.width} / ${Math.min(media.height, media.width * 1.25)}` : "16 / 9" }}
      onClick={onOpen}
      disabled={loading}
      title="Видео в архиве. Нажмите, чтобы загрузить"
    >
      {media.poster_url && <img src={mediaUrl(media.poster_url)} alt="" />}
      <span className="archived-badge">
        {loading ? <span className="attach-spinner" /> : <ArchiveIcon size={round ? 22 : 18} />}
        {!round && <span>{loading ? "Загружаем…" : "В архиве · нажмите, чтобы открыть"}</span>}
      </span>
    </button>
    {error && <p className="archived-media-error" role="alert">{error}</p>}
    </div>
  );
}
