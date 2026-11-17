// Защита от «Zalgo»-текста: не больше трёх сочетающихся знаков подряд на одну букву.
// Обычные тексты (в том числе русское «й», вьетнамский, тайский, арабский) это не затрагивает.
const MAX_MARKS = 3;
const HAS_MARK = /\p{M}/u;
const TOO_MANY = new RegExp(`(\\P{M})(\\p{M}{${MAX_MARKS + 1},})`, "gu");

export function squashMarks(text) {
  if (typeof text !== "string" || text.length < 4 || !HAS_MARK.test(text)) return text;
  return text
    .replace(/^\p{M}+/u, "")
    .replace(TOO_MANY, (_, base, marks) => base + Array.from(marks).slice(0, MAX_MARKS).join(""));
}

// Обходит ответ сервера и чистит все строки (меняет на месте: это свежий разобранный JSON)
export function cleanDeep(value) {
  if (typeof value === "string") return squashMarks(value);
  if (Array.isArray(value)) {
    for (let i = 0; i < value.length; i++) value[i] = cleanDeep(value[i]);
    return value;
  }
  if (value && typeof value === "object") {
    for (const key of Object.keys(value)) value[key] = cleanDeep(value[key]);
  }
  return value;
}
