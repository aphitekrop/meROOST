import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api.js";
import PostCard from "../components/PostCard.jsx";

// Отдельная страница записи: комментарии сразу открыты.
export default function PostPage({ onDeleted }) {
  const { id } = useParams();
  const navigate = useNavigate();
  const [post, setPost] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let alive = true;
    setPost(null);
    setError(null);
    api
      .getPost(id)
      .then((p) => alive && setPost(p))
      .catch((e) => alive && setError(e.status === 404 ? "Запись не найдена или удалена" : e.message));
    return () => {
      alive = false;
    };
  }, [id]);

  if (error) {
    return (
      <div className="card empty">
        <h3>{error}</h3>
      </div>
    );
  }
  if (!post) return <div className="spinner" />;

  return (
    <PostCard
      post={post}
      onChange={setPost}
      onDelete={onDeleted || (() => navigate("/", { replace: true }))}
      commentsOpen
    />
  );
}
