import {AdminTestModeBanner} from "./components/AdminTestMode.jsx";
import AchievementsPage from "./pages/AchievementsPage.jsx";
import ContestPage from "./pages/ContestPage.jsx";
import { GAMES_ENABLED } from "./features.js";
import HttpErrorsPage from "./pages/HttpErrorsPage.jsx";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "./auth.jsx";
import Modal from "./components/Modal.jsx";
import Layout from "./components/Layout.jsx";
import { ReportProvider } from "./components/Report.jsx";
import { ToastProvider } from "./components/Toast.jsx";
import CommunitiesPage from "./pages/CommunitiesPage.jsx";
import CommunityPage from "./pages/CommunityPage.jsx";
import { lazy, Suspense } from "react";
import ScheduledPosts from "./components/ScheduledPosts.jsx";
const ChessGame = lazy(()=>import("./games/ChessGame.jsx"));
const GamesPage = lazy(() => import("./pages/GamesPage.jsx"));
import FeedPage from "./pages/FeedPage.jsx";
import FriendsPage from "./pages/FriendsPage.jsx";
import ForgotPasswordPage from "./pages/ForgotPasswordPage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import MessagesPage from "./pages/MessagesPage.jsx";
import ModerationPage from "./pages/ModerationPage.jsx";
import NotificationsPage from "./pages/NotificationsPage.jsx";
import PostPage from "./pages/PostPage.jsx";
import ProfilePage from "./pages/ProfilePage.jsx";
import TermsPage from "./pages/TermsPage.jsx";
import LegalContactPage from "./pages/LegalContactPage.jsx";
import DiagnosticsPage from "./pages/DiagnosticsPage.jsx";
import { BUILD_ID } from "./build.js";
import PrivacyPolicyPage from "./pages/PrivacyPolicyPage.jsx";
import RecoverPage from "./pages/RecoverPage.jsx";
import RegisterPage from "./pages/RegisterPage.jsx";
import WelcomePage from "./pages/WelcomePage.jsx";
import SearchPage from "./pages/SearchPage.jsx";
import SettingsPage from "./pages/SettingsPage.jsx";
import StatsPage from "./pages/StatsPage.jsx";
import StickerPackPage, { CreateStickerPack } from "./components/StickerPacks.jsx";
import ForumPage, { CreateForumPage } from "./pages/ForumsPage.jsx";
import StoriesArchivePage from "./pages/StoriesArchivePage.jsx";

// Новый аккаунт сначала проходит стартовую анкету с выбором приватности
function Protected() {
  const { me } = useAuth();
  const { pathname } = useLocation();
  if (!me) return <Navigate to="/login" replace />;
  if (me.privacy_chosen === false && pathname !== "/welcome") return <Navigate to="/welcome" replace />;
  return <Layout />;
}

export default function App() {
  const { me, loading, afterLogin } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const destination = me?.privacy_chosen === false ? "/welcome" : afterLogin;
  const stickerBackground = me?.privacy_chosen && /^\/stickers\/\d+$/.test(location.pathname)
    ? location.state?.stickerBackground : null;
  const postLocation = stickerBackground || location;
  const postBackground = me?.privacy_chosen && postLocation.pathname.startsWith("/post/")
    ? postLocation.state?.background : null;

  if (loading) {
    return (
      <div className="center-screen">
        <div className="spinner" />
      </div>
    );
  }

  return (
    <ToastProvider>
      <ReportProvider>
      <AdminTestModeBanner/>
      {import.meta.env.DEV && !/^\/games\/(mines|sudoku|solitaire|snake|2048|water|mahjong|hexa)\/?$/.test(location.pathname) && <p className="muted small" style={{ margin: "8px 16px" }}>Локальная сборка: {BUILD_ID} · <a href="/diagnostics">Проверить версии</a></p>}
      <Routes location={postBackground || postLocation}>
        {/* Вход и регистрация — только для гостей */}
        <Route path="/login" element={me ? <Navigate to={destination} replace /> : <LoginPage />} />
        <Route path="/register" element={me ? <Navigate to={destination} replace /> : <RegisterPage />} />
        <Route path="/recover" element={me ? <Navigate to="/" replace /> : <RecoverPage />} />
        {import.meta.env.DEV && <Route path="/diagnostics" element={<DiagnosticsPage />} />}
        <Route path="/help/errors" element={<HttpErrorsPage />} />
        <Route path="/terms" element={<TermsPage />} />
        <Route path="/legal-contact" element={<LegalContactPage />} />
        <Route path="/privacy-policy" element={<PrivacyPolicyPage />} />
        {/* Доступна и после входа: так задают пароль аккаунты из Google */}
        <Route path="/forgot" element={<ForgotPasswordPage />} />

        {/* Всё остальное — только после входа */}
        <Route element={<Protected />}>
          <Route path="welcome" element={<WelcomePage />} />
          <Route index element={<FeedPage />} />
          <Route path="u/:username" element={<ProfilePage />} />
          {GAMES_ENABLED && <Route path="games/chess/:matchId?" element={<Suspense fallback={<div className="spinner"/>}><ChessGame/></Suspense>}/>}
          {GAMES_ENABLED &&
          <Route path="games/:game?" element={<Suspense fallback={<div className="spinner" />}><GamesPage /></Suspense>} />}
          <Route path="search" element={<SearchPage />} />
          <Route path="friends" element={<FriendsPage />} />
          <Route path="contest" element={<ContestPage />} />
          <Route path="post/:id" element={<PostPage />} />
          {/* Один маршрут с необязательным id: при переходе между диалогами
              страница не пересоздаётся и список слева не перезагружается */}
          <Route path="messages/:id?" element={<MessagesPage />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="forums/new" element={<CreateForumPage />} />
          <Route path="forums/:id" element={<ForumPage />} />
          <Route path="communities" element={<CommunitiesPage />} />
          <Route path="c/:slug" element={<CommunityPage />} />
          <Route path="achievements" element={<AchievementsPage />} />
          <Route path="scheduled-posts" element={<ScheduledPosts />} />
          <Route path="settings/:section?/:appearanceTab?" element={<SettingsPage />} />
          <Route path="stickers/new" element={<CreateStickerPack />} />
          <Route path="stickers/:id" element={<StickerPackPage />} />
          <Route path="stories/archive" element={<StoriesArchivePage />} />
          <Route path="admin/stats" element={<StatsPage />} />
          <Route path="moderation/:tab?" element={<ModerationPage />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      {postBackground && (
        <Routes location={postLocation}>
          <Route path="/post/:id" element={
            <Modal title="Запись" onClose={() => navigate(-1)} wide>
              <PostPage onDeleted={() => navigate(-1)} />
            </Modal>
          } />
        </Routes>
      )}
      {stickerBackground && (
        <Routes>
          <Route path="/stickers/:id" element={<StickerPackPage preview />} />
        </Routes>
      )}
      </ReportProvider>
    </ToastProvider>
  );
}
