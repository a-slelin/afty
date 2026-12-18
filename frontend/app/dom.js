// Построение DOM без innerHTML (пользовательские данные не интерпретируются как HTML), иконки, форматирование.
export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith('on') && typeof value === 'function') node.addEventListener(key.slice(2), value);
    else if (key === 'class') node.className = value;
    else if (key === 'dataset') Object.assign(node.dataset, value);
    else if (key === 'testid') node.dataset.testid = value;
    else if (value === true) node.setAttribute(key, '');
    else node.setAttribute(key, value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

// --- Иконки (статичный SVG из кода, пользовательских данных здесь нет) ---

const ICONS = {
  heart: '<path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  star: '<path d="m12 2 3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>',
  sliders: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
  headset: '<path d="M3 14v-3a9 9 0 0 1 18 0v3M21 15v2a4 4 0 0 1-4 4h-4"/><rect x="3" y="12" width="4" height="6" rx="2"/><rect x="17" y="12" width="4" height="6" rx="2"/>',
  message: '<path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"/>',
  user: '<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
  users: '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
  trash: '<path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M10 11v6M14 11v6"/>',
  eye: '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>',
  eyeOff: '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24M1 1l22 22"/>',
  flag: '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1zM4 22v-7"/>',
  ban: '<circle cx="12" cy="12" r="10"/><path d="m4.93 4.93 14.14 14.14"/>',
  send: '<path d="M22 2 11 13M22 2l-7 20-4-9-9-4 20-7z"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  chevronLeft: '<path d="m15 18-6-6 6-6"/>',
  chevronRight: '<path d="m9 18 6-6-6-6"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  checkDouble: '<path d="m18 6-9 10-5-5M22 10l-8 9-2-2"/>',
  camera: '<path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
  alert: '<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0zM12 9v4M12 17h.01"/>',
  search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.35-4.35"/>',
  more: '<circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/><circle cx="5" cy="12" r="1.4"/>',
  pin: '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>',
  clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  layers: '<path d="m12 2 10 5-10 5L2 7l10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/>',
  refresh: '<path d="M23 4v6h-6M1 20v-6h6"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>',
  lock: '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  arrowLeft: '<path d="M19 12H5M12 19l-7-7 7-7"/>',
  archive: '<path d="M21 8v13H3V8M1 3h22v5H1zM10 12h4"/>',
  target: '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
};

const FILLED = new Set(['heart', 'star']);

export function icon(name, { size = 20, filled = FILLED.has(name), cls = '' } = {}) {
  const span = document.createElement('span');
  span.className = `icon ${cls}`.trim();
  span.setAttribute('aria-hidden', 'true');
  span.innerHTML = `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="${filled ? 'currentColor' : 'none'}" `
    + `stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ''}</svg>`;
  return span;
}

// --- Справочники и форматирование ---

export function formValues(form) {
  return Object.fromEntries(new FormData(form).entries());
}

function pluralRu(n, forms) {
  const last = n % 10, tens = n % 100;
  return forms[tens >= 11 && tens <= 14 ? 2 : last === 1 ? 0 : last >= 2 && last <= 4 ? 1 : 2];
}

export function presenceText(status, gender, lastSeenAt, now = new Date()) {
  if (status === 'online') return 'В сети';
  const seen = lastSeenAt ? new Date(lastSeenAt) : null;
  let when = { today: 'сегодня', yesterday: 'вчера', long_ago: 'давно' }[status] || 'давно';
  if (seen && Number.isFinite(seen.getTime())) {
    const minutes = Math.max(0, Math.floor((now - seen) / 60000));
    const hours = Math.floor(minutes / 60);
    const clock = seen.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
    const yesterday = new Date(now);
    yesterday.setDate(yesterday.getDate() - 1);
    if (minutes < 1) when = 'только что';
    else if (minutes < 60) when = `${minutes} ${pluralRu(minutes, ['минуту', 'минуты', 'минут'])} назад`;
    else if (hours < 3) when = `${hours} ${pluralRu(hours, ['час', 'часа', 'часов'])} назад`;
    else if (seen.toDateString() === now.toDateString()) when = `сегодня в ${clock}`;
    else if (seen.toDateString() === yesterday.toDateString()) when = `вчера в ${clock}`;
    else {
      const date = seen.toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', ...(seen.getFullYear() !== now.getFullYear() ? { year: 'numeric' } : {}) });
      when = `${date} в ${clock}`;
    }
  }
  if (gender === 'male' || gender === 'female') return `${gender === 'female' ? 'Была' : 'Был'} в сети ${when}`;
  return when === 'давно' ? 'Давно без активности' : `Последняя активность: ${when}`;
}

export const GENDERS = { male: 'Мужской', female: 'Женский' };
// Анкеты, созданные до удаления третьего варианта пола, показываются с такой подписью
export const GENDER_UNKNOWN = 'Пол не указан';
export const genderLabel = (value) => GENDERS[value] || GENDER_UNKNOWN;
export const LOOKING_FOR = {
  relationship: 'Серьёзные отношения',
  dating: 'Свидания',
  friendship: 'Дружба',
  chatting: 'Общение',
  walks: 'Прогулки',
  travel: 'Путешествия вместе',
  sport: 'Спорт вместе',
  undecided: 'Пока не знаю',
};
// «Пока не знаю» не сочетается с остальными вариантами
export const LOOKING_FOR_EXCLUSIVE = 'undecided';

export function plural(n, one, few, many) {
  const mod100 = Math.abs(n) % 100;
  const mod10 = mod100 % 10;
  if (mod100 >= 11 && mod100 <= 14) return many;
  if (mod10 === 1) return one;
  if (mod10 >= 2 && mod10 <= 4) return few;
  return many;
}

export const daysText = (n) => `${n} ${plural(n, 'день', 'дня', 'дней')}`;

const sameDay = (a, b) => a.toDateString() === b.toDateString();

export function formatTime(iso) {
  const d = new Date(iso);
  const now = new Date();
  if (sameDay(d, now)) return d.toLocaleTimeString('ru', { hour: '2-digit', minute: '2-digit' });
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (sameDay(d, yesterday)) return `вчера, ${d.toLocaleTimeString('ru', { hour: '2-digit', minute: '2-digit' })}`;
  const options = { day: 'numeric', month: 'short' };
  if (d.getFullYear() !== now.getFullYear()) options.year = 'numeric';
  return d.toLocaleDateString('ru', options);
}

export const formatClock = (iso) => new Date(iso).toLocaleTimeString('ru', { hour: '2-digit', minute: '2-digit' });

export function formatDay(iso) {
  const d = new Date(iso);
  const now = new Date();
  if (sameDay(d, now)) return 'Сегодня';
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (sameDay(d, yesterday)) return 'Вчера';
  const options = { day: 'numeric', month: 'long' };
  if (d.getFullYear() !== now.getFullYear()) options.year = 'numeric';
  return d.toLocaleDateString('ru', options);
}

// --- Дата рождения: три поля ДД.ММ.ГГГГ, ввод слева направо, автопереход, дополнение нулями ---

function isoFromParts(dd, mm, yyyy) {
  if (!/^\d{4}$/.test(yyyy) || !dd || !mm) return null;
  const d = Number(dd);
  const m = Number(mm);
  const y = Number(yyyy);
  const date = new Date(Date.UTC(y, m - 1, d));
  if (date.getUTCFullYear() !== y || date.getUTCMonth() !== m - 1 || date.getUTCDate() !== d) return null;
  return `${yyyy}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

function yearsAgoIso(today, years) {
  const year = today.getFullYear() - years;
  const month = today.getMonth() + 1;
  const lastDay = new Date(year, month, 0).getDate();
  return isoFromParts(Math.min(today.getDate(), lastDay), month, String(year));
}

export function dateField(name, iso = '') {
  const [y = '', m = '', d = ''] = iso ? iso.split('-') : [];
  const hidden = el('input', { type: 'hidden', name, value: iso || '' });
  const part = (placeholder, maxlength, value, label) => el('input', {
    class: `date-part ${maxlength === 4 ? 'year' : ''}`,
    inputmode: 'numeric', autocomplete: 'off', placeholder, maxlength, value, 'aria-label': label,
  });
  const day = part('ДД', 2, d, 'День');
  const month = part('ММ', 2, m, 'Месяц');
  const year = part('ГГГГ', 4, y, 'Год');
  const parts = [day, month, year];

  const sync = () => { hidden.value = isoFromParts(day.value, month.value, year.value) || ''; };
  const pad = (input) => {
    if (input.value.length === 1 && input.value !== '0') input.value = input.value.padStart(2, '0');
  };

  parts.forEach((input, i) => {
    input.addEventListener('input', () => {
      input.value = input.value.replace(/\D/g, '').slice(0, input.maxLength);
      if (input.value.length === input.maxLength && parts[i + 1]) {
        parts[i + 1].focus();
        parts[i + 1].select();
      }
      sync();
    });
    input.addEventListener('keydown', (e) => {
      if (['.', ',', '/', '-', ' '].includes(e.key)) {
        e.preventDefault();
        if (input.value && parts[i + 1]) parts[i + 1].focus();
      } else if (e.key === 'Backspace' && !input.value && parts[i - 1]) {
        e.preventDefault();
        parts[i - 1].focus();
      }
    });
    input.addEventListener('paste', (e) => {
      const text = (e.clipboardData || window.clipboardData).getData('text').trim();
      const match = text.match(/^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$/);
      if (!match) return;
      e.preventDefault();
      [day.value, month.value, year.value] = match.slice(1);
      pad(day);
      pad(month);
      sync();
      hidden.dispatchEvent(new Event('input', { bubbles: true }));
    });
    if (input !== year) input.addEventListener('blur', () => { pad(input); sync(); });
  });

  const wrap = el('div', { class: 'date-field' }, day, el('span', {}, '.'), month, el('span', {}, '.'), year, hidden);
  // Возвращает текст ошибки или '' если дата корректна
  wrap.validate = () => {
    pad(day);
    pad(month);
    sync();
    if (!day.value && !month.value && !year.value) return 'Укажите дату рождения';
    if (!hidden.value) return 'Некорректная дата рождения';
    const today = new Date();
    if (hidden.value > yearsAgoIso(today, 0)) return 'Дата рождения не может быть в будущем';
    if (hidden.value > yearsAgoIso(today, 18)) return 'Сервис доступен только с 18 лет';
    if (hidden.value < yearsAgoIso(today, 100)) return 'Возраст не может превышать 100 лет';
    return '';
  };
  return wrap;
}

// --- Счётчик символов для textarea: «105/500» ---

export function textareaWithCounter(name, value, max, { rows = 3, placeholder = '' } = {}) {
  const area = el('textarea', { name, maxlength: max, rows, class: 'autogrow', placeholder }, value || '');
  const counter = el('div', { class: 'counter' });
  // Поле растёт вниз ровно по объёму текста
  const grow = () => {
    area.style.height = 'auto';
    area.style.height = `${area.scrollHeight + 2}px`;
  };
  const update = () => {
    counter.textContent = `${area.value.length}/${max}`;
    grow();
  };
  area.addEventListener('input', update);
  update();
  // до вставки в документ scrollHeight = 0 — пересчитываем, когда поле появилось на странице
  requestAnimationFrame(grow);
  const wrap = el('div', { class: 'textarea-wrap' }, area, counter);
  wrap.area = area;
  return wrap;
}

// --- Фото ---

export const PHOTO_MIN_SIZE = 540;
export const PHOTO_MAX_BYTES = 5 * 1024 * 1024;
export const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

// Размер изображения в пикселях до загрузки на сервер
export function readImageSize(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => { resolve({ width: img.naturalWidth, height: img.naturalHeight }); URL.revokeObjectURL(url); };
    img.onerror = () => { reject(new Error('Не удалось прочитать изображение')); URL.revokeObjectURL(url); };
    img.src = url;
  });
}
