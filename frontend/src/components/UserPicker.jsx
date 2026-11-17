import { useEffect, useState } from "react";
import { api } from "../api.js";
import Avatar from "./Avatar.jsx";
import { CloseIcon } from "./Icons.jsx";
import UserName from "./UserName.jsx";

// Выбор нескольких пользователей: поиск + выбранные «чипсами».
// exclude — id тех, кого предлагать не нужно (себя, уже участников).
export default function UserPicker({ selected, onChange, exclude = [] }) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);

  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setResults([]);
      return;
    }
    let alive = true;
    const timer = setTimeout(() => {
      api
        .searchUsers(q)
        .then((users) => alive && setResults(users))
        .catch(() => {});
    }, 250);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [query]);

  const chosen = new Set(selected.map((u) => u.id));
  const hidden = new Set(exclude);
  const options = results.filter((u) => !chosen.has(u.id) && !hidden.has(u.id));

  return (
    <div className="user-picker">
      {selected.length > 0 && (
        <div className="chips">
          {selected.map((u) => (
            <span key={u.id} className="chip">
              <Avatar user={u} size={22} />
              <UserName user={u} />
              <button
                type="button"
                onClick={() => onChange(selected.filter((x) => x.id !== u.id))}
                aria-label={`Убрать ${u.display_name}`}
              >
                <CloseIcon size={12} />
              </button>
            </span>
          ))}
        </div>
      )}
      <input
        className="input"
        type="search"
        placeholder="Найти по имени или @username"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      {options.length > 0 && (
        <ul className="picker-results">
          {options.map((u) => (
            <li key={u.id}>
              <button
                type="button"
                className="user-row"
                onClick={() => {
                  onChange([...selected, u]);
                  setQuery("");
                }}
              >
                <Avatar user={u} size={36} />
                <div>
                  <div className="name"><UserName user={u} /></div>
                  <div className="handle">@{u.username}</div>
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
