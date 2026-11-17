// Личные названия и заметки о людях (видны только мне).
// Короткий список («у кого из людей есть мои пометки») подгружается один раз и
// хранится здесь, чтобы любой экран мог показать имя так, как я его записал.
//   const personal = usePersonal();
//   personal.nameOf(user)      // моё личное название или обычное имя
//   personal.has(user.id)      // есть ли у меня пометка об этом человеке
import { useEffect, useState } from "react";
import { api } from "./api.js";

let entries = new Map(); // user_id -> {alias, has_note}
let loaded = false;
let loading = null;
const listeners = new Set();
const emit = () => listeners.forEach((fn) => fn());

export function loadPersonal(force = false) {
  if (loading && !force) return loading;
  loading = api
    .myNotes()
    .then((rows) => {
      entries = new Map(rows.map((r) => [r.user_id, { alias: r.alias || "", has_note: !!r.has_note }]));
      loaded = true;
      emit();
    })
    .catch(() => {
      loading = null; // не получилось (например, ещё не вошли): попробуем в следующий раз
    });
  return loading;
}

// Обновить после сохранения или удаления пометки
export function setPersonal(userId, entry) {
  if (!entry || (!entry.alias && !entry.has_note)) entries.delete(userId);
  else entries.set(userId, { alias: entry.alias || "", has_note: !!entry.has_note });
  emit();
}

export function usePersonal() {
  const [, rerender] = useState(0);
  useEffect(() => {
    const fn = () => rerender((n) => n + 1);
    listeners.add(fn);
    if (!loaded) loadPersonal();
    return () => listeners.delete(fn);
  }, []);
  return {
    get: (id) => entries.get(id) || null,
    has: (id) => entries.has(id),
    nameOf: (user) => entries.get(user?.id)?.alias || user?.display_name || "",
  };
}
