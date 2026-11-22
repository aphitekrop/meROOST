import { useState } from "react";
import { api } from "../api.js";
import { useToast } from "./Toast.jsx";

export default function InviteCopyButton({label}) {
  const toast=useToast();
  const [busy,setBusy]=useState(false);
  async function copy() {
    if(busy)return;
    setBusy(true);
    try {
      const {invite_code}=await api.rewards();
      const url=`${window.location.origin}/register?invite=${encodeURIComponent(invite_code)}`;
      if(navigator.clipboard?.writeText) await navigator.clipboard.writeText(url);
      else {
        const input=document.createElement("textarea");input.value=url;input.style.position="fixed";input.style.opacity="0";document.body.append(input);input.select();
        try {if(!document.execCommand("copy"))throw new Error("Копирование недоступно");} finally {input.remove();}
      }
      toast("Приглашение скопировано");
    } catch(e) {toast(e.message||"Не удалось скопировать приглашение");}
    finally {setBusy(false);}
  }
  return <button type="button" className={`btn btn-soft ${label?"invite-copy-label":"icon-btn invite-copy"}`} disabled={busy} onClick={copy} title="Копировать приглашение друга" aria-label="Копировать приглашение друга"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/></svg>{label}</button>;
}
