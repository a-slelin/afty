import { get, post, session } from '../api.js';
import { el, formatTime, icon } from '../dom.js';
import { busy, confirmDialog, dropdown, emptyState, toast, toastError } from '../ui.js';

const STATUS_OPTIONS = [
  { value: 'open', label: 'Открытые' },
  { value: 'resolved', label: 'Рассмотренные' },
  { value: '', label: 'Все' },
];

const shortId = (id) => el('code', { title: id }, `${id.slice(0, 8)}…`);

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

  const person = (name, id) => el('div', {}, el('b', {}, name || 'Без анкеты'), el('div', {}, shortId(id)));

  async function drawReports() {
    const reports = await get(`/chat/admin/reports${statusFilter ? `?status=${statusFilter}` : ''}`);
    reportsBox.replaceChildren(reports.length
      ? el('div', { class: 'table-wrap' }, el('table', { testid: 'reports-table' },
        el('thead', {}, el('tr', {}, el('th', {}, 'Дата'), el('th', {}, 'На кого'), el('th', {}, 'Кто'), el('th', {}, 'Причина'), el('th', {}, ''))),
        el('tbody', {}, reports.map((r) => {
          const resolveBtn = el('button', { type: 'button', class: 'btn ghost small', testid: 'report-resolve' }, icon('check', { size: 16 }), 'Рассмотрено');
          resolveBtn.addEventListener('click', () => busy(resolveBtn, async () => {
            try {
              await post(`/chat/admin/reports/${r.id}/resolve`);
              toast('Жалоба отмечена как рассмотренная');
              await drawReports();
            } catch (err) { toastError(err); }
          }));
          return el('tr', { testid: 'report-row' },
            el('td', { class: 'nowrap' }, formatTime(r.created_at)),
            el('td', {}, person(r.target_name, r.target_id)),
            el('td', {}, person(r.reporter_name, r.reporter_id)),
            el('td', {}, r.reason),
            el('td', {}, el('div', { class: 'cell-actions' },
              el('button', { type: 'button', class: 'btn danger small', testid: 'report-block', onclick: () => setActive(r.target_id, false, r.target_name || 'Пользователь') }, 'Заблокировать'),
              r.status === 'open' ? resolveBtn : el('span', { class: 'badge ok' }, 'рассмотрено'))));
        }))))
      : el('p', { class: 'muted pad' }, 'Жалоб нет'));
  }

  const search = el('input', { type: 'search', placeholder: 'Поиск по email', 'aria-label': 'Поиск по email', testid: 'admin-search' });
  async function drawUsers() {
    const users = await get(`/auth/admin/users?email=${encodeURIComponent(search.value.trim())}`);
    usersBox.replaceChildren(users.length
      ? el('div', { class: 'table-wrap' }, el('table', { testid: 'users-table' },
        el('thead', {}, el('tr', {}, el('th', {}, 'Email'), el('th', {}, 'ID'), el('th', {}, 'Роль'), el('th', {}, 'Статус'), el('th', {}, ''))),
        el('tbody', {}, users.map((u) => el('tr', { testid: 'user-row' },
          el('td', {}, u.email),
          el('td', {}, shortId(u.id)),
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
    onChange: (value) => { statusFilter = value; drawReports().catch(toastError); },
  });

  app.replaceChildren(el('div', { class: 'page wide' },
    el('div', { class: 'page-head' }, el('h1', {}, 'Администрирование')),
    el('section', { class: 'card' }, el('div', { class: 'card-head' }, el('h2', {}, 'Жалобы'), el('div', { class: 'head-control' }, filter)), reportsBox),
    el('section', { class: 'card' }, el('div', { class: 'card-head' }, el('h2', {}, 'Пользователи'), el('div', { class: 'head-control' }, search)), usersBox)));
  await Promise.all([drawReports(), drawUsers()]);
  return () => clearTimeout(searchTimer);
}
