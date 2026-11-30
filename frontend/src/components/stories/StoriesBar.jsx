import {Link} from "react-router-dom";
import {storyIdentity,storyKey} from "./storyIdentity.js";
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
export default function StoriesBar({community=null}) {
  const { me } = useAuth();
  const canCreate=!community||["owner","admin"].includes(community.my_role);
  const creatorIdentity=community?{...community,display_name:community.name}:me;
  const [groups, setGroups] = useState(null);
  const [open, setOpen] = useState(null); // индекс группы в просмотре
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    api.storiesFeed(community?.id).then(setGroups).catch(() => setGroups((g) => g || []));
  }, [community?.id]);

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

  const mine = canCreate ? groups.find(g=>community?g.community?.id===community.id:!g.community&&g.author?.id===me.id) : null;
  const others = groups.filter(g=>g!==mine);

  return (
    <>
      {community&&canCreate&&<div className="story-community-controls"><span>Истории сообщества</span><Link className="btn btn-soft btn-sm" to={`/stories/archive?community=${community.id}`}>Архив историй</Link></div>}
      <div className="card stories-bar" role="list" aria-label="Истории">
        {canCreate&&<div className="story-chip" role="listitem">
          <button
            type="button"
            className={`story-ring ${mine ? "own" : "add"}`}
            onClick={() => (mine ? setOpen(groups.indexOf(mine)) : setCreating(true))}
            aria-label={mine ? "Смотреть свою историю" : "Добавить историю"}
          >
            <Avatar user={creatorIdentity} size={56} />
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
          <span className="story-name">{community?"Истории сообщества":"Ваша история"}</span>
        </div>}

        {others.map((g) => (
          <div className="story-chip" role="listitem" key={storyKey(g)}>
            <button
              type="button"
              className={`story-ring ${g.all_seen ? "seen" : ""}`}
              onClick={() => setOpen(groups.indexOf(g))}
              aria-label={`История: ${storyIdentity(g).display_name}${g.all_seen ? "" : " (новое)"}`}
            >
              <Avatar user={storyIdentity(g)} size={56} />
            </button>
            <span className="story-name"><UserName user={storyIdentity(g)} /></span>
          </div>
        ))}

        {!others.length && !mine && (
          <div className="stories-empty muted small">
            {community?"Здесь появятся истории сообщества.":"Здесь появятся истории ваших подписок и сообществ. Через 24 часа они перейдут в архив."}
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
        <StoryCreator community={community}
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
