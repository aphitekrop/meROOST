import {useSearchParams} from "react-router-dom";
import {useManagedGroups} from "../hooks/useManagedGroups.js";
import { useCallback, useEffect, useRef, useState } from "react";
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
  const groups=useManagedGroups(),[params,setParams]=useSearchParams();
  const communityId=/^[1-9]\d*$/.test(params.get("community")||"")?Number(params.get("community")):null;
  const [community,setCommunity]=useState(null);
  const toast = useToast();
  const request=useRef(0);
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  const [next, setNext] = useState(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [opening, setOpening] = useState(null);
  const [open, setOpen] = useState(null); // история в просмотре

  const load = useCallback(() => {
    const current=++request.current;
    setCommunity(null);
    setError("");
    setItems(null);
    api
      .storiesArchive(undefined,communityId)
      .then((page) => {
        if(current!==request.current)return;
        setCommunity(page.community);
        setItems(page.items);
        setNext(page.next_from);
      })
      .catch((e) => {
        if(current!==request.current)return;
        setError(e.message);
      });
  }, [communityId]);

  useEffect(load, [load]);

  async function more() {
    const current=request.current;
    setLoadingMore(true);
    try {
      const page = await api.storiesArchive(next,communityId);
      if(current!==request.current)return;
      setItems((prev) => [...prev, ...page.items]);
      setNext(page.next_from);
    } catch (e) {
      toast(e.message);
    } finally {
      setLoadingMore(false);
    }
  }

  async function show(story) {
    const current=request.current;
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
      if(current!==request.current)return;
      setItems((prev) => prev.map((s) => (s.id === story.id ? { ...s, media } : s)));
    }
    if(current===request.current)setOpen({ ...story, media });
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
        <label className="field"><span className="field-label">Чей архив</span><select className="input" value={communityId||""} onChange={e=>{setOpen(null);setParams(e.target.value?{community:e.target.value}:{});}}><option value="">Мой профиль</option>{groups.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <p className="muted small">{community?`Архив «${community.name}» доступен её действующей администрации.`:"Личный архив виден только вам."} Истории хранятся с лайками и комментариями. В архиве обсуждение доступно для чтения; новые реакции закрыты.</p>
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
                    <EyeIcon size={14} /> {s.views_count ?? 0}<span>♥ {s.likes_count} · Комм. {s.comments_count}</span>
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
          groups={[{ author:community?null:me,community,can_manage:true,stories:[open],all_seen:true }]}
          startGroup={0}
          onClose={close}
          onSeen={noop}
          onDeleted={deleted}
        />
      )}
    </>
  );
}
