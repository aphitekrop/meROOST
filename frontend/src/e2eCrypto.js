// Криптография секретных чатов — только стандартный WebCrypto браузера, без библиотек.
//
// Ключ устройства: ECDH на кривой P-256. Закрытый ключ создаётся «неизвлекаемым»:
// даже код самого сайта не может его прочитать и куда-то отправить — только использовать.
// Общий ключ чата: ECDH(мой закрытый, чужой открытый) → HKDF-SHA-256 → AES-256-GCM.
// Каждое сообщение: случайные 12 байт IV + шифротекст с проверкой целостности
// (подменённое сообщение не расшифруется). Номер чата входит в проверяемые данные,
// поэтому сообщение нельзя «пересадить» из одного чата в другой.

const subtle = globalThis.crypto.subtle;
const enc = new TextEncoder();
const dec = new TextDecoder();
const ECDH = { name: "ECDH", namedCurve: "P-256" };

export function toB64(bytes) {
  const arr = new Uint8Array(bytes);
  let s = "";
  for (let i = 0; i < arr.length; i += 0x8000) s += String.fromCharCode(...arr.subarray(i, i + 0x8000));
  return btoa(s);
}

export function fromB64(text) {
  const s = atob(text);
  const out = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
  return out;
}

export async function generateDeviceKeys() {
  // false — закрытый ключ нельзя экспортировать (открытый экспортируется всегда)
  const pair = await subtle.generateKey(ECDH, false, ["deriveBits"]);
  const publicB64 = toB64(await subtle.exportKey("raw", pair.publicKey));
  return { privateKey: pair.privateKey, publicKey: pair.publicKey, publicB64 };
}

export async function deriveChatKey(privateKey, theirPublicB64, conversationId) {
  const theirs = await subtle.importKey("raw", fromB64(theirPublicB64), ECDH, false, []);
  const secret = await subtle.deriveBits({ name: "ECDH", public: theirs }, privateKey, 256);
  const hkdf = await subtle.importKey("raw", secret, "HKDF", false, ["deriveKey"]);
  return subtle.deriveKey(
    { name: "HKDF", hash: "SHA-256", salt: enc.encode("roost-secret-chat-v1"), info: enc.encode(`chat:${conversationId}`) },
    hkdf,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"]
  );
}

export async function encryptPayload(key, conversationId, obj) {
  const iv = globalThis.crypto.getRandomValues(new Uint8Array(12));
  const ct = await subtle.encrypt(
    { name: "AES-GCM", iv, additionalData: enc.encode(`chat:${conversationId}`) },
    key,
    enc.encode(JSON.stringify({ v: 1, ...obj }))
  );
  return `${toB64(iv)}.${toB64(ct)}`;
}

export async function decryptPayload(key, conversationId, payload) {
  const [iv, ct] = payload.split(".");
  const pt = await subtle.decrypt(
    { name: "AES-GCM", iv: fromB64(iv), additionalData: enc.encode(`chat:${conversationId}`) },
    key,
    fromB64(ct)
  );
  return JSON.parse(dec.decode(pt));
}

// «Отпечаток» ключа: одинаковые 8 эмодзи у обоих собеседников. Если при личной
// встрече или звонке они совпали — посередине никого нет.
const EMOJI = [
  "🐦", "🦉", "🦊", "🐻", "🐼", "🐨", "🐯", "🦁", "🐸", "🐙", "🦋", "🐝", "🐢", "🐬", "🐳", "🦄",
  "🌙", "⭐", "☀️", "🌈", "⚡", "❄️", "🔥", "🌊", "🌵", "🌲", "🌻", "🌹", "🍀", "🍁", "🍄", "🌍",
  "🍎", "🍋", "🍉", "🍇", "🍓", "🍒", "🥝", "🍕", "🍩", "🎂", "☕", "🎈", "🎁", "🎵", "🎲", "🎯",
  "🚀", "⛵", "🚲", "🏠", "⏰", "🔑", "🔔", "💎", "📚", "✏️", "🎨", "🧩", "⚽", "🏀", "🎸", "🪁",
];

export async function fingerprint(publicA, publicB, conversationId) {
  const [x, y] = [publicA, publicB].sort();
  const hash = new Uint8Array(await subtle.digest("SHA-256", enc.encode(`${conversationId}|${x}|${y}`)));
  return Array.from(hash.slice(0, 8), (b) => EMOJI[b % EMOJI.length]);
}
