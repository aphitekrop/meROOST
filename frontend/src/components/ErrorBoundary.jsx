// Страховка от «белого (синего) экрана»: если в приложении случилась ошибка отрисовки,
// показываем её текст и кнопки «Перезагрузить» и «Выйти», а не пустую страницу.
import { Component } from "react";
import { tokenStore } from "../api.js";

export default class ErrorBoundary extends Component {
  state = { error: null };

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error("Ошибка отрисовки:", error, info?.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="auth-page">
        <div className="card auth-card">
          <h1>Что-то пошло не так</h1>
          <p className="auth-sub">Страница не смогла открыться. Попробуйте перезагрузить; если не помогает — выйдите и войдите снова.</p>
          <pre className="error-details">{String(this.state.error?.stack || this.state.error).slice(0, 800)}</pre>
          <div className="row-gap">
            <button className="btn btn-primary" onClick={() => window.location.reload()}>
              Перезагрузить
            </button>
            <button
              className="btn btn-soft"
              onClick={() => {
                tokenStore.clear();
                window.location.href = "/login";
              }}
            >
              Выйти
            </button>
          </div>
        </div>
      </div>
    );
  }
}
