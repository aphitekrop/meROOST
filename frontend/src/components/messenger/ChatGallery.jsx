import { useEffect, useState } from "react";
import { api } from "../../api.js";
import { mediaUrl } from "../../config.js";
import Lightbox from "../Lightbox.jsx";
import Modal from "../Modal.jsx";
import { VideoIcon } from "../Icons.jsx";

export default function ChatGallery({ id, onClose, onJump }) {
  const [items, setItems] = useState([]);
  const [next, setNext] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [open, setOpen] = useState(null);

  useEffect(() => {
    let active = true;
    api.chatMedia(id).then((page) => {
      if (active) { setItems(page.items); setNext(page.next_before); }
    }).catch((e) => { if (active) setError(e.message); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [id]);

  async function more() {
    setBusy(true);
    setError("");
    try {
      const page = await api.chatMedia(id, next);
      setItems((current) => [...current, ...page.items]);
      setNext(page.next_before);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  return (
    <>
      <Modal title="Фото и видео чата" onClose={onClose} wide>
        {error && <p className="alert alert-error" role="alert">{error}</p>}
        {!busy && !error && items.length === 0 && <p className="muted">В чате пока нет фото и видео.</p>}
        <div className="chat-gallery">
          {items.map((item, index) => {
            const picture = item.kind === "image";
            const url = mediaUrl(picture ? item.url : item.poster_url);
            return <button className="chat-gallery-item" key={item.id} type="button" onClick={() => setOpen(index)}>
              <span className="chat-gallery-thumb">
                {url ? <img src={url} loading="lazy" alt="" /> : <VideoIcon size={22} />}
                {!picture && <span aria-hidden="true">▶</span>}
              </span>
              <span>{item.sender?.display_name || "Пользователь"}</span>
            </button>;
          })}
        </div>
        {busy && <div className="spinner" />}
        {next && !busy && <button type="button" className="btn btn-soft btn-sm" onClick={more}>Показать ещё</button>}
      </Modal>
      {open !== null && <Lightbox media={items} startIndex={open} onClose={() => setOpen(null)} onJump={(item) => {
        onClose();
        onJump(item.message_id);
      }} />}
    </>
  );
}
