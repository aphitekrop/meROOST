import { useCallback, useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { plural } from "../utils.js";

const REFRESH_MS = 30_000;
const num = new Intl.NumberFormat("ru-RU");

function bytes(n) {
  if (!n) return "0 Б";
  const units = ["Б", "КБ", "МБ", "ГБ", "ТБ"];
  const i = Math.min(units.length - 1, Math.floor(Math.log(n) / Math.log(1024)));
  return `${(n / 1024 ** i).toFixed(i > 1 ? 1 : 0)} ${units[i]}`;
}

function uptime(sec) {
  const d = Math.floor(sec / 86400);
  const h = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60);
  return d ? `${d} д ${h} ч` : h ? `${h} ч ${m} мин` : `${m} мин`;
}

function Tile({ label, value, hint, accent }) {
  return (
    <div className={`stat-tile ${accent ? `accent-${accent}` : ""}`}>
      <span className="stat-label">{label}</span>
      <span className="stat-value">{typeof value === "number" ? num.format(value) : value}</span>
      {hint && <span className="stat-hint">{hint}</span>}
    </div>
  );
}

// Столбики по дням за 30 дней; наведение/нажатие показывает число
function DayChart({ title, data, unit }) {
  const max = Math.max(1, ...data.map((d) => d.count));
  const total = data.reduce((s, d) => s + d.count, 0);
  const fmt = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short" });
  return (
    <section className="card card-pad stat-chart">
      <header>
        <h2>{title}</h2>
        <span className="muted small">
          за 30 дней: {num.format(total)} {unit}
        </span>
      </header>
      <div className="bars" role="img" aria-label={`${title}: ${data.map((d) => d.count).join(", ")}`}>
        {data.map((d) => (
          <span key={d.day} className="bar" title={`${fmt.format(new Date(d.day))}: ${d.count}`}>
            <span style={{ height: `${(d.count / max) * 100}%` }} />
          </span>
        ))}
      </div>
      <div className="bars-axis muted small">
        <span>{fmt.format(new Date(data[0].day))}</span>
        <span>сегодня</span>
      </div>
    </section>
  );
}

// Статистика сайта — только для владельца (роль admin). Только общие цифры.
export default function StatsPage() {
  const { me } = useAuth();
  const [s, setS] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(() => {
    api.adminStats().then(data => { setS(data); setError(null); }).catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(() => !document.hidden && load(), REFRESH_MS);
    return () => clearInterval(t);
  }, [load]);

  if (me.role !== "admin") return <Navigate to="/" replace />;
  if (error) return <div className="card card-pad alert alert-error">{error}</div>;
  if (!s) return <div className="card card-pad"><div className="spinner" /></div>;

  const pct = (a, b) => (b ? `${Math.round((a / b) * 100)}%` : "—");
  const diskUsed = s.disk_total_bytes - s.disk_free_bytes;

  return (
    <>
      <div className="card card-pad stats-head">
        <h1>Статистика</h1>
        <span className="muted small">
          Обновляется каждые 30 секунд · сервер работает {uptime(s.uptime_seconds)}
        </span>
      </div>

      <section className="stats-group">
        <h2>Люди</h2>
        <div className="stats-grid">
          <Tile label="Всего аккаунтов" value={s.users_total} />
          <Tile label="В сети сейчас" value={s.online_now} accent="green" />
          <Tile label="Новых сегодня" value={s.users_today} hint={`за 7 дней: ${s.users_7d} · за 30: ${s.users_30d}`} />
          <Tile label="Заходили сегодня" value={s.active_today} hint={pct(s.active_today, s.users_total) + " от всех"} />
          <Tile label="За 7 дней" value={s.active_7d} hint={pct(s.active_7d, s.users_total)} />
          <Tile label="За 30 дней" value={s.active_30d} hint={pct(s.active_30d, s.users_total)} />
          <Tile
            label="Заброшенные"
            value={s.abandoned}
            accent="amber"
            hint={`не заходят больше недели · из них ${s.never_returned} ${plural(s.never_returned, ["ушёл", "ушли", "ушли"])} в первый же день`}
          />
          <Tile label="Через Google" value={s.users_google} hint={pct(s.users_google, s.users_total)} />
          <Tile label="С push на телефоне" value={s.push_devices} hint="устройств" />
          <Tile label="Заблокированы" value={s.users_banned} accent={s.users_banned ? "red" : null} />
        </div>
      </section>

      <section className="stats-group">
        <h2>APK и веб</h2>
        <div className="stats-grid">
          <Tile label="Сейчас в APK" value={s.online_android ?? "—"} hint="людей с подключённым приложением" />
          <Tile label="Сейчас в вебе" value={s.online_web ?? "—"} hint="браузер и установленная веб-версия" />
          <Tile label="Сейчас в обоих" value={s.online_both ?? "—"} hint="учтены в обеих категориях выше" />
          <Tile label="Сегодня в APK" value={s.today_android ?? "—"} />
          <Tile label="Сегодня в вебе" value={s.today_web ?? "—"} />
          <Tile label="Сегодня в обоих" value={s.today_both ?? "—"} />
          <Tile label="Клиент не определён" value={s.online_unknown ?? "—"} hint={`сейчас · за сегодня: ${s.today_unknown ?? "—"}`} />
        </div>
        <p className="muted small">Считаются аккаунты, не вкладки и не установки. Один человек может пользоваться обоими вариантами — категории нельзя складывать. Дни считаются по UTC. Разделение собирается с этого обновления; старые клиенты могут оставаться неопределёнными.</p>
      </section>

      <DayChart title="Регистрации" data={s.registrations} unit="аккаунтов" />
      <DayChart title="Активные люди по дням" data={s.active_users} unit="визитов" />
      <DayChart title="Сообщения" data={s.messages} unit="сообщений" />

      <section className="stats-group">
        <h2>Контент</h2>
        <div className="stats-grid">
          <Tile label="Записи" value={s.posts_total} hint={`сегодня: ${s.posts_today}`} />
          <Tile label="Комментарии" value={s.comments_total} />
          <Tile label="Лайки" value={s.likes_total} />
          <Tile label="Сообщения" value={s.messages_total} hint={`сегодня: ${s.messages_today}`} />
          <Tile label="Секретные чаты" value={s.secret_chats} hint="содержимое серверу не видно" />
          <Tile label="Групповые чаты" value={s.group_chats} />
          <Tile label="Сообщества" value={s.communities} />
          <Tile label="Истории сейчас" value={s.stories_active} />
          <Tile label="Видео и кружочки" value={s.videos} />
          <Tile label="Голосовые" value={s.voices} />
          <Tile label="Пользовательские стикерпаки" value={s.sticker_packs_total ?? "—"} />
          <Tile label="Жалобы ждут" value={s.reports_open} accent={s.reports_open ? "red" : null} />
        </div>
      </section>

      <section className="stats-group">
        <h2>Сервер</h2>
        <div className="stats-grid">
          <Tile
            label="Диск"
            value={`${bytes(diskUsed)} / ${bytes(s.disk_total_bytes)}`}
            hint={`свободно ${bytes(s.disk_free_bytes)}`}
            accent={s.disk_free_bytes < s.disk_total_bytes * 0.1 ? "red" : null}
          />
          <Tile label="Фото и видео" value={bytes(s.uploads_bytes)} />
          <Tile label="Архив" value={bytes(s.archive_bytes)} />
          <Tile label="База данных" value={bytes(s.db_bytes)} />
          {s.memory_total_bytes > 0 && (
            <Tile
              label="Память"
              value={`${bytes(s.memory_total_bytes - s.memory_free_bytes)} / ${bytes(s.memory_total_bytes)}`}
              hint={`свободно ${bytes(s.memory_free_bytes)}`}
            />
          )}
        </div>
      </section>
    </>
  );
}
