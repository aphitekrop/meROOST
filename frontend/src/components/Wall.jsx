import { useEffect, useState } from "react";
import { api } from "../api.js";
import { mediaUrl } from "../config.js";
import Lightbox from "./Lightbox.jsx";
import { useToast } from "./Toast.jsx";

export default function Wall({ username, own }) {
  const [page, setPage] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(null);
  const toast = useToast();

  useEffect(() => {
    let active = true;
    api.wall(username)
      .then((result) => active && setPage(result))
      .catch((e) => active && setError(e.message));
    return () => { active = false; };
  }, [username]);

  async function run(action) {
    setBusy(true);
    try { await action(); }
    catch (e) { toast(e.message); }
    finally { setBusy(false); }
  }

  if (error) return <div className="card card-pad">{error}</div>;
  if (!page) return <div className="spinner" />;
  if (!page.public && !own) return <div className="card card-pad">Стена закрыта</div>;
  return (
    <section className="card card-pad">
      {own && (
        <label className="row-gap wall-privacy">
          <input type="checkbox" checked={page.public} disabled={busy} onChange={(e) => {
            const checked = e.target.checked;
            run(async () => {
              const settings = await api.updateSettings({ wall_public: checked });
              setPage((p) => ({ ...p, public: settings.wall_public }));
            });
          }} />
          Публичная стена
        </label>
      )}
      {!page.items.length && <p className="muted">Здесь появятся сохранённые фото и видео.</p>}
      <div className="wall-grid">
        {page.items.map((item, index) => {
          const cover = item.kind === "video" ? item.poster_url : item.url;
          return (
            <div key={item.id} className="wall-item">
              <button type="button" className="wall-preview" aria-label={item.kind === "video" ? "Открыть видео" : "Открыть фото"}
                onClick={() => setOpen(index)}>
                {cover ? <img src={mediaUrl(cover)} alt="" loading="lazy" /> : "Видео"}
                {item.kind === "video" && <span>▶</span>}
              </button>
              {own && <button type="button" className="link-btn" disabled={busy} onClick={() => run(async () => {
                await api.removeWallMedia(item.id);
                setPage((p) => ({ ...p, items: p.items.filter((m) => m.id !== item.id) }));
              })}>Убрать со стены</button>}
            </div>
          );
        })}
      </div>
      {page.next_before && <button type="button" className="btn btn-soft" disabled={busy} onClick={() => run(async () => {
        const next = await api.wall(username, page.next_before);
        setPage((p) => ({ ...next, items: [...p.items, ...next.items] }));
      })}>Показать ещё</button>}
      {open !== null && <Lightbox media={page.items} startIndex={open} onClose={() => setOpen(null)} />}
    </section>
  );
}
