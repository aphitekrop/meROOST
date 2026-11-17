// Те же правила, что на сервере (backend/app/services/passwords.py).
// Здесь — чтобы подсказывать прямо при вводе. Решает всё равно сервер.

export const MIN_LENGTH = 10;
const PASSPHRASE_LENGTH = 16;

const COMMON = new Set([
  "password", "passw0rd", "qwerty", "qwertyuiop", "qwerty123", "asdfgh", "asdfghjkl",
  "zxcvbn", "zxcvbnm", "iloveyou", "admin", "administrator", "welcome", "letmein",
  "monkey", "dragon", "football", "baseball", "master", "sunshine", "princess",
  "starwars", "superman", "batman", "pokemon", "shadow", "michael", "jennifer",
  "trustno1", "abc", "abcdef", "abcdefgh", "login", "user", "test", "secret",
  "changeme", "default", "freedom", "whatever", "hello", "loveme", "killer",
  "parol", "parol123", "privet", "lyubov", "natasha", "nastya", "maksim", "dima",
  "samsung", "nokia", "google", "yandex", "vkontakte", "telegram", "socnet",
  "пароль", "привет", "любовь", "йцукен", "йцукенгшщз", "фывапр", "солнышко",
  "котик", "зайка", "москва", "россия", "наташа", "настя",
]);

const ROWS = [
  "1234567890", "qwertyuiop", "asdfghjkl", "zxcvbnm", "йцукенгшщзхъ", "фывапролджэ",
  "ячсмитьбю", "abcdefghijklmnopqrstuvwxyz", "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
];

function classes(p) {
  return [/\p{Ll}/u, /\p{Lu}/u, /\d/, /[^\p{L}\d]/u].filter((re) => re.test(p)).length;
}

function hasSequence(p) {
  const s = p.toLowerCase();
  for (const row of ROWS) {
    for (const line of [row, [...row].reverse().join("")]) {
      for (let i = 0; i + 5 <= line.length; i++) if (s.includes(line.slice(i, i + 5))) return true;
    }
  }
  return /(.)\1{3,}/u.test(p);
}

function base(p) {
  return p.toLowerCase().replace(/^[^\p{L}]+|[^\p{L}]+$/gu, "");
}

// Список проверок для подсказки под полем: [{ ok, text }]
export function passwordChecks(password, { username = "", email = "", displayName = "" } = {}) {
  const lower = password.toLowerCase();
  const personal = [username, email.split("@")[0], displayName]
    .map((w) => w.toLowerCase())
    .filter((w) => w.length >= 3);
  const long = password.length >= PASSPHRASE_LENGTH;
  return [
    { ok: password.length >= MIN_LENGTH, text: `Не короче ${MIN_LENGTH} символов` },
    {
      ok: classes(password) >= (long ? 2 : 3),
      text: `Буквы разного регистра, цифры или знаки (или фраза от ${PASSPHRASE_LENGTH} символов)`,
    },
    {
      ok: password.length > 0 && !COMMON.has(lower) && !COMMON.has(base(password)) && new Set(lower).size > 3,
      text: "Не из списка популярных паролей",
    },
    { ok: password.length > 0 && !hasSequence(password), text: "Без 12345, qwerty, aaaa" },
    {
      ok: password.length > 0 && !personal.some((w) => lower.includes(w)),
      text: "Без вашего имени и почты",
    },
  ];
}

export function passwordOk(password, who) {
  return passwordChecks(password, who).every((c) => c.ok);
}

// 0–4 — для полоски надёжности
export function passwordStrength(password, who) {
  if (!password) return 0;
  const passed = passwordChecks(password, who).filter((c) => c.ok).length;
  if (passed < 5) return Math.min(1, passed);
  return Math.min(4, 2 + (password.length >= 14) + (classes(password) >= 4 || password.length >= 18));
}
