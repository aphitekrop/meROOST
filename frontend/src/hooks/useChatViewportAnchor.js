import { useLayoutEffect } from "react";

// Keyboard, orientation and text size should keep a reader at the same end of the chat.
export function useChatViewportAnchor(ref, conversationId, loading) {
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element || typeof ResizeObserver !== "function") return;
    let pinned = true;
    let width = element.clientWidth;
    let height = element.clientHeight;
    const onScroll = () => {
      // A resize may itself emit scroll before ResizeObserver runs.
      if (element.clientWidth !== width || element.clientHeight !== height) return;
      pinned = element.scrollHeight - element.scrollTop - element.clientHeight < 48;
    };
    const observer = new ResizeObserver(() => {
      width = element.clientWidth;
      height = element.clientHeight;
      if (pinned) element.scrollTop = element.scrollHeight;
    });
    element.addEventListener("scroll", onScroll, { passive: true });
    observer.observe(element);
    return () => { observer.disconnect(); element.removeEventListener("scroll", onScroll); };
  }, [ref, conversationId, loading]);
}
