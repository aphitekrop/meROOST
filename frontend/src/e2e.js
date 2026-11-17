// Ключ этого устройства для секретных чатов: хранится в браузере (IndexedDB)
// и никуда не отправляется. Удалили данные сайта или сменили браузер —
// старые секретные чаты на этом устройстве больше не открыть (как в Telegram).
import { api } from "./api.js";
import { decryptPayload, deriveChatKey, encryptPayload, fingerprint, generateDeviceKeys } from "./e2eCrypto.js";

const DB_NAME = "roost-e2e";
const STORE = "devices";
const ID_KEY = (userId) => `roost.secretDevice.${userId}`;

function openDb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function idb(mode, fn) {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, mode);
    const req = fn(tx.objectStore(STORE));
    tx.oncomplete = () => resolve(req?.result);
    tx.onerror = () => reject(tx.error);
  });
}

export function secretSupported() {
  return typeof indexedDB !== "undefined" && !!globalThis.crypto?.subtle;
}

// Номер устройства без обращения к базе — чтобы список чатов знал, какие секретные чаты свои
export function localDeviceId(userId) {
  try {
    return Number(localStorage.getItem(ID_KEY(userId))) || null;
  } catch {
    return null;
  }
}

let devicePromise = null;

export function getDevice(userId) {
  if (!devicePromise || devicePromise.userId !== userId) {
    devicePromise = loadDevice(userId);
    devicePromise.userId = userId;
    devicePromise.catch(() => (devicePromise = null));
  }
  return devicePromise;
}

async function loadDevice(userId) {
  let device = await idb("readonly", (s) => s.get(`user:${userId}`));
  if (!device) {
    const keys = await generateDeviceKeys();
    device = { ...keys, id: null };
  }
  // Регистрируем (или подтверждаем) открытый ключ на сервере: тот же ключ — тот же номер
  const label = navigator.userAgent.includes("Mobile") ? "Телефон" : "Компьютер";
  const { id } = await api.secretRegisterDevice(device.publicB64, label);
  if (id !== device.id) {
    device = { ...device, id };
    await idb("readwrite", (s) => s.put(device, `user:${userId}`));
  }
  try {
    localStorage.setItem(ID_KEY(userId), String(id));
  } catch {
    /* не страшно */
  }
  return device;
}

// Подключиться к секретному чату на этом устройстве.
// Возвращает { status: waiting | active | other-device, encrypt, decrypt, emoji }
export async function openSecretChat(userId, conversationId) {
  const device = await getDevice(userId);
  let info = await api.secretInfo(conversationId);
  const iAmInitiator = info.initiator_id === userId;
  if (!iAmInitiator && info.peer_device_id == null) {
    info = await api.secretAccept(conversationId, device.id);
  }
  const mine = iAmInitiator ? info.initiator_device_id : info.peer_device_id;
  if (mine !== device.id) return { status: "other-device" };
  if (!info.active) return { status: "waiting" };
  const theirs = iAmInitiator ? info.peer_key : info.initiator_key;
  const key = await deriveChatKey(device.privateKey, theirs, conversationId);
  const cache = new Map();
  return {
    status: "active",
    emoji: await fingerprint(info.initiator_key, info.peer_key, conversationId),
    encrypt: (obj) => encryptPayload(key, conversationId, obj),
    decrypt: (messageId, payload) => {
      if (!cache.has(messageId)) {
        cache.set(messageId, decryptPayload(key, conversationId, payload).catch(() => null));
      }
      return cache.get(messageId);
    },
  };
}
