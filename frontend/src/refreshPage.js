// Reloading keeps the session and local keys; only unsent form contents can be lost.
export function hasUnsentDraft(root = document) {
  const forms = '.composer, .chat-composer, .edit-form, .comment-form';
  return [...root.querySelectorAll(forms)].some(form =>
    [...form.querySelectorAll('textarea, input:not([type]), input[type="text"]')]
      .some(field => field.value.trim()) ||
    form.querySelector('.attach, .attach-video, audio, .rec-bar')
  );
}

export function refreshPage() {
  if (hasUnsentDraft() && !window.confirm('Обновить страницу? Неотправленный текст и вложения будут потеряны.')) return false;
  window.location.reload();
  return true;
}

export function canStartPull(target) {
  if (!(target instanceof Element) || window.scrollY > 1) return false;
  if (document.documentElement.hasAttribute('data-kb') || document.documentElement.classList.contains('scroll-locked')) return false;
  if (document.querySelector('.modal-overlay, .lightbox, .pe-overlay, .story-overlay, .menu-portal, .account-dropdown')) return false;
  if (window.getSelection()?.toString()) return false;
  if (target.closest('input, textarea, select, button, a, video, audio, [contenteditable="true"], .story-rail')) return false;
  for (let parent = target; parent && parent !== document.body; parent = parent.parentElement) {
    const style = getComputedStyle(parent);
    if (/(auto|scroll)/.test(style.overflowY) && parent.scrollHeight > parent.clientHeight + 1) return false;
  }
  return true;
}
