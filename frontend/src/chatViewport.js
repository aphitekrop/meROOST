// iOS может прислать последнее событие viewport до окончания анимации клавиатуры.
const root = document.documentElement;
const viewport = window.visualViewport;
let frame;
let settle;
let restingHeight = window.innerHeight;
let restingWidth = window.innerWidth;

function update() {
  if (!viewport || viewport.scale > 1.01) {
    root.style.removeProperty("--vvh");
    root.style.removeProperty("--vvt");
    delete root.dataset.kb;
    return;
  }
  const focused = document.activeElement;
  const editing = focused?.matches('textarea, input:not([type="checkbox"]):not([type="radio"]), [contenteditable="true"]');
  // Browser chrome/rotation must not be mistaken for the software keyboard.
  if (!editing || Math.abs(window.innerWidth - restingWidth) > 60) {
    restingHeight = window.innerHeight;
    restingWidth = window.innerWidth;
  }
  // Android may resize the whole WebView for IME, so visualViewport alone has no gap.
  const keyboard = editing && (window.innerHeight - viewport.height > 100 || restingHeight - window.innerHeight > 100);
  if (keyboard) {
    root.style.setProperty("--vvh", `${Math.round(viewport.height)}px`);
    root.style.setProperty("--vvt", `${Math.round(viewport.offsetTop)}px`);
    root.dataset.kb = "1";
  } else {
    root.style.removeProperty("--vvh");
    root.style.removeProperty("--vvt");
    delete root.dataset.kb;
  }
}

function refresh() {
  cancelAnimationFrame(frame);
  clearTimeout(settle);
  frame = requestAnimationFrame(update);
  settle = setTimeout(update, 420);
}

if (viewport) {
  viewport.addEventListener("resize", refresh);
  viewport.addEventListener("scroll", refresh);
  window.addEventListener("resize", refresh);
  window.addEventListener("pageshow", refresh);
  document.addEventListener("focusin", refresh);
  document.addEventListener("focusout", refresh);
  update();
}
