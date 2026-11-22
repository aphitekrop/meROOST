import ProfileBasePicker from "./ProfileBasePicker.jsx";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { EXTRA_PALETTES } from "../cosmeticCatalog.js";
import { Link } from "react-router-dom";
import { useEffect, useRef, useState } from "react";
import {
  BUBBLES, CHAT_BGS, DENSITIES, DIMS, FONTS, HUE_MAX, HUE_MIN, POWERS, RADII, SCALES, SCHEMES, SCOPES, STYLES,
  useAppearance,
} from "../appearance.js";
import { useToast } from "./Toast.jsx";

function Segmented({ options, value, onChange }) {
  return (
    <div className="segmented">
      {options.map((o) => (
        <button key={String(o.id)} type="button" className={o.id === value ? "active" : ""} onClick={() => onChange(o.id)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

function Row({ label, hint, children }) {
  return (
    <div className="choice-row ap-row">
      <span className="switch-label">
        {label}
        {hint && <span className="muted small ap-hint">{hint}</span>}
      </span>
      {children}
    </div>
  );
}

function Slider({ label, value, min, max, step = 5, onChange }) {
  return (
    <div className="choice-row ap-row">
      <span className="switch-label">{label}</span>
      <div className="ap-slider">
        <input className="ap-range" type="range" min={min} max={max} step={step} value={value}
          onChange={(e) => onChange(Number(e.target.value))} />
        <output>{value}%</output>
      </div>
    </div>
  );
}

function Group({ title, children }) {
  return (
    <>
      <h4 className="ap-group">{title}</h4>
      <div className="settings-rows">{children}</div>
    </>
  );
}

const YES_NO = (yes, no) => [
  { id: true, label: yes },
  { id: false, label: no },
];

export default function AppearancePanel() {
  const app = useAppearance();
  const { me } = useAuth();
  const [palettes,setPalettes] = useState([]);
  useEffect(()=>{ let alive=true;api.rewards().then(r=>alive&&setPalettes(r.items.filter(i=>i.kind==="palette"&&i.unlocked).map(i=>i.code))).catch(()=>{});return()=>{alive=false;}; },[]);
  const toast = useToast();
  useEffect(() => {
    const onError = () => toast("Не удалось сохранить оформление в аккаунте. Попробуйте ещё раз.");
    window.addEventListener("roost:appearance-error", onError);
    return () => window.removeEventListener("roost:appearance-error", onError);
  }, [toast]);
  const fileRef = useRef(null);
  const pattern = app.style !== "none" && app.style !== "photo";

  async function onPhoto(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      await app.setPhoto(file);
      toast("Фон установлен");
    } catch (err) {
      toast(err.message);
    }
  }

  return (
    <div className="card settings-section">
      <h3>Оформление</h3>
      <ProfileBasePicker />
      <p className="settings-hint muted">Сохраняется в аккаунте и применяется на ваших устройствах.</p>

      <div className="ap-preview" aria-hidden="true">
        <div className="ap-bubble theirs">Привет! Как тебе новый вид?</div>
        <div className="ap-bubble mine">Очень нравится 🙂</div>
      </div>

      <label className="row-gap">
        <input type="checkbox" checked={app.tintStatus} onChange={(e) => app.set({ tintStatus: e.target.checked })} />
        Окрашивать строку состояния
      </label>
      <Group title="Цвет приложения">
        <div className="choice-row ap-row">
          <span className="switch-label">Оттенок</span>
          <div className="ap-swatches">
            {SCHEMES.map((s) => (
              <button key={s.id} type="button" className={`ap-scheme ${app.hue === s.hue ? "active" : ""}`}
                onClick={() => app.set({ hue: s.hue })}>
                <i style={{ background: `hsl(${s.hue} 70% 58%)` }} />
                {s.label}
              </button>
            ))}
          </div>
        </div>
        <div className="ap-earned-colors"><span className="switch-label">Цвета за достижения</span><div className="ap-swatches">{[...EXTRA_PALETTES].sort((a,b)=>Number(palettes.includes(b.id))-Number(palettes.includes(a.id))).map(s=>{
          const unlocked=palettes.includes(s.id)||me?.role==="admin";
          return <button key={s.id} type="button" className={`ap-scheme ${app.hue===s.hue?"active":""}`} disabled={!unlocked} aria-label={`${s.label}${unlocked?"":" · Закрыто"}`} title={s.limited?s.label:unlocked?`${s.label}: ${s.features}`:"Откройте цвет в достижениях"} onClick={()=>app.set({hue:s.hue})}><i style={{background:unlocked?`hsl(${s.hue} 85% 55%)`:"var(--surface-soft)"}}>{!unlocked&&<span aria-hidden="true">◇</span>}</i>{s.label}{!unlocked&&<small>Закрыто</small>}</button>;
        })}</div>{EXTRA_PALETTES.find(s=>s.hue===app.hue)&&<p className="muted small ap-palette-feature" aria-live="polite">{EXTRA_PALETTES.find(s=>s.hue===app.hue).features}</p>}<Link className="small" to="/settings/appearance/customization">Открыть достижения</Link></div>
        <div className="choice-row ap-row">
          <span className="switch-label">Плавный оттенок голубой гаммы</span>
          <input className="ap-range ap-hue" type="range" min={HUE_MIN} max={HUE_MAX} value={Math.min(HUE_MAX,Math.max(HUE_MIN,app.hue))}
            aria-label="Оттенок" onChange={(e) => app.set({ hue: Number(e.target.value) })} />
        </div>
        <Row label="Что красить" hint="Выбранный цвет интерфейса">
          <Segmented options={YES_NO("Весь интерфейс", "Только акценты")} value={app.tintApp}
            onChange={(v) => app.set({ tintApp: v })} />
        </Row>
      </Group>

      <Group title="Стиль и фон">
        <div className="ap-styles">
          {STYLES.map((s) => (
            <button key={s.id} type="button" className={`ap-style ${app.style === s.id ? "active" : ""}`}
              onClick={() => (s.id === "photo" && !app.hasPhoto ? fileRef.current?.click() : app.set({ style: s.id }))}>
              <span className="glyph">{s.glyph}</span>
              {s.label}
            </button>
          ))}
        </div>
        <input ref={fileRef} type="file" accept="image/*" hidden onChange={onPhoto} />
        {app.style !== "none" && (
          <>
            <Row label="Где показывать">
              <Segmented options={SCOPES} value={app.scope} onChange={(v) => app.set({ scope: v })} />
            </Row>
            {pattern && (
              <>
                <Row label="Яркость рисунка">
                  <Segmented options={POWERS} value={app.power} onChange={(v) => app.set({ power: v })} />
                </Row>
                <Row label="Размер рисунка">
                  <Segmented options={SCALES} value={app.scale} onChange={(v) => app.set({ scale: v })} />
                </Row>
              </>
            )}
            {app.style === "photo" && (
              <>
                <Row label="Затемнение фото">
                  <Segmented options={DIMS} value={app.dim} onChange={(v) => app.set({ dim: v })} />
                </Row>
                <Row label="Своё фото" hint="Остаётся только на этом устройстве">
                  <div className="ap-buttons">
                    <button type="button" className="btn btn-soft btn-sm" onClick={() => fileRef.current?.click()}>
                      Выбрать другое
                    </button>
                    <button type="button" className="btn btn-soft btn-sm danger-text" onClick={() => app.removePhoto()}>
                      Убрать
                    </button>
                  </div>
                </Row>
              </>
            )}
            {app.style !== "photo" && (
              <Row label="Украшения у логотипа" hint="Неподвижные">
                <Segmented options={YES_NO("Да", "Нет")} value={app.deco} onChange={(v) => app.set({ deco: v })} />
              </Row>
            )}
          </>
        )}
        <Row label="Цвет фона чатов">
          <Segmented options={CHAT_BGS} value={app.chatBg} onChange={(v) => app.set({ chatBg: v })} />
        </Row>
      </Group>

      <Group title="Текст">
        <Row label="Шрифт" hint="Берётся из шрифтов вашего устройства">
          <Segmented options={FONTS} value={app.font} onChange={(v) => app.set({ font: v })} />
        </Row>
        <Slider label="Размер текста" value={app.textSize} min={85} max={130} onChange={(v) => app.set({ textSize: v })} />
        <Slider label="Текст в сообщениях" value={app.msgSize} min={85} max={140} onChange={(v) => app.set({ msgSize: v })} />
      </Group>

      <Group title="Сообщения и блоки">
        <Row label="Форма пузырей">
          <Segmented options={BUBBLES} value={app.bubble} onChange={(v) => app.set({ bubble: v })} />
        </Row>
        <Row label="Мои сообщения">
          <Segmented options={YES_NO("Градиент", "Однотонные")} value={app.bubbleGradient}
            onChange={(v) => app.set({ bubbleGradient: v })} />
        </Row>
        <Row label="Углы блоков">
          <Segmented options={RADII} value={app.radius} onChange={(v) => app.set({ radius: v })} />
        </Row>
        <Row label="Плотность">
          <Segmented options={DENSITIES} value={app.density} onChange={(v) => app.set({ density: v })} />
        </Row>
      </Group>

      <div className="ap-footer">
        <button type="button" className="btn btn-soft btn-sm" onClick={() => app.reset()}>
          Сбросить всё
        </button>
      </div>
    </div>
  );
}
