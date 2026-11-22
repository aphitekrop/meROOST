import { useEffect, useState } from "react";
import { api } from "../api.js";
export default function ProfileInviteScore({ username }) {
  const [result, setResult] = useState(null);
  useEffect(() => {
    let alive = true;
    setResult(null);
    api.profileRewardScore(username).then(r => alive && setResult(r)).catch(() => {});
    return () => { alive = false; };
  }, [username]);
  return result?.score != null ? <span className="muted small">Приглашения: {result.score} очков</span> : null;
}
