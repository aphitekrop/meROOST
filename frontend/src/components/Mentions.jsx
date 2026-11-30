import { inlineFormat, LINK_PATTERN } from "../inlineFormat.js";
import { textLink } from "../textLinks.js";
import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link, useLocation } from "react-router-dom";
import { api } from "../api.js";
import Avatar from "./Avatar.jsx";

export function MentionText({ text, stickerLinks = false, allowed }) {
  const location = useLocation();
  function linkify(text, key) {
    const pattern = LINK_PATTERN;
    const parts = [];
    let start = 0;
    for (const match of text.matchAll(pattern)) {
      const token = match[0];
      parts.push(text.slice(start, match.index));
      start = match.index + token.length;
      if (token.startsWith("#")) {
        const params = new URLSearchParams({ tab: "posts", q: token });
        parts.push(<Link key={`${key}-${match.index}`} className="hashtag" to={`/search?${params}`}
          onClick={(event) => { event.stopPropagation(); window.scrollTo(0, 0); }}>{token}</Link>);
        continue;
      }
      if (match[1] || token.startsWith("@")) {
        const label = match[1] || token;
        const username = label.slice(1).toLowerCase();
        parts.push(allowed && !allowed.includes(username) ? label :
          <Link key={`${key}-${match.index}`} to={username.startsWith("c/") ? `/${username}` : `/u/${username}`}>{label}</Link>);
        continue;
      }
      if (token.startsWith("/stickers/") && !stickerLinks) {
        parts.push(token);
        continue;
      }
      const link = textLink(match[3] || token, window.location.origin, !match[3]);
      if (!link) { parts.push(token); continue; }
      const label = match[2] || link.label;
      if (link.internal) {
        const sticker = stickerLinks && /^\/stickers\/\d+$/.test(link.pathname);
        parts.push(<Link key={`${key}-${match.index}`} to={link.to} state={sticker ? { stickerBackground: location } : undefined}
          onClick={(event) => event.stopPropagation()}>{label}</Link>);
      } else {
        parts.push(<a key={`${key}-${match.index}`} href={link.href} rel="noopener noreferrer"
          onClick={(event) => event.stopPropagation()}>{label}</a>);
      }
      if (link.suffix) parts.push(link.suffix);
    }
    parts.push(text.slice(start));
    return parts;
  }
  function render(nodes, path = "text") {
    return nodes.map((node, index) => {
      const key = `${path}-${index}`;
      if (typeof node === "string") return linkify(node, key);
      if (node.literal !== undefined) return node.literal;
      const children = render(node.children, key);
      if (!node.closed) return [node.marker, ...children];
      const Tag = node.tag;
      return <Tag key={key}>{children}</Tag>;
    });
  }
  return render(inlineFormat(text));
}

export default function MentionField({
  as: Element = "textarea", ref: fieldRef, value, onChange, onKeyDown, onBlur, ...props
}) {
  const field = useRef(null);
  const id = useId();
  const [trigger, setTrigger] = useState(null);
  const [result, setResult] = useState(null);
  const [index, setIndex] = useState(0);
  const [box, setBox] = useState(null);
  const query = trigger?.query;
  const items = result?.query === query ? result?.items || [] : [];

  function scan(el) {
    const cursor = el.selectionStart;
    if (cursor !== el.selectionEnd) return setTrigger(null);
    const match = el.value.slice(0, cursor).match(/(?<![\p{L}\p{N}_@./])@((?:c\/)?[a-zA-Z0-9_]{0,32})$/u);
    setTrigger(match ? { query: match[1].toLowerCase(), start: match.index, end: cursor } : null);
  }

  useEffect(() => {
    if (query === undefined) return undefined;
    let active = true;
    const timer = setTimeout(() => {
      Promise.all([query.startsWith("c/") ? Promise.resolve([]) : api.mentionFriends(query), api.communities(query.replace(/^c\//,""))]).then(([users, groups]) => {
        users = [...users, ...groups.slice(0, 6).map(c => ({...c,id:`community-${c.id}`,username:`c/${c.slug}`,display_name:c.name}))];
        if (active) { setResult({ query, items: users }); setIndex(0); }
      }).catch(() => { if (active) setResult({ query, items: [] }); });
    }, query ? 150 : 0);
    return () => { active = false; clearTimeout(timer); };
  }, [query]);

  const open = Boolean(trigger && items.length);
  useEffect(() => {
    if (!open) return undefined;
    function place() {
      const rect = field.current?.getBoundingClientRect();
      if (!rect) return;
      const viewport = window.visualViewport;
      const bottom = (viewport?.offsetTop || 0) + (viewport?.height || window.innerHeight);
      const above = bottom - rect.bottom < 190 && rect.top > 150;
      const width = Math.min(Math.max(rect.width, 200), 320, window.innerWidth - 16);
      setBox({
        left: Math.max(8, Math.min(rect.left, window.innerWidth - width - 8)), width,
        ...(above ? { bottom: window.innerHeight - rect.top + 4 } : { top: rect.bottom + 4 }),
      });
    }
    place();
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    window.visualViewport?.addEventListener("resize", place);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
      window.visualViewport?.removeEventListener("resize", place);
    };
  }, [open]);

  function choose(user) {
    const el = field.current;
    const tail = value.slice(trigger.end).replace(/^[A-Za-z0-9_]+/, "");
    const insert = `@${user.username}${/^\s/.test(tail) ? "" : " "}`;
    const next = value.slice(0, trigger.start) + insert + tail;
    if (props.maxLength && next.length > props.maxLength) return;
    onChange({ target: { value: next }, currentTarget: el });
    setTrigger(null);
    requestAnimationFrame(() => {
      el.focus();
      const at = trigger.start + insert.length;
      el.setSelectionRange(at, at);
    });
  }

  return (
    <>
      <Element {...props} ref={(el) => {
        field.current = el;
        if (typeof fieldRef === "function") fieldRef(el);
        else if (fieldRef) fieldRef.current = el;
      }} value={value}
        aria-autocomplete="list" aria-controls={open ? id : undefined}
        aria-activedescendant={open ? `${id}-${index}` : undefined}
        onChange={(e) => { onChange(e); scan(e.target); }}
        onBlur={(e) => { setTrigger(null); onBlur?.(e); }}
        onKeyDown={(e) => {
          if (open && !e.nativeEvent.isComposing) {
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault();
              setIndex((current) => (current + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length);
              return;
            }
            if (e.key === "Enter" && !e.shiftKey && !e.ctrlKey && !e.metaKey) {
              e.preventDefault();
              choose(items[index]);
              return;
            }
            if (e.key === "Escape") {
              e.preventDefault();
              e.stopPropagation();
              setTrigger(null);
              return;
            }
          }
          onKeyDown?.(e);
        }} />
      {open && box && createPortal(
        <div className="card mention-menu" id={id} role="listbox" style={box} aria-label="Кого отметить">
          {items.map((user, i) => (
            <button type="button" role="option" tabIndex={-1} aria-selected={index === i} id={`${id}-${i}`}
              key={user.id} onPointerDown={(e) => e.preventDefault()} onClick={() => choose(user)}>
              <Avatar user={user} size={26} />
              <span>{user.display_name} <small className="muted">@{user.username}</small></span>
            </button>
          ))}
        </div>, document.body)}
    </>
  );
}
