import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { useTheme } from "../theme.js";
import { MoonIcon, SunIcon } from "./Icons.jsx";

// Переключение светлой/тёмной темы. Выбор сохраняется в аккаунте.
export function useThemeToggle() {
  const { theme, setPref } = useTheme();
  const { me, setSettings } = useAuth();
  const isDark = theme === "dark";
  const label = isDark ? "Светлая тема" : "Тёмная тема";

  function toggle() {
    const next = isDark ? "light" : "dark";
    setPref(next);
    if (me) {
      api
        .updateSettings({ theme: next })
        .then(setSettings)
        .catch(() => {});
    }
  }

  return { isDark, label, toggle };
}

// Кнопка-переключатель (на страницах входа и регистрации)
export default function ThemeToggle({ className = "" }) {
  const { isDark, label, toggle } = useThemeToggle();
  return (
    <button
      type="button"
      className={`btn btn-ghost btn-sm theme-toggle ${className}`}
      onClick={toggle}
      title={label}
      aria-label={label}
    >
      {isDark ? <SunIcon size={18} /> : <MoonIcon size={18} />}
    </button>
  );
}
