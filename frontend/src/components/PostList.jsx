import { useEffect, useRef } from "react";
import { api } from "../api.js";
import { useViewTracker } from "../hooks/useViewTracker.js";
import PostCard from "./PostCard.jsx";
import { useToast } from "./Toast.jsx";

// Отрисовывает список из usePostList и сама подгружает следующую страницу,
// когда пользователь долистал почти до конца. viewSource — откуда просмотры
// (feed | recommended | profile | community), для рекомендаций.
// Пока лента грузится впервые — «скелеты» постов вместо пустого экрана
function PostSkeletons({ count = 3 }) {
  return Array.from({ length: count }, (_, i) => (
    <div key={i} className="card card-pad post-skeleton" aria-hidden="true">
      <div className="sk-head">
        <div className="skeleton sk-avatar" />
        <div className="sk-lines">
          <div className="skeleton sk-line w40" />
          <div className="skeleton sk-line w25" />
        </div>
      </div>
      <div className="skeleton sk-line w90" />
      <div className="skeleton sk-line w70" />
    </div>
  ));
}

export default function PostList({ list, empty, onReposted, onProfilePin, viewSource = "feed" }) {
  const { items, setItems, loading, error, hasMore, loadMore, reload } = list;
  const sentinel = useRef(null);
  const track = useViewTracker(viewSource);
  const toast = useToast();

  useEffect(() => {
    const el = sentinel.current;
    if (!el || !hasMore || error) return;
    const observer = new IntersectionObserver(
      (entries) => entries[0].isIntersecting && loadMore(),
      { rootMargin: "400px" }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [hasMore, loadMore, error]);

  const update = (post) => setItems((prev) => {
    const original = post.repost_of ?? post;
    const reactions = {
      likes_count: original.likes_count, liked_by_me: original.liked_by_me,
      dislikes_count: original.dislikes_count, disliked_by_me: original.disliked_by_me,
      reposts_count: original.reposts_count,
    };
    return prev.map((item) => {
      if (item.id === post.id) return { ...post, pinned_in_profile: item.pinned_in_profile };
      if (item.id === original.id) return { ...item, ...reactions };
      if (item.repost_of?.id !== original.id) return item;
      const plain = !item.text && !item.title && !item.media?.length;
      return { ...item, ...(plain ? reactions : {}), repost_of: { ...item.repost_of, ...reactions } };
    });
  });
  const remove = (id) => setItems((prev) => prev.filter((p) => p.id !== id));

  // Управление рекомендациями прямо из ленты
  const recActions =
    viewSource === "recommended"
      ? {
          async notInterested(post) {
            remove(post.id);
            try {
              await api.notInterested(post.id);
              toast("Больше не покажем — и учтём при подборе");
            } catch (e) {
              toast(e.message);
            }
          },
          async hideSource(post) {
            const c = post.community;
            setItems((prev) =>
              prev.filter((p) => (c ? p.community?.id !== c.id : p.community || p.author.id !== post.author.id))
            );
            try {
              await api.recHide(c ? { slug: c.slug } : { username: post.author.username });
              toast(c ? `«${c.name}» скрыто из рекомендаций` : `${post.author.display_name} скрыт(а) из рекомендаций`);
            } catch (e) {
              toast(e.message);
            }
          },
        }
      : null;

  if (error && items.length === 0) {
    return (
      <div className="card empty">
        <h3>Не удалось загрузить</h3>
        <p>{error}</p>
        <button className="btn btn-soft" onClick={hasMore ? loadMore : reload}>
          Повторить
        </button>
      </div>
    );
  }

  if (!loading && !hasMore && items.length === 0) return empty;

  return (
    <>
      {items.map((post) => (
        <div key={post.id} data-post-id={post.id} ref={track}>
          <PostCard
            post={post}
            onChange={update}
            onDelete={remove}
            onReposted={onReposted}
            onProfilePin={onProfilePin}
            recActions={recActions}
            onReported={remove}
          />
        </div>
      ))}
      <div ref={sentinel} />
      {items.length === 0 && (loading || hasMore) && <PostSkeletons />}
      {loading && items.length > 0 && <div className="spinner" />}
      {error && items.length > 0 && (
        <button className="btn btn-soft" onClick={loadMore}>
          Ошибка загрузки. Повторить
        </button>
      )}
      {!loading && !hasMore && items.length > 0 && <div className="list-end">Это все записи</div>}
    </>
  );
}
