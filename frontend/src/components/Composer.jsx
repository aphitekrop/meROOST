import { Link } from "react-router-dom";
import { useToast } from "./Toast.jsx";
import PollEditor from "./PollEditor.jsx";
import { PollIcon } from "./Icons.jsx";
import { useManagedGroups } from "../hooks/useManagedGroups.js";
import MentionField from "./Mentions.jsx";
import { useRef, useState } from "react";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { AudienceSelect } from "../audience.jsx";
import { usePhotoUploads } from "../hooks/usePhotoUploads.js";
import { useVideoUpload } from "../hooks/useVideoUpload.js";
import AttachList from "./AttachList.jsx";
import { ExpressionPicker, ExpressionToggle, useInsertAtCursor } from "./ExpressionPicker.jsx";
import { Menu } from "./Controls.jsx";
import { CheckIcon } from "./Icons.jsx";
import Avatar from "./Avatar.jsx";
import { CloseIcon, ImageIcon, VideoIcon } from "./Icons.jsx";

const MAX_LENGTH = 4000;

// Поле «Что у вас нового?» над лентой, на своей стене и на стене сообщества
// (communityId). avatarUser — чей аватар показать слева (по умолчанию свой).
export default function Composer({ onCreated, communityId = null, placeholder, avatarUser, forum = false, choosePublisher = false, repostOfId = null, communityAdmin = false }) {
  const { me } = useAuth();
  const toast = useToast();
  const [schedule,setSchedule]=useState(false),[publishAt,setPublishAt]=useState(""),[asGroup,setAsGroup]=useState(false);
  const groups = useManagedGroups(choosePublisher);
  const [publisher, setPublisher] = useState("");
  const selectedGroup = choosePublisher ? groups.find(c => String(c.id) === publisher) : null;
  const publisherMissing = choosePublisher && publisher && !selectedGroup;
  const targetCommunity = communityId || selectedGroup?.id || null;
  const [commentsMembers, setCommentsMembers] = useState(false);
  const [repostsMembers, setRepostsMembers] = useState(false);
  const [anonymous, setAnonymous] = useState(false);
  const [text, setText] = useState("");
  const [title, setTitle] = useState("");
  const [pollEnabled,setPollEnabled]=useState(false),[pollQuestion,setPollQuestion]=useState(""),[pollOptions,setPollOptions]=useState(["",""]);
  const [pollMultiple,setPollMultiple]=useState(false);
  const cleanOptions=pollOptions.map(v=>v.trim());
  const pollValid=Boolean(pollQuestion.trim()&&cleanOptions.every(Boolean)&&new Set(cleanOptions.map(v=>v.replace(/\s+/g," ").toLocaleLowerCase())).size===cleanOptions.length);
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const fileInput = useRef(null);
  const uploads = usePhotoUploads(10);
  const clip = useVideoUpload();
  const videoInput = useRef(null);
  const [audience, setAudience] = useState("followers");
  // Одно видео без фото; в сообществе у него та же видимость, что у стены.
  const textarea = useRef(null);
  const [picker, setPicker] = useState(false);
  const pickerToggle = useRef(null);
  const insert = useInsertAtCursor(textarea, text, setText);

  const value = text.trim();
  const hasVideo = Boolean(clip.video);
  const mediaIds = hasVideo ? (clip.mediaId ? [clip.mediaId] : []) : uploads.mediaIds;
  const canSend = (forum ? title.trim() && value : value || mediaIds.length > 0 || repostOfId || (pollEnabled&&pollValid)) && (!pollEnabled||pollValid) && !publisherMissing && uploads.photos.every(p => p.status === "done") && !uploads.uploading && !clip.busy && (!hasVideo || Boolean(clip.mediaId)) && !sending;
  const error = sendError || uploads.error || clip.error;

  async function submit(e) {
    e?.preventDefault();
    if (!canSend) return;
    if(schedule && (!publishAt || !Number.isFinite(new Date(publishAt).getTime()))){setSendError("Выберите дату и время публикации");return;}
    setSending(true);
    setSendError(null);
    try {
      const publishOptions = {
        poll: pollEnabled?{multiple:pollMultiple,question:pollQuestion.trim(),options:cleanOptions}:null,
        as_community:Boolean(selectedGroup || (communityAdmin && asGroup)),
        comments_members_only:Boolean(targetCommunity && commentsMembers),
        reposts_members_only:Boolean(targetCommunity && repostsMembers),
      };
      const post = schedule && !forum ? await api.schedulePost({publish_at:new Date(publishAt).toISOString(),post:{text:value,title:title.trim(),media_ids:mediaIds,community_id:targetCommunity,audience:hasVideo&&!targetCommunity?audience:null,...publishOptions}}) : forum
        ? await api.createForum({ title: title.trim(), description: value, media_ids: mediaIds, anonymous })
        : await api.createPost(value, repostOfId, mediaIds, targetCommunity, hasVideo && !targetCommunity ? audience : null, title.trim(), publishOptions);
      uploads.clear();
      clip.clear();
      setText("");
      setTitle("");
      setPollMultiple(false);setPollEnabled(false);setPollQuestion("");setPollOptions(["",""]);
      if(schedule){toast("Запись запланирована");setSchedule(false);setPublishAt("");}else onCreated(post);
    } catch (err) {
      setSendError(err.message);
    } finally {
      setSending(false);
    }
  }

  return (
    <form
      className={`card card-pad composer ${dragOver ? "drag-over" : ""}`}
      onSubmit={submit}
      onDragOver={(e) => {
        if (e.dataTransfer.types.includes("Files")) {
          e.preventDefault();
          setDragOver(true);
        }
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragOver(false);
        if (hasVideo) {
          setSendError("Сначала уберите прикреплённое видео, чтобы добавить другой файл");
          return;
        }
        const files = [...e.dataTransfer.files];
        const vid = files.find((f) => f.type.startsWith("video/"));
        if (vid && !uploads.photos.length) clip.add(vid);
        else uploads.addFiles(files);
      }}
    >
      {!forum && <div className="composer-publisher">
        <Avatar user={selectedGroup ? { avatar_url: selectedGroup.avatar_url, display_name: selectedGroup.name } : avatarUser || me} size={40} />
        {choosePublisher && groups.length > 0 && <Menu className="publisher-picker" listClassName="publisher-list"
          label="От чьего имени опубликовать" focusItems disabled={sending} align="left" trigger={<span aria-hidden="true">▾</span>}
          items={[
            { id: "", name: "Мой профиль", hint: `@${me.username}`, user: me },
            ...groups.map(c => ({ id: String(c.id), name: c.name, hint: c.kind === "channel" ? "Канал" : "Группа",
              user: { avatar_url: c.avatar_url, display_name: c.name } })),
          ].map(item => ({
            key: item.id, label: item.name, checked: publisher === item.id,
            content: <><Avatar user={item.user} size={36} /><span className="publisher-option-text"><b>{item.name}</b><small>{item.hint}</small></span>
              {publisher === item.id && <CheckIcon size={18} />}</>,
            onClick: () => { setPublisher(item.id); setCommentsMembers(false); setRepostsMembers(false); },
          }))} />}
      </div>}
      <div className="composer-main">
        {publisherMissing && <p className="alert alert-error">Группа больше недоступна для публикации. Выберите отправителя заново.</p>}
        {selectedGroup && <p className="field-hint">Публикация от имени «{selectedGroup.name}» в её ленту</p>}
        <MentionField as="input"
          className="input composer-title"
          aria-label={forum ? "Название форума" : "Название записи"}
          placeholder={forum ? "Название форума" : "Название (необязательно)"}
          required={forum}
          value={title}
          maxLength={forum ? 64 : 120}
          onChange={(e) => setTitle(e.target.value)}
        />
        <MentionField
          ref={textarea}
          className="textarea"
          aria-label={forum ? "Описание форума" : undefined}
          placeholder={forum ? "Описание форума" : placeholder || "Что у вас нового?"}
          required={forum}
          value={text}
          maxLength={MAX_LENGTH}
          onChange={(e) => setText(e.target.value)}
          onPaste={(e) => {
            // Вставка скриншота из буфера обмена (Ctrl+V)
            if (e.clipboardData.files.length) {
              e.preventDefault();
              if (hasVideo) setSendError("Сначала уберите видео, чтобы прикрепить фото");
              else uploads.addFiles(e.clipboardData.files);
            }
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit(e);
          }}
        />

        <p className="field-hint">{"Форматирование: *курсив*, **жирный**, __подчёркнутый__, ~~зачёркнутый~~."}</p>
        {!forum&&pollEnabled&&<PollEditor multiple={pollMultiple} onMultiple={setPollMultiple} question={pollQuestion} options={pollOptions} onQuestion={setPollQuestion} onOptions={setPollOptions} onRemove={()=>setPollEnabled(false)}/>}
        <AttachList photos={uploads.photos} onRemove={uploads.remove} />
        {clip.video && (
          <div className="attach-video">
            <video src={clip.video.preview} muted playsInline preload="metadata" />
            <span className="attach-video-status">
              {clip.video.status === "uploading" && "Загружаем видео…"}
              {clip.video.status === "processing" && "Сжимаем видео…"}
              {clip.video.status === "done" && "Видео готово"}
              {clip.video.status === "error" && "Ошибка"}
            </span>
            {clip.busy && <span className="attach-spinner" />}
            <button type="button" className="attach-remove" onClick={clip.clear} aria-label="Убрать видео">
              <CloseIcon size={14} />
            </button>
          </div>
        )}
        {forum && <label className="row-gap forum-anonymous">
          <input type="checkbox" checked={anonymous} onChange={(e) => setAnonymous(e.target.checked)} />
          Скрыть имя автора форума
        </label>}
        {forum && anonymous && <p className="small muted">В чате сообщения будут подписаны вашим именем.</p>}
        {hasVideo && !forum && !targetCommunity && (
          <div className="composer-audience">
            <AudienceSelect value={audience} onChange={setAudience} />
            <span className="muted small">Видео видят только свои, в рекомендации оно не попадает</span>
          </div>
        )}
        {hasVideo && targetCommunity && <p className="field-hint">Видео будет доступно вместе с записью открытого сообщества. До 1 минуты, до 100 МБ; без фото.</p>}
        {targetCommunity && <div className="group-post-permissions">
          <label><input type="checkbox" checked={commentsMembers} onChange={(e) => setCommentsMembers(e.target.checked)} /> Комментарии только для участников</label>
          <label><input type="checkbox" checked={repostsMembers} onChange={(e) => setRepostsMembers(e.target.checked)} /> Репосты только для участников</label>
        </div>}
        {communityAdmin && <label className="row-gap"><input type="checkbox" checked={asGroup} onChange={e=>setAsGroup(e.target.checked)}/> От имени сообщества</label>}
        {!forum && !repostOfId && (!communityId || communityAdmin) && <div className="composer-schedule"><label className="row-gap"><input type="checkbox" checked={schedule} onChange={e=>setSchedule(e.target.checked)}/> Отложить публикацию</label>{schedule&&<label className="field">Дата и время на этом устройстве<input className="input" type="datetime-local" required value={publishAt} onChange={e=>setPublishAt(e.target.value)}/></label>}{!targetCommunity&&<Link to="/scheduled-posts">Мои отложенные записи</Link>}</div>}
        {error && <div className="alert alert-error">{error}</div>}

        <div className="composer-foot">
          <div className="composer-tools">
            <button
              type="button"
              className="action"
              onClick={() => fileInput.current.click()}
              disabled={uploads.full || hasVideo}
              title="Прикрепить фото или GIF"
            >
              <ImageIcon size={18} /> <span className="action-label">Фото / GIF</span>
            </button>
            <button
              type="button"
              className="action"
              onClick={() => videoInput.current.click()}
              disabled={hasVideo || uploads.photos.length > 0}
              title={targetCommunity ? "Видео до минуты — видно вместе с записью сообщества" : "Видео до минуты"}
            >
              <VideoIcon size={18} /> <span className="action-label">Видео</span>
            </button>
            {!forum&&<button type="button" className="action" aria-label="Добавить опрос" title="Анонимный опрос" aria-pressed={pollEnabled} onClick={()=>setPollEnabled(!pollEnabled)}><PollIcon size={18}/><span className="action-label">Опрос</span></button>}
            <ExpressionToggle ref={pickerToggle} open={picker} onClick={() => setPicker((v) => !v)} />
            {picker && <ExpressionPicker anchorRef={pickerToggle} preferBelow gifs={false} onEmoji={insert} onClose={() => setPicker(false)} />}
            <input
              ref={fileInput}
              type="file"
              accept="image/*"
              multiple
              hidden
              onChange={(e) => {
                uploads.addFiles(e.target.files);
                e.target.value = ""; // чтобы можно было выбрать тот же файл ещё раз
              }}
            />
            <input
              ref={videoInput}
              type="file"
              accept="video/*"
              hidden
              onChange={(e) => {
                clip.add(e.target.files[0]);
                e.target.value = "";
              }}
            />
            <span className="muted composer-hint">
              {text.length > MAX_LENGTH - 500 ? `${text.length} / ${MAX_LENGTH}` : "Ctrl+Enter — опубликовать"}
            </span>
          </div>
          <button className="btn btn-primary" disabled={!canSend}>
            {sending ? "Публикуем…" : uploads.uploading ? "Загружаем фото…" : clip.busy ? "Готовим видео…" : schedule ? "Запланировать" : "Опубликовать"}
          </button>
        </div>
      </div>
    </form>
  );
}
