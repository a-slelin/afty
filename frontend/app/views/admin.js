import { get, post, session } from '../api.js';
import { el, formatTime, icon } from '../dom.js';
import { profileCard } from './cards.js';
import { onChatEvent } from '../socket.js';
import { busy, confirmDialog, dropdown, emptyState, toast, toastError } from '../ui.js';

const STATUS_OPTIONS = [
  { value: 'open', label: 'Открытые' },
  { value: 'resolved', label: 'Рассмотренные' },
  { value: 'rejected', label: 'Отклонённые' },
  { value: 'blocked', label: 'С блокировкой' },
  { value: '', label: 'Все' },
];

const userLink = (id) => el('a', { class: 'user-id', href: `#/admin/users/${id}` }, id);

function durationPicker() {
  return dropdown({
    name: 'duration', value: 'day', options: [
      { value: 'day', label: 'На сутки' },
      { value: 'week', label: 'На неделю' },
      { value: 'permanent', label: 'Бессрочно' },
    ],
  });
}

export async function renderAdmin(app) {
  if (!session.user.scopes.includes('admin')) {
    app.replaceChildren(emptyState({ iconName: 'lock', title: 'Нет доступа', text: 'Раздел доступен только администратору.' }));
    return;
  }
  const reportsBox = el('div');
  const usersBox = el('div');
  let statusFilter = 'open';
  let reportRequest = 0;
  let userRequest = 0;
  const pending = new Set();

  async function setActive(userId, active, label) {
    const duration = active ? null : durationPicker();
    const ok = await confirmDialog({
      body: duration,
      danger: !active, kind: 'info', iconName: active ? 'check' : 'ban', testid: 'admin-confirm',
      title: active ? 'Разблокировать пользователя?' : 'Заблокировать пользователя?',
      text: active
        ? `${label} снова сможет войти. Личные настройки видимости сохранятся.`
        : `${label} не сможет войти и пользоваться сервисом, анкета пропадёт из ленты. Блокировку можно снять.`,
      confirmText: active ? 'Разблокировать' : 'Заблокировать',
    });
    if (!ok) return;
    try {
      await post(`/auth/admin/users/${userId}/${active ? 'unblock' : 'block'}`, active ? undefined : { duration: duration.value });
      toast(active ? 'Пользователь разблокирован' : 'Пользователь заблокирован');
      await Promise.all([drawReports(), drawUsers()]);
    } catch (err) { toastError(err); }
  }

  const person = (name, id) => el('div', {}, el('b', {}, name || 'Без анкеты'), el('div', {}, userLink(id)));

  function reportActions(report) {
    if (report.status !== 'open') {
      const labels = { rejected: 'Отклонена', blocked: 'Пользователь заблокирован', resolved: 'Рассмотрена' };
      return el('span', { class: 'badge ok' }, labels[report.status] || report.status);
    }
    const actions = el('div', { class: 'cell-actions' });
    const decide = async (block) => {
      if (pending.has(report.id)) return;
      pending.add(report.id);
      for (const button of actions.children) button.disabled = true;
      try {
        const duration = block ? durationPicker() : null;
        const ok = await confirmDialog({
          title: block ? 'Заблокировать по жалобе?' : 'Отклонить жалобу?',
          text: report.target_name || report.target_id, body: duration, danger: block,
          confirmText: block ? 'Заблокировать' : 'Отклонить',
        });
        if (!ok) return;
        const action = block ? `block?duration=${duration.value}` : 'reject';
        await post(`/chat/admin/reports/${report.id}/${action}`);
        toast(block ? 'Пользователь заблокирован' : 'Жалоба отклонена');
        await Promise.all([drawReports(), block && drawUsers()]);
      } catch (err) { toastError(err); }
      finally {
        pending.delete(report.id);
        for (const button of actions.children) button.disabled = false;
      }
    };
    actions.append(
      el('button', { type: 'button', class: 'btn ghost small', testid: 'report-reject', onclick: () => decide(false) }, 'Отклонить'),
      el('button', { type: 'button', class: 'btn danger small', testid: 'report-block', onclick: () => decide(true) }, 'Заблокировать'));
    return actions;
  }

  async function drawReports() {
    const request = ++reportRequest;
    const reports = await get(`/chat/admin/reports${statusFilter ? `?status=${statusFilter}` : ''}`);
    if (request !== reportRequest) return;
    reportsBox.replaceChildren(reports.length
      ? el('div', { class: 'table-wrap' }, el('table', { testid: 'reports-table' },
        el('thead', {}, el('tr', {}, el('th', {}, 'Дата'), el('th', {}, 'На кого'), el('th', {}, 'Кто'), el('th', {}, 'Причина'), el('th', {}, ''))),
        el('tbody', {}, reports.map((r) => {
          return el('tr', { testid: 'report-row' },
            el('td', { class: 'nowrap' }, formatTime(r.created_at)),
            el('td', {}, person(r.target_name, r.target_id)),
            el('td', {}, person(r.reporter_name, r.reporter_id)),
            el('td', {}, r.reason),
            el('td', {}, reportActions(r)));
        }))))
      : el('p', { class: 'muted pad' }, 'Жалоб нет'));
  }

  const search = el('input', { type: 'search', placeholder: 'Поиск по email', 'aria-label': 'Поиск по email', testid: 'admin-search' });
  async function drawUsers() {
    const request = ++userRequest;
    const users = await get(`/auth/admin/users?email=${encodeURIComponent(search.value.trim())}`);
    if (request !== userRequest) return;
    usersBox.replaceChildren(users.length
      ? el('div', { class: 'table-wrap' }, el('table', { testid: 'users-table' },
        el('thead', {}, el('tr', {}, el('th', {}, 'Email'), el('th', {}, 'ID'), el('th', {}, 'Роль'), el('th', {}, 'Статус'), el('th', {}, ''))),
        el('tbody', {}, users.map((u) => el('tr', { testid: 'user-row' },
          el('td', {}, u.email),
          el('td', {}, userLink(u.id)),
          el('td', {}, u.role === 'admin' ? 'администратор' : 'пользователь'),
          el('td', {}, u.is_active ? el('span', { class: 'badge ok' }, 'активен')
            : el('span', { class: 'badge warn' }, u.blocked_until
              ? `до ${new Date(u.blocked_until).toLocaleString('ru')}` : 'заблокирован бессрочно')),
          el('td', {}, u.id === session.user.id ? null
            : el('button', {
              type: 'button', class: `btn small ${u.is_active ? 'danger' : 'ghost'}`, testid: 'user-toggle',
              onclick: (e) => busy(e.currentTarget, () => setActive(u.id, !u.is_active, u.email)),
            }, u.is_active ? 'Заблокировать' : 'Разблокировать')))))))
      : el('p', { class: 'muted pad' }, 'Никого не найдено'));
  }
  let searchTimer;
  search.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => drawUsers().catch(toastError), 250);
  });

  const filter = dropdown({
    name: 'status', options: STATUS_OPTIONS, value: statusFilter, testid: 'reports-filter',
    onChange: (value) => { statusFilter = value; reportsBox.replaceChildren(); drawReports().catch(toastError); },
  });

  app.replaceChildren(el('div', { class: 'page wide admin-page' },
    el('div', { class: 'page-head' }, el('h1', {}, 'Администрирование')),
    el('section', { class: 'card' }, el('div', { class: 'card-head' }, el('h2', {}, 'Жалобы'), el('div', { class: 'head-control' }, filter)), reportsBox),
    el('section', { class: 'card' }, el('div', { class: 'card-head' }, el('h2', {}, 'Пользователи'), el('div', { class: 'head-control' }, search)), usersBox)));
  await Promise.all([drawReports(), drawUsers()]);
  return () => clearTimeout(searchTimer);
}

export async function renderAdminUser(app, owner) {
  const base = `/chat/admin/users/${owner}`;
  const [profile, chats] = await Promise.all([get(`${base}/profile`), get(`${base}/chats`)]);
  const list = chats.map((c) => el('a', { class: 'list-item', href: `#/admin/users/${owner}/chats/${c.id}` },
    el('div', { class: 'grow' }, el('b', {}, c.partner?.display_name || c.partner_id),
      el('div', { class: 'muted ellipsis' }, c.last_message?.text || 'Сообщений пока нет')),
    icon('chevronRight')));
  app.replaceChildren(el('div', { class: 'page' },
    el('a', { href: '#/admin' }, '← Администрирование'),
    el('div', { class: 'page-head' }, el('h1', {}, 'Профиль пользователя')),
    el('section', { class: 'card' }, el('p', { class: 'user-id' }, owner),
      profile ? profileCard(profile) : el('p', { class: 'muted' }, 'Анкета пока не заполнена')),
    el('section', { class: 'card' }, el('div', { class: 'card-head' }, el('h2', {}, 'Диалоги'),
      el('a', { class: 'btn ghost', href: `#/admin/support/${owner}` }, 'Написать пользователю')),
      list.length ? el('div', { class: 'list' }, list) : el('p', { class: 'muted' }, 'Личных диалогов пока нет'))));
}

export async function renderSupportInbox(app) {
  const box = el('div', { class: 'card' });
  const pageSize = 50;
  let offset = 0;
  let revision = 0;
  async function draw() {
    const current = ++revision;
    const threads = await get(`/chat/admin/support?limit=${pageSize + 1}&offset=${offset}`);
    if (current !== revision) return;
    const rows = threads.slice(0, pageSize).map((t) => el('div', { class: 'list-item' },
      el('div', { class: 'grow' }, el('b', {}, t.display_name || 'Без анкеты'), el('div', {}, userLink(t.user_id)),
        el('div', { class: 'muted ellipsis' }, t.last_message?.text)),
      el('a', { class: 'btn ghost small', href: `#/admin/support/${t.user_id}` }, 'Открыть чат')));
    const page = offset;
    const pager = (label, step) => el('button', { type: 'button', class: 'btn ghost small',
      onclick: () => { offset = Math.max(0, page + step); draw().catch(toastError); } }, label);
    box.replaceChildren(rows.length ? el('div', { class: 'list' }, rows) : el('p', { class: 'muted' }, 'Обращений пока нет'),
      el('div', { class: 'actions' }, offset ? pager('Назад', -pageSize) : null,
        threads.length > pageSize ? pager('Далее', pageSize) : null));
  }
  app.replaceChildren(el('div', { class: 'page' }, el('div', { class: 'page-head' }, el('h1', {}, 'Чат поддержки')), box));
  const off = onChatEvent((event) => { if (event.type === 'support' || event.type === 'connected') draw().catch(toastError); });
  try { await draw(); } catch (err) { off(); throw err; }
  const timer = setInterval(() => draw().catch(() => {}), 30000);
  return () => { clearInterval(timer); off(); };
}
