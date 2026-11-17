// Поля ввода растут по мере набора текста и сжимаются после отправки (в том числе когда
// текст меняется программно). Рамка ручного изменения размера и полоса прокрутки скрыты стилями.
const MAX_SHARE = 0.4; // не выше 40% высоты экрана

const num = (v) => parseFloat(v) || 0;

function fit(el) {
  if (!(el instanceof HTMLTextAreaElement) || el.dataset.noAutosize !== undefined) return;
  if (!el.isConnected) return;
  const style = getComputedStyle(el);
  if (style.display === "none") return;
  el.style.height = "auto";
  let height = el.scrollHeight;
  if (style.boxSizing === "border-box") height += num(style.borderTopWidth) + num(style.borderBottomWidth);
  else height -= num(style.paddingTop) + num(style.paddingBottom);
  const cap = Math.round(window.innerHeight * MAX_SHARE);
  el.style.height = `${Math.min(height, cap)}px`;
  // Полоса прокрутки нужна, только если текст не поместился даже в максимальную высоту
  el.style.overflowY = el.scrollHeight > el.clientHeight + 1 ? "auto" : "hidden";
}

function fitSoon(el) {
  requestAnimationFrame(() => fit(el));
}

document.addEventListener("input", (e) => fit(e.target), true);
document.addEventListener("focusin", (e) => fit(e.target), true);
window.addEventListener("resize", () => document.querySelectorAll("textarea").forEach(fit));

// React сбрасывает текст после отправки через textarea.value = "" и не вызывает событие input,
// поэтому следим за самим присваиванием.
const descriptor = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value");
if (descriptor && descriptor.set) {
  Object.defineProperty(HTMLTextAreaElement.prototype, "value", {
    ...descriptor,
    set(next) {
      descriptor.set.call(this, next);
      fitSoon(this);
    },
  });
}

// Поля, появившиеся на странице позже (окна, редактирование)
new MutationObserver((mutations) => {
  for (const m of mutations) {
    for (const node of m.addedNodes) {
      if (node.nodeType !== 1) continue;
      if (node.matches?.("textarea")) fitSoon(node);
      node.querySelectorAll?.("textarea").forEach(fitSoon);
    }
  }
}).observe(document.documentElement, { childList: true, subtree: true });
