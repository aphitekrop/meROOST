import { useEffect, useMemo, useState } from "react";
import { api } from "../../api.js";
import Modal from "../Modal.jsx";
import { useToast } from "../Toast.jsx";

const LIMITS = [
  ["requests", "Запросов в день", "1"],
  ["tokens", "Токенов в день", "1000"],
  ["usd", "Бюджет в день, $", "0.01"],
];

function toForm(s) {
  return {
    enabled: s.enabled,
    ai_model: s.ai_model || "",
    user_requests: String(s.user_requests),
    user_tokens: String(s.user_tokens),
    user_usd: String(s.user_usd),
    global_requests: String(s.global_requests),
    global_tokens: String(s.global_tokens),
    global_usd: String(s.global_usd),
    max_answer_tokens: String(s.max_answer_tokens),
    knowledge: s.knowledge || "",
  };
}

const num = (v) => Number(String(v).replace(",", ".")) || 0;

function money(n) {
  if (!n) return "0";
  return n < 0.01 ? Number(n).toPrecision(2) : Number(n).toFixed(2);
}

function price(m) {
  if (m.free) return "бесплатная";
  return `$${money(m.prompt_m)} / $${money(m.completion_m)} за 1 млн токенов`;
}

// Панель настроек ИИ. Её можно встроить и во вкладку «Модерация»: <AiAdminPanel />
export function AiAdminPanel() {
  const toast = useToast();
  const [data, setData] = useState(null);
  const [form, setForm] = useState(null);
  const [models, setModels] = useState(null);
  const [q, setQ] = useState("");
  const [paid, setPaid] = useState(true);
  const [busy, setBusy] = useState(false);
  const [test, setTest] = useState(null);

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  useEffect(() => {
    api
      .roostAiAdmin()
      .then((d) => {
        setData(d);
        setForm(toForm(d.settings));
      })
      .catch((e) => toast(e.message));
    api.roostAiModels().then(setModels).catch(() => setModels([]));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return (models || [])
      .filter((m) => (paid || m.free) && (!needle || `${m.id} ${m.name}`.toLowerCase().includes(needle)))
      .slice(0, 80);
  }, [models, q, paid]);

  if (!form || !data) return <div className="spinner" />;
  const u = data.usage;
  const chosen = (models || []).find((m) => m.id === form.ai_model);

  async function save() {
    setBusy(true);
    try {
      const d = await api.roostAiAdminSave({
        enabled: form.enabled,
        ai_model: form.ai_model.trim(),
        user_requests: Math.round(num(form.user_requests)),
        user_tokens: Math.round(num(form.user_tokens)),
        user_usd: num(form.user_usd),
        global_requests: Math.round(num(form.global_requests)),
        global_tokens: Math.round(num(form.global_tokens)),
        global_usd: num(form.global_usd),
        max_answer_tokens: Math.round(num(form.max_answer_tokens)) || 600,
        knowledge: form.knowledge,
      });
      setData(d);
      setForm(toForm(d.settings));
      toast("Настройки сохранены");
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function runTest() {
    setTest({ busy: true });
    try {
      setTest(await api.roostAiTest({ ai_model: form.ai_model.trim() }));
    } catch (e) {
      setTest({ ok: false, error: e.message });
    }
  }

  return (
    <div className="ai-admin">
      <p className="muted small">
        Ключ OpenRouter: {data.key_hint ? `задан (${data.key_hint})` : "не задан"}. Он хранится в backend/.env и здесь не
        меняется.
      </p>
      <p className="small">
        Сегодня по всей сети: {u.requests} запросов, {u.tokens} токенов, ${money(u.usd)}.
      </p>
      <label className="ai-check">
        <input type="checkbox" checked={form.enabled} onChange={(e) => set("enabled", e.target.checked)} /> ИИ включён для
        всех
      </label>

      <h4 className="ai-h">Модель</h4>
      <p className="small">
        Сейчас: <b>{form.ai_model || "авто (бесплатные модели)"}</b>
        {chosen && <span className="muted"> · {price(chosen)}</span>}
      </p>
      {form.ai_model && !form.ai_model.endsWith(":free") && chosen && !chosen.free && (
        <p className="small ai-warn">Платная модель тратит деньги на вашем счёте OpenRouter. Задайте бюджет ниже.</p>
      )}
      <div className="ai-row">
        <input className="input" placeholder="Поиск: gpt, claude, llama…" value={q} onChange={(e) => setQ(e.target.value)} />
        <label className="ai-check">
          <input type="checkbox" checked={paid} onChange={(e) => setPaid(e.target.checked)} /> платные
        </label>
      </div>
      {models === null && <div className="spinner" />}
      {models?.length === 0 && <p className="muted small">Не удалось получить список моделей у OpenRouter.</p>}
      <div className="ai-model-list">
        <button type="button" className={`ai-model${form.ai_model === "" ? " active" : ""}`} onClick={() => set("ai_model", "")}>
          <b>Авто</b>
          <span className="muted small">сама выбирает бесплатную из списка OpenRouter</span>
        </button>
        {shown.map((m) => (
          <button
            key={m.id}
            type="button"
            className={`ai-model${form.ai_model === m.id ? " active" : ""}`}
            onClick={() => set("ai_model", m.id)}
          >
            <b>{m.name}</b>
            <span className="muted small">
              {m.id} · {price(m)} · контекст {Math.round(m.context / 1000)}k
            </span>
          </button>
        ))}
      </div>
      <div className="ai-row">
        <button type="button" className="btn btn-soft btn-sm" disabled={test?.busy} onClick={runTest}>
          Проверить модель
        </button>
        {test && !test.busy && test.ok && (
          <span className="small">
            ✅ «{test.text}» (токенов: {test.tokens}, ≈${money(test.usd)})
          </span>
        )}
        {test && !test.busy && !test.ok && <span className="small ai-warn">❌ {test.error}</span>}
        {test?.busy && <span className="small muted">Проверяю…</span>}
      </div>
      <p className="muted small">Проверка использует выбранную модель, но ещё не сохранённую. Она не входит в лимиты людей.</p>

      <h4 className="ai-h">Лимиты</h4>
      <p className="muted small">0 означает «без ограничения». Лимиты обнуляются каждую ночь по UTC.</p>
      <table className="ai-limits">
        <thead>
          <tr>
            <th></th>
            <th>На человека</th>
            <th>На всю сеть</th>
          </tr>
        </thead>
        <tbody>
          {LIMITS.map(([k, label, step]) => (
            <tr key={k}>
              <td>{label}</td>
              {["user", "global"].map((who) => (
                <td key={who}>
                  <input
                    className="input"
                    type="number"
                    min="0"
                    step={step}
                    value={form[`${who}_${k}`]}
                    onChange={(e) => set(`${who}_${k}`, e.target.value)}
                  />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted small">
        Бюджет считается по цене, которую сообщает OpenRouter. Лимит проверяется перед запросом, поэтому последний ответ
        может немного превысить его.
      </p>
      <label className="field">
        <span className="field-label">Максимум токенов в одном ответе</span>
        <input
          className="input"
          type="number"
          min="50"
          max="4000"
          value={form.max_answer_tokens}
          onChange={(e) => set("max_answer_tokens", e.target.value)}
        />
      </label>

      <h4 className="ai-h">Что бот знает о сети</h4>
      <p className="muted small">
        Публичные сведения, на которые ИИ может опираться: правила, как что делается, что нового. Не пишите сюда
        ничего личного и секретного: текст уходит в OpenRouter при каждом вопросе.
      </p>
      <textarea
        className="input"
        rows={6}
        maxLength={4000}
        value={form.knowledge}
        placeholder="Например: Roost — небольшая закрытая сеть. Чтобы добавить друга, откройте его профиль и нажмите «Добавить»…"
        onChange={(e) => set("knowledge", e.target.value)}
      />

      <button type="button" className="btn btn-primary" disabled={busy} onClick={save}>
        Сохранить
      </button>
    </div>
  );
}

// Кнопка для панели чата с Roost: видна только администратору
export function AiAdminButton() {
  const [ok, setOk] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    api
      .roostAiAdmin()
      .then(() => setOk(true))
      .catch(() => setOk(false));
  }, []);

  if (!ok) return null;
  return (
    <>
      <button type="button" className="btn btn-soft btn-sm" onClick={() => setOpen(true)}>
        ⚙️ ИИ (админ)
      </button>
      {open && (
        <Modal title="Настройки ИИ" onClose={() => setOpen(false)}>
          <AiAdminPanel />
        </Modal>
      )}
    </>
  );
}
