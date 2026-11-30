import {getTestSession,clearTestSession,isTestSessionEnding} from "./testMode.js";
import { isAndroidApp } from "./native.js";
import { HTTP_ERRORS } from "./httpErrors.js";
// Всё общение с бэкендом — здесь. Компоненты вызывают api.xxx() и не думают о fetch.
import { API_URL } from "./config.js";
import { cleanDeep } from "./textSafe.js";

const TOKEN_KEY = "socnet_token";

export const tokenStore = {
  get() {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set(token) {
    try {
      localStorage.setItem(TOKEN_KEY, token);
    } catch {
      /* приватный режим браузера — просто не запоминаем */
    }
  },
  clear() {
    clearTestSession();
    try {
      localStorage.removeItem(TOKEN_KEY);
      fetch(`${API_URL}/auth/media-session`, { method: "DELETE", credentials: "include" }).catch(() => {});
    } catch {
      /* ничего */
    }
  },
};

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

// Антиспам: сервер отвечает 429/403 и заголовком X-Antispam (warning | timeout | ban).
// Сообщение показывается красным уведомлением (см. ToastProvider).
let onAntispam = () => {};
export function setAntispamHandler(fn) {
  onAntispam = fn;
}

// Вызывается, когда сервер ответил 401 на запрос с токеном (токен истёк).
let onUnauthorized = () => {};
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

const FIELD_NAMES = {
  username: "Имя пользователя",
  email: "Email",
  password: "Пароль",
  display_name: "Имя",
  text: "Текст",
  bio: "О себе",
};

function errorMessage(data, status) {
  const detail = data?.detail;
  // Стандартный ответ FastAPI, когда такого адреса нет вовсе (наши ошибки — на русском).
  // Почти всегда значит, что запущена старая версия бэкенда.
  if (detail === "Not Found") {
    return "Сервер не знает этот адрес. Похоже, бэкенд старой версии — перезапустите его из папки с новым кодом.";
  }
  if (typeof detail === "string") return detail;
  // Ошибки валидации FastAPI приходят списком.
  if (Array.isArray(detail)) {
    return detail
      .map((e) => {
        const field = e.loc?.[e.loc.length - 1];
        return `${FIELD_NAMES[field] || field}: ${e.msg}`;
      })
      .join("; ");
  }
  return `${HTTP_ERRORS[status] || "Не удалось выполнить запрос"} (HTTP ${status})`;
}

async function request(path, { method = "GET", body, form, formData, params } = {}) {
  // API_URL может быть и полным адресом, и относительным ("/api")
  const url = new URL(API_URL + path, window.location.origin);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, value);
    }
  }

  const headers = { "X-Roost-Client": isAndroidApp() ? "android" : "web" };
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;

  const endingError=()=>Object.assign(new ApiError(409,"Тестовый режим завершён"),{testModeExpired:true});
  const test=getTestSession();
  if(isTestSessionEnding())throw endingError();
  if(test&&token){try{if(Number(JSON.parse(atob(token.split(".")[1].replace(/-/g,"+").replace(/_/g,"/"))).sub)===test.user_id)headers["X-Roost-Test-Session"]=test.token;}catch{/* Server still checks every sandbox credential. */}}

  let payload;
  if (formData) {
    payload = formData; // файлы: Content-Type с границей частей браузер поставит сам
  } else if (form) {
    payload = new URLSearchParams(form); // для /auth/login (стандарт OAuth2)
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(url, { method, headers, body: payload, credentials: "include" });
  } catch {
    throw new ApiError(0, "Сервер недоступен. Проверьте, что бэкенд запущен.");
  }

  if(headers["X-Roost-Test-Session"]){const currentTest=getTestSession();if(isTestSessionEnding()||currentTest?.token!==test.token)throw endingError();}
  if (response.status === 204) {
    const receipt = response.headers.get("X-Erasure-Receipt");
    return receipt ? { receipt } : null;
  }
  if(response.headers.get("X-Roost-Test-Expired")){clearTestSession(true);window.location.reload();}
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && token) onUnauthorized();
    const message = errorMessage(data, response.status);
    const antispam = response.headers.get("X-Antispam");
    if (antispam) onAntispam(message, antispam);
    const error=new ApiError(response.status,message);error.testModeExpired=!!response.headers.get("X-Roost-Test-Expired");throw error;
  }
  if (method !== "GET" && !path.startsWith("/achievements")) window.dispatchEvent(new Event("roost:achievement-check"));
  return cleanDeep(data); // убираем «Zalgo»-текст
}

const u = (username) => encodeURIComponent(username);

// Выгрузка данных: scope = "all" | "public". Скачивает файл JSON.
export async function downloadMyData(scope) {
  let response;
  try {
    response = await fetch(`${API_URL}/settings/export?scope=${scope}`, {
      headers: { Authorization: `Bearer ${tokenStore.get()}` },
    });
  } catch {
    throw new ApiError(0, "Сервер недоступен. Проверьте, что бэкенд запущен.");
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new ApiError(response.status, errorMessage(data, response.status));
  }
  const blob = await response.blob();
  const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") || "")?.[1] || `roost-${scope}.json`;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function fileForm(file) {
  const fd = new FormData();
  fd.append("file", file);
  return fd;
}

function stickerForm(files, name) {
  const form = new FormData();
  if (name !== undefined) form.append("name", name);
  for (const file of files) form.append("files", file);
  return form;
}

export const api = {
  startTestMode: () => request("/admin/test-mode",{method:"POST"}),
  stopTestMode: () => request("/admin/test-mode",{method:"DELETE"}),
  testModeStatus: () => request("/admin/test-mode"),
  gameRewards: () => request("/games/rewards"),
  selectGameReward: (slot,code) => request("/games/rewards",{method:"PUT",body:{slot,code}}),
  gameAchievements: () => request("/games/achievements"),
  achievements: () => request("/achievements"),
  achievementUpdates: () => request("/achievements/updates"),
  achievementsSeen: codes => request("/achievements/seen", { method: "POST", body: { codes } }),
  achievementShowcase: codes => request("/achievements/showcase", { method: "PUT", body: { codes } }),
  profileAchievements: username => request(`/achievements/profile/${encodeURIComponent(username)}`),
  gameVisibility: () => request("/games/visibility"),
  setGameVisibility: (audience,visible) => request("/games/visibility",{method:"PUT",body:{audience,visible}}),
  gameLeaderboard: (audience,offset=0) => request("/games/leaderboard",{params:{audience,offset}}),
  gameRating: () => request("/games/rating"),
  gameResult: body => request("/games/results", {method:"POST",body}),
  contest: (offset=0) => request("/contest",{params:{offset}}),
  contestParticipation: participate => request("/contest/participation",{method:"PUT",body:{participate}}),
  contestPrize: codes => request("/contest/prize",{method:"POST",body:{codes}}),
  contestExclusion: body => request("/contest/admin/exclusion",{method:"PUT",body}),
  profileTimezone: timezone => request("/settings/timezone",{method:"PUT",body:{timezone}}),
  grantRewardSet: body => request("/rewards/admin/grant-set",{method:"POST",body}),
  rewards: () => request("/rewards"),
  selectReward: body => request("/rewards/selection", { method: "PUT", body }),
  rewardVisibility: show => request("/rewards/visibility", { method: "PUT", body: { show } }),
  profileRewardScore: username => request(`/rewards/profile/${encodeURIComponent(username)}`),
  grantReward: body => request("/rewards/admin/grant", { method: "POST", body }),
  closeBetaRewards: () => request("/rewards/admin/close-beta", { method: "POST" }),
  privacyRequests: () => request("/privacy/requests"),
  privacyRequestCreate: (body) => request("/privacy/requests", { method: "POST", body }),
  privacyRequestReply: (id, body) => request(`/privacy/requests/${encodeURIComponent(id)}/reply`, { method: "POST", body }),
  privacyRequestQueue: () => request("/privacy/admin/requests"),
  privacyRequestUpdate: (id, body) => request(`/privacy/admin/requests/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  privacyCleanup: () => request("/privacy/admin/cleanup"),
  privacyCleanupRetry: () => request("/privacy/admin/cleanup/retry", { method: "POST" }),

  forums: (before) => request("/forums", { params: { before } }),
  forum: (id) => request(`/forums/${id}`),
  deleteForum: (id) => request(`/forums/${id}`, { method: "DELETE" }),
  createForum: (body) => request("/forums", { method: "POST", body }),
  joinForumChat: (id) => request(`/forums/${id}/chat`, { method: "PUT" }),
  stickerPacks: () => request("/stickers"),
  stickerPack: (id) => request(`/stickers/${id}`),
  deleteStickerPack: (id) => request(`/stickers/${id}`, { method: "DELETE" }),
  stickerPackName: (name) => request("/stickers/name", { params: { name } }),
  createStickerPack: (name, files) => request("/stickers", { method: "POST", formData: stickerForm(files, name) }),
  addStickerPack: (id) => request(`/stickers/${id}/collection`, { method: "PUT" }),
  removeStickerPack: (id) => request(`/stickers/${id}/collection`, { method: "DELETE" }),
  addStickers: (id, files) => request(`/stickers/${id}/images`, { method: "POST", formData: stickerForm(files) }),
  replaceSticker: (id, stickerId, file) => request(`/stickers/${id}/images/${stickerId}`, { method: "PUT", formData: fileForm(file) }),
  removeSticker: (id, stickerId) => request(`/stickers/${id}/images/${stickerId}`, { method: "DELETE" }),
  // Авторизация
  usernameAvailability: (username) => request("/auth/username-availability", { params: { username } }),
  authConfig: () => request("/auth/config"),
  signup: (data) => request("/auth/signup", { method: "POST", body: data }),
  recoverPassword: (data) => request("/auth/password/recover", { method: "POST", body: data }),
  privacySummary: () => request("/settings/privacy/summary"),
  setPrivacyMode: (data) => request("/settings/privacy/mode", { method: "POST", body: data }),
  removeEmail: (password) => request("/settings/email", { method: "DELETE", body: { password } }),
  newRecoveryCode: (password) => request("/settings/recovery-code", { method: "POST", body: { password } }),
  registerStart: (data) => request("/auth/register/start", { method: "POST", body: data }),
  register: (data) => request("/auth/register", { method: "POST", body: data }),
  login: (username, password) =>
    request("/auth/login", { method: "POST", form: { username, password } }),
  googleLogin: (credential, rules = {}) => request("/auth/google", { method: "POST", body: { credential, ...rules } }),
  forgotPassword: (data) => request("/auth/password/forgot", { method: "POST", body: data }),
  resetPassword: (email, code, newPassword) =>
    request("/auth/password/reset", {
      method: "POST",
      body: { email, code, new_password: newPassword },
    }),

  // Пользователи
  me: () => request("/users/me"),
  updateMe: (data) => request("/users/me", { method: "PATCH", body: data }),
  searchSuggestions: () => request("/posts/search/suggestions"),
  searchPosts: (q, startFrom) => request("/posts/search", { params: { q, start_from: startFrom } }),
  searchUsers: (q) => request("/users/search", { params: { q } }),
  suggestions: () => request("/discover/suggestions"),
  profile: (username) => request(`/users/${u(username)}`),
  about: (username) => request(`/users/${u(username)}/about`),
  pinProfilePost: (id, pinned) => request(`/users/me/pinned-post/${id}`, { method: pinned ? "PUT" : "DELETE" }),
  reactToMessage: (conversationId, messageId, reaction) =>
    request(`/conversations/${conversationId}/messages/${messageId}/reaction`, { method: "PUT", body: { reaction } }),
  userPosts: async (username, startFrom, section) => {
    const page = await request(`/users/${u(username)}/posts`, { params: { start_from: startFrom, section } });
    // Старые версии API игнорируют section и возвращают смешанный список.
    if (!section) return page;
    const items = page.items.filter((post) => {
      const isRepost = Boolean(post.is_repost || post.repost_of || post.repost_unavailable);
      return isRepost === (section === "reposts");
    });
    return { ...page, items };
  },
  mentionFriends: (q) => request("/users/me/mention-friends", { params: { q } }),
  connections: (tab, q, offset) => request("/users/me/connections", { params: { tab, q, offset } }),
  connectionCounts: () => request("/users/me/connections/counts"),
  removeFollower: (username) => request(`/users/me/followers/${u(username)}`, { method: "DELETE" }),
  follow: (username) => request(`/users/${u(username)}/follow`, { method: "POST" }),
  unfollow: (username) => request(`/users/${u(username)}/follow`, { method: "DELETE" }),

  communityDevelopment: slug => request(`/communities/${slug}/development`),
  scheduledPosts: community_id => request("/scheduled-posts", {params:{community_id}}),
  schedulePost: body => request("/scheduled-posts",{method:"POST",body}),
  updateScheduledPost: (id,body) => request(`/scheduled-posts/${id}`,{method:"PATCH",body}),
  cancelScheduledPost: id => request(`/scheduled-posts/${id}`,{method:"DELETE"}),
  chessMatches:()=>request("/chess"),
  chessMatch:id=>request(`/chess/${id}`),
  chessInvite:body=>request("/chess",{method:"POST",body}),
  chessMove:(id,body)=>request(`/chess/${id}/move`,{method:"POST",body}),
  chessAction:(id,action)=>request(`/chess/${id}/action`,{method:"POST",body:{action}}),
  chessEmoji:(id,emoji)=>request(`/chess/${id}/emoji`,{method:"POST",body:{emoji}}),
  // Лента и посты
  feed: (startFrom, count = 20) => request("/feed", { params: { start_from: startFrom, count } }),
  createPost: (text, repostOfId = null, mediaIds = [], communityId = null, audience = null, title = "", options = {}) =>
    request("/posts", {
      method: "POST",
      body: { text, repost_of_id: repostOfId, media_ids: mediaIds, community_id: communityId, audience, title, ...options },
    }),
  recommended: (startFrom, count = 20) =>
    request("/feed/recommended", { params: { start_from: startFrom, count } }),
  recordViews: (postIds, source) =>
    request("/posts/views", { method: "POST", body: { post_ids: postIds, source } }),
  getPost: (id) => request(`/posts/${id}`),
  getPoll: id => request(`/posts/${id}/poll`),
  votePollMultiple: (id,option_indices) => request(`/posts/${id}/poll/vote`,{method:"PUT",body:{option_indices}}),
  votePoll: (id,option_index) => request(`/posts/${id}/poll/vote`,{method:"PUT",body:{option_index}}),
  removePollVote: id => request(`/posts/${id}/poll/vote`,{method:"DELETE"}),
  closePoll: id => request(`/posts/${id}/poll/close`,{method:"POST"}),
  deletePost: (id) => request(`/posts/${id}`, { method: "DELETE" }),
  like: (id) => request(`/posts/${id}/like`, { method: "POST" }),
  unlike: (id) => request(`/posts/${id}/like`, { method: "DELETE" }),
  dislike: (id) => request(`/posts/${id}/dislike`, { method: "POST" }),
  undislike: (id) => request(`/posts/${id}/dislike`, { method: "DELETE" }),

  // Фото
  uploadMedia: (file) => request("/media", { method: "POST", formData: fileForm(file) }),
  uploadVideo: (file, kind = "video") => {
    const fd = fileForm(file);
    fd.append("kind", kind);
    return request("/media/video", { method: "POST", formData: fd });
  },
  uploadVoice: (file) => request("/media/voice", { method: "POST", formData: fileForm(file) }),
  getMedia: (id) => request(`/media/${id}`),
  restoreMedia: async (id) => {
    const media = await request(`/media/${id}/restore`, { method: "POST" });
    if (media.url) media.url += `${media.url.includes("?") ? "&" : "?"}restored=${Date.now()}`;
    return media;
  },

  // Истории
  storiesFeed: (community_id) => request("/stories/feed",{params:{community_id}}),
  storiesArchive: (startFrom, community_id) => request("/stories/archive", { params: { start_from: startFrom, community_id } }),
  createStory: (mediaId, caption, audience, community_id = null) =>
    request("/stories", { method: "POST", body: { media_id: mediaId, caption, audience, community_id } }),
  viewStory: (id) => request(`/stories/${id}/view`, { method: "POST" }),
  story: id => request(`/stories/${id}`),
  storyLike: (id,on) => request(`/stories/${id}/like`,{method:on?"PUT":"DELETE"}),
  storyComments:(id,before_id)=>request(`/stories/${id}/comments`,{params:{before_id}}),
  storyComment:(id,text)=>request(`/stories/${id}/comments`,{method:"POST",body:{text}}),
  deleteStoryComment:(id,comment)=>request(`/stories/${id}/comments/${comment}`,{method:"DELETE"}),
  storyViewers: (id) => request(`/stories/${id}/viewers`),
  deleteStory: (id) => request(`/stories/${id}`, { method: "DELETE" }),
  uploadAvatar: (file) =>
    request("/users/me/avatar", { method: "POST", formData: fileForm(file) }),
  deleteAvatar: () => request("/users/me/avatar", { method: "DELETE" }),
  uploadCover: (file) => request("/users/me/cover", { method: "POST", formData: fileForm(file) }),
  deleteCover: () => request("/users/me/cover", { method: "DELETE" }),
  myNotes: () => request("/users/me/notes"),
  userNote: (username) => request(`/users/${username}/note`),
  saveUserNote: (username, data) => request(`/users/${username}/note`, { method: "PUT", body: data }),
  deleteUserNote: (username) => request(`/users/${username}/note`, { method: "DELETE" }),

  // Мессенджер
  conversations: () => request("/conversations"),
  unreadCount: () => request("/conversations/unread"),
  openDirect: (username) =>
    request("/conversations/direct", { method: "POST", body: { username } }),
  conversation: (id) => request(`/conversations/${id}`),
  chatMedia: (id, before) => request(`/conversations/${id}/media`, {
    params: { before_message: before?.[0], before_id: before?.[1] },
  }),
  messages: (id, { before, around, after } = {}) =>
    request(`/conversations/${id}/messages`, { params: { before_id: before, around_id: around, after_id: after } }),
  sendMessage: (id, text, mediaIds = [], gif = null, secret = null, stickerId = null, replyTo = null) =>
    request(`/conversations/${id}/messages`, {
      method: "POST",
      body: { text, media_ids: mediaIds, gif, secret, sticker_id: stickerId, reply_to_id: replyTo },
    }),

  deleteMessage: (id, messageId) => request(`/conversations/${id}/messages/${messageId}`, { method: "DELETE" }),
  editMessage: (id, messageId, body) =>
    request(`/conversations/${id}/messages/${messageId}`, { method: "PATCH", body }),
  pinMessage: (id, messageId) => request(`/conversations/${id}/messages/${messageId}/pin`, { method: "PUT" }),
  unpinMessage: (id, messageId) => request(`/conversations/${id}/messages/${messageId}/pin`, { method: "DELETE" }),
  pins: (id) => request(`/conversations/${id}/pins`),

  // Секретные чаты (сквозное шифрование)
  secretRegisterDevice: (publicKey, label) =>
    request("/secret/devices", { method: "POST", body: { public_key: publicKey, label } }),
  secretCreate: (username, deviceId) =>
    request("/secret/chats", { method: "POST", body: { username, device_id: deviceId } }),
  secretInfo: (id) => request(`/secret/chats/${id}`),
  secretAccept: (id, deviceId) =>
    request(`/secret/chats/${id}/accept`, { method: "POST", body: { device_id: deviceId } }),
  secretDelete: (id) => request(`/secret/chats/${id}`, { method: "DELETE" }),

  // Статистика (только владелец)
  adminStats: () => request("/admin/stats"),
  gifConfig: () => request("/gifs/config"),
  markRead: (id, messageId) =>
    request(`/conversations/${id}/read`, { method: "POST", body: { message_id: messageId } }),

  // Групповые чаты
  createGroup: (title, usernames) =>
    request("/conversations/group", { method: "POST", body: { title, usernames } }),
  renameGroup: (id, title) => request(`/conversations/${id}`, { method: "PATCH", body: { title } }),
  uploadGroupAvatar: (id, file) =>
    request(`/conversations/${id}/avatar`, { method: "POST", formData: fileForm(file) }),
  groupMembers: (id) => request(`/conversations/${id}/members`),
  addGroupMembers: (id, usernames) =>
    request(`/conversations/${id}/members`, { method: "POST", body: { usernames } }),
  removeGroupMember: (id, userId) =>
    request(`/conversations/${id}/members/${userId}`, { method: "DELETE" }),
  setGroupRole: (id, userId, role) =>
    request(`/conversations/${id}/members/${userId}/role`, { method: "PUT", body: { role } }),

  // Уведомления
  notifications: (beforeId, kind) => request("/notifications", { params: { before_id: beforeId, kind } }),
  notificationsUnread: () => request("/notifications/unread"),
  markNotificationsRead: () => request("/notifications/read", { method: "POST" }),

  // Сообщества
  communities: (q, kind, offset = 0) => request("/communities", { params: { q, kind, offset } }),
  wall: (username, before) => request(`/wall/${u(username)}`, { params: { before } }),
  saveWallMedia: (id) => request(`/wall/media/${id}`, { method: "PUT" }),
  removeWallMedia: (id) => request(`/wall/media/${id}`, { method: "DELETE" }),
  myCommunities: () => request("/communities/mine"),
  createCommunity: (data) => request("/communities", { method: "POST", body: data }),
  community: (slug) => request(`/communities/${u(slug)}`),
  updateCommunity: (slug, data) =>
    request(`/communities/${u(slug)}`, { method: "PATCH", body: data }),
  uploadCommunityAvatar: (slug, file) =>
    request(`/communities/${u(slug)}/avatar`, { method: "POST", formData: fileForm(file) }),
  uploadCommunityCover: (slug, file) => request(`/communities/${u(slug)}/cover`, { method: "POST", formData: fileForm(file) }),
  deleteCommunityCover: (slug) => request(`/communities/${u(slug)}/cover`, { method: "DELETE" }),
  postPermissions: (id, body) => request(`/posts/${id}/permissions`, { method: "PATCH", body }),
  joinCommunity: (slug) => request(`/communities/${u(slug)}/join`, { method: "POST" }),
  leaveCommunity: (slug) => request(`/communities/${u(slug)}/join`, { method: "DELETE" }),
  communityPosts: (slug, startFrom) =>
    request(`/communities/${u(slug)}/posts`, { params: { start_from: startFrom } }),
  communityMembers: (slug, offset = 0) => request(`/communities/${u(slug)}/members`, { params: { offset, count: 100 } }),
  transferCommunity: (slug, username) => request(`/communities/${u(slug)}/owner`, {
    method: "POST", body: { username },
  }),
  setCommunityRole: (slug, username, role) =>
    request(`/communities/${u(slug)}/members/${u(username)}/role`, {
      method: "PUT",
      body: { role },
    }),
  removeCommunityMember: (slug, username) =>
    request(`/communities/${u(slug)}/members/${u(username)}`, { method: "DELETE" }),

  // Настройки
  settings: () => request("/settings"),
  updateSettings: (data) => request("/settings", { method: "PATCH", body: data }),
  changeUsername: (username) =>
    request("/settings/username", { method: "POST", body: { username } }),
  changeEmailStart: (email, password) =>
    request("/settings/email/start", { method: "POST", body: { email, password } }),
  changeEmail: (email, code) => request("/settings/email", { method: "POST", body: { email, code } }),
  changePassword: (currentPassword, newPassword) =>
    request("/settings/password", {
      method: "POST",
      body: { current_password: currentPassword, new_password: newPassword },
    }),
  logoutAll: () => request("/settings/logout-all", { method: "POST" }),
  deleteAccount: (password) =>
    request("/settings/delete-account", { method: "POST", body: { password } }),

  // «Близкие» и анкета
  closeFriends: () => request("/settings/close-friends"),
  addCloseFriend: (username) => request(`/settings/close-friends/${u(username)}`, { method: "PUT" }),
  removeCloseFriend: (username) =>
    request(`/settings/close-friends/${u(username)}`, { method: "DELETE" }),
  profileFieldsSchema: () => request("/settings/profile-fields/schema"),
  profileFields: () => request("/settings/profile-fields"),
  saveProfileFields: (fields) =>
    request("/settings/profile-fields", { method: "PUT", body: { fields } }),

  // Push-уведомления
  pushKey: () => request("/push/key"),
  pushSubscribe: (subscription) => request("/push/subscribe", { method: "POST", body: subscription }),
  androidPushConfig: () => request("/push/android/config"),
  androidPushSubscribe: (device) => request("/push/android/subscribe", { method: "POST", body: device }),
  pushUnsubscribe: (endpoint) => request("/push/unsubscribe", { method: "POST", body: { endpoint } }),
  pushTest: () => request("/push/test", { method: "POST" }),

  // Жалобы и модерация
  report: (targetType, targetId, reason, comment) =>
    request("/reports", {
      method: "POST",
      body: { target_type: targetType, target_id: targetId, reason, comment },
    }),
  moderationCount: () => request("/moderation/count"),
  moderationEvents: (pending = true) => request("/moderation/events", { params: { pending: pending ? "true" : "false" } }),
  reviewEvent: (id) => request(`/moderation/events/${id}/review`, { method: "POST" }),
  userCase: (username) => request(`/moderation/users/${u(username)}/case`),
  userNote: (username, text) => request(`/moderation/users/${u(username)}/note`, { method: "POST", body: { text } }),
  userWarn: (username, text) => request(`/moderation/users/${u(username)}/warn`, { method: "POST", body: { text } }),
  userMute: (username, minutes, reason) =>
    request(`/moderation/users/${u(username)}/mute`, { method: "POST", body: { minutes, reason } }),
  userUnmute: (username) => request(`/moderation/users/${u(username)}/mute`, { method: "DELETE" }),
  userResetStrikes: (username) => request(`/moderation/users/${u(username)}/strikes/reset`, { method: "POST" }),
  moderationQueue: (status = "open") => request("/moderation/reports", { params: { status } }),
  moderationResolve: (data) => request("/moderation/resolve", { method: "POST", body: data }),
  moderationUsers: (params) => request("/moderation/users", { params }),
  banUser: (username, days, reason) =>
    request(`/moderation/users/${u(username)}/ban`, { method: "POST", body: { days, reason } }),
  unbanUser: (username) => request(`/moderation/users/${u(username)}/ban`, { method: "DELETE" }),
  setUserRole: (username, role) =>
    request(`/moderation/users/${u(username)}/role`, { method: "PUT", body: { role } }),

  // Чёрный список
  blocks: () => request("/settings/blocks"),
  block: (username) => request(`/users/${u(username)}/block`, { method: "POST" }),
  unblock: (username) => request(`/users/${u(username)}/block`, { method: "DELETE" }),

  // Управление рекомендациями
  notInterested: (postId) => request(`/posts/${postId}/not-interested`, { method: "POST" }),
  recHidden: () => request("/settings/recommendations/hidden"),
  recHide: (target) => request("/settings/recommendations/hidden", { method: "POST", body: target }),
  recUnhide: (id) => request(`/settings/recommendations/hidden/${id}`, { method: "DELETE" }),
  recReset: () => request("/settings/recommendations/reset", { method: "POST" }),

  // Настройки чатов и сообществ
  conversationSettings: (id, data) =>
    request(`/conversations/${id}/settings`, { method: "PUT", body: data }),
  communitySettings: (slug, data) =>
    request(`/communities/${u(slug)}/settings`, { method: "PUT", body: data }),
  deleteCommunity: (slug) => request(`/communities/${u(slug)}`, { method: "DELETE" }),

  // Комментарии
  comments: (postId, startFrom) =>
    request(`/posts/${postId}/comments`, { params: { start_from: startFrom, sticker_images: true } }),
  addComment: (postId, text, gif = null, parentId = null, stickerId = null) =>
    request(`/posts/${postId}/comments`, { method: "POST", body: { text, gif, parent_id: parentId, sticker_id: stickerId } }),
  reactToComment: (postId, commentId, value) =>
    request(`/posts/${postId}/comments/${commentId}/reaction`, { method: "PUT", body: { value }, params: { sticker_images: true } }),
  deleteComment: (postId, commentId) =>
    request(`/posts/${postId}/comments/${commentId}`, { method: "DELETE" }),

  // Плашка «Новое обновление!»
  activeAnnouncement: () => request("/announcements/active"),
  dismissAnnouncement: (id) => request(`/announcements/${id}/read`, { method: "POST" }),
  publishAnnouncement: (data) => request("/announcements", { method: "POST", body: data }),

  // Чат с Roost: поддержка
  supportOpen: () => request("/roost/support/open", { method: "POST" }),
  supportClose: () => request("/roost/support/close", { method: "POST" }),
  supportQueue: () => request("/roost/support/queue"),
  supportMessages: (id) => request(`/roost/support/${id}/messages`),
  supportReply: (id, text) => request(`/roost/support/${id}/reply`, { method: "POST", body: { text } }),
  supportCloseTicket: (id) => request(`/roost/support/${id}/close`, { method: "POST" }),
  roostBroadcast: (text) => request("/roost/broadcast", { method: "POST", body: { text } }),
  roostTimezone: (utc_offset_minutes) => request("/roost/timezone", { method: "PUT", body: { utc_offset_minutes } }),
  roostTimezoneGet: () => request("/roost/timezone"),
  roostTimezoneDelete: () => request("/roost/timezone", { method: "DELETE" }),
  roostReminders: () => request("/roost/reminders"),
  roostAddReminder: (data) => request("/roost/reminders", { method: "POST", body: data }),
  roostCancelReminder: (id) => request(`/roost/reminders/${id}`, { method: "DELETE" }),
  roostAi: () => request("/roost/ai"),
  roostSetAi: (data) => request("/roost/ai", { method: "PUT", body: data }),
  roostAiAdmin: () => request("/roost/ai/admin"),
  roostAiAdminSave: (data) => request("/roost/ai/admin", { method: "PUT", body: data }),
  roostAiModels: () => request("/roost/ai/admin/models"),
  roostAiTest: (data) => request("/roost/ai/admin/test", { method: "POST", body: data }),
};
