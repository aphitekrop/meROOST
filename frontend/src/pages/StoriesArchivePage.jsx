import { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { ArchiveIcon, EyeIcon, VideoIcon } from "../components/Icons.jsx";
import StoryViewer from "../components/stories/StoryViewer.jsx";
import { useToast } from "../components/Toast.jsx";
import { mediaUrl } from "../config.js";

const dateFmt = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short", year: "numeric" });

// Архив историй: прошедшие истории видны только вам. Нажмите — история достаётся
// из архива на 24 часа: можно посмотреть, скачать или удалить совсем.
export default function StoriesArchivePage() {
  const { me } = useAuth();
  const toast = useToast();
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  const [next, setNext] = useState(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [opening, setOpening] = useState(null);
  const [open, setOpen] = useState(null); // история в просмотре

  const load = useCallback(() => {
    setError("");
    setItems(null);
    api
      .storiesArchive()
      .then((page) => {
        setItems(page.items);
        setNext(page.next_from);
      })
      .catch((e) => {
        setError(e.message);
      });
  }, []);

  useEffect(load, [load]);

  async function more() {
    setLoadingMore(true);
    try {
      const page = await api.storiesArchive(next);
      setItems((prev) => [...prev, ...page.items]);
      setNext(page.next_from);
    } catch (e) {
      toast(e.message);
    } finally {
      setLoadingMore(false);
    }
  }

  async function show(story) {
    let media = story.media;
    if (media.archived) {
      setOpening(story.id);
      try {
        media = await api.restoreMedia(media.id);
      } catch (e) {
        toast(e.status === 410 ? "Файл этой истории больше недоступен" : e.message);
        return;
      } finally {
        setOpening(null);
      }
      setItems((prev) => prev.map((s) => (s.id === story.id ? { ...s, media } : s)));
    }
    setOpen({ ...story, media });
  }

  const close = useCallback(() => setOpen(null), []);
  const deleted = useCallback((id) => setItems((prev) => prev.filter((s) => s.id !== id)), []);
  const noop = useCallback(() => {}, []);

  return (
    <>
      <div className="card card-pad">
        <h1 className="archive-title">
          <ArchiveIcon size={22} /> Архив историй
        </h1>
        <p className="muted small">
          Истории через 24 часа уходят сюда. Их видите только вы. Нажмите на историю — она загрузится на 24 часа:
          можно посмотреть, скачать или удалить.
        </p>
      </div>

      {error ? (
        <div className="card card-pad">
          <p role="alert">{error}</p>
          <button className="btn btn-soft" onClick={load}>Повторить</button>
        </div>
      ) : items === null ? (
        <div className="story-archive">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <span key={i} className="story-tile skeleton" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="card empty">
          <h3>Архив пуст</h3>
          <p>Здесь появятся ваши истории, когда пройдёт 24 часа после публикации.</p>
        </div>
      ) : (
        <>
          <div className="story-archive">
            {items.map((s) => {
              const cover = s.media.poster_url || (s.media.kind === "image" && !s.media.archived ? s.media.url : null);
              return (
                <button key={s.id} type="button" className="story-tile" onClick={() => show(s)} disabled={opening === s.id}>
                  {cover && <img src={mediaUrl(cover)} alt="" loading="lazy" />}
                  <span className="story-tile-date">{dateFmt.format(new Date(s.created_at))}</span>
                  <span className="story-tile-meta">
                    {s.media.kind === "video" && <VideoIcon size={14} />}
                    <EyeIcon size={14} /> {s.views_count ?? 0}
                  </span>
                  {s.media.archived && <span className="story-tile-arch"><ArchiveIcon size={14} /></span>}
                  {opening === s.id && <span className="attach-spinner" />}
                </button>
              );
            })}
          </div>
          {next != null && (
            <div className="center-pad">
              <button className="btn btn-soft" onClick={more} disabled={loadingMore}>
                {loadingMore ? "Загружаем…" : "Показать ещё"}
              </button>
            </div>
          )}
        </>
      )}

      {open && (
        <StoryViewer
          groups={[{ author: me, stories: [open], all_seen: true }]}
          startGroup={0}
          onClose={close}
          onSeen={noop}
          onDeleted={deleted}
        />
      )}
    </>
  );
}
