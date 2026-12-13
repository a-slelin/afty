// Точка входа SPA: hash-роутинг, навигация, WebSocket.
import { describeError, session } from './api.js';
import { el, icon } from './dom.js';
import { connectSocket, disconnectSocket } from './socket.js';
import { emptyState, loader } from './ui.js';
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
  { pattern: /^\/matches$/, view: renderMatches, title: 'Мэтчи' },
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
  { href: '#/matches', label: 'Мэтчи', icon: 'heart' },
  { href: '#/chats', label: 'Чаты', icon: 'message' },
  { href: '#/profile', label: 'Анкета', icon: 'user' },
  { href: '#/admin', label: 'Админ', icon: 'shield', admin: true },
  { href: '#/admin/support', label: 'Чат поддержки', icon: 'message', admin: true },
];

// метка для страховочного скрипта в index.html: приложение загрузилось и работает
window.__affinityStarted = true;

let cleanup = null;
let renderToken = 0;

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

  updateNav(path);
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
  const sectionPath = path === '/support' ? '/chats' : path;
  // Вложенная вкладка поддержки идёт после общего раздела администрирования.
  const activeItem = sections.filter((item) => sectionPath.startsWith(item.href.slice(1))).at(-1);
  nav.replaceChildren(...sections.map((item) => {
    const active = item === activeItem;
    return el('a', { href: item.href, class: active ? 'active' : '', 'aria-current': active ? 'page' : null, testid: `nav-${item.href.slice(2)}` },
      icon(item.icon, { size: 20, filled: false }), el('span', {}, item.label));
  }));
  if (!actions.firstChild) {
    actions.append(el('button', {
      type: 'button', class: 'icon-btn', title: 'Выйти', 'aria-label': 'Выйти из аккаунта', testid: 'logout-btn', onclick: logoutDialog,
    }, icon('logout', { size: 20 })));
  }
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
window.addEventListener('storage', (e) => { if (e.key === 'access_token' && !e.newValue) forceLogout(); });
router();
