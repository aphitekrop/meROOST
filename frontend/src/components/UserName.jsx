// Имя пользователя + красная «табличка» ЗАБАНЕН, если аккаунт заблокирован модерацией.
// Используйте везде, где показывается имя человека: <UserName user={u} />.
export default function UserName({ user, name }) {
  return (
    <>
      {name ?? user?.display_name}
      {user?.is_banned && (
        <span className="banned-tag" title="Аккаунт заблокирован модерацией">
          ЗАБАНЕН
        </span>
      )}
    </>
  );
}
