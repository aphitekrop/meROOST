import { memo, useCallback, useState } from "react";
import { mediaUrl } from "../config.js";
import Lightbox from "./Lightbox.jsx";
import VideoPlayer from "./VideoPlayer.jsx";

// Сетка фото в посте. Раскладка зависит от количества (стили — .media-grid в styles.css):
// 1 фото — во всю ширину с родными пропорциями, 2 — рядом, 3 — одно большое слева,
// 4 — квадрат 2×2, 5 и больше — два крупных сверху, остальные по три в ряд.
function PostMedia({ media, allowSave = true }) {
  const [open, setOpen] = useState(null);
  const close = useCallback(() => setOpen(null), []);
  if (!media?.length) return null;
  if (media[0].kind === "video") return (
    <>
      <VideoPlayer media={media[0]} />
      {(!media[0].status || media[0].status === "ready") &&
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setOpen(0)}>Открыть видео</button>}
      {open !== null && <Lightbox media={media} startIndex={open} onClose={close} allowSave={allowSave} />}
    </>
  );

  const count = media.length;
  const layout = count >= 5 ? "many" : String(count);
  const single = count === 1 ? media[0] : null;
  // Одиночное фото: родные пропорции, но не слишком вытянутое по вертикали
  const singleStyle = single
    ? { aspectRatio: `${single.width} / ${Math.min(single.height, single.width * 1.25)}` }
    : undefined;

  return (
    <>
      <div className={`media-grid media-${layout}`} style={singleStyle}>
        {media.map((m, i) => (
          <button
            key={m.id}
            type="button"
            className="media-tile"
            onClick={() => setOpen(i)}
            aria-label={`Открыть фото ${i + 1} из ${count}`}
          >
            <img src={mediaUrl(m.url)} alt="" loading="lazy" decoding="async" width={m.width} height={m.height} />
          </button>
        ))}
      </div>
      {open !== null && <Lightbox media={media} startIndex={open} onClose={close} allowSave={allowSave} />}
    </>
  );
}

// Reaction counters arrive with fresh arrays; keep unchanged photo/video trees mounted.
export default memo(PostMedia, (prev, next) => {
  if (prev.allowSave !== next.allowSave || prev.media?.length !== next.media?.length) return false;
  return (prev.media || []).every((item, index) => {
    const other = next.media[index];
    return Object.keys(item).length === Object.keys(other).length && Object.keys(item).every(key => item[key] === other[key]);
  });
});
