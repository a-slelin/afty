import { ApiError, get, post } from '../api.js';
import { el, formatTime, icon, plural } from '../dom.js';
import { busy, emptyState, toast, toastError } from '../ui.js';
import { limitReachedDialog, matchDialog } from './actions.js';
import { avatar, compatBadge, openProfileModal, profileName } from './cards.js';

export async function renderMatches(app) {
  const [matches, superLikes] = await Promise.all([get('/matching/matches'), get('/matching/super-likes/incoming')]);

  async function openChat(matchId, button) {
    await busy(button, async () => {
      try {
        const chat = await post(`/chat/chats/by-match/${matchId}`);
        location.hash = `#/chats/${chat.id}`;
      } catch (err) { toastError(err); }
    });
  }

  async function respond(card, like, button) {
    await busy(button, async () => {
      try {
        if (like) {
          const result = await post('/matching/likes', { to_user: card.user_id });
          if (location.hash === '#/matches') await renderMatches(app);
          if (result.matched) matchDialog(card, result.match);
        } else {
          await post('/matching/skips', { to_user: card.user_id });
          toast('Супер-лайк пропущен', 'info');
          if (location.hash === '#/matches') await renderMatches(app);
        }
      } catch (err) {
        if (err instanceof ApiError && err.status === 429) limitReachedDialog('like');
        else toastError(err);
      }
    });
  }

  const superSection = superLikes.length
    ? el('section', { class: 'card', testid: 'super-likes' },
      el('div', { class: 'card-head' },
        el('h2', {}, icon('star', { size: 20, cls: 'gold' }), 'Супер-лайки для вас'),
        el('span', { class: 'count-badge' }, superLikes.length)),
      el('p', { class: 'muted' }, 'Эти люди выделили вас и написали сообщение. Ответьте взаимностью — и получится мэтч.'),
      el('div', { class: 'super-list' }, superLikes.map((s) => {
        const card = s.from_user;
        const skipBtn = el('button', { type: 'button', class: 'btn ghost', testid: 'super-skip' }, 'Пропустить');
        const likeBtn = el('button', { type: 'button', class: 'btn', testid: 'super-accept' }, icon('heart', { size: 18 }), 'Взаимно');
        skipBtn.addEventListener('click', () => respond(card, false, skipBtn));
        likeBtn.addEventListener('click', () => respond(card, true, likeBtn));
        return el('div', { class: 'super-item', testid: 'super-item' },
          el('button', { type: 'button', class: 'avatar-btn', 'aria-label': `Открыть анкету: ${card.display_name}`, onclick: () => openProfileModal(card) }, avatar(card, 'lg')),
          el('div', { class: 'grow' },
            el('div', { class: 'row-line' }, profileName(card, `${card.display_name}, ${card.age}`), compatBadge(card.compatibility)),
            el('div', { class: 'muted' }, `${card.city} · ${formatTime(s.created_at)}`),
            el('div', { class: 'quote' }, s.message || '')),
          el('div', { class: 'item-actions' }, skipBtn, likeBtn));
      })))
    : null;

  const grid = matches.length
    ? el('div', { class: 'match-grid' }, matches.map((m) => {
      const user = m.user;
      const writeBtn = el('button', { type: 'button', class: 'btn block', testid: 'match-chat' }, icon('message', { size: 18 }), 'Написать');
      writeBtn.addEventListener('click', () => openChat(m.id, writeBtn));
      const photo = user && user.photos.length
        ? el('img', { src: user.photos[0], alt: '', loading: 'lazy' })
        : el('div', { class: 'match-photo-empty' }, icon('user', { size: 36 }));
      return el('div', { class: 'match-tile', testid: 'match-tile' },
        el('button', { type: 'button', class: 'match-photo', disabled: !user, 'aria-label': 'Открыть анкету', onclick: () => openProfileModal(user) },
          photo, compatBadge(m.compatibility, 'on-photo')),
        el('div', { class: 'match-info' },
          profileName(user, user ? `${user.display_name}, ${user.age}` : 'Анкета удалена'),
          el('div', { class: 'muted' }, `Мэтч: ${formatTime(m.created_at)}`),
          writeBtn));
    }))
    : emptyState({
      iconName: 'heart', title: 'Пока нет мэтчей',
      text: 'Мэтч появляется, когда симпатия взаимна. Лайкайте анкеты в ленте — и здесь появятся люди.',
      action: el('a', { class: 'btn', href: '#/feed' }, 'Перейти в ленту'),
    });

  app.replaceChildren(el('div', { class: 'page' },
    el('div', { class: 'page-head' }, el('h1', {}, 'Мэтчи'),
      matches.length ? el('span', { class: 'muted' }, `${matches.length} ${plural(matches.length, 'мэтч', 'мэтча', 'мэтчей')}`) : null),
    superSection, grid));
}
