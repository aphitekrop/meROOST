import { useCallback, useEffect, useState } from "react";
import { api } from "../../api.js";
import { useAuth } from "../../auth.jsx";
import { subscribe } from "../../realtime.js";
import Avatar from "../Avatar.jsx";
import { PlusIcon } from "../Icons.jsx";
import StoryCreator from "./StoryCreator.jsx";
import StoryViewer from "./StoryViewer.jsx";
import UserName from "../UserName.jsx";

const REFRESH_MS = 60_000;

// Кружки историй над лентой: «Ваша история» и истории тех, на кого вы подписаны.
// Цветное кольцо — есть непросмотренное, серое — всё просмотрено.
export default function StoriesBar() {
  const { me } = useAuth();
  const [groups, setGroups] = useState(null);
  const [open, setOpen] = useState(null); // индекс группы в просмотре
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    api.storiesFeed().then(setGroups).catch(() => setGroups((g) => g || []));
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(() => !document.hidden && open === null && load(), REFRESH_MS);
    const off = subscribe("connected", load);
    return () => {
      clearInterval(timer);
      off();
    };
  }, [load, open]);

  const markSeen = useCallback((storyId) => {
    setGroups((prev) =>
      prev?.map((g) => {
        if (!g.stories.some((s) => s.id === storyId)) return g;
        const stories = g.stories.map((s) => (s.id === storyId ? { ...s, seen: true } : s));
        return { ...g, stories, all_seen: stories.every((s) => s.seen) };
      })
    );
  }, []);

  const removed = useCallback((storyId) => {
    setGroups((prev) =>
      prev?.map((g) => ({ ...g, stories: g.stories.filter((s) => s.id !== storyId) })).filter((g) => g.stories.length)
    );
  }, []);

  if (groups === null) {
    return (
      <div className="card stories-bar" aria-busy="true">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="story-chip">
            <span className="story-ring skeleton" />
            <span className="story-name sk-line skeleton" />
          </div>
        ))}
      </div>
    );
  }

  const mine = groups[0]?.author.id === me.id ? groups[0] : null;
  const others = mine ? groups.slice(1) : groups;
  const offset = mine ? 1 : 0;

  return (
    <>
      <div className="card stories-bar" role="list" aria-label="Истории">
        <div className="story-chip" role="listitem">
          <button
            type="button"
            className={`story-ring ${mine ? "own" : "add"}`}
            onClick={() => (mine ? setOpen(0) : setCreating(true))}
            aria-label={mine ? "Смотреть свою историю" : "Добавить историю"}
          >
            <Avatar user={me} size={56} />
          </button>
          <button
            type="button"
            className="story-add"
            onClick={() => setCreating(true)}
            aria-label="Добавить историю"
            title="Добавить историю"
          >
            <PlusIcon size={14} />
          </button>
          <span className="story-name">Ваша история</span>
        </div>

        {others.map((g, i) => (
          <div className="story-chip" role="listitem" key={g.author.id}>
            <button
              type="button"
              className={`story-ring ${g.all_seen ? "seen" : ""}`}
              onClick={() => setOpen(i + offset)}
              aria-label={`История: ${g.author.display_name}${g.all_seen ? "" : " (новое)"}`}
            >
              <Avatar user={g.author} size={56} />
            </button>
            <span className="story-name"><UserName user={g.author} /></span>
          </div>
        ))}

        {!others.length && (
          <div className="stories-empty muted small">
            Здесь появятся истории тех, на кого вы подписаны. Они исчезают через 24 часа.
          </div>
        )}
      </div>

      {open !== null && groups[open] && (
        <StoryViewer
          groups={groups}
          startGroup={open}
          onClose={() => {
            setOpen(null);
            load();
          }}
          onSeen={markSeen}
          onDeleted={removed}
        />
      )}
      {creating && (
        <StoryCreator
          onClose={() => setCreating(false)}
          onCreated={() => {
            setCreating(false);
            load();
          }}
        />
      )}
    </>
  );
}
