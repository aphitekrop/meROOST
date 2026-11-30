import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { groupsChanged } from "../hooks/useManagedGroups.js";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { MentionText } from "../components/Mentions.jsx";
import Avatar from "../components/Avatar.jsx";
import CoverEditor, { CoverImage } from "../components/CoverEditor.jsx";
import AvatarUploader from "../components/AvatarUploader.jsx";
import Composer from "../components/Composer.jsx";
import { Choice, Menu, Switch } from "../components/Controls.jsx";
import { SettingsIcon } from "../components/Icons.jsx";
import Modal from "../components/Modal.jsx";
import PostList from "../components/PostList.jsx";
import { useReport } from "../components/Report.jsx";
import { useToast } from "../components/Toast.jsx";
import { usePostList } from "../hooks/usePostList.js";
import CommunityDevelopment from "../components/CommunityDevelopment.jsx";
import StoriesBar from "../components/stories/StoriesBar.jsx";
import ScheduledPosts from "../components/ScheduledPosts.jsx";
import { KindBadge, membersText } from "./CommunitiesPage.jsx";
import UserName from "../components/UserName.jsx";

const ROLE_LABELS = { owner: "владелец", admin: "администратор" };

function EditCommunityForm({ community, onSaved, onCancel }) {
  const [form, setForm] = useState({ name: community.name, description: community.description, theme:community.theme||"default", rules:community.rules||"" });
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setSaving(true);
    try {
      onSaved(
        await api.updateCommunity(community.slug, {
          name: form.name.trim(),
          description: form.description.trim(),
          theme:form.theme, rules:form.rules.trim(),
        })
      );
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  }

  return (
    <form className="edit-form" onSubmit={submit}>
      <label className="field">
        <span className="field-label">Название</span>
        <input className="input" required maxLength={64} value={form.name} onChange={set("name")} />
      </label>
      <label className="field">
        <span className="field-label">Описание</span>
        <textarea className="textarea" rows={3} maxLength={1000} value={form.description} onChange={set("description")} />
      </label>
      <label className="field"><span className="field-label">Оформление пространства</span><select className="input" value={form.theme} onChange={set("theme")}>{[["default","Как в соцсети"],["ocean","Океан"],["garden","Сад"],["sunset","Закат"],["night","Ночное небо"],["rose","Розовый сад"]].map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
      <label className="field"><span className="field-label">Правила сообщества</span><textarea className="textarea" maxLength={4000} rows={5} value={form.rules} onChange={set("rules")}/></label>
      {error && <div className="alert alert-error">{error}</div>}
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

function MembersTab({ community, onChanged }) {
  const { me } = useAuth();
  const toast = useToast();
  const [members, setMembers] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [more, setMore] = useState(false);
  const myRole = community.my_role;

  const load = useCallback(() => {
    api
      .communityMembers(community.slug)
      .then((items) => { setMembers(items); setMore(items.length === 100); setError(null); })
      .catch((e) => setError(e.message));
  }, [community.slug, toast]);
  useEffect(load, [load]);

  async function act(fn, done) {
    if (busy) return;
    setBusy(true);
    try {
      await fn();
      groupsChanged();
      onChanged(await api.community(community.slug));
      toast(done);
      load();
    } catch (e) { toast(e.message); }
    finally { setBusy(false); }
  }

  async function loadMore() {
    if (busy) return;
    setBusy(true);
    try {
      const items = await api.communityMembers(community.slug, members.length);
      setMembers((prev) => [...prev, ...items]);
      setMore(items.length === 100);
      setError(null);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  if (!members) return error
    ? <div className="card card-pad"><p className="alert alert-error">{error}</p><button className="btn btn-soft" onClick={load}>Повторить</button></div>
    : <div className="spinner" />;

  return (
    <section className={`card community-space space-${community.theme||"default"}`}>
      <ul className="member-list">
        {members.map(({ user, role }) => {
          const isMe = user.id === me.id;
          const canSetRole = myRole === "owner" && role !== "owner";
          const canRemove =
            !isMe && role !== "owner" && (myRole === "owner" || (myRole === "admin" && role === "member"));
          return (
            <li key={user.id} className="member">
              <Link to={`/u/${user.username}`} className="member-user">
                <Avatar user={user} size={40} />
                <div>
                  <div className="name"><UserName user={user} /></div>
                  <div className="handle">
                    @{user.username}
                    {ROLE_LABELS[role] && <span className="role-badge">{ROLE_LABELS[role]}</span>}
                  </div>
                </div>
              </Link>
              <div className="member-actions">
                {canSetRole && (
                  <button
                    className="btn btn-ghost btn-sm"
                    disabled={busy}
                    onClick={() =>
                      act(
                        () => api.setCommunityRole(community.slug, user.username, role === "admin" ? "member" : "admin"),
                        role === "admin" ? "Права администратора сняты" : "Назначен администратором"
                      )
                    }
                  >
                    {role === "admin" ? "Снять админа" : "Сделать админом"}
                  </button>
                )}
                {myRole === "owner" && role === "admin" && (
                  <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => {
                    const answer = window.prompt(`Передать группу @${user.username}? Вы останетесь администратором и потеряете права владельца. Введите адрес группы «${community.slug}».`);
                    if (answer?.trim().toLowerCase() !== community.slug) return;
                    act(() => api.transferCommunity(community.slug, user.username), "Владелец изменён");
                  }}>Передать владение</button>
                )}
                {canRemove && (
                  <button
                    className="btn btn-ghost btn-sm danger-text"
                    disabled={busy}
                    onClick={() =>
                      window.confirm(`Исключить ${user.display_name}?`) &&
                      act(() => api.removeCommunityMember(community.slug, user.username), "Участник исключён")
                    }
                  >
                    Исключить
                  </button>
                )}
              </div>
            </li>
          );
        })}
      </ul>
      {error && <p className="alert alert-error">{error}</p>}
      {more && <button className="btn btn-soft" disabled={busy} onClick={loadMore}>{busy ? "Загружаем…" : "Ещё участники"}</button>}
    </section>
  );
}

// Настройки группы: мои (показывать в ленте) и для админов (комментарии, удаление)
function CommunitySettingsModal({ community, onClose, onChanged }) {
  const { me } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const isAdmin = community.my_role === "owner" || community.my_role === "admin";

  const isForum = community.kind === "forum";
  const canDelete = community.my_role === "owner" || (isForum && ["moderator", "admin"].includes(me.role));

  async function run(fn, done) {
    try {
      const result = await fn();
      if (result) onChanged(result);
      if (done) toast(done);
    } catch (e) {
      toast(e.message);
    }
  }

  return (
    <Modal title="Настройки группы" onClose={onClose}>
      <div className="group-info">
        {community.my_role && (
          <Switch
            label="Показывать записи в моей ленте"
            hint="Можно скрыть из ленты, оставаясь участником."
            checked={community.show_in_feed}
            onChange={(v) => run(() => api.communitySettings(community.slug, { show_in_feed: v }), "Сохранено")}
          />
        )}
        {isAdmin && (
          <Choice
            label="Кто может комментировать"
            value={community.comments_policy}
            options={[["everyone", "Все"], ["members", "Участники"], ["nobody", "Никто"]]}
            onChange={(v) => run(() => api.updateCommunity(community.slug, { comments_policy: v }), "Сохранено")}
          />
        )}
        {canDelete && (
          <button
            className="btn btn-soft danger-text self-start"
            onClick={() => {
              const answer = window.prompt(`Удалить ${isForum ? "форум" : "группу"} со всеми записями? Введите его адрес «${community.slug}» для подтверждения.`);
              if (answer?.trim().toLowerCase() !== community.slug) return;
              api
                .deleteCommunity(community.slug)
                .then(() => {
                  groupsChanged();
                  toast(isForum ? "Форум удалён" : "Группа удалена");
                  navigate(isForum ? "/?tab=forums" : "/communities", { replace: true });
                })
                .catch((e) => toast(e.message));
            }}
          >
            {isForum ? "Удалить форум" : "Удалить группу"}
          </button>
        )}
      </div>
    </Modal>
  );
}

export default function CommunityPage() {
  const { me } = useAuth();
  const { slug } = useParams();
  const toast = useToast();
  const report = useReport();
  const [community, setCommunity] = useState(null);
  const [notFound, setNotFound] = useState(false);
  const [loadError, setLoadError] = useState(null);
  const [retry, setRetry] = useState(0);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState("posts");
  const [showSettings, setShowSettings] = useState(false);
  const list = usePostList((startFrom) => api.communityPosts(slug, startFrom), [slug]);

  useEffect(() => {
    let alive = true;
    setCommunity(null);
    setNotFound(false);
    setLoadError(null);
    setEditing(false);
    setTab("posts");
    api
      .community(slug)
      .then((c) => alive && setCommunity(c))
      .catch((e) => alive && (e.status === 404 ? setNotFound(true) : setLoadError(e.message)));
    return () => {
      alive = false;
    };
  }, [slug, retry]);

  async function toggleJoin() {
    setBusy(true);
    try {
      setCommunity(await (community.my_role ? api.leaveCommunity(slug) : api.joinCommunity(slug)));
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (notFound) {
    return (
      <div className="card empty">
        <h3>Группа не найдена</h3>
        <p>
          <Link to="/communities">К списку групп</Link>
        </p>
      </div>
    );
  }
  if (loadError) return <div className="card card-pad">
    <p className="alert alert-error">{loadError}</p>
    <button className="btn btn-soft" onClick={() => setRetry((value) => value + 1)}>Повторить загрузку</button>
  </div>;
  if (!community) return <div className="spinner" />;

  const isAdmin = community.my_role === "owner" || community.my_role === "admin";
  const asUser = { avatar_url: community.avatar_url, display_name: community.name };
  const isChannel = community.kind === "channel";

  return (
    <>
      <section className={`card community-space space-${community.theme||"default"}`}>
        <div className={`profile-cover ${community.cover_url ? "has-img" : ""}`}>
          {community.cover_url && <CoverImage src={community.cover_url} debug={isAdmin} />}
          {isAdmin && editing && <CoverEditor hasCover={!!community.cover_url} onChanged={setCommunity}
            upload={(file) => api.uploadCommunityCover(slug, file)} removeCover={() => api.deleteCommunityCover(slug)} />}
        </div>
        <div className="profile-body">
          <div className="profile-top">
            <AvatarUploader
              user={asUser}
              disabled={!isAdmin}
              upload={(file) => api.uploadCommunityAvatar(slug, file)}
              onUploaded={setCommunity}
            />
            <div className="row-gap">
              {isAdmin && !editing && (
                <button className="btn btn-soft" onClick={() => setEditing(true)}>
                  Редактировать
                </button>
              )}
              {(community.my_role || (community.kind === "forum" && ["moderator", "admin"].includes(me.role))) && (
                <button
                  className="btn btn-soft icon-btn btn-round"
                  onClick={() => setShowSettings(true)}
                  title="Настройки группы"
                  aria-label="Настройки группы"
                >
                  <SettingsIcon size={18} />
                </button>
              )}
              {community.my_role === "owner" ? (
                <span className="btn btn-soft is-static">Вы владелец</span>
              ) : (
                <button
                  className={`btn ${community.my_role ? "btn-soft" : "btn-primary"}`}
                  onClick={toggleJoin}
                  disabled={busy}
                >
                  {community.my_role
                    ? isChannel ? "Отписаться" : "Выйти из группы"
                    : isChannel ? "Подписаться" : "Вступить"}
                </button>
              )}
              {community.my_role !== "owner" && (
                <Menu label="Действия" items={[{ label: "Пожаловаться", onClick: () => report("community", community.id) }]} />
              )}
            </div>
          </div>

          {editing ? (
            <EditCommunityForm
              community={community}
              onSaved={(c) => {
                setCommunity(c);
                setEditing(false);
                toast("Сохранено");
              }}
              onCancel={() => setEditing(false)}
            />
          ) : (
            <>
              <div className="profile-name">
                <h1>{community.name}</h1>
                <span className="muted">
                  @{community.slug} · <KindBadge kind={community.kind} />
                </span>
              </div>
              <p className="muted small">{isChannel ? "Канал: записи публикуют владелец и администраторы." : community.kind === "forum" ? "Форум для обсуждений участников." : "Открытая группа: записи публикуют все участники."} Записи видны всем пользователям.</p>
              {community.description && <p className="profile-bio"><MentionText text={community.description} /></p>}
            </>
          )}
          <div className="stats">
            <button className="stat stat-btn" onClick={() => setTab("members")}>
              <b>{community.members_count}</b>
              <span>{membersText(community.members_count, community.kind).replace(/^\d+ /, "")}</span>
            </button>
          </div>
        </div>
      </section>

      {community.my_role&&<StoriesBar key={community.id} community={community}/>}
      <div className="tabs card community-tabs" role="tablist" aria-label="Разделы сообщества">
        {[
          ["posts", community.kind === "forum" ? "Темы" : "Записи"],
          ["about", "О пространстве"],
          ["members", isChannel ? "Подписчики" : "Участники"],
          ...(isAdmin ? [["scheduled", "Отложенные"], ["development", "Развитие"]] : []),
        ].map(([key,label]) => <button key={key} role="tab" aria-selected={tab===key} className={`tab ${tab===key?"active":""}`} onClick={()=>setTab(key)}>{label}</button>)}
      </div>

      {showSettings && (
        <CommunitySettingsModal
          community={community}
          onClose={() => setShowSettings(false)}
          onChanged={setCommunity}
        />
      )}

      {tab === "development"&&isAdmin ? <CommunityDevelopment slug={community.slug}/> : tab === "about" ? <section className={`card card-pad community-space space-${community.theme||"default"}`}><h2>О пространстве</h2><p className="pre-wrap">{community.description||"Описание пока не добавлено."}</p><h3>Правила</h3><p className="pre-wrap">{community.rules||"Правила пока не добавлены."}</p><p className="muted">{community.members_count} участников · @{community.slug}</p>{isAdmin&&<button className="btn btn-soft" onClick={()=>{setTab("posts");setEditing(true);}}>Изменить оформление и правила</button>}</section> : tab==="scheduled"&&isAdmin ? <ScheduledPosts communityId={community.id}/> : tab === "members" ? (
        <MembersTab key={community.id} community={community} onChanged={setCommunity} />
      ) : (
        <>
          {community.can_post && (
            <Composer
              communityAdmin={isAdmin}
              communityId={community.id}
              avatarUser={isChannel ? asUser : undefined}
              placeholder={community.kind === "forum" ? "Начать обсуждение…" : isChannel ? "Новая публикация в канале" : "Написать в группу…"}
              onCreated={(post) => list.setItems((prev) => [post, ...prev])}
            />
          )}
          {!community.my_role && !isChannel && (
            <div className="card card-pad muted center">Вступите в группу, чтобы писать на её стене.</div>
          )}
          <PostList
            list={list}
            viewSource="community"
            empty={
              <div className="card empty">
                <h3>Записей пока нет</h3>
                <p>{community.can_post ? "Опубликуйте первую запись." : "Здесь появятся записи группы."}</p>
              </div>
            }
          />
        </>
      )}
    </>
  );
}
