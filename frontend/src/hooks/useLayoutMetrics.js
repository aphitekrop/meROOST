import { useLayoutEffect } from "react";

// Reserve the real navigation height, including large text and Android/iOS safe areas.
export function useLayoutMetrics(pathname) {
  useLayoutEffect(() => {
    const root = document.documentElement;
    const top = document.querySelector(".topbar");
    const nav = document.querySelector(".sidenav");
    const update = () => {
      if (top) root.style.setProperty("--topbar-height", `${Math.ceil(top.getBoundingClientRect().height)}px`);
      const fixed = nav && getComputedStyle(nav).position === "fixed";
      root.style.setProperty("--bottom-nav-height", `${fixed ? Math.ceil(nav.getBoundingClientRect().height) : 0}px`);
    };
    const observer = typeof ResizeObserver === "function" ? new ResizeObserver(update) : null;
    if (top) observer?.observe(top);
    if (nav) observer?.observe(nav);
    window.addEventListener("resize", update);
    update();
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", update);
      root.style.removeProperty("--topbar-height");
      root.style.removeProperty("--bottom-nav-height");
    };
  }, [pathname]);
}
