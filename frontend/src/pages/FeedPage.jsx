import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import Composer from "../components/Composer.jsx";
import { SearchIcon, SettingsIcon } from "../components/Icons.jsx";
import PostList from "../components/PostList.jsx";
import { ForumList } from "./ForumsPage.jsx";
import StoriesBar from "../components/stories/StoriesBar.jsx";
import { usePostList } from "../hooks/usePostList.js";
import { plural } from "../utils.js";

const CHECK_INTERVAL_MS = 30_000;

// Лента подписок: по времени, с кнопкой «N новых записей»
function SubscriptionsFeed() {
  const list = usePostList((startFrom) => api.feed(startFrom), []);
  const { items, setItems, loading, reload } = list;

  // Раз в 30 секунд берём первую страницу и ищем пересечение с тем, что уже показано
  // (та же идея, что в старом клиенте ВК).
  const [fresh, setFresh] = useState([]);
  const [freshOverflow, setFreshOverflow] = useState(false);
  const itemsRef = useRef(items);
  itemsRef.current = items;

  useEffect(() => {
    if (loading) return;
    const timer = setInterval(async () => {
      if (document.hidden) return;
      try {
        const page = await api.feed(undefined, 20);
        const shown = itemsRef.current;
        const shownIds = new Set(shown.map((p) => p.id));
        const lowestShown = shown.length ? shown[shown.length - 1].id : 0;
        const newer = page.items.filter((p) => p.id > lowestShown && !shownIds.has(p.id));
        setFresh(newer);
        // Пересечения нет вообще — новых слишком много, проще перезагрузить ленту.
        setFreshOverflow(newer.length > 0 && newer.length === page.items.length && page.next_from != null);
      } catch {
        /* тихо пропускаем: попробуем в следующий раз */
      }
    }, CHECK_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [loading]);

  function showFresh() {
    if (freshOverflow) {
      reload();
    } else {
      setItems((prev) => [...fresh, ...prev]);
    }
    setFresh([]);
    setFreshOverflow(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const prepend = (post) => setItems((prev) => [post, ...prev]);

  return (
    <>
      <Composer choosePublisher onCreated={prepend} />

      {fresh.length > 0 && (
        <button className="btn btn-primary new-posts" onClick={showFresh}>
          {freshOverflow
            ? "Есть новые записи"
            : `${fresh.length} ${plural(fresh.length, ["новая запись", "новые записи", "новых записей"])}`}
        </button>
      )}

      <PostList
        list={list}
        viewSource="feed"
        onReposted={prepend}
        empty={
          <div className="card empty">
            <h3>Здесь пока тихо</h3>
            <p>Подпишитесь на людей и сообщества — их записи появятся здесь.</p>
            <div className="row-gap center">
              <Link className="btn btn-primary" to="/search">
                Найти людей
              </Link>
              <Link className="btn btn-soft" to="/communities">
                Группы
              </Link>
            </div>
          </div>
        }
      />
    </>
  );
}

// Рекомендации: интересное от тех, на кого вы ещё не подписаны
function RecommendedFeed() {
  const list = usePostList((startFrom) => api.recommended(startFrom), []);
  return (
    <>
    <div className="card rec-hint">
      <span className="muted small">
        Подобрано по вашим лайкам и интересам подписок. Уберите лишнее через «⋯» у записи.
      </span>
      <Link className="btn btn-ghost btn-sm" to="/settings/recommendations">
        <SettingsIcon size={16} /> Настроить
      </Link>
    </div>
    <PostList
      list={list}
      viewSource="recommended"
      empty={
        <div className="card empty">
          <h3>Пока нечего порекомендовать</h3>
          <p>Рекомендации появятся, когда в сети станет больше записей от других людей.</p>
        </div>
      }
    />
    </>
  );
}
// Ссылку из плашки пускаем только на свой сайт или на https:// (никаких javascript: и прочего)
function safeLink(url) {
  if (url.startsWith("/") && !url.startsWith("//")) return { internal: true, url };
  if (url.startsWith("https://")) return { internal: false, url };
  return null;
}

function AnnouncementText({ text }) {
  const paragraph = useRef(null);
  const [expanded, setExpanded] = useState(false);
  const [overflow, setOverflow] = useState(false);

  useEffect(() => {
    const el = paragraph.current;
    const measure = () => {
      const height = parseFloat(getComputedStyle(el).lineHeight);
      setOverflow(el.scrollHeight > height * 3 + 1);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [text, expanded]);

  return (
    <>
      <p ref={paragraph} className={`announce-text ${expanded ? "" : "announce-clamped"} ${overflow && !expanded ? "announce-fade" : ""}`}>
        {text}
      </p>
      {(overflow || expanded) && (
        <button type="button" className="link-btn announce-more" aria-expanded={expanded}
          onClick={() => setExpanded((value) => !value)}>
          {expanded ? "Свернуть" : "Читать дальше"}
        </button>
      )}
    </>
  );
}

// Плашка «Новое обновление!» от администратора
function AnnouncementBanner() {
  const [item, setItem] = useState(null);

  useEffect(() => {
    let alive = true;
    api
      .activeAnnouncement()
      .then((a) => {
        if (alive) setItem(a);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  if (!item) return null;

  const link = item.button_label && item.button_url ? safeLink(item.button_url) : null;
  const dismiss = () => {
    api.dismissAnnouncement(item.id).catch(() => {});
    setItem(null);
  };

  return (
    <div className="card announce" role="status">
      <div className="announce-body">
        <strong className="announce-title">Новое обновление!</strong>
        <AnnouncementText key={item.id} text={item.text} />
        {link &&
          (link.internal ? (
            <Link className="btn btn-primary btn-sm" to={link.url}>
              {item.button_label}
            </Link>
          ) : (
            <a className="btn btn-primary btn-sm" href={link.url} target="_blank" rel="noopener noreferrer">
              {item.button_label}
            </a>
          ))}
      </div>
      <button type="button" className="btn btn-ghost btn-sm announce-close" aria-label="Закрыть" onClick={dismiss}>
        ×
      </button>
    </div>
  );
}
export default function FeedPage() {
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState("");
  const navigate = useNavigate();
  const tab = params.get("tab") || "subs";

  return (
    <>
      <AnnouncementBanner />
      <form className="card card-pad feed-search" role="search" onSubmit={event => {
        event.preventDefault();
        if (search.trim()) navigate(`/search?${new URLSearchParams({ tab: "posts", q: search.trim() })}`);
      }}>
        <SearchIcon size={19} />
        <input className="input" type="search" aria-label="Поиск по постам" placeholder="Найти пост или #хэштег"
          maxLength={200} value={search} onChange={event => setSearch(event.target.value)} />
        <button className="btn btn-soft" disabled={!search.trim()}>Найти</button>
      </form>
      <StoriesBar />
      <div className="tabs card feed-tabs" role="tablist">
        <button
          role="tab"
          aria-selected={tab === "subs"}
          className={`tab ${tab === "subs" ? "active" : ""}`}
          onClick={() => setParams({}, { replace: true })}
        >
          Подписки
        </button>
        <button
          role="tab"
          aria-selected={tab === "rec"}
          className={`tab ${tab === "rec" ? "active" : ""}`}
          onClick={() => setParams({ tab: "rec" }, { replace: true })}
        >
          Рекомендации
        </button>
        <button role="tab" aria-selected={tab === "forums"} className={`tab ${tab === "forums" ? "active" : ""}`}
          onClick={() => setParams({ tab: "forums" })}>Форумы</button>
      </div>
      {/* key: при смене вкладки список создаётся заново со своей прокруткой */}
      {tab === "forums" ? <ForumList /> : tab === "rec" ? <RecommendedFeed key="rec" /> : <SubscriptionsFeed key="subs" />}
    </>
  );
}
