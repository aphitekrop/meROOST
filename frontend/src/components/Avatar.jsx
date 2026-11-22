import { FRAME_CODES } from "../cosmeticCatalog.js";
import { useState } from "react";
import { mediaUrl } from "../config.js";

// Фото пользователя или кружок с первой буквой имени.
export default function Avatar({ user, size = 40 }) {
  const [broken, setBroken] = useState(false);
  const [lastUrl, setLastUrl] = useState(user?.avatar_url);
  // Сменился аватар — пробуем показать заново
  if (user?.avatar_url !== lastUrl) {
    setLastUrl(user?.avatar_url);
    setBroken(false);
  }
  const style = { width: size, height: size, fontSize: Math.round(size * 0.42) };

  const frame = FRAME_CODES.includes(user?.cosmetics?.frame) ? user.cosmetics.frame : null;
  const wrap = node => frame ? <span className={`avatar-frame frame-${frame}`} style={{ width: size, height: size }}>{node}<span className="frame-ornament" aria-hidden="true">{frame === "beta_founder" ? "✦" : frame === "invite_10" ? "◆" : ""}</span></span> : node;
  if (user?.avatar_url && !broken) {
    return wrap(
      <img
        className="avatar"
        src={mediaUrl(user.avatar_url)}
        alt=""
        style={style}
        onError={() => setBroken(true)}
      />
    );
  }
  const letter = (user?.display_name || user?.username || "?").trim().charAt(0).toUpperCase();
  return wrap(
    <span className="avatar" style={style} aria-hidden="true">
      {letter}
    </span>
  );
}
