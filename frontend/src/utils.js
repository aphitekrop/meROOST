// plural(5, ["запись", "записи", "записей"]) → "записей"
export function plural(n, [one, few, many]) {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
}

// SQLite отдаёт время без часового пояса, хотя хранит UTC. Дописываем "Z",
// иначе браузер решит, что это местное время, и всё съедет на несколько часов.
export function parseDate(value) {
  if (typeof value === "string" && !/[zZ]|[+-]\d\d:?\d\d$/.test(value)) value += "Z";
  return new Date(value);
}

const pad = (n) => String(n).padStart(2, "0");
const MONTHS = ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"];

export function timeAgo(value) {
  const date = parseDate(value);
  const seconds = Math.floor((Date.now() - date.getTime()) / 1000);
  const time = `${pad(date.getHours())}:${pad(date.getMinutes())}`;

  if (seconds < 60) return "только что";
  if (seconds < 3600) {
    const m = Math.floor(seconds / 60);
    return `${m} ${plural(m, ["минуту", "минуты", "минут"])} назад`;
  }
  const today = new Date();
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  if (date.toDateString() === today.toDateString()) return `сегодня в ${time}`;
  if (date.toDateString() === yesterday.toDateString()) return `вчера в ${time}`;

  const day = `${date.getDate()} ${MONTHS[date.getMonth()]}`;
  return date.getFullYear() === today.getFullYear()
    ? `${day} в ${time}`
    : `${day} ${date.getFullYear()}`;
}

const MONTHS_FULL = [
  "января", "февраля", "марта", "апреля", "мая", "июня",
  "июля", "августа", "сентября", "октября", "ноября", "декабря",
];

function sameDay(a, b) {
  return a.toDateString() === b.toDateString();
}

// "14:05"
export function clockTime(value) {
  const d = parseDate(value);
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

// Время в списке диалогов: сегодня — "14:05", вчера — "вчера", раньше — "3 ноя"
export function shortTime(value) {
  const d = parseDate(value);
  const now = new Date();
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (sameDay(d, now)) return clockTime(value);
  if (sameDay(d, yesterday)) return "вчера";
  const day = `${d.getDate()} ${MONTHS[d.getMonth()]}`;
  return d.getFullYear() === now.getFullYear() ? day : `${day} ${d.getFullYear()}`;
}

// Разделитель дней в переписке: "Сегодня", "Вчера", "5 ноября"
export function dayLabel(value) {
  const d = parseDate(value);
  const now = new Date();
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (sameDay(d, now)) return "Сегодня";
  if (sameDay(d, yesterday)) return "Вчера";
  const day = `${d.getDate()} ${MONTHS_FULL[d.getMonth()]}`;
  return d.getFullYear() === now.getFullYear() ? day : `${day} ${d.getFullYear()}`;
}

export function isSameDay(a, b) {
  return sameDay(parseDate(a), parseDate(b));
}

// "в сети" / "был(а) 5 минут назад" / "был(а) вчера в 21:40"
export function lastSeenText(user) {
  if (user?.online) return "в сети";
  if (!user?.last_seen_at) return "не в сети";
  return `был(а) ${timeAgo(user.last_seen_at)}`;
}
