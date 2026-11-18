// Share the same link rules between posts, comments and messages.
export function textLink(value, origin, trim = true) {
  let href = value, suffix = "";
  if (trim) {
    while (href) {
      const last = href.at(-1);
      const opening = { ")": "(", "]": "[", "}": "{" }[last];
      const extraClosing = opening && href.split(last).length > href.split(opening).length;
      if (!/[.,!?;:»”"']/.test(last) && !extraClosing) break;
      suffix = last + suffix;
      href = href.slice(0, -1);
    }
  }
  try {
    const url = new URL(href, origin);
    if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) return null;
    const sameOrigin = url.origin === origin;
    const resource = /^\/(api|android|errors)(\/|$)/.test(url.pathname);
    return { href: url.href, to: url.pathname + url.search + url.hash, internal: sameOrigin && !resource,
      pathname: url.pathname, sameOrigin, label: href, suffix };
  } catch { return null; }
}
