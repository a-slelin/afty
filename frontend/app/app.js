// Точка входа SPA: hash-роутинг, навигация, WebSocket.
import { describeError, get, session } from './api.js';
import { el, icon } from './dom.js';
import { connectSocket, disconnectSocket, onChatEvent } from './socket.js';
import { emptyState, loader, toast } from './ui.js';
import { logoutDialog } from './views/actions.js';
import { renderAdmin, renderAdminUser, renderSupportInbox } from './views/admin.js';
import { renderAuth } from './views/auth.js';
import { renderChat, renderChats, renderReviewChat, renderSupport } from './views/chat.js';
import { renderFeed } from './views/feed.js';
import { renderMatches } from './views/matches.js';
import { renderProfile } from './views/profile.js';

const routes = [
  { pattern: /^\/login$/, view: renderAuth, public: true, title: 'Вход' },
  { pattern: /^\/profile$/, view: renderProfile, title: 'Анкета' },
  { pattern: /^\/feed$/, view: renderFeed, title: 'Лента' },
  { pattern: /^\/matches$/, view: renderMatches, title: 'Мэтчи и лайки' },
  { pattern: /^\/likes$/, view: renderMatches, title: 'Входящие лайки' },
  { pattern: /^\/chats$/, view: renderChats, title: 'Чаты' },
  { pattern: /^\/chats\/([0-9a-f-]+)$/, view: renderChat, title: 'Чат' },
  { pattern: /^\/support$/, view: renderSupport, title: 'Чат поддержки' },
  { pattern: /^\/admin\/support$/, view: renderSupportInbox, title: 'Чат поддержки' },
  { pattern: /^\/admin\/support\/([0-9a-f-]+)$/, view: renderSupport, title: 'Чат поддержки' },
  { pattern: /^\/admin\/users\/([0-9a-f-]+)$/, view: renderAdminUser, title: 'Профиль пользователя' },
  { pattern: /^\/admin\/users\/([0-9a-f-]+)\/chats\/([0-9a-f-]+)$/, view: renderReviewChat, title: 'История диалога' },
  { pattern: /^\/admin$/, view: renderAdmin, title: 'Администрирование' },
];

const NAV = [
  { href: '#/feed', label: 'Лента', icon: 'layers' },
  { href: '#/likes', label: 'Лайки', icon: 'heart', badge: 'likes' },
  { href: '#/chats', label: 'Чаты', icon: 'message', badge: 'chats' },
  { href: '#/profile', label: 'Анкета', icon: 'user' },
  { href: '#/admin', label: 'Админ', icon: 'shield', admin: true },
  { href: '#/admin/support', label: 'Чат поддержки', icon: 'message', admin: true },
];

// метка для страховочного скрипта в index.html: приложение загрузилось и работает
window.__affinityStarted = true;

let cleanup = null;
let renderToken = 0;
let counts = { chats: 0, likes: 0, support: 0 };
let countsUser = null;
let countsRequest = 0;
let countsReady = false;
let lastLiveEvent = { chats: 0, likes: 0, support: 0 };
let refreshTimer;
const shownEvents = new Set();

function paintCounts() {
  document.querySelectorAll('[data-nav-count]').forEach((node) => {
    const n = counts[node.dataset.navCount] || 0;
    node.hidden = !n;
    node.textContent = node.dataset.navCount === 'support' ? '' : n > 99 ? '99+' : String(n);
    node.setAttribute('aria-label', `Новых: ${n}`);
  });
}

function countBadge(key) {
  return key ? el('span', { class: `nav-count${key === 'support' ? ' nav-dot' : ''}`, dataset: { navCount: key }, hidden: true }) : null;
}

async function refreshCounts() {
  const user = session.user;
  if (!user || user.scopes.includes('admin')) return;
  const request = ++countsRequest;
  const results = await Promise.allSettled([
    get('/chat/unread'), get('/matching/likes/incoming'), get('/chat/support/unread'),
  ]);
  if (request !== countsRequest || session.user?.id !== user.id) return;
  const [chats, likes, support] = results;
  const previous = { ...counts };
  if (chats.status === 'fulfilled') counts.chats = chats.value.unread_count;
  if (likes.status === 'fulfilled') counts.likes = likes.value.filter((like) => !like.seen_at).length;
  if (support.status === 'fulfilled') counts.support = support.value.unread_count;
  paintCounts();
  // Pub/Sub не хранит события. После обрыва/возвращения во вкладку сверяем БД.
  if (countsReady) {
    const destinations = { chats: ['У вас новые непрочитанные сообщения', '#/chats'],
      support: ['Новое сообщение от администратора', '#/support'], likes: ['Вам поставили лайк! Посмотрите, кто это сделал.', '#/likes'] };
    for (const [key, [text, href]] of Object.entries(destinations)) {
      if (counts[key] > previous[key] && Date.now() - lastLiveEvent[key] > 6000) notify(text, href);
    }
  }
  if (results.every((result) => result.status === 'fulfilled')) countsReady = true;
}

function scheduleCounts() {
  clearTimeout(refreshTimer);
  refreshTimer = setTimeout(refreshCounts, 120);
}

function notify(text, href, kind = 'info') {
  const node = toast(text, kind, { timeout: 6500, href });
  node?.addEventListener('click', () => {
    if (location.hash === href) {
      const messages = document.querySelector('.messages');
      if (messages) messages.scrollTop = messages.scrollHeight;
    }
  });
}

onChatEvent((event) => {
  const user = session.user;
  if (!user || user.scopes.includes('admin')) return;
  const eventKey = event.message?.id || event.message_id || (event.type === 'match' ? `match:${event.match_id}` : null);
  const duplicate = eventKey && shownEvents.has(eventKey);
  if (eventKey) {
    shownEvents.add(eventKey);
    if (shownEvents.size > 500) shownEvents.delete(shownEvents.values().next().value);
  }
  if (event.type === 'message') lastLiveEvent.chats = Date.now();
  if (event.type === 'support') lastLiveEvent.support = Date.now();
  if (event.type === 'like' || event.type === 'match') lastLiveEvent.likes = Date.now();
  if (!duplicate) {
    if (event.type === 'message' && event.message.sender_id !== user.id) {
      const href = `#/chats/${event.chat_id}`;
      notify(event.sender_name ? `Новое сообщение от пользователя ${event.sender_name}` : 'Вам пришло новое сообщение', href);
    } else if (event.type === 'support' && event.sender_id && event.sender_id !== user.id) {
      notify('Вам пришло сообщение от администратора. Проверьте поддержку.', '#/support');
    } else if (event.type === 'like') {
      if (event.is_super) notify(event.sender_name ? `Суперлайк от пользователя ${event.sender_name}. Посмотрите анкету!` : 'Вам поставили суперлайк! Посмотрите анкету.', '#/likes', 'incoming-super');
      else notify('Вам поставили лайк! Посмотрите, кто это сделал.', '#/likes', 'info');
    } else if (event.type === 'match') {
      notify('У вас новый мэтч!', '#/matches', 'match');
    }
  }
  if (['message', 'support', 'read', 'like', 'match', 'matching_changed', 'likes_seen', 'connected'].includes(event.type)) scheduleCounts();
});
window.addEventListener('focus', scheduleCounts);
document.addEventListener('visibilitychange', () => { if (!document.hidden) scheduleCounts(); });
window.addEventListener('notifications:refresh', scheduleCounts);
setInterval(() => { if (!document.hidden) scheduleCounts(); }, 20000);

async function router() {
  const path = location.hash.replace(/^#/, '') || '/feed';
  const loggedIn = Boolean(session.access);
  const isAdmin = session.user?.scopes.includes('admin');
  const home = isAdmin ? '#/admin' : '#/feed';
  const route = routes.find((r) => r.pattern.test(path));

  if (!route) { location.hash = loggedIn ? home : '#/login'; return; }
  if (!route.public && !loggedIn) { location.hash = '#/login'; return; }
  if (route.public && loggedIn) { location.hash = home; return; }

  if (isAdmin && !path.startsWith('/admin')) { location.hash = '#/admin'; return; }

  if (countsUser !== session.user?.id) {
    countsUser = session.user?.id;
    counts = { chats: 0, likes: 0, support: 0 };
    countsRequest++;
    countsReady = false;
    lastLiveEvent = { chats: 0, likes: 0, support: 0 };
    shownEvents.clear();
  }
  updateNav(path);
  if (loggedIn) scheduleCounts();
  document.title = `${route.title} — Affinity`;
  document.body.classList.toggle('guest', !loggedIn);
  if (loggedIn) connectSocket();

  if (typeof cleanup === 'function') cleanup();
  cleanup = null;
  // открытые модальные окна прошлого экрана закрываем
  document.querySelectorAll('dialog[open]').forEach((d) => d.close());
  const token = ++renderToken;
  const app = document.getElementById('app');
  const screen = el('div', {}, loader());
  app.replaceChildren(screen);
  window.scrollTo(0, 0);
  try {
    const params = path.match(route.pattern).slice(1);
    if (path.startsWith('/admin') && !isAdmin) {
      app.replaceChildren(emptyState({ iconName: 'lock', title: 'Нет доступа', text: 'Раздел доступен только администратору.' }));
      return;
    }
    // Асинхронный ответ предыдущего экрана не должен заменить уже открытую страницу.
    const result = await route.view(screen, ...params);
    // пока экран грузился, пользователь мог уйти на другой
    if (token === renderToken) cleanup = result;
    else if (typeof result === 'function') result();
  } catch (err) {
    if (token !== renderToken || !session.access) return;
    app.replaceChildren(emptyState({
      iconName: 'alert', title: 'Не удалось загрузить страницу', text: describeError(err),
      action: el('button', { class: 'btn', onclick: router }, icon('refresh', { size: 18 }), 'Повторить'),
    }));
  }
}

function updateNav(path) {
  const user = session.user;
  const nav = document.getElementById('nav');
  const actions = document.getElementById('topbar-actions');
  nav.hidden = !user;
  actions.hidden = !user;
  if (!user) { nav.replaceChildren(); actions.replaceChildren(); return; }
  const isAdmin = user.scopes.includes('admin');
  const sections = NAV.filter((item) => Boolean(item.admin) === isAdmin);
  const sectionPath = path === '/matches' ? '/likes' : path;
  // Вложенная вкладка поддержки идёт после общего раздела администрирования.
  const activeItem = sections.filter((item) => sectionPath.startsWith(item.href.slice(1))).at(-1);
  nav.replaceChildren(...sections.map((item) => {
    const active = item === activeItem;
    return el('a', { href: item.href, class: active ? 'active' : '', 'aria-label': item.label, title: item.label, 'aria-current': active ? 'page' : null, testid: `nav-${item.href.slice(2)}` },
      icon(item.icon, { size: 20, filled: false }), el('span', { class: 'nav-label' }, item.label), countBadge(item.badge));
  }));
  actions.replaceChildren();
  if (!isAdmin) {
    actions.append(el('a', { href: '#/support', class: `support-nav ${path === '/support' ? 'active' : ''}`,
      title: 'Поддержка', 'aria-label': 'Поддержка', testid: 'nav-support', 'aria-current': path === '/support' ? 'page' : null },
    icon('headset', { size: 20 }), el('span', { class: 'support-label' }, 'Поддержка'), countBadge('support')));
  }
  actions.append(el('button', {
      type: 'button', class: 'icon-btn', title: 'Выйти', 'aria-label': 'Выйти из аккаунта', testid: 'logout-btn', onclick: logoutDialog,
    }, icon('logout', { size: 20 })));
  paintCounts();
}

export function forceLogout() {
  session.clear();
  disconnectSocket();
  if (location.hash === '#/login') router();
  else location.hash = '#/login';
}

window.addEventListener('auth:logout', forceLogout);
window.addEventListener('hashchange', router);
// другая вкладка вышла из аккаунта или вошла под другим пользователем
window.addEventListener('storage', (e) => {
  if (e.key !== 'access_token') return;
  if (!e.newValue) forceLogout();
  else if (countsUser !== session.user?.id) { disconnectSocket(); router(); }
});
router();
