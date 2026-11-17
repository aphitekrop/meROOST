/*
 * «Мостик» для отправки писем через ваш Gmail — если хостинг закрыл почтовые порты.
 * Сервер Roost отправляет запрос сюда по обычному HTTPS, а письмо уходит из вашего Gmail.
 * Бесплатно, до ~100 писем в сутки (лимит Google для обычных аккаунтов).
 *
 * Как включить:
 *  1. На сервере:  socnet relay-secret   — секретная строка.
 *  2. script.google.com → «Новый проект» → вставьте ЭТОТ файл целиком.
 *  3. Впишите секрет вместо ВСТАВЬТЕ_СЕКРЕТ, Ctrl+S.
 *  4. «Начать развертывание» → «Новое развертывание» → «Веб-приложение»,
 *     запуск от имени «Я», доступ «Все». Разрешите доступ («Дополнительные настройки»
 *     → «Перейти на страницу … (небезопасно)» → «Разрешить» — это ваш собственный скрипт).
 *  5. Откройте URL веб-приложения в браузере: должно быть {"ok":true,"version":3,...}.
 *  6. На сервере: socnet config — EMAIL_RELAY_URL=… и EMAIL_RELAY_SECRET=…
 *  7. Проверка:  socnet test-email ваша@почта
 * После любых правок скрипта: «Управление развертываниями» → карандаш → «Новая версия».
 */
const SECRET = "REPLACE_WITH_RANDOM_SHARED_SECRET";

function clean(s) {
  return String(s || "").trim().replace(/^EMAIL_RELAY_SECRET=/, "").replace(/^["']|["']$/g, "").trim();
}

// Открыть адрес в браузере — проверка, что работает именно эта версия
function doGet() {
  const s = clean(SECRET);
  return reply({ ok: true, version: 3, secret_length: s === "ВСТАВЬТЕ_СЕКРЕТ" ? 0 : s.length });
}

function doPost(e) {
  let data;
  try {
    data = JSON.parse(e.postData.contents);
  } catch (err) {
    return reply({ ok: false, error: "сервер прислал не JSON" });
  }
  const expected = clean(SECRET), got = clean(data.secret);
  if (!expected || expected === "ВСТАВЬТЕ_СЕКРЕТ") return reply({ ok: false, error: "в скрипте не вписан SECRET" });
  if (got !== expected) {
    let i = 0;
    while (i < got.length && i < expected.length && got[i] === expected[i]) i++;
    return reply({ ok: false, error: "секрет не совпал: от сервера " + got.length + " симв., в скрипте " + expected.length + ", совпадают первые " + i });
  }
  MailApp.sendEmail({ to: String(data.to), subject: String(data.subject).slice(0, 200),
    body: String(data.text).slice(0, 5000), name: String(data.name || "Roost") });
  return reply({ ok: true, left: MailApp.getRemainingDailyQuota() });
}

function reply(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
