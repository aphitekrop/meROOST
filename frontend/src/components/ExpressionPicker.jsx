// Панель «Эмодзи / GIF» над полем ввода — в сообщениях и комментариях.
// Эмодзи вставляются в текст, GIF отправляется сразу (как в Telegram).
import { MyStickers } from "./StickerPacks.jsx";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api } from "../api.js";
import { CloseIcon, SearchIcon, SmileIcon } from "./Icons.jsx";

// ---------- Эмодзи ----------

const EMOJI = [
  ["😀", "Смайлы", "😀😃😄😁😆😅😂🤣🥲☺️😊😇🙂🙃😉😌😍🥰😘😗😙😚😋😛😝😜🤪🤨🧐🤓😎🥸🤩🥳😏😒😞😔😟😕🙁☹️😣😖😫😩🥺😢😭😤😠😡🤬🤯😳🥵🥶😱😨😰😥😓🤗🤔🫣🤭🫢🤫🤥😶😐😑😬🙄😯😦😧😮😲🥱😴🤤😪😵🤐🥴🤢🤮🤧😷🤒🤕🤑🤠😈👿👻💀☠️👽🤖🎃😺😸😹😻😼😽🙀😿😾"],
  ["👍", "Жесты", "👍👎👌🤌🤏✌️🤞🫰🤟🤘🤙👈👉👆👇☝️✋🤚🖐️🖖👋🤝🙏👏🙌🫶👐🤲💪🦾✍️💅🤳👀👁️👅👄💋🫦"],
  ["❤️", "Сердца", "❤️🧡💛💚💙🩵💜🤎🖤🩶🤍💔❤️‍🔥❤️‍🩹❣️💕💞💓💗💖💘💝💟♥️💯💢💥💫💦💨🕳️💬💭💤"],
  ["🐶", "Природа", "🐶🐱🐭🐹🐰🦊🐻🐼🐨🐯🦁🐮🐷🐸🐵🙈🙉🙊🐔🐧🐦🐤🦆🦅🦉🦇🐺🐗🐴🦄🐝🦋🐌🐞🐢🐍🐙🦀🐠🐬🐳🦈🐊🐘🦒🦔🐾🌵🌲🌳🌴🌱🌿🍀🍁🍂🌷🌹🌺🌸🌼🌻🌞🌝🌚🌙⭐🌟✨⚡🔥🌈☀️⛅☁️🌧️⛈️❄️☃️🌊"],
  ["🍕", "Еда", "🍏🍎🍐🍊🍋🍌🍉🍇🍓🫐🍒🍑🥭🍍🥥🥝🍅🥑🥦🥒🌶️🌽🥕🥔🥐🍞🧀🥚🍳🥞🥓🍗🍖🌭🍔🍟🍕🥪🌮🌯🥗🍝🍜🍲🍛🍣🍱🥟🍤🍙🍚🍰🎂🧁🍩🍪🍫🍬🍭🍮🍯☕🍵🧃🥤🧋🍺🍻🥂🍷🍸🍹"],
  ["⚽", "Занятия", "⚽🏀🏈⚾🎾🏐🏉🎱🏓🏸🥊🥋⛳⛸️🎿🏂🏋️🚴🏊🧘🎮🕹️🎲♟️🎯🎳🎨🎬🎤🎧🎼🎹🥁🎸🎻🎉🎊🎈🎁🏆🥇🥈🥉🏅🎫"],
  ["🚗", "Мир", "🚗🚕🚌🏎️🚓🚑🚒🚲🛴🏍️✈️🚀🛸🚁⛵🚢🚂🏠🏡🏢🏰🗼🗽⛪🕌⛩️🗻🏔️🏕️🏖️🏝️🌋🌅🌄🌃🌉🎡🎢🎠🗺️🧭"],
  ["💡", "Предметы", "⌚📱💻⌨️🖥️🖨️🖱️💾📷📸📹🎥📞☎️📺📻⏰⌛💡🔦🕯️💸💵💰💳💎🔧🔨🛠️⚙️🔑🗝️🔒🔓🚪🛏️🛋️🧸🎀✉️📦📝📚📖🔖📌📎✂️🖊️✏️🔍"],
  ["✅", "Символы", "✅❌⭕❗❓‼️⁉️💤🔔🔕🎵🎶➕➖✖️➗♾️🔝🆗🆕🆒🆓🔴🟠🟡🟢🔵🟣⚫⚪🟥🟧🟨🟩🟦🟪⬛⬜🔶🔷▶️⏸️⏹️⏺️🔁🔀↩️↪️⬆️⬇️⬅️➡️"],
];

const RECENT_KEY = "roost_recent_emoji";

function split(str) {
  // Правильно делим строку на эмодзи (включая составные вроде ❤️‍🔥)
  if (typeof Intl !== "undefined" && Intl.Segmenter) {
    return [...new Intl.Segmenter("ru", { granularity: "grapheme" }).segment(str)].map((s) => s.segment);
  }
  return Array.from(str);
}

const CATEGORIES = EMOJI.map(([icon, name, list]) => ({ icon, name, items: split(list) }));

function loadRecent() {
  try {
    return JSON.parse(localStorage.getItem(RECENT_KEY)) || [];
  } catch {
    return [];
  }
}

function EmojiTab({ onPick }) {
  const [recent, setRecent] = useState(loadRecent);
  const [cat, setCat] = useState(recent.length ? -1 : 0);
  const items = cat === -1 ? recent : CATEGORIES[cat].items;

  function pick(e) {
    onPick(e);
    const next = [e, ...recent.filter((x) => x !== e)].slice(0, 32);
    setRecent(next);
    try {
      localStorage.setItem(RECENT_KEY, JSON.stringify(next));
    } catch {
      /* приватный режим — просто не запоминаем */
    }
  }

  return (
    <>
      <div className="emoji-grid" role="listbox" aria-label="Эмодзи">
        {items.map((e) => (
          <button key={e} type="button" className="emoji-btn" onClick={() => pick(e)} aria-label={e}>
            {e}
          </button>
        ))}
      </div>
      <div className="emoji-cats">
        {recent.length > 0 && (
          <button type="button" className={cat === -1 ? "active" : ""} onClick={() => setCat(-1)} title="Недавние">
            🕘
          </button>
        )}
        {CATEGORIES.map((c, i) => (
          <button key={c.name} type="button" className={cat === i ? "active" : ""} onClick={() => setCat(i)} title={c.name}>
            {c.icon}
          </button>
        ))}
      </div>
    </>
  );
}

// ---------- GIF (KLIPY) ----------

let gifConfigPromise = null;
function gifConfig() {
  gifConfigPromise ??= api.gifConfig().catch(() => {
    gifConfigPromise = null;
    return { enabled: false };
  });
  return gifConfigPromise;
}

// Берём из ответа KLIPY файл подходящего размера (поддерживаем webp и gif)
function pickFile(file, sizes) {
  for (const size of sizes) {
    const variant = file?.[size];
    const f = variant?.webp || variant?.gif;
    if (f?.url) return { url: f.url, width: Number(f.width) || 200, height: Number(f.height) || 200 };
  }
  return null;
}

function normalize(json) {
  let list = json?.data?.data ?? json?.data ?? [];
  if (!Array.isArray(list)) list = list?.data ?? [];
  return list
    .map((item) => ({
      id: item.id ?? item.slug,
      title: item.title || "GIF",
      preview: pickFile(item.file, ["sm", "xs", "md"]),
      full: pickFile(item.file, ["md", "hd", "sm"]),
    }))
    .filter((g) => g.preview && g.full);
}

function GifTab({ onPick }) {
  const [config, setConfig] = useState(null);
  const [query, setQuery] = useState("");
  const [items, setItems] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    gifConfig().then(setConfig);
  }, []);

  useEffect(() => {
    if (!config?.enabled) return;
    let alive = true;
    const q = query.trim();
    const t = setTimeout(async () => {
      const base = `https://api.klipy.com/api/v1/${encodeURIComponent(config.key)}/gifs`;
      const url = q
        ? `${base}/search?q=${encodeURIComponent(q)}&per_page=24&locale=ru`
        : `${base}/trending?per_page=24&locale=ru`;
      try {
        const res = await fetch(url);
        if (!res.ok) throw new Error(String(res.status));
        const list = normalize(await res.json());
        if (alive) {
          setItems(list);
          setError(null);
        }
      } catch {
        if (alive) setError("Не удалось загрузить GIF. Проверьте интернет и попробуйте ещё раз.");
      }
    }, q ? 350 : 0); // пока человек печатает — ждём паузу
    return () => {
      alive = false;
      clearTimeout(t);
    };
  }, [config, query]);

  if (config === null) return <div className="spinner" />;
  if (!config.enabled) {
    return (
      <div className="picker-empty">
        GIF пока не подключены. Администратору: получите бесплатный ключ на klipy.com и впишите его в настройки сервера
        (KLIPY_API_KEY).
      </div>
    );
  }
  return (
    <>
      <label className="gif-search">
        <SearchIcon size={16} />
        <input placeholder="Поиск GIF" value={query} onChange={(e) => setQuery(e.target.value)} autoFocus />
      </label>
      {error && <div className="picker-empty">{error}</div>}
      {!error && items === null && <div className="spinner" />}
      {!error && items?.length === 0 && <div className="picker-empty">Ничего не нашлось</div>}
      <div className="gif-grid">
        {items?.map((g) => (
          <button key={g.id} type="button" className="gif-btn" onClick={() => onPick(g.full)} title={g.title}>
            <img src={g.preview.url} alt={g.title} loading="lazy" width={g.preview.width} height={g.preview.height} />
          </button>
        ))}
      </div>
      <div className="gif-attrib">GIF — KLIPY</div>
    </>
  );
}

// ---------- Панель целиком ----------

export function ExpressionPicker({ anchorRef, preferBelow = false, onEmoji, onGif, onClose, gifs = true, onSticker, initialTab = "emoji", onTabChange, preferredPack }) {
  const [tab, setTab] = useState(initialTab === "stickers" && !onSticker ? "emoji" : initialTab);

  function selectTab(next) {
    setTab(next);
    onTabChange?.(next);
  }
  const ref = useRef(null);

  useLayoutEffect(() => {
    const panel = ref.current;
    const toggle = anchorRef.current;
    if (!panel || !toggle) return;
    const viewport = window.visualViewport;

    function position() {
      const gap = 8;
      const rect = toggle.getBoundingClientRect();
      const left = (viewport?.offsetLeft ?? 0) + gap;
      const top = (viewport?.offsetTop ?? 0) + gap;
      const right = left + (viewport?.width ?? window.innerWidth) - 2 * gap;
      const bottom = top + (viewport?.height ?? window.innerHeight) - 2 * gap;
      const width = Math.max(0, Math.min(360, right - left));
      const above = rect.top - gap - top;
      const below = bottom - rect.bottom - gap;
      const openBelow = preferBelow ? below >= 360 || below > above : above < 360 && below > above;
      const height = Math.max(0, Math.min(360, Math.max(120, openBelow ? below : above), bottom - top));
      const x = preferBelow ? rect.left : rect.right - width;
      const y = openBelow ? rect.bottom + gap : rect.top - gap - height;
      Object.assign(panel.style, {
        width: `${width}px`,
        height: `${height}px`,
        left: `${Math.max(left, Math.min(x, right - width))}px`,
        top: `${Math.max(top, Math.min(y, bottom - height))}px`,
        visibility: "visible",
      });
    }

    function onScroll(event) {
      if (!(event.target instanceof Node) || !panel.contains(event.target)) position();
    }

    position();
    window.addEventListener("resize", position);
    window.addEventListener("scroll", onScroll, true);
    viewport?.addEventListener("resize", position);
    viewport?.addEventListener("scroll", position);
    return () => {
      window.removeEventListener("resize", position);
      window.removeEventListener("scroll", onScroll, true);
      viewport?.removeEventListener("resize", position);
      viewport?.removeEventListener("scroll", position);
    };
  }, [anchorRef, preferBelow]);

  useEffect(() => {
    const close = (e) => !ref.current?.contains(e.target) && !anchorRef.current?.contains(e.target) && onClose();
    const onKey = (e) => e.key === "Escape" && onClose();
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", onKey);
    };
  }, [anchorRef, onClose]);

  return createPortal(
    <div className="expr-picker card" ref={ref}>
      <div className="expr-tabs">
        <button type="button" className={tab === "emoji" ? "active" : ""} onClick={() => selectTab("emoji")}>
          Эмодзи
        </button>
        {gifs && (
          <button type="button" className={tab === "gif" ? "active" : ""} onClick={() => selectTab("gif")}>
            GIF
          </button>
        )}
        {onSticker && <button type="button" className={tab === "stickers" ? "active" : ""}
          onClick={() => selectTab("stickers")}>Стикеры</button>}
        <span className="grow" />
        <button type="button" className="expr-close" onClick={onClose} aria-label="Закрыть">
          <CloseIcon size={16} />
        </button>
      </div>
      <div className="expr-body">
        {tab === "emoji" && <EmojiTab onPick={onEmoji} />}
        {tab === "gif" && <GifTab onPick={onGif} />}
        {tab === "stickers" && <MyStickers preferredPack={preferredPack} onSticker={onSticker} onOpenPack={onClose} />}
      </div>
    </div>,
    document.body
  );
}

// Кнопка-смайлик, открывающая панель
export function ExpressionToggle({ ref, open, onClick }) {
  return (
    <button
      type="button"
      ref={ref}
      className={`action expr-toggle ${open ? "active" : ""}`}
      onClick={onClick}
      title="Эмодзи и GIF"
      aria-label="Эмодзи и GIF"
      aria-expanded={open}
    >
      <SmileIcon size={20} />
    </button>
  );
}

// Вставить текст в поле там, где стоит курсор
export function useInsertAtCursor(ref, value, setValue) {
  return useCallback(
    (insert) => {
      const el = ref.current;
      if (!el) return setValue(value + insert);
      const start = el.selectionStart ?? value.length;
      const end = el.selectionEnd ?? value.length;
      const next = value.slice(0, start) + insert + value.slice(end);
      setValue(next);
      requestAnimationFrame(() => {
        el.focus();
        el.setSelectionRange(start + insert.length, start + insert.length);
      });
    },
    [ref, value, setValue]
  );
}

// Как показать GIF в сообщении или комментарии
export function GifImage({ gif, maxWidth = 260 }) {
  const ratio = gif.height && gif.width ? gif.height / gif.width : 0.75;
  const width = Math.min(maxWidth, gif.width || maxWidth);
  return (
    <img
      className="gif-media"
      src={gif.url}
      alt="GIF"
      loading="lazy"
      width={width}
      height={Math.round(width * ratio)}
      style={{ aspectRatio: `${gif.width || 4} / ${gif.height || 3}` }}
    />
  );
}
