import {useManagedGroups} from "../../hooks/useManagedGroups.js";
import {useAuth} from "../../auth.jsx";
import { useEffect, useRef, useState } from "react";
import { api } from "../../api.js";
import { AudienceSelect } from "../../audience.jsx";
import { useVideoUpload } from "../../hooks/useVideoUpload.js";
import { EDIT_STORY, openPhotoEditor } from "../PhotoEditor.jsx";
import { ImageIcon, VideoIcon } from "../Icons.jsx";
import Modal from "../Modal.jsx";
import { useToast } from "../Toast.jsx";

const MAX_PHOTO_MB = 10;

// Новая история: фото или видео до минуты, подпись и кто увидит.
export default function StoryCreator({ onClose, onCreated, community = null }) {
  const toast = useToast();
  const {me}=useAuth(),groups=useManagedGroups();
  const [publisher,setPublisher]=useState(community?String(community.id):"");
  const selectedGroup=publisher?groups.find(c=>String(c.id)===publisher)||(community&&String(community.id)===publisher?community:null):null;
  const input = useRef(null);
  const clip = useVideoUpload();
  const [photo, setPhoto] = useState(null); // {preview, status, media}
  const [photoError, setPhotoError] = useState(null);
  const [caption, setCaption] = useState("");
  const [audience, setAudience] = useState("followers");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);

  const preview = photo?.preview;
  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview]);

  async function pick(file) {
    if (!file) return;
    setError(null);
    setPhotoError(null);
    if (file.type.startsWith("video/")) {
      setPhoto(null);
      clip.add(file);
      return;
    }
    if (!file.type.startsWith("image/")) return setPhotoError("Подойдёт фото или видео");
    const edited = await openPhotoEditor(file, EDIT_STORY);
    if (!edited) return;
    file = edited;
    if (file.size > MAX_PHOTO_MB * 1024 * 1024) return setPhotoError(`Фото больше ${MAX_PHOTO_MB} МБ`);
    clip.clear();
    const item = { preview: URL.createObjectURL(file), status: "uploading" };
    setPhoto(item);
    api
      .uploadMedia(file)
      .then((media) => setPhoto((p) => (p?.preview === item.preview ? { ...p, status: "done", media } : p)))
      .catch((e) => {
        setPhoto((p) => (p?.preview === item.preview ? { ...p, status: "error" } : p));
        setPhotoError(e.message);
      });
  }

  const mediaId = photo?.status === "done" ? photo.media.id : clip.mediaId;
  const busy = photo?.status === "uploading" || clip.busy;
  const shownError = error || photoError || clip.error;

  async function publish() {
    if (!mediaId || sending) return;
    setSending(true);
    setError(null);
    try {
      if(publisher&&!selectedGroup)throw new Error("Сообщество больше недоступно. Выберите автора заново.");
      await api.createStory(mediaId, caption.trim(), audience, selectedGroup?.id||null);
      toast("История опубликована — через 24 часа перейдёт в архив");
      onCreated();
    } catch (e) {
      setError(e.message);
      setSending(false);
    }
  }

  const empty = !photo && !clip.video;

  return (
    <Modal title="Новая история" onClose={onClose}>
      <div className="story-create">
        <label className="field"><span className="field-label">От чьего имени</span><select className="input" value={publisher} disabled={sending} onChange={e=>setPublisher(e.target.value)}><option value="">Мой профиль · @{me.username}</option>{[...groups,...(community&&!groups.some(c=>c.id===community.id)?[community]:[])].map(c=><option key={c.id} value={String(c.id)}>{c.kind==="channel"?"Канал":"Группа"} · {c.name}</option>)}</select></label>
        <div
          className={`story-create-preview ${empty ? "is-empty" : ""}`}
          onClick={() => empty && input.current.click()}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            pick(e.dataTransfer.files[0]);
          }}
        >
          {empty && (
            <div className="story-create-pick">
              <div className="row-gap center">
                <ImageIcon size={26} />
                <VideoIcon size={26} />
              </div>
              <strong>Выберите фото или видео</strong>
              <span className="muted small">Видео — до одной минуты</span>
            </div>
          )}
          {photo && <img src={photo.preview} alt="" />}
          {clip.video && <video src={clip.video.preview} autoPlay muted loop playsInline />}
          {caption.trim() && !empty && <div className="story-caption">{caption}</div>}
          {busy && (
            <div className="story-create-busy">
              <span className="attach-spinner" />
              {clip.video?.status === "processing" ? "Сжимаем видео…" : "Загружаем…"}
            </div>
          )}
        </div>

        <input
          ref={input}
          type="file"
          accept="image/*,video/*"
          hidden
          onChange={(e) => {
            pick(e.target.files[0]);
            e.target.value = "";
          }}
        />

        {!empty && (
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => input.current.click()}>
            Выбрать другое
          </button>
        )}

        <input
          className="input"
          placeholder="Подпись (необязательно)"
          maxLength={300}
          value={caption}
          onChange={(e) => setCaption(e.target.value)}
        />
        {selectedGroup?<p className="muted small">Историю увидят участники и подписчики «{selectedGroup.name}». Архив доступен её администрации.</p>:<AudienceSelect value={audience} onChange={setAudience} />}
        <p className="muted small">
          История показывается 24 часа, затем сохраняется в архиве вместе с лайками и комментариями. Комментарии видны её зрителям; список просмотров — владельцу или администрации сообщества.
        </p>
        {shownError && <div className="alert alert-error">{shownError}</div>}

        <div className="row-gap end">
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Отмена
          </button>
          <button type="button" className="btn btn-primary" disabled={!mediaId || busy || sending} onClick={publish}>
            {sending ? "Публикуем…" : busy ? "Подождите…" : "Опубликовать"}
          </button>
        </div>
      </div>
    </Modal>
  );
}
