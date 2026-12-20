import { ApiError, get, post } from '../api.js';
import { daysText, el, icon } from '../dom.js';
import { emptyState, loader, toast, toastError } from '../ui.js';
import { blockDialog, limitReachedDialog, reportDialog, superLikeDialog } from './actions.js';
import { profileCard } from './cards.js';
import { openFiltersDialog } from './filters.js';

export async function renderFeed(app) {
  let queue = [];
  let limits = null;
  let acting = false;
  let alive = true;

  const likePill = el('span', { class: 'pill like', title: 'Лайков осталось сегодня', testid: 'likes-left' });
  const superPill = el('span', { class: 'pill super', title: 'Супер-лайков осталось сегодня', testid: 'super-left' });
  const slot = el('div', { class: 'deck', testid: 'deck' }, loader());
  const missedNotice = el('div', { class: 'missed-match', role: 'status', hidden: true, testid: 'missed-match' });
  let missedTimer;
  function showMissedMatch() {
    clearTimeout(missedTimer);
    missedNotice.replaceChildren(icon('heart', { size: 18 }), el('div', {}, el('b', {}, 'Вы пропустили мэтч'), el('p', {}, 'Этот человек уже поставил вам лайк.')));
    missedNotice.hidden = false;
    missedTimer = setTimeout(() => { missedNotice.hidden = true; }, 5500);
  }
  const hint = el('p', { class: 'feed-hint muted' });

  function paintLimits() {
    if (!limits) return;
    likePill.replaceChildren(icon('heart', { size: 14 }), `${limits.likes_left} из ${limits.likes_limit}`);
    superPill.replaceChildren(icon('star', { size: 14 }), `${limits.super_likes_left} из ${limits.super_likes_limit}`);
    likePill.classList.toggle('empty', limits.likes_left === 0);
    superPill.classList.toggle('empty', limits.super_likes_left === 0);
    hint.textContent = `Пропущенные анкеты вернутся в ленту через ${daysText(limits.skip_hide_days ?? 7)}.`;
  }

  async function loadLimits() {
    try {
      limits = await get('/matching/limits');
      paintLimits();
    } catch { /* лимиты — справочная информация, лента работает и без них */ }
  }

  async function loadMore() {
    slot.replaceChildren(loader('Подбираем анкеты…'));
    try {
      queue = await get('/matching/feed?limit=10');
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        filtersBtn.hidden = true;
        hint.hidden = true;
        slot.replaceChildren(emptyState({
          iconName: 'user', title: 'Сначала заполните анкету',
          text: 'Расскажите о себе, добавьте фото и пройдите короткий тест — после этого здесь появятся анкеты.',
          action: el('a', { class: 'btn', href: '#/profile' }, 'Заполнить анкету'),
        }));
        return;
      }
      slot.replaceChildren(emptyState({
        iconName: 'alert', title: 'Не удалось загрузить ленту', text: err.message,
        action: el('button', { class: 'btn', onclick: loadMore }, icon('refresh', { size: 18 }), 'Повторить'),
      }));
      return;
    }
    show();
  }

  function next() {
    queue.shift();
    if (queue.length) show(); else loadMore();
  }

  function cardMenu(card) {
    const menu = el('div', { class: 'popover', hidden: true },
      el('button', { type: 'button', testid: 'card-report', onclick: () => { menu.hidden = true; reportDialog(card.user_id, card.display_name); } },
        icon('flag', { size: 16 }), 'Пожаловаться'),
      el('button', {
        type: 'button', class: 'danger-text', testid: 'card-block',
        onclick: async () => { menu.hidden = true; if (await blockDialog(card.user_id, card.display_name)) next(); },
      }, icon('ban', { size: 16 }), 'Заблокировать'));
    const toggle = el('button', {
      type: 'button', class: 'icon-btn on-photo', 'aria-label': 'Ещё действия', testid: 'card-menu',
      onclick: (e) => { e.stopPropagation(); menu.hidden = !menu.hidden; },
    }, icon('more', { size: 20 }));
    return [toggle, menu];
  }

  function show() {
    const card = queue[0];
    if (!card) {
      slot.replaceChildren(emptyState({
        iconName: 'layers', title: 'Анкеты закончились',
        text: 'Вы посмотрели всех, кто подходит под фильтры. Загляните позже или расширьте условия поиска.',
        action: el('div', { class: 'actions center' },
          el('button', { class: 'btn ghost', onclick: () => filtersBtn.click() }, icon('sliders', { size: 18 }), 'Изменить фильтры'),
          el('button', { class: 'btn', testid: 'feed-refresh', onclick: loadMore }, icon('refresh', { size: 18 }), 'Обновить')),
      }));
      return;
    }
    const superNote = card.super_like_message
      ? el('div', { class: 'super-note', testid: 'super-note' },
        el('div', { class: 'super-note-title' }, icon('star', { size: 16 }), 'Вам отправили супер-лайк'),
        el('p', {}, card.super_like_message))
      : null;
    const actionBtn = (kind, name, label, testid) => el('button', {
      type: 'button', class: `round ${kind}`, title: label, 'aria-label': label, testid, onclick: () => act(kind),
    }, icon(name, { size: kind === 'like' ? 30 : 24 }));
    const node = profileCard(card, { extra: [superNote], menu: cardMenu(card), testid: 'feed-card' });
    slot.replaceChildren(node,
      el('div', { class: 'deck-actions' },
        actionBtn('skip', 'x', 'Пропустить', 'act-skip'),
        actionBtn('super', 'star', 'Супер-лайк', 'act-super'),
        actionBtn('like', 'heart', 'Нравится', 'act-like')));
  }

  async function act(kind) {
    const card = queue[0];
    if (!card || acting) return;
    // Лимит проверяем заранее — без лишнего запроса и до ввода сообщения
    if (kind === 'like' && limits && limits.likes_left <= 0) { limitReachedDialog('like', limits); return; }
    if (kind === 'super' && limits && limits.super_likes_left <= 0) { limitReachedDialog('super', limits); return; }

    let body = null;
    if (kind === 'super') {
      const answer = await superLikeDialog(card, limits);
      if (!answer || !alive) return;
      body = { to_user: card.user_id, is_super: true };
      if (answer.message) body.message = answer.message;
    } else if (kind === 'like') {
      body = { to_user: card.user_id, is_super: false };
    }

    acting = true;
    slot.classList.add('busy');
    try {
      if (kind === 'skip') {
        const result = await post('/matching/skips', { to_user: card.user_id });
        if (result?.missed_match && alive) showMissedMatch();
      } else {
        const result = await post('/matching/likes', body);
        if (kind === 'super') toast(`Супер-лайк отправлен — ${card.display_name} увидит ваше сообщение`, 'super');
        if (result.matched) toast(`У вас новый мэтч: ${card.display_name}!`, 'match', { href: '#/matches', timeout: 6500 });
        else if (kind === 'like') toast('Лайк отправлен');
        loadLimits();
      }
      slot.firstElementChild?.classList.add(kind === 'skip' ? 'leave-left' : 'leave-right');
      await new Promise((resolve) => { setTimeout(resolve, 180); });
      if (alive) next();
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) {
        await loadLimits();
        limitReachedDialog(kind === 'super' ? 'super' : 'like', limits);
      } else if (err instanceof ApiError && [403, 404, 409].includes(err.status)) {
        // анкета стала недоступна или уже отмечена — показываем следующую
        toast(err.message, 'info');
        next();
      } else {
        toastError(err);
      }
    } finally {
      acting = false;
      slot.classList.remove('busy');
    }
  }

  const filtersBtn = el('button', {
    type: 'button', class: 'btn ghost', testid: 'filters-btn',
    onclick: async () => {
      try { await openFiltersDialog(loadMore); } catch (err) { toastError(err); }
    },
  }, icon('sliders', { size: 18 }), 'Фильтры');

  const onKey = (e) => {
    if (document.querySelector('dialog[open]') || e.target.closest('input, textarea, [contenteditable]')) return;
    if (e.key === 'ArrowLeft') act('skip');
    else if (e.key === 'ArrowRight') act('like');
    else if (e.key === 'ArrowUp') { e.preventDefault(); act('super'); }
  };
  // клик мимо меню карточки закрывает его
  const onDocClick = (e) => {
    if (!e.target.closest('.card-menu')) slot.querySelectorAll('.popover').forEach((p) => { p.hidden = true; });
  };
  document.addEventListener('keydown', onKey);
  document.addEventListener('click', onDocClick);

  app.replaceChildren(el('div', { class: 'page feed' },
    el('div', { class: 'page-head' },
      el('h1', {}, 'Лента'),
      el('div', { class: 'limits' }, likePill, superPill),
      filtersBtn),
    el('div', { class: 'feed-deck-wrap' }, missedNotice, slot), hint));
  await Promise.all([loadLimits(), loadMore()]);

  return () => {
    alive = false;
    clearTimeout(missedTimer);
    document.removeEventListener('keydown', onKey);
    document.removeEventListener('click', onDocClick);
  };
}
