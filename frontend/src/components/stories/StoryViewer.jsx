import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { api } from "../../api.js";
import { audienceLabel } from "../../audience.jsx";
import { useAuth } from "../../auth.jsx";
import { mediaUrl } from "../../config.js";
import { timeAgo } from "../../utils.js";
import Avatar from "../Avatar.jsx";
import { CloseIcon, DownloadIcon, EyeIcon, HeartIcon, LockIcon, MuteIcon, PauseIcon, PlayIcon, TrashIcon, VolumeIcon } from "../Icons.jsx";
import { useToast } from "../Toast.jsx";
import StorySocial from "./StorySocial.jsx";
import {storyIdentity,storyHref} from "./storyIdentity.js";
import UserName from "../UserName.jsx";

const PHOTO_MS = 5000;
const HOLD_MS = 220; // дольше — это «держу, чтобы рассмотреть», а не нажатие

// Просмотр историй на весь экран, как в Instagram и Telegram:
// полоски сверху, нажатие справа — дальше, слева — назад, удержание — пауза,
// свайп вниз или Esc — закрыть. Истории одного человека идут подряд, потом следующий.
export default function StoryViewer({ groups, startGroup, onClose, onSeen, onDeleted }) {
  const { me } = useAuth();
  const toast = useToast();
  const [gi, setGi] = useState(startGroup);
  const [si, setSi] = useState(() => {
    const first = groups[startGroup].stories.findIndex((s) => !s.seen);
    return first >= 0 ? first : 0;
  });
  const [progress, setProgress] = useState(0);
  const [paused, setPaused] = useState(false);
  const [muted, setMuted] = useState(false);
  const [viewers, setViewers] = useState(null); // список «кто посмотрел» открыт
  const [loaded, setLoaded] = useState(false);
  const videoRef = useRef(null);
  const press = useRef(null);
  const startY = useRef(null);

  const group = groups[gi];
  const story = group?.stories[si];
  const identity=group?storyIdentity(group):null;
  const own = story?.can_manage ?? (!group?.community && group?.author?.id === me.id);
  const [commentsOpen,setCommentsOpen]=useState(false);
  const [failedStory, setFailedStory] = useState(null);
  const isVideo = story?.media.kind === "video";
  const holding = paused || viewers !== null || commentsOpen;

  const next = useCallback(() => {
    setProgress(0);
    setLoaded(false);
    if (si + 1 < group.stories.length) return setSi(si + 1);
    if (gi + 1 < groups.length) {
      const g = groups[gi + 1];
      const first = g.stories.findIndex((s) => !s.seen);
      setGi(gi + 1);
      setSi(first >= 0 ? first : 0);
      return;
    }
    onClose();
  }, [si, gi, group, groups, onClose]);

  const prev = useCallback(() => {
    setProgress(0);
    setLoaded(false);
    if (si > 0) return setSi(si - 1);
    if (gi > 0) {
      setGi(gi - 1);
      setSi(groups[gi - 1].stories.length - 1);
      return;
    }
    if (videoRef.current) videoRef.current.currentTime = 0;
  }, [si, gi, groups]);

  // Группа опустела (удалили последнюю) — закрываем
  useEffect(() => {
    if (!story) onClose();
  }, [story, onClose]);

  // Отмечаем просмотр
  useEffect(() => {
    if (!story || own || story.seen) return;
    onSeen(story.id);
    api.viewStory(story.id).catch(() => {});
  }, [story, own, onSeen]);

  // Таймер для фото
  useEffect(() => {
    if (!story || story.can_interact===false || isVideo || holding || !loaded) return;
    let start = performance.now() - progress * PHOTO_MS;
    let frame;
    const tick = (t) => {
      const p = Math.min(1, (t - start) / PHOTO_MS);
      setProgress(p);
      if (p >= 1) next();
      else frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
    // progress специально не в зависимостях: он меняется каждый кадр
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [story, isVideo, holding, loaded, next]);

  // Видео: пауза/продолжение
  useEffect(() => {
    const v = videoRef.current;
    if (!v || !isVideo) return;
    if (holding) v.pause();
    else
      v.play().catch(() => {
        // Браузер не дал включить звук без нажатия — играем без звука
        v.muted = true;
        setMuted(true);
        v.play().catch(() => {});
      });
  }, [holding, isVideo, story]);

  useEffect(() => {
    if (videoRef.current) videoRef.current.muted = muted;
  }, [muted, story]);

  // Клавиатура
  useEffect(() => {
    const onKey = (e) => {
      if(commentsOpen){if(e.key==="Escape")setCommentsOpen(false);return;}
      if(e.target.closest?.("textarea,input"))return;
      if (e.key === "Escape") return viewers !== null ? setViewers(null) : onClose();
      if (viewers !== null) return;
      if (e.key === "ArrowRight") next();
      else if (e.key === "ArrowLeft") prev();
      else if (e.key === " ") {
        e.preventDefault();
        setPaused((p) => !p);
      }
    };
    document.addEventListener("keydown", onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = overflow;
    };
  }, [next, prev, onClose, viewers, commentsOpen]);

  if (!story) return null;

  function onPointerDown(e) {
    if (e.target.closest("button, a, input, textarea, form, [data-story-interactions]")) return;
    startY.current = e.clientY;
    press.current = { at: Date.now(), x: e.clientX, timer: setTimeout(() => setPaused(true), HOLD_MS) };
  }

  function onPointerUp(e) {
    const p = press.current;
    press.current = null;
    if (!p) return;
    clearTimeout(p.timer);
    const dy = e.clientY - (startY.current ?? e.clientY);
    if (dy > 90) return onClose(); // свайп вниз
    if (Date.now() - p.at >= HOLD_MS) return setPaused(false);
    const rect = e.currentTarget.getBoundingClientRect();
    if (p.x - rect.left < rect.width / 3) prev();
    else next();
  }

  async function showViewers() {
    setCommentsOpen(false);
    setViewers([]);
    try {
      setViewers(await api.storyViewers(story.id));
    } catch (e) {
      toast(e.message);
      setViewers(null);
    }
  }

  async function remove() {
    if (!window.confirm("Удалить эту историю?")) return;
    try {
      await api.deleteStory(story.id);
      toast("История удалена");
      onDeleted(story.id);
      setProgress(0);
      if (si >= group.stories.length - 1) {
        if (group.stories.length === 1) return onClose();
        setSi(si - 1);
      }
    } catch (e) {
      toast(e.message);
    }
  }

  const media = story.media;
  const failed = failedStory === story.id;

  return createPortal(
    <div className="story-overlay" role="dialog" aria-modal="true" aria-label={`История: ${identity.display_name}`}>
      <div
        className="story-stage"
        onPointerDown={onPointerDown}
        onPointerUp={onPointerUp}
        onPointerCancel={() => press.current && clearTimeout(press.current.timer)}
        onContextMenu={(e) => e.preventDefault()}
      >
        <div className="story-media">
          {isVideo ? (
            <video
              key={story.id}
              ref={videoRef}
              src={mediaUrl(media.url)}
              poster={mediaUrl(media.poster_url) || undefined}
              playsInline
              autoPlay
              muted={muted}
              preload="auto"
              onLoadedData={() => setLoaded(true)}
              onError={() => setFailedStory(story.id)}
              onTimeUpdate={(e) => {
                const v = e.currentTarget;
                if (v.duration) setProgress(v.currentTime / v.duration);
              }}
              onEnded={next}
            />
          ) : (
            <img key={story.id} src={mediaUrl(media.url)} alt="" onLoad={() => setLoaded(true)} onError={() => setFailedStory(story.id)} draggable={false} />
          )}
          {!loaded && !failed && <span className="story-loading attach-spinner" />}
          {failed && <p className="story-loading" role="alert">Не удалось загрузить файл истории</p>}
        </div>

        <div className="story-top">
          <div className="story-bars">
            {group.stories.map((s, i) => (
              <span key={s.id} className="story-bar">
                <span style={{ transform: `scaleX(${i < si ? 1 : i === si ? progress : 0})` }} />
              </span>
            ))}
          </div>
          <div className="story-head">
            <Link to={storyHref(group)} className="story-author" onClick={onClose}>
              <Avatar user={identity} size={34} />
              <span>
                <strong><UserName user={identity} /></strong>
                <span className="story-time">
                  {timeAgo(story.created_at)}
                  {own && (
                    <>
                      {" · "}
                      <LockIcon size={10} /> {group.community?"Участники сообщества":audienceLabel(story.audience)}
                    </>
                  )}
                </span>
              </span>
            </Link>
            <span className="story-head-tools">
              <button type="button" onClick={() => setPaused((p) => !p)} aria-label={paused ? "Продолжить" : "Пауза"}>
                {paused ? <PlayIcon size={18} /> : <PauseIcon size={18} />}
              </button>
              {isVideo && (
                <button type="button" onClick={() => setMuted((m) => !m)} aria-label={muted ? "Включить звук" : "Выключить звук"}>
                  {muted ? <MuteIcon size={18} /> : <VolumeIcon size={18} />}
                </button>
              )}
              <button type="button" onClick={onClose} aria-label="Закрыть">
                <CloseIcon size={22} />
              </button>
            </span>
          </div>
        </div>

        {story.caption && <div className="story-caption">{story.caption}</div>}

        <StorySocial key={story.id} story={story} open={commentsOpen} onOpenChange={value=>{if(value)setViewers(null);setCommentsOpen(value);}} onLeave={onClose}>
        {own && (
          <>
            <button type="button" className="story-views" onClick={showViewers}>
              <EyeIcon size={16} /> {story.views_count ?? 0}
            </button>
            <span className="story-foot-tools">
              <a href={mediaUrl(media.url)} download aria-label="Скачать" title="Скачать">
                <DownloadIcon size={18} />
              </a>
              <button type="button" onClick={remove} aria-label="Удалить историю">
                <TrashIcon size={18} />
              </button>
            </span>
          </>
        )}
        </StorySocial>

        {viewers !== null && (
          <div className="story-viewers" onPointerDown={(e) => e.stopPropagation()} onPointerUp={(e) => e.stopPropagation()}>
            <header>
              <strong>Просмотры · {viewers.length}</strong>
              <button type="button" onClick={() => setViewers(null)} aria-label="Закрыть">
                <CloseIcon size={18} />
              </button>
            </header>
            {viewers.length === 0 ? (
              <p className="muted small">Пока никто не посмотрел</p>
            ) : (
              <ul>
                {viewers.map((v) => (
                  <li key={v.user.id}>
                    <Link to={`/u/${v.user.username}`} onClick={onClose}>
                      <Avatar user={v.user} size={32} />
                      <span>{v.user.display_name}{v.liked&&<span className="story-viewer-liked" aria-label="Поставил лайк"><HeartIcon size={14}/></span>}</span>
                    </Link>
                    <span className="muted small">{timeAgo(v.viewed_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </div>,
    document.body
  );
}
