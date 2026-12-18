// Общие действия с модальными окнами: супер-лайк, лимиты, мэтч, жалоба, блокировка, выход, удаление аккаунта.
import { ApiError, del, post, session } from '../api.js';
import { el, icon, textareaWithCounter } from '../dom.js';
import { alertDialog, busy, confirmDialog, errorBox, openModal, toast } from '../ui.js';
import { avatar } from './cards.js';

export const SUPER_MESSAGE_MAX = 500;
const FALLBACK_SUPER_MESSAGE = 'Привет! Мне очень понравилась твоя анкета ✨';

// --- Лимиты ---

export function limitReachedDialog(kind, limits) {
  const isSuper = kind === 'super';
  const total = limits ? (isSuper ? limits.super_likes_limit : limits.likes_limit) : null;
  return alertDialog({
    kind: 'warning',
    iconName: isSuper ? 'star' : 'heart',
    testid: isSuper ? 'super-limit-modal' : 'like-limit-modal',
    title: isSuper ? 'Лимит супер-лайков исчерпан' : 'Лимит лайков исчерпан',
    text: isSuper
      ? `Сегодня вы уже отправили все супер-лайки${total ? ` (${total} в день)` : ''}. Новые появятся после полуночи по московскому времени — а пока можно поставить обычный лайк.`
      : `Сегодня вы уже поставили все лайки${total ? ` (${total} в день)` : ''}. Лимит обновится после полуночи по московскому времени.`,
  });
}

// --- Супер-лайк ---

// Окно с сообщением к супер-лайку. Возвращает Promise<{ message } | null> (null — отмена).
export function superLikeDialog(card, limits) {
  const fallback = limits?.super_like_default_message || FALLBACK_SUPER_MESSAGE;
  return new Promise((resolve) => {
    let result = null;
    const text = textareaWithCounter('message', '', SUPER_MESSAGE_MAX, { rows: 3, placeholder: fallback });
    text.area.dataset.testid = 'super-message';
    text.area.setAttribute('aria-label', 'Сообщение к супер-лайку');
    const send = el('button', { type: 'submit', class: 'btn super', testid: 'super-send' }, icon('star', { size: 18 }), 'Отправить супер-лайк');
    const cancel = el('button', { type: 'button', class: 'btn ghost', testid: 'super-cancel', onclick: () => dialog.close() }, 'Отмена');
    const form = el('form', { class: 'super-form', novalidate: true },
      el('div', { class: 'super-target' }, avatar(card), el('div', {},
        el('b', {}, `${card.display_name}, ${card.age}`),
        el('div', { class: 'muted' }, 'увидит ваше сообщение сразу, ещё до мэтча'))),
      text,
      el('p', { class: 'stub-note' }, icon('info', { size: 15 }),
        el('span', {}, 'Не хочется писать? Оставьте поле пустым — отправим сообщение-заглушку: ', el('i', {}, `«${fallback}»`))),
      el('div', { class: 'modal-actions' }, cancel, send));
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      result = { message: text.area.value.trim() };
      dialog.close();
    });
    const dialog = openModal({
      kind: 'super', title: 'Супер-лайк', testid: 'super-modal',
      text: limits ? `Осталось сегодня: ${limits.super_likes_left} из ${limits.super_likes_limit}` : '',
      body: form, onClose: () => resolve(result),
    });
    text.area.focus();
  });
}

// --- Мэтч ---

export function matchDialog(card, match) {
  const write = el('button', { type: 'button', class: 'btn', testid: 'match-write' }, icon('message', { size: 18 }), 'Написать');
  const later = el('button', { type: 'button', class: 'btn ghost', testid: 'match-later', onclick: () => dialog.close() }, 'Продолжить смотреть');
  const compat = match && match.compatibility !== null && match.compatibility !== undefined
    ? `Ваша совместимость — ${match.compatibility}%. ` : '';
  const dialog = openModal({
    kind: 'match', title: 'Это мэтч!', testid: 'match-modal', cls: 'match-modal',
    text: `Вы и ${card.display_name} понравились друг другу. ${compat}Чат уже открыт. Начните разговор!`,
    body: el('div', { class: 'match-avatar' }, avatar(card, 'xl')),
    actions: [later, write],
  });
  write.addEventListener('click', () => busy(write, async () => {
    try {
      const chat = await post(`/chat/chats/by-match/${match.id}`);
      dialog.close();
      location.hash = `#/chats/${chat.id}`;
    } catch (err) {
      dialog.close();
      toast(err.message, 'error');
    }
  }));
  return dialog;
}

// --- Жалоба ---

const REPORT_OTHER = 'Другая причина';
const REPORT_OTHER_MAX = 500;
const REPORT_REASONS = [
  'Спам или реклама',
  'Мошенничество',
  'Выдаёт себя за другого человека',
  'Оскорбления или угрозы',
  'Непристойный контент',
  'Пользователю нет 18 лет',
  REPORT_OTHER,
];

export function reportDialog(userId, name = 'Пользователь') {
  const error = errorBox();
  const options = REPORT_REASONS.map((reason) => el('label', { class: 'radio' },
    el('input', { type: 'radio', name: 'reason', value: reason }), el('span', {}, reason)));
  const other = textareaWithCounter('other', '', REPORT_OTHER_MAX, { placeholder: 'Опишите, что произошло' });
  other.hidden = true;
  other.area.dataset.testid = 'report-other';
  const submit = el('button', { type: 'submit', class: 'btn', testid: 'report-send' }, 'Отправить жалобу');
  const form = el('form', { class: 'report-form', novalidate: true },
    el('div', { class: 'radios' }, options),
    other,
    error,
    el('div', { class: 'modal-actions' },
      el('button', { type: 'button', class: 'btn ghost', onclick: () => dialog.close() }, 'Отмена'),
      submit));
  const dialog = openModal({
    kind: 'warning', iconName: 'flag', title: 'Пожаловаться', testid: 'report-modal',
    text: `Анкета «${name}». Укажите причину жалобы. Её рассмотрит администратор.`, body: form,
  });

  form.addEventListener('change', (e) => {
    if (e.target.name !== 'reason') return;
    error.show();
    other.hidden = e.target.value !== REPORT_OTHER;
    if (!other.hidden) {
      other.area.dispatchEvent(new Event('input')); // пересчёт высоты: пока поле было скрыто, она была 0
      other.area.focus();
    }
  });
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const choice = form.elements.reason.value;
    const text = other.area.value.trim();
    if (!choice) { error.show('Выберите причину жалобы'); return; }
    if (choice === REPORT_OTHER && text.length < 3) { error.show('Опишите причину жалобы (минимум 3 символа)'); return; }
    busy(submit, async () => {
      try {
        await post('/chat/reports', { target_id: userId, reason: choice === REPORT_OTHER ? `Другое: ${text}` : choice });
        dialog.close();
        toast('Жалоба отправлена. Спасибо, что помогаете делать сервис безопаснее');
      } catch (err) { error.show(err); }
    });
  });
  return dialog;
}

// --- Блокировка ---

// Promise<boolean> — заблокирован ли пользователь
export async function blockDialog(userId, name = 'Пользователь') {
  const ok = await confirmDialog({
    danger: true, iconName: 'ban', testid: 'block-modal',
    title: `Заблокировать аккаунт «${name}»?`,
    text: 'Вы перестанете видеть друг друга в ленте и не сможете переписываться. Мэтч и история сохранятся. Разблокировать можно в разделе «Анкета».',
    confirmText: 'Заблокировать',
  });
  if (!ok) return false;
  try {
    await post('/matching/blocks', { user_id: userId });
    toast('Пользователь заблокирован');
    return true;
  } catch (err) {
    toast(err.message, 'error');
    return false;
  }
}

// --- Выход ---

export async function logoutDialog() {
  const ok = await confirmDialog({
    kind: 'brand', iconName: 'logout', testid: 'logout-modal',
    title: 'Выйти из аккаунта?',
    text: 'Чтобы вернуться к анкете, мэтчам и переписке, нужно будет снова ввести email и пароль.',
    confirmText: 'Выйти', cancelText: 'Остаться',
  });
  if (!ok) return;
  try { await post('/auth/logout', { refresh_token: session.refresh }); } catch { /* токен уже недействителен */ }
  window.dispatchEvent(new CustomEvent('auth:logout'));
  toast('Вы вышли из аккаунта', 'info');
}

// --- Удаление аккаунта: два подтверждения ---

export async function deleteAccountDialog() {
  const first = await confirmDialog({
    danger: true, iconName: 'trash', testid: 'delete-modal',
    title: 'Удалить аккаунт?',
    body: el('div', { class: 'modal-body-text' },
      el('p', {}, 'Вместе с аккаунтом будут удалены:'),
      el('ul', { class: 'bullet-list' },
        el('li', {}, 'анкета, фото и ответы теста;'),
        el('li', {}, 'лайки, супер-лайки и мэтчи;'),
        el('li', {}, 'все чаты и сообщения.'))),
    confirmText: 'Продолжить',
  });
  if (!first) return;

  const deleted = await new Promise((resolve) => {
    let done = false;
    const error = errorBox();
    const agree = el('input', { type: 'checkbox', testid: 'delete-agree' });
    const confirm = el('button', { type: 'button', class: 'btn danger', disabled: true, testid: 'delete-final' }, 'Удалить навсегда');
    const cancel = el('button', { type: 'button', class: 'btn ghost', testid: 'delete-cancel', onclick: () => dialog.close() }, 'Не удалять');
    agree.addEventListener('change', () => { confirm.disabled = !agree.checked; });
    confirm.addEventListener('click', () => busy(confirm, async () => {
      error.show();
      try {
        await del('/auth/me');
        done = true;
        dialog.close();
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) { done = true; dialog.close(); return; }
        error.show(err);
      }
    }));
    const dialog = openModal({
      kind: 'danger', iconName: 'alert', testid: 'delete-modal-final',
      title: 'Восстановить ничего не получится',
      text: 'Удаление необратимо: данные стираются во всех сервисах сразу и навсегда. Вернуть анкету, мэтчи или переписку не сможет даже поддержка.',
      body: el('div', {},
        el('label', { class: 'check danger-check' }, agree, el('span', {}, 'Я понимаю, что данные будет невозможно восстановить')),
        error),
      actions: [cancel, confirm],
      onClose: () => resolve(done),
    });
    cancel.focus();
  });
  if (!deleted) return;
  session.clear();
  window.dispatchEvent(new CustomEvent('auth:logout'));
  toast('Аккаунт и все данные удалены', 'info');
}
