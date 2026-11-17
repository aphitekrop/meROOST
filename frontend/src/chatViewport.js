// iOS может прислать последнее событие viewport до окончания анимации клавиатуры.
const root = document.documentElement;
const viewport = window.visualViewport;
let frame;
let settle;

function update() {
  if (!viewport || viewport.scale > 1.01) return;
  const keyboard = window.innerHeight - viewport.height > 120;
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
