import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../../api.js";
import { useAuth } from "../../auth.jsx";
import { lastSeenText } from "../../utils.js";
import AvatarUploader from "../AvatarUploader.jsx";
import Avatar from "../Avatar.jsx";
import { Switch } from "../Controls.jsx";
import Modal from "../Modal.jsx";
import PresenceAvatar from "../PresenceAvatar.jsx";
import { useToast } from "../Toast.jsx";
import UserPicker from "../UserPicker.jsx";
import UserName from "../UserName.jsx";

const ROLE_LABELS = { owner: "владелец", admin: "администратор" };

// «Без звука» — личная настройка чата, другие участники её не видят
function MuteSwitch({ conversation, onChanged }) {
  const toast = useToast();
  return (
    <Switch
      label="Без звука"
      hint="Чат не попадает в счётчик непрочитанных и не присылает всплывающих уведомлений."
      checked={conversation.muted}
      onChange={async (muted) => {
        try {
          onChanged(await api.conversationSettings(conversation.id, { muted }));
        } catch (e) {
          toast(e.message);
        }
      }}
    />
  );
}

// Настройки личного диалога: без звука, профиль, блокировка
export function DirectSettingsModal({ conversation, onClose, onChanged, onMedia }) {
  const toast = useToast();
  const peer = conversation.peer;
  const [profile, setProfile] = useState(null);

  useEffect(() => {
    if (peer) api.profile(peer.username).then(setProfile).catch(() => {});
  }, [peer?.username]);

  async function toggleBlock() {
    const blocking = !profile.i_blocked;
    if (blocking && !window.confirm(`Заблокировать ${peer.display_name}? Он(а) не сможет вам писать.`)) return;
    try {
      await (blocking ? api.block(peer.username) : api.unblock(peer.username));
      setProfile(await api.profile(peer.username));
      onChanged(await api.conversation(conversation.id));
      toast(blocking ? "Пользователь заблокирован" : "Пользователь разблокирован");
    } catch (e) {
      toast(e.message);
    }
  }

  return (
    <Modal title="Настройки чата" onClose={onClose}>
      <div className="group-info">
        {peer && <Link to={`/u/${peer.username}`} className="member-user" onClick={onClose}>
          <Avatar user={peer} size={56} />
          <div>
            <div className="name"><UserName user={peer} /></div>
            <div className="handle">@{peer.username}</div>
          </div>
        </Link>}
        <button type="button" className="btn btn-soft self-start" onClick={onMedia}>Фото и видео чата</button>
        <MuteSwitch conversation={conversation} onChanged={onChanged} />
        {conversation.kind === "direct" && [
          ["block_voice", "Запретить входящие голосовые"],
          ["block_circle", "Запретить входящие видеокружочки"],
        ].map(([key, label]) => (
          <Switch key={key} label={label} checked={conversation[key]} onChange={async (value) => {
            try {
              const result = await api.conversationSettings(conversation.id, { muted: conversation.muted, [key]: value });
              if (result[key] !== value) {
                toast("Перезапустите бэкенд с новой версией Roost, чтобы сохранять эти настройки");
                return;
              }
              onChanged(result);
            } catch (e) { toast(e.message); }
          }} />
        ))}
        {profile && (
          <button
            className={`btn btn-soft self-start ${profile.i_blocked ? "" : "danger-text"}`}
            onClick={toggleBlock}
          >
            {profile.i_blocked ? "Разблокировать" : "Заблокировать"}
          </button>
        )}
      </div>
    </Modal>
  );
}

// Создание группового чата: название + участники
export function NewGroupModal({ onClose }) {
  const navigate = useNavigate();
  const { me } = useAuth();
  const [title, setTitle] = useState("");
  const [people, setPeople] = useState([]);
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const c = await api.createGroup(title.trim(), people.map((u) => u.username));
      onClose();
      navigate(`/messages/${c.id}`);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  }

  return (
    <Modal title="Новая группа" onClose={onClose}>
      <form className="edit-form" onSubmit={submit}>
        <label className="field">
          <span className="field-label">Название</span>
          <input
            className="input"
            required
            maxLength={64}
            autoFocus
            placeholder="Например, «Поход в горы»"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
        <div className="field">
          <span className="field-label">Участники</span>
          <UserPicker selected={people} onChange={setPeople} exclude={[me.id]} />
        </div>
        {error && <div className="alert alert-error">{error}</div>}
        <button className="btn btn-primary" disabled={saving || !title.trim()}>
          {saving ? "Создаём…" : people.length ? `Создать (${people.length + 1} участн.)` : "Создать"}
        </button>
      </form>
    </Modal>
  );
}

// Информация о группе: название, аватар, участники и права
export function GroupInfoModal({ conversation, onClose, onChanged, onLeft, onMedia }) {
  const { me } = useAuth();
  const toast = useToast();
  const [members, setMembers] = useState(null);
  const [title, setTitle] = useState(conversation.title || "");
  const [adding, setAdding] = useState([]);
  const myRole = conversation.my_role;
  const isAdmin = myRole === "owner" || myRole === "admin";
  const cid = conversation.id;

  const load = useCallback(() => {
    api
      .groupMembers(cid)
      .then(setMembers)
      .catch((e) => toast(e.message));
  }, [cid, toast]);
  useEffect(load, [load]);

  async function act(fn, done) {
    try {
      const result = await fn();
      if (done) toast(done);
      if (result && result.id === cid) onChanged(result);
      load();
      return true;
    } catch (e) {
      toast(e.message);
      return false;
    }
  }

  async function leave() {
    if (!window.confirm("Выйти из группы?")) return;
    if (await act(() => api.removeGroupMember(cid, me.id))) onLeft();
  }

  return (
    <Modal title="Группа" onClose={onClose}>
      <div className="group-info">
        <div className="group-info-head">
          <AvatarUploader
            user={{ avatar_url: conversation.avatar_url, display_name: conversation.title }}
            size={72}
            disabled={!isAdmin}
            upload={(file) => api.uploadGroupAvatar(cid, file)}
            onUploaded={onChanged}
          />
          {isAdmin ? (
            <form
              className="row-gap grow"
              onSubmit={(e) => {
                e.preventDefault();
                if (title.trim() && title.trim() !== conversation.title) {
                  act(() => api.renameGroup(cid, title.trim()), "Название изменено");
                }
              }}
            >
              <input className="input" maxLength={64} value={title} onChange={(e) => setTitle(e.target.value)} />
              <button className="btn btn-soft" disabled={!title.trim() || title.trim() === conversation.title}>
                Сохранить
              </button>
            </form>
          ) : (
            <h3>{conversation.title}</h3>
          )}
        </div>

        <button type="button" className="btn btn-soft self-start" onClick={onMedia}>Фото и видео чата</button>
        <MuteSwitch conversation={conversation} onChanged={onChanged} />

        {isAdmin && (
          <div className="field">
            <span className="field-label">Добавить участников</span>
            <UserPicker
              selected={adding}
              onChange={setAdding}
              exclude={(members || []).map((m) => m.user.id)}
            />
            {adding.length > 0 && (
              <button
                className="btn btn-primary btn-sm self-start"
                onClick={async () => {
                  if (await act(() => api.addGroupMembers(cid, adding.map((u) => u.username)), "Участники добавлены")) {
                    setAdding([]);
                  }
                }}
              >
                Добавить ({adding.length})
              </button>
            )}
          </div>
        )}

        <div className="field-label">{members ? `Участники: ${members.length}` : "Участники"}</div>
        {!members && <div className="spinner" />}
        <ul className="member-list">
          {members?.map(({ user, role }) => {
            const isMe = user.id === me.id;
            const canSetRole = myRole === "owner" && role !== "owner";
            const canRemove =
              !isMe && role !== "owner" && (myRole === "owner" || (myRole === "admin" && role === "member"));
            return (
              <li key={user.id} className="member">
                <Link to={`/u/${user.username}`} className="member-user" onClick={onClose}>
                  <PresenceAvatar user={user} size={40} />
                  <div>
                    <div className="name">
                      <UserName user={user} /> {isMe && <span className="muted">(вы)</span>}
                    </div>
                    <div className="handle">
                      {lastSeenText(user)}
                      {ROLE_LABELS[role] && <span className="role-badge">{ROLE_LABELS[role]}</span>}
                    </div>
                  </div>
                </Link>
                <div className="member-actions">
                  {canSetRole && (
                    <button
                      className="btn btn-ghost btn-sm"
                      onClick={() =>
                        act(() => api.setGroupRole(cid, user.id, role === "admin" ? "member" : "admin"))
                      }
                    >
                      {role === "admin" ? "Снять админа" : "Сделать админом"}
                    </button>
                  )}
                  {canRemove && (
                    <button
                      className="btn btn-ghost btn-sm danger-text"
                      onClick={() =>
                        window.confirm(`Исключить ${user.display_name}?`) &&
                        act(() => api.removeGroupMember(cid, user.id), "Участник исключён")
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

        <button className="btn btn-ghost danger-text self-start" onClick={leave}>
          Выйти из группы
        </button>
      </div>
    </Modal>
  );
}
