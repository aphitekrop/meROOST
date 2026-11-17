import { useEffect, useId, useState } from "react";
import { api } from "../api.js";

const messages = {
  taken: "Этот никнейм занят",
  reserved: "Этот никнейм зарезервирован",
};

export function useUsernameAvailability(value, current = "") {
  const id = useId();
  const username = value.trim().toLowerCase();
  const [checked, setChecked] = useState(null);
  const [rejected, setRejected] = useState(null);

  useEffect(() => {
    setChecked(null);
    setRejected(null);
    if (!/^[a-z0-9_]{3,32}$/.test(username) || username === current.toLowerCase()) return undefined;
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const result = await api.usernameAvailability(username);
        if (active) setChecked({ username, reason: result.reason });
      } catch {
        // При недоступной подсказке проверку всё равно выполнит сервер при отправке формы.
      }
    }, 300);
    return () => { active = false; clearTimeout(timer); };
  }, [username, current]);

  const reason = rejected?.username === username ? rejected.reason : checked?.username === username ? checked.reason : null;
  const message = messages[reason];
  return {
    message,
    id,
    inputProps: message ? { "aria-invalid": true, "aria-describedby": id } : {},
    showSubmitError(error) {
      const reason = Object.keys(messages).find((key) => messages[key] === error.message);
      if (error.status !== 409 || !reason) return false;
      setRejected({ username, reason });
      return true;
    },
  };
}

export default function UsernameAvailability({ check }) {
  return check.message ? <span id={check.id} className="alert alert-error username-unavailable" role="alert">
    {check.message}
  </span> : null;
}
