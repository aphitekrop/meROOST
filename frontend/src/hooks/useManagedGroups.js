import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { api } from "../api.js";
import { useAuth } from "../auth.jsx";

export const groupsChanged = () => window.dispatchEvent(new Event("roost:groups-changed"));

export function useManagedGroups(enabled = true) {
  const { me } = useAuth();
  const { pathname } = useLocation();
  const [state, setState] = useState({ user: null, items: [] });
  useEffect(() => {
    if (!enabled || !me) return;
    let alive = true;
    let request = 0;
    const load = () => {
      const current = ++request;
      api.myCommunities().then(items => {
        if (alive && current === request) setState({ user: me.id, items: items.filter(c => ["owner", "admin"].includes(c.my_role)) });
      }).catch(() => {});
    };
    load();
    window.addEventListener("roost:groups-changed", load);
    return () => { alive = false; window.removeEventListener("roost:groups-changed", load); };
  }, [me?.id, pathname, enabled]);
  return state.user === me?.id && enabled ? state.items : [];
}
