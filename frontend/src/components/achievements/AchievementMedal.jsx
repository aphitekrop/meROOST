const marks = { start: "✧", rhythm: "◷", create: "✎", social: "♡", audience: "✦", invite: "↗", groups: "⌂", stickers: "☺", special: "✶" };
export default function AchievementMedal({ item, size = 48 }) {
  const hidden = item.secret && !item.unlocked;
  return <span className={`achievement-medal rarity-${item.rarity || "unknown"} ${item.unlocked ? "earned" : ""}`} style={{ width:size, height:size }} aria-hidden="true">
    <svg viewBox="0 0 64 64"><path d="M32 3 56 17v30L32 61 8 47V17Z" fill="currentColor" opacity=".15" /><path d="M32 3 56 17v30L32 61 8 47V17Z" fill="none" stroke="currentColor" strokeWidth="2" /><circle cx="32" cy="32" r="20" fill="none" stroke="currentColor" opacity=".5" /><text x="32" y="40" textAnchor="middle" fill="currentColor" fontSize="26" fontFamily="system-ui">{hidden ? "?" : marks[item.category] || "✧"}</text></svg>
  </span>;
}
