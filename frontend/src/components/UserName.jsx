// Имя пользователя + красная «табличка» ЗАБАНЕН, если аккаунт заблокирован модерацией.
// Используйте везде, где показывается имя человека: <UserName user={u} />.
export default function UserName({ user, name }) {
  return (
    <>
      <span className={["helper_1", "helper_2", "helper_3"].includes(user?.cosmetics?.name) ? `cosmetic-name-${user.cosmetics.name}` : undefined}>{name ?? user?.display_name}</span>
      {user?.cosmetics?.badge === "invite_badge" && !name?.startsWith("@") && <span className="reward-name-badge" title="Своё окружение: 3 очка приглашений" aria-label="Награда за приглашения">✦</span>}
      {user?.is_banned && (
        <span className="banned-tag" title="Аккаунт заблокирован модерацией">
          ЗАБАНЕН
        </span>
      )}
    </>
  );
}
