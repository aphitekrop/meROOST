// Only these markers are interpreted. HTML stays ordinary React text.
export const LINK_PATTERN = /\[(@(?:c\/)?[a-zA-Z0-9_]{3,32})\]\([^)\n]*\)|\[([^\]\n]{1,200})\]\((https?:\/\/[^)\s]+)\)|https?:\/\/\S+|\/stickers\/\d+|(?<![\p{L}\p{N}_@./])@(?:c\/)?[a-zA-Z0-9_]{3,32}(?![\p{L}\p{N}_@])|(?<![\p{L}\p{N}_/#@])#[\p{L}\p{N}_]{1,64}(?![\p{L}\p{N}_])/gu;

const tags = { "*": "em", "**": "strong", "__": "u", "~~": "del" };

export function inlineFormat(value) {
  const text = String(value ?? "");
  const pattern = new RegExp(`${LINK_PATTERN.source}|\\\\[\\\\*_~]|\\*+|__|~~`, "gu");
  const root = { children: [] };
  const stack = [root];
  let start = 0;
  const append = (value) => stack.at(-1).children.push(value);
  let match;
  while ((match = pattern.exec(text))) {
    append(text.slice(start, match.index));
    let token = match[0];
    // A bare URL may end immediately before the surrounding closing markers.
    if (/^https?:\/\//.test(token)) {
      let candidate = token.replace(/[.,!?;:»”"']+$/u, "");
      let closed = false;
      for (let i = stack.length - 1; i > 0; i--) {
        const marker = stack[i].marker;
        if (!candidate.endsWith(marker)) break;
        candidate = candidate.slice(0, -marker.length);
        closed = true;
      }
      if (closed) {
        pattern.lastIndex -= token.length - candidate.length;
        token = candidate;
      }
    }
    start = match.index + token.length;
    if (token.startsWith("\\")) {
      // Keep escaped symbols out of the formatting parser.
      append({ literal: token.slice(1) });
      continue;
    }
    if (!/^(\*{1,3}|__|~~)$/.test(token)) { append(token); continue; }
    const before = text[match.index - 1] || "";
    const after = text[start] || "";
    let remaining = token;
    const canClose = before && !/\s/.test(before);
    if (canClose) {
      while (stack.length > 1 && remaining.startsWith(stack.at(-1).marker)) {
        const node = stack.pop();
        node.closed = true;
        remaining = remaining.slice(node.marker.length);
      }
    }
    if (!remaining) continue;
    const canOpen = after && !/\s/.test(after);
    if (!canOpen || stack.length >= 32 || (remaining === "__" && /[\p{L}\p{N}_]/u.test(before))) {
      append(remaining);
      continue;
    }
    const markers = remaining === "***" ? ["**", "*"] : [remaining];
    for (const marker of markers) {
      const node = { marker, tag: tags[marker], children: [] };
      append(node);
      stack.push(node);
    }
  }
  append(text.slice(start));
  return root.children;
}
