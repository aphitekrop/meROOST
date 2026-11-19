import { useEffect, useId, useRef, useState } from "react";
import { useAuth } from "../auth.jsx";
import { api } from "../api.js";
import { forgetSearch, readSearchHistory, rememberSearch } from "../searchHistory.js";
import { CloseIcon, HistoryIcon, SearchIcon, SparkIcon } from "./Icons.jsx";

export default function PostSearchBox({ value, onChange, onSearch, embedded = false }) {
  const { me } = useAuth();
  const owner = me?.id;
  const root = useRef(null);
  const field = useRef(null);
  const id = useId();
  const [open, setOpen] = useState(false);
  const [history, setHistory] = useState([]);
  const [interesting, setInteresting] = useState([]);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(-1);
  const cached = useRef(null);

  useEffect(() => {
    setHistory(readSearchHistory(owner));
    setInteresting([]);
    cached.current = null;
  }, [owner]);

  useEffect(() => {
    if (!open || !owner) return;
    setHistory(readSearchHistory(owner));
    if (cached.current?.owner === owner && Date.now() - cached.current.time < 60_000) return;
    let alive = true;
    setLoading(true);
    api.searchSuggestions().then(list => {
      if (!alive) return;
      setInteresting(list);
      cached.current = { owner, time: Date.now() };
    }).catch(() => {}).finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [open, owner]);

  useEffect(() => {
    if (!open) return;
    const outside = event => { if (!root.current?.contains(event.target)) setOpen(false); };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open]);

  const needle = value.trim().toLocaleLowerCase();
  const recent = history.filter(q => q.toLocaleLowerCase().includes(needle)).slice(0, 5);
  const suggested = interesting.filter(q => q.toLocaleLowerCase().includes(needle) && !recent.includes(q)).slice(0, 6);
  const rows = [...recent, ...suggested];
  useEffect(() => { setActive(-1); }, [value, history, interesting, open]);
  useEffect(() => {
    if (active >= 0) document.getElementById(`${id}-${active}`)?.scrollIntoView({ block: 'nearest' });
  }, [active, id]);

  function submit(query) {
    const q = query.trim();
    if (!q) return;
    setHistory(rememberSearch(owner, q));
    setOpen(false);
    field.current?.blur();
    onSearch(q);
  }

  function row(query, index, recentQuery) {
    const Icon = recentQuery ? HistoryIcon : SearchIcon;
    return <div key={`${recentQuery}-${query}`} id={`${id}-${index}`} className="search-suggestion"
      role="option" aria-selected={active === index} aria-label={query}>
      <button type="button" className="search-suggestion-pick" tabIndex={-1} onClick={() => submit(query)}>
        <Icon size={18} /><span>{query}</span>
      </button>
      {recentQuery && <button type="button" className="btn btn-ghost search-suggestion-remove"
        aria-label={`Удалить из истории: ${query}`} onClick={() => setHistory(forgetSearch(owner, query))}>
        <CloseIcon size={16} />
      </button>}
    </div>;
  }

  return <div ref={root} className={`post-search ${embedded ? 'post-search-embedded' : 'card'} ${open ? 'is-open' : ''}`}
    onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false); }}>
    <form className="post-search-bar" role="search" onSubmit={event => { event.preventDefault(); submit(open && active >= 0 ? rows[active] : value); }}>
      <div className="post-search-field">
        <SearchIcon size={19} />
        <input ref={field} className="input" type="search" role="combobox" aria-label="Поиск по постам"
          aria-autocomplete="list" aria-expanded={open} aria-controls={open ? id : undefined}
          aria-activedescendant={open && active >= 0 ? `${id}-${active}` : undefined}
          autoComplete="off" maxLength={200} placeholder="Найти пост или #хэштег" value={value}
          onFocus={() => setOpen(true)} onClick={() => setOpen(true)} onChange={event => { onChange(event.target.value); setOpen(true); }}
          onKeyDown={event => {
            if (event.nativeEvent.isComposing) return;
            if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); setOpen(false); }
            if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
              event.preventDefault(); setOpen(true);
              if (rows.length) setActive(previous => event.key === 'ArrowDown' ? (previous + 1) % rows.length : (previous <= 0 ? rows.length - 1 : previous - 1));
            }
          }} />
      </div>
      <button type="submit" className="btn btn-soft" disabled={!value.trim() && active < 0}>Найти</button>
    </form>
    {open && <div className="post-search-panel" id={id} role="listbox" aria-label="Подсказки поиска" aria-busy={loading}>
      {recent.length > 0 && <div role="group" aria-label="Искали раньше">
        <div className="post-search-heading"><HistoryIcon size={16} />Искали раньше</div>
        {recent.map((q, index) => row(q, index, true))}
      </div>}
      {suggested.length > 0 && <div role="group" aria-label="Интересное">
        <div className="post-search-heading"><SparkIcon size={16} />Интересное</div>
        {suggested.map((q, index) => row(q, recent.length + index, false))}
      </div>}
      {rows.length === 0 && <p className="post-search-empty">{loading ? '…' : needle ? 'Нет подсказок' : 'Пока пусто'}</p>}
    </div>}
  </div>;
}
