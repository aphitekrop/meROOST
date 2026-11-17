import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { API_URL } from "../config.js";
import { BUILD_ID } from "../build.js";

export default function DiagnosticsPage() {
  const [backend, setBackend] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    fetch(`${API_URL}/health`, { cache: "no-store", signal: controller.signal })
      .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then(setBackend).catch((e) => { if (e.name !== "AbortError") setError(e.message); });
    return () => controller.abort();
  }, []);
  return <div className="policy-page"><article className="card card-pad policy">
    <h1>Проверка локальной версии Roost</h1>
    <p>Интерфейс: <strong>{BUILD_ID}</strong></p>
    <p>API: <code>{API_URL}</code></p>
    <p>Сервер: <strong>{backend?.build || (backend ? "нет идентификатора новой сборки" : error || "проверяем…")}</strong></p>
    {backend && <p role="status">{backend.build === BUILD_ID ? "Версии интерфейса и сервера совпадают." : "Сервер другой версии. Закройте старое окно backend и запустите его из этой папки."}</p>}
    {backend && <pre style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(backend, null, 2)}</pre>}
    <p><Link to="/register">Регистрация: две отметки — 16+ и принятие правил</Link></p>
    <p><Link to="/terms">Условия использования</Link> · <Link to="/legal-contact">Обращения</Link></p>
    <h2>Что означает результат</h2>
    <p>Если этой страницы нет — открыт другой frontend, другая папка или старая оболочка из кеша. Если идентификаторы не совпадают — frontend и backend запущены из разных версий. Проверяйте адреса на одном origin: не смешивайте localhost и 127.0.0.1.</p>
    <p>Для приватности проверяйте изображение в новой закрытой записи. Аватары и материалы открытых записей остаются доступными без входа.</p>
    <p><Link to="/settings/data">Экспорт данных</Link> · <Link to="/settings/security">Удаление тестового аккаунта</Link></p>
    <p>Удаление проверяйте только на специально созданном тестовом аккаунте, не на основном.</p>
  </article></div>;
}
