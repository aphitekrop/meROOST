import { registerPlugin } from "@capacitor/core";
import { isAndroidApp } from "./native.js";
import { API_URL } from "./config.js";
import { api, tokenStore } from "./api.js";
const push = registerPlugin("RoostPush");
let device = null;
let generation = 0;

export async function nativePushState() {
  if (!isAndroidApp()) return null;
  const state = await push.status();
  device = state;
  return state.enabled ? state : null;
}

export async function enableNativePush() {
  if (!(await api.androidPushConfig()).enabled) throw new Error("Android push ещё не настроены на сервере");
  const attempt = ++generation;
  try {
    const sub = await push.prepare();
    if (attempt !== generation) throw new Error("Подписка отменена");
    await api.androidPushSubscribe(sub);
    if (attempt !== generation) throw new Error("Подписка отменена");
    await push.commit({ binding: sub.binding });
    device = { ...sub, enabled: true };
    return device;
  } catch (error) {
    if (attempt === generation) await push.disable().catch(() => {});
    throw error;
  }
}

export async function disableNativePush() {
  if (!isAndroidApp()) return;
  generation++;
  const token = tokenStore.get(); // capture before logout clears it
  const previous = device ? Promise.resolve(device) : push.status().catch(() => null);
  device = null;
  await push.disable(); // stops local display even when the server cannot be reached
  const sub = await previous;
  if (sub?.token && sub?.binding && token) await fetch(API_URL + "/push/android/unsubscribe", {
    method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify({ token: sub.token, binding: sub.binding }),
  }).catch(() => {});
}

export async function syncNativePush() {
  const attempt = generation;
  const state = await nativePushState();
  if (state && attempt === generation && tokenStore.get()) {
    await api.androidPushSubscribe({ token: state.token, binding: state.binding });
  }
}
