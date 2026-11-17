// Код восстановления: показывается один раз. Без почты это единственный способ вернуть доступ.
import { useState } from "react";
import { useToast } from "./Toast.jsx";

export default function RecoveryCode({ code, onDone, doneLabel = "Продолжить" }) {
  const toast = useToast();
  const [saved, setSaved] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      return toast("Код скопирован");
    } catch {
      // Clipboard API недоступен — старый способ через выделение текста
    }
    try {
      const area = document.createElement("textarea");
      area.value = code;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(area);
      if (ok) return toast("Код скопирован");
    } catch {
      // ниже подскажем, что делать
    }
    selectCode();
    toast("Не удалось скопировать автоматически — код выделен, нажмите Ctrl+C или скачайте файлом");
  }

  function selectCode() {
    const el = document.getElementById("recovery-code");
    if (!el) return;
    const range = document.createRange();
    range.selectNodeContents(el);
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
  }

  function download() {
    const blob = new Blob([`Код восстановления: ${code}\n`], { type: "text/plain" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "recovery-code.txt";
    link.click();
    URL.revokeObjectURL(link.href);
  }

  return (
    <div className="recovery">
      <p className="auth-sub">
        У вас нет почты, поэтому, если вы забудете пароль, вернуть доступ можно только по этому коду.
        <b> Мы не сможем показать его ещё раз.</b> Сохраните его в менеджере паролей или запишите.
      </p>
      <div id="recovery-code" className="recovery-code" aria-label="Код восстановления" onClick={selectCode}>{code}</div>
      <div className="row-gap">
        <button type="button" className="btn btn-soft btn-sm" onClick={copy}>Скопировать</button>
        <button type="button" className="btn btn-soft btn-sm" onClick={download}>Скачать файлом</button>
      </div>
      <label className="check-row">
        <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} />
        <span>Я сохранил(а) код восстановления</span>
      </label>
      <button className="btn btn-primary btn-block" disabled={!saved} onClick={onDone}>
        {doneLabel}
      </button>
    </div>
  );
}
