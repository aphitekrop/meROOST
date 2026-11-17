// Плашка для забаненного: что случилось, что ещё доступно и как оправдаться.
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api.js";
import { useToast } from "./Toast.jsx";

export default function BannedBanner({ me }) {
  const navigate = useNavigate();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (!me?.restricted) return null;

  async function contactSupport() {
    setBusy(true);
    try {
      const conversation = await api.supportOpen();
      navigate(`/messages/${conversation.id}`);
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="banned-banner" role="alert">
      <div>
        {me.is_banned ? <b>ЗАБАНЕН.</b> : <b>Аккаунт ограничен.</b>} Лента, публикации и комментарии закрыты.
        Личные сообщения и поддержка работают.
        {!me.is_banned && " Ограничение выдал антиспам автоматически — модератор проверит его и снимет, если это ошибка."}
        {me.ban_reason && <> Причина: {me.ban_reason}</>}
      </div>
      <button className="btn btn-sm" onClick={contactSupport} disabled={busy}>
        Написать в поддержку
      </button>
    </div>
  );
}
