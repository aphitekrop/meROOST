// Имя пользователя + красная «табличка» ЗАБАНЕН, если аккаунт заблокирован модерацией.
// Используйте везде, где показывается имя человека: <UserName user={u} />.
export default function UserName({ user, name }) {
  return (
    <>
      <span className={["helper_1", "helper_2", "helper_3"].includes(user?.cosmetics?.name) ? `cosmetic-name-${user.cosmetics.name}` : undefined}>{name ?? user?.display_name}</span>
      {user?.cosmetics?.badge === "invite_badge" && !name?.startsWith("@") && <span className={`reward-name-badge badge-color-${["gold", "rose", "sky", "mint", "violet", "ruby"].includes(user?.cosmetics?.badge_color) ? user.cosmetics.badge_color : "gold"}`} title="Своё окружение: 3 очка приглашений" aria-label="Награда за приглашения">✦</span>}
      {user?.cosmetics?.moderator === "shield" && !name?.startsWith("@") && <span className="moderator-symbol" title="Команда модерации Roost" aria-label="Команда модерации Roost"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2 21 6v6c0 5-5 8-9 10-4-2-9-5-9-10V6Z" fill="currentColor"/><path d="m8 12 3 3 5-6" fill="none" stroke="var(--surface)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/></svg></span>}
      {user?.is_banned && (
        <span className="banned-tag" title="Аккаунт заблокирован модерацией">
          ЗАБАНЕН
        </span>
      )}
    </>
  );
}
