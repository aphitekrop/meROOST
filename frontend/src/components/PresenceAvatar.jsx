import Avatar from "./Avatar.jsx";

// Аватар с зелёной точкой, когда человек в сети
export default function PresenceAvatar({ user, size = 44 }) {
  return (
    <span className="presence-avatar">
      <Avatar user={user} size={size} />
      {user?.online && <span className="online-dot" title="В сети" />}
    </span>
  );
}
