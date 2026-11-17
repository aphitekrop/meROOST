import { Component, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import Avatar from "../components/Avatar.jsx";
import UserName from "../components/UserName.jsx";

// «1 общий друг», «2 общих друга», «5 общих друзей»
function mutualText(n) {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return `${n} общий друг`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 10 || mod100 >= 20)) return `${n} общих друга`;
  return `${n} общих друзей`;
}

function UserRow({ user, note }) {
  return (
    <Link className="user-row" to={`/u/${user.username}`}>
      <Avatar user={user} size={44} />
      <div>
        <div className="name"><UserName user={user} /></div>
        <div className="handle">@{user.username}</div>
      </div>
      {note && <span className="user-row-note">{note}</span>}
    </Link>
  );
}

// Подсказки необязательны: если в них что-то сломается, поиск всё равно должен работать.
class SuggestionsGuard extends Component {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? null : this.props.children;
  }
}

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [maybe, setMaybe] = useState([]); // «Возможно знакомы»

  // Подсказки загружаем один раз, при открытии страницы.
  useEffect(() => {
    let alive = true;
    try {
      if (typeof api.suggestions === "function") {
        api
          .suggestions()
          .then((list) => {
            if (alive && Array.isArray(list)) setMaybe(list.filter((x) => x && x.user && x.user.username));
          })
          .catch(() => {});
      }
    } catch {
      // подсказки не обязательны для работы поиска
    }
    return () => {
      alive = false;
    };
  }, []);

  // Ищем через 300 мс после того, как человек перестал печатать.
  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) {
      setResults([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    let alive = true;
    const timer = setTimeout(() => {
      api
        .searchUsers(q)
        .then((users) => alive && (setResults(users), setError(null)))
        .catch((e) => alive && setError(e.message))
        .finally(() => alive && setLoading(false));
    }, 300);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [query]);

  const q = query.trim();

  return (
    <section className="card card-pad">
      <h2 style={{ fontSize: 18, marginBottom: 12 }}>Поиск людей</h2>
      <input
        className="input"
        type="search"
        placeholder="Имя или @username"
        autoFocus
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />

      <div style={{ marginTop: 10 }}>
        {error && <div className="alert alert-error">{error}</div>}
        {loading && <div className="spinner" />}
        {!loading && q.length >= 2 && results.length === 0 && !error && (
          <p className="muted" style={{ textAlign: "center" }}>
            Никого не нашли
          </p>
        )}
        {q.length < 2 && maybe.length === 0 && (
          <p className="muted" style={{ textAlign: "center" }}>
            Введите не меньше двух символов
          </p>
        )}
        {q.length < 2 && maybe.length > 0 && (
          <SuggestionsGuard>
            <h3 className="suggest-title">Возможно знакомы</h3>
            {maybe.map(({ user, mutual_count }) => (
              <UserRow key={user.id} user={user} note={mutualText(Number(mutual_count) || 0)} />
            ))}
          </SuggestionsGuard>
        )}
        {!loading && results.map((user) => <UserRow key={user.id} user={user} />)}
      </div>
    </section>
  );
}
