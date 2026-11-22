import { useState } from 'react';
import { api } from '../api.js';
import { useAuth } from '../auth.jsx';
import { useToast } from './Toast.jsx';
export default function ProfileTimezonePicker(){
 const {settings,setSettings}=useAuth(),toast=useToast();const [busy,setBusy]=useState(false);
 const zones=[...new Set(['Europe/Moscow','Asia/Yekaterinburg','Europe/Kaliningrad','Asia/Novosibirsk','Asia/Vladivostok','UTC',settings?.profile_timezone,...(Intl.supportedValuesOf?.('timeZone')||[])].filter(Boolean))];
 async function save(timezone){setBusy(true);try{setSettings(await api.profileTimezone(timezone));toast('Часовой пояс профиля сохранён');}catch(e){toast(e.message);}finally{setBusy(false);}}
 return <section className="card settings-section"><h3>Время профиля</h3><p className="muted small">Нужно для функций, зависящих от вашего местного времени. Часовой пояс не показывается другим пользователям. Старые публикации не пересчитываются.</p><label>Часовой пояс<select className="input" value={settings?.profile_timezone||''} disabled={busy} onChange={e=>save(e.target.value||null)}><option value="">Не указан</option>{zones.map(zone=><option key={zone} value={zone}>{zone}</option>)}</select></label><button className="btn btn-soft" disabled={busy} onClick={()=>save(Intl.DateTimeFormat().resolvedOptions().timeZone)}>Использовать время устройства</button></section>;
}
