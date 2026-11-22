export function registrationInvite() {
  const code = new URLSearchParams(window.location.search).get("invite");
  return code && /^[A-Za-z0-9_-]{1,32}$/.test(code) ? code : null;
}
export function inviteHref(path) {
  const code = registrationInvite();
  return code ? `${path}?invite=${encodeURIComponent(code)}` : path;
}
