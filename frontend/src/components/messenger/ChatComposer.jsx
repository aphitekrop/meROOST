import MentionField from "../Mentions.jsx";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "../../api.js";
import { usePhotoUploads } from "../../hooks/usePhotoUploads.js";
import { MAX_SECONDS, recordingSupported, useRecorder } from "../../hooks/useRecorder.js";
import { useVideoUpload, waitUntilReady } from "../../hooks/useVideoUpload.js";
import { send as sendRealtime } from "../../realtime.js";
import AttachList from "../AttachList.jsx";
import { formatDuration } from "../chat-media/useRestorable.js";
import { ExpressionPicker, ExpressionToggle, useInsertAtCursor } from "../ExpressionPicker.jsx";
import { OPEN_STICKERS_EVENT } from "../StickerPacks.jsx";
import { CheckIcon, CircleVideoIcon, CloseIcon, ImageIcon, LockIcon, MicIcon, SendIcon, TrashIcon } from "../Icons.jsx";

const TYPING_THROTTLE_MS = 3000;
const HOLD_MS = 220; // дольше — начинаем запись; короче — переключаем «голос ↔ кружок»
const CANCEL_PX = 90; // увести палец влево — отмена
const LOCK_PX = 70; // вверх — запись «без рук»
const MODE_KEY = "roost.recordMode";

function readMode() {
  try {
    return localStorage.getItem(MODE_KEY) === "circle" ? "circle" : "voice";
  } catch {
    return "voice";
  }
}

// Живое превью камеры, пока пишется «кружочек»
function CirclePreview({ stream, seconds }) {
  const ref = useRef(null);
  useEffect(() => {
    if (ref.current && stream) ref.current.srcObject = stream;
  }, [stream]);
  const R = 48;
  const C = 2 * Math.PI * R;
  return (
    <div className="circle-rec" aria-hidden="true">
      <div className="circle-rec-inner">
        <video ref={ref} autoPlay muted playsInline />
        <svg viewBox="0 0 100 100">
          <circle cx="50" cy="50" r={R} strokeDasharray={C} strokeDashoffset={C * (1 - seconds / MAX_SECONDS.circle)} />
        </svg>
      </div>
    </div>
  );
}

// Поле ввода сообщения. Enter — отправить, Shift+Enter — новая строка.
// Когда поле пустое, справа кнопка записи: удерживать — голосовое (или «кружочек»),
// короткое нажатие — переключить голосовое ↔ кружочек. Влево — отмена, вверх — без рук.
// secret — секретный чат: только текст, эмодзи и GIF, всё шифруется на устройстве.
// editing — правка своего сообщения: {message, text}; onEdited(message) / onCancelEdit().
export default function ChatComposer({
  conversationId,
  onSent,
  onError,
  secret = null,
  editing = null,
  reply = null,
  replyPreview,
  onCancelReply,
  canSendVoice = true,
  canSendCircle = true,
  onEdited,
  onCancelEdit,
}) {
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const textarea = useRef(null);
  const fileInput = useRef(null);
  const lastTypingSent = useRef(0);
  const uploads = usePhotoUploads(10);
  const clip = useVideoUpload();
  const [picker, setPicker] = useState(false);
  const [pickerTab, setPickerTab] = useState("emoji");
  const [preferredPack, setPreferredPack] = useState(null);
  const pickerToggle = useRef(null);
  const insert = useInsertAtCursor(textarea, text, setText);
  const [preferredMode, setMode] = useState(readMode);
  const draft = useRef(null); // что было в поле до начала правки

  const editingId = editing?.message.id;
  useEffect(() => {
    if (!editingId) return;
    setText((current) => {
      if (draft.current === null) draft.current = current;
      return editing.text;
    });
    requestAnimationFrame(() => {
      autoGrow();
      textarea.current?.focus();
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [editingId]);

  function finishEdit() {
    setText(draft.current ?? "");
    draft.current = null;
    requestAnimationFrame(autoGrow);
  }
  const [locked, setLocked] = useState(false);
  const [drag, setDrag] = useState({ x: 0, y: 0 });
  const [outgoing, setOutgoing] = useState(0); // сколько записей сейчас отправляется
  const press = useRef(null);
  const [recordError, setRecordError] = useState("");
  useEffect(() => () => clearTimeout(press.current?.timer), []);

  function sendChatMessage(text, mediaIds = [], gif = null, cipher = null, stickerId = null) {
    return api.sendMessage(conversationId, text, mediaIds, gif, cipher, stickerId, reply?.id);
  }

  const recorder = useRecorder(async (blob, kind) => {
    setRecordError("");
    setOutgoing((n) => n + 1);
    try {
      let media;
      if (kind === "voice") media = await api.uploadVoice(blob);
      else media = await waitUntilReady(await api.uploadVideo(blob, "circle"));
      onSent(await sendChatMessage("", [media.id]));
    } catch (err) {
      setRecordError(err.message);
    } finally {
      setOutgoing((n) => n - 1);
    }
  });
  const recording = recorder.state !== "idle";

  useEffect(() => {
    if (recorder.error) {
      setRecordError(recorder.error);
      recorder.setError(null);
    }
  }, [recorder.error, recorder]);

  const value = text.trim();
  const hasVideo = Boolean(clip.video);
  const mediaIds = hasVideo ? (clip.mediaId ? [clip.mediaId] : []) : uploads.mediaIds;
  const busy = uploads.uploading || clip.busy;
  const canSend = (value || mediaIds.length > 0) && !busy && !sending;
  const mode = canSendVoice && canSendCircle ? preferredMode : canSendVoice ? "voice" : "circle";
  const showRecord = (canSendVoice || canSendCircle) && !editing && !secret && !value && !uploads.photos.length && !hasVideo;

  function autoGrow() {
    const el = textarea.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 140)}px`;
  }

  useLayoutEffect(autoGrow, [text, editingId, recording]);

  function onChange(e) {
    setText(e.target.value);
    // Сообщаем собеседнику «печатает…», но не чаще раза в 3 секунды
    const now = Date.now();
    if (e.target.value && now - lastTypingSent.current > TYPING_THROTTLE_MS) {
      lastTypingSent.current = now;
      sendRealtime({ type: "typing", conversation_id: conversationId });
    }
  }

  function addFiles(files) {
    const list = [...files];
    const video = list.find((f) => f.type.startsWith("video/"));
    if (video && !uploads.photos.length) clip.add(video);
    else uploads.addFiles(list);
  }

  async function submit(e) {
    e?.preventDefault();
    if (editing) {
      if (!value || sending) return;
      setSending(true);
      try {
        const body = secret ? { secret: await secret.encrypt({ t: value }) } : { text: value };
        const message = await api.editMessage(conversationId, editing.message.id, body);
        finishEdit();
        onEdited(message);
      } catch (err) {
        onError(err.message);
      } finally {
        setSending(false);
      }
      return;
    }
    if (!canSend) return;
    setSending(true);
    try {
      const message = secret
        ? await sendChatMessage("", [], null, await secret.encrypt({ t: value }))
        : await sendChatMessage(value, mediaIds);
      setText("");
      uploads.clear();
      clip.clear();
      lastTypingSent.current = 0;
      onSent(message);
    } catch (err) {
      onError(err.message);
    } finally {
      setSending(false);
    }
  }

  async function sendGif(gif) {
    setPicker(false);
    try {
      onSent(
        secret
          ? await sendChatMessage("", [], null, await secret.encrypt({ g: gif }))
          : await sendChatMessage("", [], gif)
      );
    } catch (err) {
      onError(err.message);
    }
  }

  useEffect(() => {
    if (secret || editing) return;
    function openStickers(event) {
      setPickerTab("stickers");
      setPreferredPack(event.detail);
      setPicker(true);
    }
    window.addEventListener(OPEN_STICKERS_EVENT, openStickers);
    return () => window.removeEventListener(OPEN_STICKERS_EVENT, openStickers);
  }, [secret, editing]);

  async function sendSticker(id) {
    try {
      const message = await sendChatMessage("", [], null, null, id);
      onSent(message);
      setPicker(false);
      setPreferredPack(null);
      return true;
    } catch (e) {
      onError(e.message);
      return false;
    }
  }

  // ----- Кнопка записи -----
  function onRecordDown(e) {
    if (recording || e.button !== 0) return;
    setRecordError("");
    if (!recordingSupported()) {
      recorder.start(mode);
      return;
    }
    e.currentTarget.setPointerCapture?.(e.pointerId);
    const p = { x: e.clientX, y: e.clientY, started: false };
    p.timer = setTimeout(async () => {
      p.started = true;
      setLocked(false);
      setDrag({ x: 0, y: 0 });
      const result = await recorder.start(mode);
      if (result === "locked") setLocked(true);
    }, HOLD_MS);
    press.current = p;
  }

  function onRecordMove(e) {
    const p = press.current;
    if (!p?.started || locked) return;
    const dx = Math.min(0, e.clientX - p.x);
    const dy = Math.min(0, e.clientY - p.y);
    setDrag({ x: dx, y: dy });
    if (dx < -CANCEL_PX) {
      press.current = null;
      recorder.stop(false);
    } else if (dy < -LOCK_PX) {
      press.current = null;
      setLocked(true);
      setDrag({ x: 0, y: 0 });
    }
  }

  function onRecordUp() {
    const p = press.current;
    press.current = null;
    if (!p) return;
    clearTimeout(p.timer);
    if (!p.started) {
      if (!canSendVoice || !canSendCircle) return;
      // Короткое нажатие — сменить режим
      const next = mode === "voice" ? "circle" : "voice";
      setMode(next);
      try {
        localStorage.setItem(MODE_KEY, next);
      } catch {
        /* не страшно */
      }
      return;
    }
    if (!locked) recorder.stop(true);
  }

  function onRecordCancel() {
    const p = press.current;
    press.current = null;
    if (!p) return;
    clearTimeout(p.timer);
    if (p.started) setLocked(true);
  }

  const recordTitle =
    canSendVoice !== canSendCircle
      ? mode === "voice" ? "Удерживайте для голосового сообщения" : "Удерживайте для видеокружочка"
      : mode === "voice"
      ? "Удерживайте — голосовое. Нажмите — переключить на видеосообщение"
      : "Удерживайте — видеосообщение. Нажмите — переключить на голосовое";

  return (
    <form className={`chat-composer ${editing ? "chat-composer-editing" : ""}`} onSubmit={submit}>
      {reply && !editing && <div className="edit-bar">
        <span className="edit-bar-text">
          <strong>Ответ для {reply.sender?.display_name || "пользователя"}</strong>
          <span>{replyPreview}</span>
        </span>
        <button type="button" className="btn btn-ghost btn-sm" onClick={onCancelReply} aria-label="Отменить ответ">
          <CloseIcon size={16} />
        </button>
      </div>}
      {editing && (
        <div className="edit-bar">
          <span className="edit-bar-text">
            <strong>Редактирование</strong>
            <span>{editing.text}</span>
          </span>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => {
              finishEdit();
              onCancelEdit();
            }}
            aria-label="Отменить правку"
          >
            <CloseIcon size={16} />
          </button>
        </div>
      )}
      {picker && <ExpressionPicker anchorRef={pickerToggle} initialTab={pickerTab} onTabChange={setPickerTab}
        preferredPack={preferredPack} onEmoji={insert} onGif={sendGif} onSticker={secret || editing ? undefined : sendSticker} onClose={() => { setPicker(false); setPreferredPack(null); }} />}
      {recording && recorder.kind === "circle" && <CirclePreview stream={recorder.stream} seconds={recorder.seconds} />}
      <AttachList photos={uploads.photos} onRemove={uploads.remove} small />
      {clip.video && (
        <div className="attach-video attach-video-sm">
          <video src={clip.video.preview} muted playsInline preload="metadata" />
          <span className="attach-video-status">
            {clip.video.status === "uploading" && "Загружаем…"}
            {clip.video.status === "processing" && "Сжимаем…"}
            {clip.video.status === "done" && "Готово"}
            {clip.video.status === "error" && "Ошибка"}
          </span>
          {clip.busy && <span className="attach-spinner" />}
          <button type="button" className="attach-remove" onClick={clip.clear} aria-label="Убрать видео">
            <CloseIcon size={14} />
          </button>
        </div>
      )}
      {(uploads.error || clip.error) && <div className="alert alert-error">{uploads.error || clip.error}</div>}
      {outgoing > 0 && <div className="chat-outgoing muted small"><span className="dot-pulse" /> Отправляем запись…</div>}

      {recordError && <p className="alert alert-error record-error" role="alert">{recordError}</p>}
      <div className="chat-composer-row">
        {recording ? (
          <div className={`rec-bar ${locked ? "locked" : ""}`}>
            {locked && (
              <button type="button" className="action" onClick={() => recorder.stop(false)} aria-label="Удалить запись">
                <TrashIcon size={20} />
              </button>
            )}
            <span className="rec-dot" />
            <span className="rec-time">{recorder.state === "starting" ? "…" : formatDuration(recorder.seconds)}</span>
            {!locked ? (
              <span className="rec-hint" style={{ transform: `translateX(${drag.x}px)`, opacity: 1 + drag.x / CANCEL_PX }}>
                ‹ Влево — отмена
              </span>
            ) : (
              <span className="rec-hint muted">{recorder.kind === "circle" ? "Видеосообщение" : "Голосовое"}</span>
            )}
          </div>
        ) : (
          <>
            {!secret && !editing && <button
              type="button"
              className="action"
              onClick={() => fileInput.current.click()}
              disabled={uploads.full || hasVideo}
              title="Фото или видео"
              aria-label="Прикрепить фото или видео"
            >
              <ImageIcon size={20} />
            </button>}
            <input
              ref={fileInput}
              type="file"
              accept="image/*,video/*"
              multiple
              hidden
              onChange={(e) => {
                addFiles(e.target.files);
                e.target.value = "";
              }}
            />
            <MentionField
              ref={textarea}
              className="textarea chat-input"
              rows={1}
              placeholder={secret ? "Секретное сообщение" : "Сообщение"}
              value={text}
              maxLength={4000}
              onChange={onChange}
              onPaste={(e) => {
                if (e.clipboardData.files.length && !secret) {
                  e.preventDefault();
                  addFiles(e.clipboardData.files);
                }
              }}
              onKeyDown={(e) => {
                // На телефоне (нет физической клавиатуры) Enter переносит строку, отправка кнопкой
                const touchOnly = window.matchMedia("(hover: none) and (pointer: coarse)").matches;
                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing && !touchOnly) submit(e);
                if (e.key === "Escape" && editing) {
                  finishEdit();
                  onCancelEdit();
                }
              }}
            />
            <span className="chat-expression"><ExpressionToggle ref={pickerToggle} open={picker} onClick={() => { setPreferredPack(null); setPicker((v) => !v); }} /></span>
          </>
        )}

        {recording && locked ? (
          <button type="button" className="btn btn-primary send-btn" onClick={() => recorder.stop(true)} aria-label="Отправить запись">
            <SendIcon size={18} />
          </button>
        ) : showRecord || recording ? (
          <button
            type="button"
            className={`btn btn-primary send-btn rec-btn ${recording ? "active" : ""}`}
            title={recordTitle}
            aria-label={recordTitle}
            style={recording ? { transform: `translate(${drag.x / 3}px, ${drag.y}px) scale(1.5)` } : undefined}
            onPointerDown={onRecordDown}
            onPointerMove={onRecordMove}
            onPointerUp={onRecordUp}
            onPointerCancel={onRecordCancel}
            onClick={async (e) => {
              if (e.detail !== 0 || recording) return;
              setRecordError("");
              setLocked(true);
              await recorder.start(mode);
            }}
            onContextMenu={(e) => e.preventDefault()}
          >
            {mode === "voice" ? <MicIcon size={19} /> : <CircleVideoIcon size={20} />}
            {recording && !locked && (
              <span className="rec-lock" style={{ opacity: Math.min(1, 0.4 - drag.y / LOCK_PX) }}>
                <LockIcon size={14} />
              </span>
            )}
          </button>
        ) : (
          <button
            className="btn btn-primary send-btn"
            onPointerDown={(e) => {
              if (document.activeElement === textarea.current) e.preventDefault();
            }}
            onMouseDown={(e) => {
              if (document.activeElement === textarea.current) e.preventDefault();
            }}
            disabled={editing ? !value || sending : !canSend}
            title={editing ? "Сохранить" : "Отправить"}
            aria-label={editing ? "Сохранить" : "Отправить"}
          >
            {editing ? <CheckIcon size={18} /> : <SendIcon size={18} />}
          </button>
        )}
      </div>
    </form>
  );
}
