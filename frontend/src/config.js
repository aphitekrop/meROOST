// Название сети в одном месте: поменяйте, когда придумаете своё.
export const APP_NAME = "Roost";

// По умолчанию — "/api" на том же адресе, что и сайт (Vite пересылает запросы
// бэкенду, см. vite.config.js). Так сайт работает и с компьютера, и с телефона.
export const API_URL = import.meta.env.VITE_API_URL || "/api";

// Сервер отдаёт адреса фото как "/files/...". Дописываем адрес бэкенда.
// Внешние ссылки (https://...) оставляем как есть.
export function mediaUrl(url) {
  if (!url) return null;
  if (url.startsWith("/files/")) {
    // Прежняя версия кешировала вложения надолго. Новый адрес запрашивает проверку доступа.
    return API_URL + url + (url.includes("?") ? "&" : "?") + "access=2";
  }
  return url.startsWith("/") ? API_URL + url : url;
}
