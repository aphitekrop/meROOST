const LIMIT = 12;
const keyFor = userId => `roost.search.posts.${userId}`;

export function readSearchHistory(userId) {
  if (!userId) return [];
  try {
    const list = JSON.parse(localStorage.getItem(keyFor(userId)) || '[]');
    return Array.isArray(list) ? list.filter(q => typeof q === 'string' && q.trim() && q.length <= 200).slice(0, LIMIT) : [];
  } catch { return []; }
}

export function rememberSearch(userId, query) {
  const value = query.trim().slice(0, 200);
  if (!userId || !value) return readSearchHistory(userId);
  const history = [value, ...readSearchHistory(userId).filter(q => q.toLocaleLowerCase() !== value.toLocaleLowerCase())].slice(0, LIMIT);
  try { localStorage.setItem(keyFor(userId), JSON.stringify(history)); } catch { /* Storage may be disabled. */ }
  return history;
}

export function forgetSearch(userId, query) {
  const history = readSearchHistory(userId).filter(q => q !== query);
  try { if (userId) localStorage.setItem(keyFor(userId), JSON.stringify(history)); } catch { /* Keep the field usable. */ }
  return history;
}
