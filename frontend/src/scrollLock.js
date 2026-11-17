// Пока открыт просмотр фото/видео, окно или история, страница под ними не прокручивается.
const OVERLAYS = ".modal-overlay, .lightbox, .pe-overlay, .story-overlay";

let locked = false;
function update() {
  const need = Boolean(document.querySelector(OVERLAYS));
  if (need !== locked) {
    locked = need;
    document.documentElement.classList.toggle("scroll-locked", need);
  }
}

new MutationObserver(update).observe(document.documentElement, { childList: true, subtree: true });
update();
