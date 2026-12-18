// Карточка анкеты: галерея фото, имя, совместимость, «о себе», цели и интересы.
import { el, genderLabel, icon, LOOKING_FOR } from '../dom.js';
import { openModal, openPhotoViewer } from '../ui.js';

export function compatBadge(value, cls = '') {
  if (value === null || value === undefined) return null;
  return el('span', { class: `compat ${cls}`.trim(), title: 'Совместимость по тесту', testid: 'compat' },
    icon('heart', { size: 14 }), `${value}%`);
}

// Галерея: одно фото на экран, точки и стрелки; клик по фото открывает его целиком
function gallery(card, overlay) {
  const urls = card.photos || [];
  if (!urls.length) {
    return el('div', { class: 'gallery no-photo' }, el('div', { class: 'gallery-empty' }, icon('camera', { size: 34 }), 'Нет фото'), overlay);
  }
  let index = 0;
  const img = el('img', { src: urls[0], alt: `Фото: ${card.display_name}`, draggable: 'false' });
  const dots = urls.length > 1 ? el('div', { class: 'gallery-dots' }, urls.map(() => el('span'))) : null;
  const show = (next) => {
    index = (next + urls.length) % urls.length;
    img.src = urls[index];
    if (dots) [...dots.children].forEach((d, i) => d.classList.toggle('on', i === index));
  };
  show(0);
  const arrow = (dir, label, name) => el('button', {
    type: 'button', class: `gallery-arrow ${dir < 0 ? 'prev' : 'next'}`, 'aria-label': label,
    onclick: (e) => { e.stopPropagation(); show(index + dir); },
  }, icon(name, { size: 22 }));
  const root = el('div', { class: 'gallery' },
    el('button', { type: 'button', class: 'gallery-photo', 'aria-label': 'Открыть фото целиком', onclick: () => openPhotoViewer(urls, index) }, img),
    dots,
    urls.length > 1 ? arrow(-1, 'Предыдущее фото', 'chevronLeft') : null,
    urls.length > 1 ? arrow(1, 'Следующее фото', 'chevronRight') : null,
    overlay);
  root.step = (d) => show(index + d);
  return root;
}

// extra — узлы под описанием (сообщение супер-лайка, кнопки); menu — кнопка в углу фото
export function profileCard(card, { extra = [], menu = null, testid = 'profile-card' } = {}) {
  const overlay = el('div', { class: 'gallery-info' },
    el('h2', { class: 'card-name' }, `${card.display_name}, ${card.age}`),
    el('div', { class: 'card-meta' }, icon('pin', { size: 15 }), `${card.city} · ${genderLabel(card.gender)}`));
  const goals = (card.looking_for || []).map((k) => LOOKING_FOR[k] || k);
  return el('article', { class: 'profile-card', testid, dataset: { user: card.user_id || '' } },
    el('div', { class: 'gallery-wrap' },
      gallery(card, overlay),
      compatBadge(card.compatibility, 'on-photo'),
      menu ? el('div', { class: 'card-menu' }, menu) : null),
    el('div', { class: 'card-body' },
      card.bio ? el('p', { class: 'bio' }, card.bio) : null,
      goals.length
        ? el('div', { class: 'card-section' }, el('div', { class: 'section-label' }, icon('target', { size: 14 }), 'Ищет'),
          el('div', { class: 'tags' }, goals.map((g) => el('span', { class: 'tag goal' }, g))))
        : null,
      card.interests && card.interests.length
        ? el('div', { class: 'card-section' }, el('div', { class: 'section-label' }, icon('star', { size: 14, filled: false }), 'Интересы'),
          el('div', { class: 'tags' }, card.interests.map((t) => el('span', { class: 'tag' }, t))))
        : null,
      !card.bio && !goals.length && !(card.interests || []).length
        ? el('p', { class: 'muted' }, 'Пользователь пока ничего не рассказал о себе.') : null,
      extra));
}

export function avatar(card, size = '') {
  return card && card.photos && card.photos.length
    ? el('img', { class: `avatar ${size}`.trim(), src: card.photos[0], alt: '', loading: 'lazy' })
    : el('div', { class: `avatar placeholder ${size}`.trim() }, icon('user', { size: 22 }));
}

// Анкета собеседника в модальном окне (чат, мэтчи, список заблокированных)
export function openProfileModal(card, { title = 'Анкета' } = {}) {
  if (!card) return null;
  return openModal({ title, body: profileCard(card), cls: 'profile-modal', testid: 'profile-modal' });
}

// Имя собеседника — кнопка, открывающая его анкету
export function profileName(card, text) {
  return card
    ? el('button', { type: 'button', class: 'name-link', testid: 'profile-name', onclick: () => openProfileModal(card) }, text)
    : el('b', {}, text);
}
