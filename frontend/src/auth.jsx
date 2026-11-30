import { disableNativePush, syncNativePush } from "./nativePush.js";
import { isAndroidApp } from "./native.js";
// Кто сейчас вошёл и его настройки. Доступно в любом компоненте через useAuth().
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, setUnauthorizedHandler, tokenStore } from "./api.js";
import { startRealtime, stopRealtime } from "./realtime.js";
import { receiveAppearance, startAppearanceSync, stopAppearanceSync } from "./appearance.js";
import { useRealtimeEvent } from "./hooks/useRealtimeEvent.js";
import { setThemePref } from "./theme.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [me, setMe] = useState(null);
  const [settings, setSettings] = useState(null);
  const [loading, setLoading] = useState(Boolean(tokenStore.get()));
  const [tokenVersion, setTokenVersion] = useState(0); // меняется, когда выдан новый токен
  // Куда перейти сразу после входа (например, новичка — к заполнению анкеты)
  const [afterLogin, setAfterLogin] = useState("/");

  const logout = useCallback(() => {
    if (isAndroidApp()) void disableNativePush().catch(() => {});
    stopAppearanceSync();
    tokenStore.clear();
    setMe(null);
    setSettings(null);
    setAfterLogin("/");
  }, []);

  // При открытии сайта: если токен сохранён — узнаём, чей он.
  useEffect(() => {
    setUnauthorizedHandler(logout);
    if (!tokenStore.get()) return;
    api
      .me()
      .then(setMe)
      .catch(error => {if(!error.testModeExpired)logout();})
      .finally(() => setLoading(false));
  }, [logout]);

  // Настройки аккаунта — сразу после входа. Тема из аккаунта применяется на этом устройстве.
  const userId = me?.id;
  useEffect(() => {
    if (!userId) return;
    let active = true;
    const refresh = (initial = false) => api.settings().then((s) => {
      if (!active) return;
      setSettings(s);
      setThemePref(s.theme);
      if (initial) startAppearanceSync(userId, s.appearance);
      else receiveAppearance(s.appearance);
    }).catch(() => {});
    const resume = () => { if (!document.hidden) refresh(); };
    refresh(true);
    document.addEventListener("visibilitychange", resume);
    return () => {
      active = false;
      document.removeEventListener("visibilitychange", resume);
      stopAppearanceSync();
    };
  }, [userId]);

  useRealtimeEvent("appearance_updated", ({ theme, appearance }) => {
    if (!userId) return;
    setThemePref(theme);
    receiveAppearance(appearance);
    setSettings((current) => current ? { ...current, theme, appearance } : current);
  });

  // Пока пользователь вошёл — держим соединение реального времени
  useEffect(() => {
    if (!userId) return;
    startRealtime(tokenStore.get());
    return stopRealtime;
  }, [userId, tokenVersion]);

  // Вход по готовому токену (после регистрации, Google, сброса пароля)
  const loginWithToken = useCallback(async (token, next = "/") => {
    tokenStore.set(token);
    const user = await api.me();
    setAfterLogin(user.privacy_chosen === false ? "/welcome" : next);
    setMe(user);
  }, []);

  const login = useCallback(
    async (username, password) => {
      const { access_token } = await api.login(username, password);
      await loginWithToken(access_token);
    },
    [loginWithToken]
  );

  // После смены пароля или «выйти везде» сервер выдаёт новый токен этому устройству
  const replaceToken = useCallback((token) => {
    tokenStore.set(token);
    setTokenVersion((v) => v + 1);
    if (isAndroidApp()) void syncNativePush().catch(() => {});
  }, []);

  const value = useMemo(
    () => ({
      me, setMe, settings, setSettings, loading, login, loginWithToken, logout, replaceToken, afterLogin,
    }),
    [me, settings, loading, login, loginWithToken, logout, replaceToken, afterLogin]
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}
