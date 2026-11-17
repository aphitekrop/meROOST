// Короткие всплывающие уведомления: const toast = useToast(); toast("Готово");
// Красное предупреждение антиспама показывается дольше и приходит из api.js само.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { setAntispamHandler } from "../api.js";

const ToastContext = createContext(() => {});

export function ToastProvider({ children }) {
  const [toast, setToast] = useState(null); // { text, danger }
  const timer = useRef(null);
  const lastDanger = useRef({ text: "", at: 0 });

  const show = useCallback((text) => {
    // То же сообщение уже показано красным (его выдал api.js) — не затираем обычным
    const last = lastDanger.current;
    if (text === last.text && Date.now() - last.at < 3000) return;
    clearTimeout(timer.current);
    setToast({ text, danger: false });
    timer.current = setTimeout(() => setToast(null), 2500);
  }, []);

  useEffect(() => {
    setAntispamHandler((text, level) => {
      clearTimeout(timer.current);
      lastDanger.current = { text, at: Date.now() };
      setToast({ text, danger: true, level });
      timer.current = setTimeout(() => setToast(null), level === "warning" ? 9000 : 12000);
    });
    return () => setAntispamHandler(() => {});
  }, []);

  return (
    <ToastContext.Provider value={show}>
      {children}
      {toast && (
        <div
          className={`toast${toast.danger ? " toast-danger" : ""}`}
          role={toast.danger ? "alert" : "status"}
          onClick={() => setToast(null)}
          title="Нажмите, чтобы закрыть"
        >
          <div className="toast-text">
            {toast.danger && <strong>Антиспам. </strong>}
            {toast.text}
          </div>
        </div>
      )}
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
