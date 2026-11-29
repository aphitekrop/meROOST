import AchievementHub from "../components/achievements/AchievementHub.jsx";
import InviteCopyButton from "../components/InviteCopyButton.jsx";
import ProfileAchievementShowcase from "../components/achievements/ProfileAchievementShowcase.jsx";
import ProfileInviteScore from "../components/ProfileInviteScore.jsx";
import Wall from "../components/Wall.jsx";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams,useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import Avatar from "../components/Avatar.jsx";
import AvatarUploader from "../components/AvatarUploader.jsx";
import CoverEditor, { CoverImage } from "../components/CoverEditor.jsx";
import Composer from "../components/Composer.jsx";
import { Menu } from "../components/Controls.jsx";
import { LockIcon, MessageIcon, SettingsIcon } from "../components/Icons.jsx";
import PostList from "../components/PostList.jsx";
import { useReport } from "../components/Report.jsx";
import { useToast } from "../components/Toast.jsx";
import { usePostList } from "../hooks/usePostList.js";
import { useRealtimeEvent } from "../hooks/useRealtimeEvent.js";
import { lastSeenText, plural } from "../utils.js";
import { PersonalNoteBlock, PersonalNoteModal } from "../components/PersonalNote.jsx";
import { setPersonal } from "../personal.js";
import UserName from "../components/UserName.jsx";

// «Подробная информация»: пункты анкеты, которые владелец открыл смотрящему
function About({ username, isMe }) {
  const [items, setItems] = useState(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    let alive = true;
    api.about(username).then((r) => alive && setItems(r)).catch(() => alive && setItems([]));
    return () => {
      alive = false;
    };
  }, [username]);

  if (!items) return null;
  if (items.length === 0) {
    return isMe ? (
      <p className="muted small about-empty">
        <Link to="/settings/profile">Заполнить анкету</Link> — город, интересы, любимое. Для каждого пункта можно выбрать, кто его видит.
      </p>
    ) : null;
  }
  const city = items.find((i) => i.key === "city");
  const shown = open ? items : items.filter((i) => i.key === "city").slice(0, 1);
  return (
    <div className="about">
      {(open || city) && (
        <dl className="about-list">
          {shown.map((i) => (
            <div key={i.key} className="about-row">
              <dt>{i.label}</dt>
              <dd>{i.value}</dd>
            </div>
          ))}
        </dl>
      )}
      {items.length > (city && !open ? 1 : 0) && (
        <button className="link-btn" onClick={() => setOpen((v) => !v)}>
          {open ? "Скрыть подробности" : "Подробная информация"}
        </button>
      )}
    </div>
  );
}

function EditProfileForm({ me, onSaved, onCancel }) {
  const [form, setForm] = useState({
    display_name: me.display_name,
    bio: me.bio || "",
  });
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const updated = await api.updateMe({
        display_name: form.display_name.trim(),
        bio: form.bio.trim(),
      });
      onSaved(updated);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  }

  return (
    <form className="edit-form" onSubmit={submit}>
      <label className="field">
        <span className="field-label">Имя</span>
        <input className="input" required maxLength={64} value={form.display_name} onChange={set("display_name")} />
      </label>
      <label className="field">
        <span className="field-label">О себе</span>
        <textarea className="textarea" rows={3} maxLength={500} value={form.bio} onChange={set("bio")} />
      </label>
      {error && <div className="alert alert-error">{error}</div>}
      <Link className="btn btn-soft profile-customize-link" to="/settings/appearance/customization">✦ Кастомизация</Link>
      <div className="row-gap">
        <button className="btn btn-primary" disabled={saving}>
          {saving ? "Сохраняем…" : "Сохранить"}
        </button>
        <button type="button" className="btn btn-ghost" onClick={onCancel}>
          Отмена
        </button>
      </div>
    </form>
  );
}

// На своём профиле счётчики ведут к спискам (чужие списки скрыты — это приватность)
function StatLink({ own, to, children }) {
  return own ? (
    <Link className="stat stat-link" to={to}>
      {children}
    </Link>
  ) : (
    <div className="stat">{children}</div>
  );
}

export default function ProfilePage() {
  const { username } = useParams();
  const { me, setMe } = useAuth();
  const toast = useToast();
  const [params,setParams]=useSearchParams();
  const [tab, setTab] = useState(params.get("tab")==="achievements"?"achievements":"posts");
  function changeTab(value){setTab(value);const next=new URLSearchParams(params);if(value==="achievements")next.set("tab",value);else{next.delete("tab");next.delete("category");next.delete("achievement");}setParams(next,{replace:true});}
  useEffect(()=>{if(params.get("tab")==="achievements")setTab("achievements");},[params]);
  const [profile, setProfile] = useState(null);
  const [notFound, setNotFound] = useState(false);
  const [editing, setEditing] = useState(false);
  const [followBusy, setFollowBusy] = useState(false);
  const [opening, setOpening] = useState(false);
  const navigate = useNavigate();
  const report = useReport();

  const isMe = me.username === username.toLowerCase();
  const [pinBusy, setPinBusy] = useState(false);
  const posts = usePostList((startFrom) => api.userPosts(username, startFrom, "posts"), [username]);
  const reposts = usePostList((startFrom) => api.userPosts(username, startFrom, "reposts"), [username]);
  const isReposts = tab === "reposts";
  const list = isReposts ? reposts : posts;

  // Моя личная пометка об этом человеке (видна только мне)
  const [noting, setNoting] = useState(false);
  const [mine, setMine] = useState(null); // {alias, note}
  useEffect(() => {
    setNoting(false);
    setMine(null);
    if (isMe) return undefined;
    let alive = true;
    api.userNote(username).then((n) => alive && setMine(n)).catch(() => {});
    return () => {
      alive = false;
    };
  }, [username, isMe]);
  const personal = !!(mine && (mine.alias || mine.note));

  useEffect(() => {
    let alive = true;
    setProfile(null);
    setTab(params.get("tab")==="achievements"?"achievements":"posts");
    setNotFound(false);
    setEditing(false);
    api
      .profile(username)
      .then((p) => alive && setProfile(p))
      .catch((e) => {
        if (!alive) return;
        if (e.status === 404) setNotFound(true);
        else toast(e.message);
      });
    return () => {
      alive = false;
    };
  }, [username, toast]);

  // Статус «в сети» обновляется на лету
  useRealtimeEvent("presence", (e) => {
    setProfile((p) =>
      p && p.id === e.user_id
        ? { ...p, online: e.online, last_seen_at: e.last_seen_at ?? p.last_seen_at }
        : p
    );
  });

  async function writeMessage() {
    setOpening(true);
    try {
      const conversation = await api.openDirect(username);
      navigate(`/messages/${conversation.id}`);
    } catch (e) {
      toast(e.message);
      setOpening(false);
    }
  }

  async function toggleFollow() {
    setFollowBusy(true);
    const was = profile.is_following;
    try {
      await (was ? api.unfollow(username) : api.follow(username));
      setProfile((p) => ({
        ...p,
        is_following: !was,
        followers_count: p.followers_count == null ? null : p.followers_count + (was ? -1 : 1),
      }));
    } catch (e) {
      toast(e.message);
    } finally {
      setFollowBusy(false);
    }
  }

  async function toggleBlock() {
    const blocking = !profile.i_blocked;
    if (blocking && !window.confirm(`Заблокировать ${profile.display_name}? Взаимные подписки будут удалены.`)) return;
    try {
      await (blocking ? api.block(username) : api.unblock(username));
      setProfile(await api.profile(username));
      toast(blocking ? "Пользователь заблокирован" : "Пользователь разблокирован");
      if (!blocking) list.reload();
    } catch (e) {
      toast(e.message);
    }
  }

  function onSaved(updated) {
    setMe(updated);
    setProfile((p) => ({ ...p, ...updated }));
    setEditing(false);
    toast("Профиль сохранён");
  }

  function onAvatarChanged(updated) {
    setMe(updated);
    setProfile((p) => ({ ...p, avatar_url: updated.avatar_url }));
  }

  function onCoverChanged(updated) {
    setMe(updated);
    setProfile((p) => ({ ...p, cover_url: updated.cover_url }));
  }

  async function removeAvatar() {
    if (!window.confirm("Удалить фото профиля?")) return;
    try {
      onAvatarChanged(await api.deleteAvatar());
    } catch (e) {
      toast(e.message);
    }
  }

  function onPostCreated(post) {
    posts.setItems((prev) => [post, ...prev]);
    setProfile((p) => p && { ...p, posts_count: (p.posts_count ?? 0) + 1 });
  }

  if (notFound) {
    return (
      <div className="card empty">
        <h3>Пользователь не найден</h3>
        <p>Возможно, ссылка устарела или имя написано с ошибкой.</p>
      </div>
    );
  }
  if (!profile) return <div className="spinner" />;

  return (
    <>
      <section className={`card profile-card cosmetic-profile-${profile.cosmetics?.profile || "none"} profile-base-${profile.cosmetics?.profile_base || "none"}`}>
        <div className={`profile-cover ${profile.cover_url ? "has-img" : ""}`}>
          {profile.cover_url && <CoverImage src={profile.cover_url} debug={isMe} />}
          {isMe && editing && <CoverEditor hasCover={!!profile.cover_url} onChanged={onCoverChanged} />}
        </div>
        <div className="profile-body">
          <div className="profile-top">
            {isMe && editing ? (
              <AvatarUploader user={profile} upload={api.uploadAvatar} onUploaded={onAvatarChanged} />
            ) : (
              <Avatar user={profile} size={96} />
            )}
            {isMe ? (
              !editing && (
                <div className="row-gap profile-actions">
                  <button className="btn btn-soft" onClick={() => setEditing(true)}>
                    Редактировать
                  </button>
                  <Link className="btn btn-soft icon-btn btn-round" to="/settings" title="Настройки" aria-label="Настройки">
                    <SettingsIcon size={18} />
                  </Link>
                </div>
              )
            ) : (
              <div className="row-gap profile-actions">
                {profile.can_message && (
                  <button className="btn btn-soft icon-btn profile-message" onClick={writeMessage} disabled={opening} title="Написать" aria-label="Написать сообщение">
                    <MessageIcon size={18} />
                  </button>
                )}
                {!profile.blocked_me && !profile.i_blocked && (
                  <button
                    aria-pressed={profile.is_following}
                    className={`btn profile-follow ${profile.is_following ? "btn-soft is-following" : "btn-primary"}`}
                    onClick={toggleFollow}
                    disabled={followBusy}
                  >
                    {profile.is_following ? "Вы подписаны" : "Подписаться"}
                  </button>
                )}
                {profile.i_blocked && <span className="btn btn-soft is-static danger-text">Заблокирован</span>}
                <Menu
                  label="Действия"
                  items={[
                    {
                      label: profile.i_blocked ? "Разблокировать" : "Заблокировать",
                      danger: !profile.i_blocked,
                      onClick: toggleBlock,
                    },
                    { label: personal ? "Личное название и заметка" : "Добавить заметку", onClick: () => setNoting(true) },
                    { label: "Пожаловаться", onClick: () => report("user", profile.id) },
                  ]}
                />
              </div>
            )}
          </div>

          {editing ? (
            <>
              <EditProfileForm me={me} onSaved={onSaved} onCancel={() => setEditing(false)} />
              {me.avatar_url && (
                <button className="link-btn remove-avatar" onClick={removeAvatar}>
                  Удалить фото профиля
                </button>
              )}
            </>
          ) : (
            <div className="profile-copy">
              <div className="profile-identity-row"><div className="profile-name">
                <h1 title={(personal && mine.alias) || profile.display_name} className={personal ? "personal-name" : undefined}><UserName user={profile} name={(personal && mine.alias) || profile.display_name} /></h1>
                <span className="muted"><UserName user={profile} name={`@${profile.username}`} /></span>
                <ProfileInviteScore username={profile.username} />
                {personal && mine.alias && <span className="muted small personal-real">({profile.display_name})</span>}
                {!isMe && (
                  <span className={`profile-status ${profile.online ? "online" : ""}`}>
                    {lastSeenText(profile)}
                  </span>
                )}
              </div>
              {isMe&&<div className="profile-friends-invite"><Link to="/friends" className="profile-friends-link">Друзья</Link><InviteCopyButton /></div>}</div>
              {profile.bio && <p className="profile-bio">{profile.bio}</p>}
              {!isMe && mine?.note && <PersonalNoteBlock note={mine.note} onEdit={() => setNoting(true)} />}
              {profile.closed ? (
                <p className="profile-closed">
                  <LockIcon size={15} /> Профиль закрыт — подробности видны только тем, кому владелец разрешил.
                </p>
              ) : (
                <About username={profile.username} isMe={isMe} />
              )}
            </div>
          )}


          {!profile.closed && (
          <div className="stats">
            <div className="stat">
              <b>{profile.posts_count}</b>
              <span>{plural(profile.posts_count, ["запись", "записи", "записей"])}</span>
            </div>
            <StatLink own={isMe} to="/friends?tab=followers">
              <b>{profile.followers_count}</b>
              <span>{plural(profile.followers_count, ["подписчик", "подписчика", "подписчиков"])}</span>
            </StatLink>
            <StatLink own={isMe} to="/friends?tab=following">
              <b>{profile.following_count}</b>
              <span>{plural(profile.following_count, ["подписка", "подписки", "подписок"])}</span>
            </StatLink>
          </div>
          )}
        </div>
      </section>
      {!profile.closed && !editing && <ProfileAchievementShowcase username={profile.username} own={isMe} cosmetics={profile.cosmetics} />}

      {noting && (
        <PersonalNoteModal
          profile={profile}
          initial={mine}
          onClose={() => setNoting(false)}
          onSaved={(n) => {
            setMine(n);
            setPersonal(profile.id, { alias: n.alias, has_note: !!n.note });
            setNoting(false);
          }}
        />
      )}
      <div className="tabs card profile-tabs" aria-label="Разделы профиля">
        <button className={`tab ${tab === "posts" ? "active" : ""}`} aria-pressed={tab === "posts"}
          onClick={() => changeTab("posts")}>Посты</button>
        <button className={`tab ${isReposts ? "active" : ""}`} aria-pressed={isReposts}
          onClick={() => changeTab("reposts")}>Репосты</button>
        <button className={`tab ${tab === "wall" ? "active" : ""}`} aria-pressed={tab === "wall"}
          onClick={() => changeTab("wall")}>Стена</button>
        <button className={`tab ${tab==="achievements"?"active":""}`} aria-pressed={tab==="achievements"} onClick={()=>changeTab("achievements")}>Достижения</button>
      </div>
      {tab==="achievements"&&<AchievementHub key={username} username={username} own={isMe}/>}
      {tab === "wall" && <Wall key={username} username={username} own={isMe} />}
      {tab === "posts" && isMe && <Composer onCreated={onPostCreated} />}

      {["posts","reposts"].includes(tab) && (!profile.posts_visible ? (
        <div className="card empty">
          <LockIcon size={28} className="muted" />
          <h3>{profile.blocked_me ? "Пользователь ограничил вам доступ" : "Записи скрыты"}</h3>
          <p>
            {profile.blocked_me
              ? "Вы не можете просматривать записи этого пользователя."
              : "Пользователь показывает записи не всем. Возможно, они откроются, если вы подпишетесь друг на друга."}
          </p>
        </div>
      ) : (
      <PostList
        list={list}
        viewSource="profile"
        onReposted={isMe ? () => reposts.reload() : undefined}
        onProfilePin={isMe && !pinBusy ? async (post) => {
          setPinBusy(true);
          try {
            await api.pinProfilePost(post.id, !post.pinned_in_profile);
            await Promise.all([posts.reload(), reposts.reload()]);
          } catch (e) { toast(e.message); }
          finally { setPinBusy(false); }
        } : undefined}
        empty={
          <div className="card empty">
            <h3>{isReposts ? "Репостов пока нет" : "Постов пока нет"}</h3>
            {!isReposts && isMe && <p>Напишите первую запись — её увидят подписчики.</p>}
          </div>
        }
      />
      ))}
    </>
  );
}
