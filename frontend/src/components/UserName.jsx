import { NAME_CODES, SYMBOLS } from "../cosmeticCatalog.js";
// Имя пользователя + красная «табличка» ЗАБАНЕН, если аккаунт заблокирован модерацией.
// Используйте везде, где показывается имя человека: <UserName user={u} />.
export default function UserName({ user, name }) {
  return (
    <>
      <span className={NAME_CODES.includes(user?.cosmetics?.name) ? `cosmetic-name-${user.cosmetics.name}` : undefined}>{name ?? user?.display_name}</span>
      {SYMBOLS[user?.cosmetics?.badge] && !name?.startsWith("@") && <span className={`reward-name-badge symbol-${user.cosmetics.badge} badge-color-${["gold", "rose", "sky", "mint", "violet", "ruby"].includes(user?.cosmetics?.badge_color) ? user.cosmetics.badge_color : "gold"}`} title={SYMBOLS[user.cosmetics.badge].name} aria-label={SYMBOLS[user.cosmetics.badge].name}>{user.cosmetics.badge==="artist_badge"?<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="m9 15 9-12 3 3-10 11Z" fill="currentColor"/><path d="M10 16c-6-3-3 5-8 5 7 3 12-1 8-5" fill="#f388bc"/></svg>:SYMBOLS[user.cosmetics.badge].glyph}</span>}
      {user?.cosmetics?.moderator === "shield" && !name?.startsWith("@") && <span className="moderator-symbol" title="Команда модерации Roost" aria-label="Команда модерации Roost"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2 21 6v6c0 5-5 8-9 10-4-2-9-5-9-10V6Z" fill="currentColor"/><path d="m8 12 3 3 5-6" fill="none" stroke="var(--surface)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/></svg></span>}
      {user?.is_banned && (
        <span className="banned-tag" title="Аккаунт заблокирован модерацией">
          ЗАБАНЕН
        </span>
      )}
    </>
  );
}
