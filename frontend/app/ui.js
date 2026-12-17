// UI-компоненты в теме приложения: уведомления, модальные окна, выпадающие списки, ошибки форм.
import { describeError } from './api.js';
import { el, icon } from './dom.js';

// --- Уведомления (тосты) ---

const TOAST_ICONS = { success: 'check', error: 'alert', info: 'info', match: 'heart', super: 'star', 'incoming-super': 'star' };

export function toast(text, kind = 'success', { timeout, href } = {}) {
  const box = document.getElementById('toasts');
  if (!box) return null;
  const node = el(href ? 'a' : 'div', { href, class: `toast ${kind}`, testid: 'toast', role: href ? null : kind === 'error' ? 'alert' : 'status' },
    icon(TOAST_ICONS[kind] || 'info', { size: 18 }), el('span', {}, text));
  const close = () => {
    node.classList.add('leaving');
    setTimeout(() => node.remove(), 200);
  };
  node.addEventListener('click', close);
  box.append(node);
  while (box.children.length > 4) box.firstElementChild.remove();
  setTimeout(close, timeout ?? (kind === 'error' ? 5000 : 3200));
  return node;
}

export const toastError = (err) => toast(describeError(err), 'error');

// --- Блок ошибки формы ---

export function errorBox() {
  const box = el('div', { class: 'form-error', role: 'alert', hidden: true, testid: 'form-error' });
  box.show = (err) => {
    const text = describeError(err);
    box.replaceChildren(...(text ? [icon('alert', { size: 16 }), el('span', {}, text)] : []));
    box.hidden = !text;
  };
  return box;
}

// Поле формы: подпись, элемент управления, место под ошибку
export function field(label, control, { hint = '', name = '' } = {}) {
  const error = el('div', { class: 'field-error', role: 'alert' });
  const wrap = el('div', { class: 'field', dataset: name ? { field: name } : {} },
    label ? el('label', { class: 'field-label' }, label) : null,
    control,
    hint ? el('div', { class: 'field-hint' }, hint) : null,
    error);
  wrap.setError = (text) => {
    error.textContent = text || '';
    wrap.classList.toggle('invalid', Boolean(text));
  };
  // ошибка исчезает, как только пользователь начал исправлять
  wrap.addEventListener('input', () => wrap.setError(''));
  wrap.addEventListener('change', () => wrap.setError(''));
  return wrap;
}

// Проверяет поля по правилам [[field, () => 'текст ошибки' | '']]; фокус — на первом неверном
export function validate(rules) {
  let first = null;
  for (const [wrap, check] of rules) {
    const message = check();
    wrap.setError(message);
    if (message && !first) first = wrap;
  }
  if (first) {
    first.querySelector('input:not([type=hidden]), textarea, button')?.focus();
    return false;
  }
  return true;
}

// Раскладывает ошибки валидации сервера по полям; возвращает true, если удалось показать хотя бы одну
export function applyFieldErrors(err, fields) {
  let shown = false;
  for (const [name, message] of Object.entries(err?.fields || {})) {
    if (fields[name]) {
      fields[name].setError(message);
      shown = true;
    }
  }
  return shown;
}

// --- Модальные окна ---

const MODAL_ICONS = {
  danger: 'alert', warning: 'alert', info: 'info', success: 'check', super: 'star', match: 'heart', brand: 'heart',
};

export function openModal({
  title, text, body, actions = [], kind = '', iconName, wide = false, cls = '', testid = 'modal', closable = true, onClose,
} = {}) {
  const head = el('div', { class: 'modal-head' },
    kind ? el('div', { class: `modal-icon ${kind}` }, icon(iconName || MODAL_ICONS[kind] || 'info', { size: 26 })) : null,
    title ? el('h3', { class: 'modal-title' }, title) : null,
    text ? el('p', { class: 'modal-text' }, text) : null);
  const closeBtn = closable
    ? el('button', { type: 'button', class: 'modal-close icon-btn', 'aria-label': 'Закрыть', onclick: () => dialog.close() }, icon('x', { size: 18 }))
    : null;
  const dialog = el('dialog', { class: `modal ${wide ? 'wide' : ''} ${cls}`.trim(), testid },
    closeBtn, head, body || null,
    actions.length ? el('div', { class: 'modal-actions' }, actions) : null);
  // клик по фону закрывает окно (но не протяжка выделения текста из поля наружу)
  let downOnBackdrop = false;
  dialog.addEventListener('mousedown', (e) => { downOnBackdrop = e.target === dialog; });
  dialog.addEventListener('click', (e) => { if (closable && e.target === dialog && downOnBackdrop) dialog.close(); });
  dialog.addEventListener('cancel', (e) => { if (!closable) e.preventDefault(); });
  dialog.addEventListener('close', () => {
    dialog.remove();
    if (onClose) onClose(dialog.returnValue);
  });
  document.body.append(dialog);
  dialog.showModal();
  return dialog;
}

// Подтверждение действия; Promise<boolean>
export function confirmDialog({
  title, text, body, confirmText = 'Подтвердить', cancelText = 'Отмена', kind = 'info', danger = false, iconName, testid = 'confirm',
}) {
  return new Promise((resolve) => {
    let result = false;
    const confirm = el('button', {
      type: 'button', class: danger ? 'btn danger' : 'btn', testid: 'confirm-ok',
      onclick: () => { result = true; dialog.close(); },
    }, confirmText);
    const cancel = el('button', { type: 'button', class: 'btn ghost', testid: 'confirm-cancel', onclick: () => dialog.close() }, cancelText);
    const dialog = openModal({
      title, text, body, kind: danger ? 'danger' : kind, iconName, testid, actions: [cancel, confirm], onClose: () => resolve(result),
    });
    cancel.focus();
  });
}

// Сообщение с одной кнопкой
export function alertDialog({ title, text, body, buttonText = 'Понятно', kind = 'info', iconName, testid = 'alert' }) {
  return new Promise((resolve) => {
    const ok = el('button', { type: 'button', class: 'btn', testid: 'alert-ok', onclick: () => dialog.close() }, buttonText);
    const dialog = openModal({ title, text, body, kind, iconName, testid, actions: [ok], onClose: () => resolve() });
    ok.focus();
  });
}

// --- Выпадающий список в теме приложения (замена <select> и <datalist>) ---
// options: [{ value, label }]; searchable — строка поиска; значение лежит в скрытом input[name].

const normalize = (s) => String(s).trim().toLowerCase().replace(/ё/g, 'е');

let openDropdown = null;

export function dropdown({
  name, options, value = '', placeholder = 'Выберите', searchable = false, searchPlaceholder = 'Поиск…', testid, onChange, iconName,
}) {
  const hidden = el('input', { type: 'hidden', name, value: value ?? '' });
  const valueLabel = el('span', { class: 'dd-value' });
  const trigger = el('button', {
    type: 'button', class: 'dd-trigger', 'aria-haspopup': 'listbox', 'aria-expanded': 'false', testid: testid || `dd-${name}`,
  }, iconName ? icon(iconName, { size: 18, cls: 'dd-lead' }) : null, valueLabel, icon('chevronDown', { size: 18, cls: 'dd-chevron' }));
  const search = searchable
    ? el('input', { class: 'dd-search', type: 'text', placeholder: searchPlaceholder, autocomplete: 'off', 'aria-label': searchPlaceholder })
    : null;
  const list = el('ul', { class: 'dd-list', role: 'listbox' });
  const empty = el('div', { class: 'dd-empty', hidden: true }, 'Ничего не найдено');
  const panel = el('div', { class: 'dd-panel', hidden: true },
    search ? el('div', { class: 'dd-search-wrap' }, icon('search', { size: 16 }), search) : null, list, empty);
  const root = el('div', { class: 'dd' }, hidden, trigger, panel);

  let items = [];
  let active = -1;
  let dialog = null;

  function paintValue() {
    const current = options.find((o) => o.value === hidden.value);
    valueLabel.textContent = current ? current.label : placeholder;
    trigger.classList.toggle('placeholder', !current || current.muted === true);
  }

  function setActive(index, scroll = true) {
    active = index;
    items.forEach((item, i) => item.classList.toggle('active', i === index));
    if (scroll && items[index]) items[index].scrollIntoView({ block: 'nearest' });
  }

  function renderList() {
    const query = search ? normalize(search.value) : '';
    const visible = options.filter((o) => !query || normalize(o.label).includes(query));
    // совпадения с начала слова — выше остальных
    if (query) visible.sort((a, b) => Number(normalize(b.label).startsWith(query)) - Number(normalize(a.label).startsWith(query)));
    items = visible.map((o) => {
      const selected = o.value === hidden.value;
      return el('li', {
        class: `dd-option ${selected ? 'selected' : ''}`, role: 'option', 'aria-selected': String(selected), dataset: { value: o.value },
        onclick: () => choose(o.value),
      }, el('span', {}, o.label), selected ? icon('check', { size: 16 }) : null);
    });
    list.replaceChildren(...items);
    empty.hidden = visible.length > 0;
    const selectedIndex = visible.findIndex((o) => o.value === hidden.value);
    setActive(query ? (visible.length ? 0 : -1) : selectedIndex, false);
  }

  function place() {
    const rect = trigger.getBoundingClientRect();
    const below = window.innerHeight - rect.bottom;
    const height = Math.min(panel.scrollHeight, 320);
    const up = below < height + 12 && rect.top > below;
    panel.style.width = `${rect.width}px`;
    panel.style.left = `${rect.left}px`;
    panel.style.top = up ? '' : `${rect.bottom + 6}px`;
    panel.style.bottom = up ? `${window.innerHeight - rect.top + 6}px` : '';
    panel.style.maxHeight = `${Math.max(Math.min(up ? rect.top : below, 340) - 16, 160)}px`;
  }

  const onOutside = (e) => { if (!root.contains(e.target)) close(); };
  const onReflow = (e) => { if (!(e.target instanceof Node) || !panel.contains(e.target)) close(); };
  const onDialogCancel = (e) => { e.preventDefault(); close(); trigger.focus(); };

  function open() {
    if (!panel.hidden) return;
    if (openDropdown) openDropdown();
    panel.hidden = false;
    trigger.setAttribute('aria-expanded', 'true');
    root.classList.add('open');
    if (search) search.value = '';
    renderList();
    place();
    if (items[active]) items[active].scrollIntoView({ block: 'center' });
    document.addEventListener('mousedown', onOutside, true);
    window.addEventListener('resize', onReflow);
    window.addEventListener('scroll', onReflow, true);
    dialog = root.closest('dialog');
    if (dialog) dialog.addEventListener('cancel', onDialogCancel);
    openDropdown = close;
    if (search) search.focus();
  }

  function close() {
    if (panel.hidden) return;
    panel.hidden = true;
    trigger.setAttribute('aria-expanded', 'false');
    root.classList.remove('open');
    document.removeEventListener('mousedown', onOutside, true);
    window.removeEventListener('resize', onReflow);
    window.removeEventListener('scroll', onReflow, true);
    if (dialog) dialog.removeEventListener('cancel', onDialogCancel);
    dialog = null;
    if (openDropdown === close) openDropdown = null;
  }

  function choose(next) {
    const changed = hidden.value !== next;
    hidden.value = next;
    paintValue();
    close();
    trigger.focus();
    if (changed) {
      hidden.dispatchEvent(new Event('change', { bubbles: true }));
      if (onChange) onChange(next);
    }
  }

  trigger.addEventListener('click', () => (panel.hidden ? open() : close()));
  root.addEventListener('keydown', (e) => {
    if (panel.hidden) {
      if (['ArrowDown', 'ArrowUp'].includes(e.key)) { e.preventDefault(); open(); }
      return;
    }
    if (e.key === 'ArrowDown') { e.preventDefault(); setActive(Math.min(active + 1, items.length - 1)); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(Math.max(active - 1, 0)); }
    else if (e.key === 'Home' && !search) { e.preventDefault(); setActive(0); }
    else if (e.key === 'End' && !search) { e.preventDefault(); setActive(items.length - 1); }
    else if (e.key === 'Enter') {
      e.preventDefault();
      if (items[active]) choose(items[active].dataset.value);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      close();
      trigger.focus();
    } else if (e.key === 'Tab') close();
  });
  if (search) search.addEventListener('input', renderList);

  paintValue();
  root.input = hidden;
  root.trigger = trigger;
  root.setValue = (next) => { hidden.value = next ?? ''; paintValue(); };
  Object.defineProperty(root, 'value', { get: () => hidden.value });
  return root;
}

// --- Город: выпадающий список с поиском по городам России ---

let citiesPromise = null;
function loadCities() {
  citiesPromise ??= import('./data/cities.js').then(({ CITIES }) => [...new Set(CITIES)].sort((a, b) => a.localeCompare(b, 'ru')));
  return citiesPromise;
}

// emptyLabel — пункт «любой город» (для фильтров); без него город обязателен
export async function cityDropdown(name, value = '', { emptyLabel = '', placeholder = 'Выберите город', testid } = {}) {
  const cities = await loadCities();
  const options = cities.map((c) => ({ value: c, label: c }));
  // город из старой анкеты, которого нет в списке, не теряем
  if (value && !cities.includes(value)) options.unshift({ value, label: value });
  if (emptyLabel) options.unshift({ value: '', label: emptyLabel, muted: true });
  return dropdown({
    name, options, value: value || '', placeholder, searchable: true, searchPlaceholder: 'Начните вводить город', iconName: 'pin', testid,
  });
}

// --- Переключатель ---

export function switchField(label, checked, onChange, { hint = '', testid } = {}) {
  const input = el('input', { type: 'checkbox', checked, role: 'switch', testid });
  input.addEventListener('change', () => onChange(input.checked, input));
  return el('label', { class: 'switch' },
    el('span', { class: 'switch-text' }, el('b', {}, label), hint ? el('span', { class: 'muted' }, hint) : null),
    input, el('span', { class: 'switch-track', 'aria-hidden': 'true' }));
}

// --- Просмотр фото целиком (без обрезки) со стрелками между фото анкеты ---

export function openPhotoViewer(urls, start = 0) {
  let index = start;
  const img = el('img', { alt: 'Фото анкеты' });
  const counter = el('div', { class: 'viewer-counter' });
  const show = () => {
    img.src = urls[index];
    counter.textContent = urls.length > 1 ? `${index + 1} / ${urls.length}` : '';
  };
  const step = (d) => { index = (index + d + urls.length) % urls.length; show(); };
  const nav = urls.length > 1;
  const dialog = el('dialog', { class: 'viewer', testid: 'photo-viewer' },
    img,
    nav ? el('button', { type: 'button', class: 'viewer-prev', 'aria-label': 'Предыдущее фото', onclick: () => step(-1) }, icon('chevronLeft', { size: 28 })) : null,
    nav ? el('button', { type: 'button', class: 'viewer-next', 'aria-label': 'Следующее фото', onclick: () => step(1) }, icon('chevronRight', { size: 28 })) : null,
    el('button', { type: 'button', class: 'viewer-close', 'aria-label': 'Закрыть', onclick: () => dialog.close() }, icon('x', { size: 22 })),
    counter);
  dialog.addEventListener('click', (e) => { if (e.target === dialog || e.target === img) dialog.close(); });
  dialog.addEventListener('keydown', (e) => {
    if (nav && e.key === 'ArrowLeft') step(-1);
    if (nav && e.key === 'ArrowRight') step(1);
  });
  dialog.addEventListener('close', () => dialog.remove());
  show();
  document.body.append(dialog);
  dialog.showModal();
}

// --- Заглушки состояний ---

export function emptyState({ iconName = 'info', title, text, action }) {
  return el('div', { class: 'empty-state', testid: 'empty-state' },
    el('div', { class: 'empty-icon' }, icon(iconName, { size: 30 })),
    el('h3', {}, title),
    text ? el('p', { class: 'muted' }, text) : null,
    action || null);
}

export function loader(text = 'Загрузка…') {
  return el('div', { class: 'loader', role: 'status' }, el('span', { class: 'spinner', 'aria-hidden': 'true' }), text);
}

// Кнопка на время запроса блокируется — защита от двойного нажатия
export async function busy(button, fn) {
  if (button.disabled) return undefined;
  button.disabled = true;
  button.classList.add('busy');
  try {
    return await fn();
  } finally {
    button.disabled = false;
    button.classList.remove('busy');
  }
}
