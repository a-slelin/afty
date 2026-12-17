import { ApiError, get, post, session } from '../api.js';
import { el, formatTime, icon } from '../dom.js';
import { busy, emptyState, toast, toastError } from '../ui.js';
import { limitReachedDialog } from './actions.js';
import { compatBadge, openProfileModal, profileName } from './cards.js';
import { onChatEvent } from '../socket.js';

export async function renderMatches(app) {
  let alive = true;
  let revision = 0;
  let currentLikes = [];
  const likesPage = location.hash === '#/likes';
  const owner = session.user?.id;
  const active = () => alive && app.isConnected && session.user?.id === owner && location.hash === (likesPage ? '#/likes' : '#/matches');
  async function markSeen() {
    if (!active() || !likesPage || document.hidden || !document.hasFocus()) return;
    const ids = currentLikes.filter((like) => !like.seen_at).map((like) => like.id);
    try {
      for (let i = 0; i < ids.length; i += 1000) await post('/matching/likes/seen', { ids: ids.slice(i, i + 1000) });
      if (ids.length) window.dispatchEvent(new Event('notifications:refresh'));
    } catch { /* повтор при следующей синхронизации */ }
  }
  async function draw() {
    const request = ++revision;
    const [matches, incomingLikes] = await Promise.all([get('/matching/matches'), get('/matching/likes/incoming')]);
    if (!active() || request !== revision) return;
    currentLikes = incomingLikes;

    async function openChat(matchId, button) {
      await busy(button, async () => {
        try {
          const chat = await post(`/chat/chats/by-match/${matchId}`);
          location.hash = `#/chats/${chat.id}`;
        } catch (err) { toastError(err); }
      });
    }

    async function respond(card, button) {
      await busy(button, async () => {
        try {
          const result = await post('/matching/super-likes/accept', { to_user: card.user_id });
          if (active()) await draw();
          if (result.matched) toast(`У вас новый мэтч: ${card.display_name}!`, 'match', { href: '#/matches', timeout: 6500 });
        } catch (err) {
          if (err instanceof ApiError && err.status === 429) limitReachedDialog('like');
          else toastError(err);
        }
      });
    }

    function incomingTile(s) {
      const card = s.from_user;
      const photo = card.photos?.length ? el('img', { src: card.photos[0], alt: '', loading: 'lazy' })
        : el('div', { class: 'match-photo-empty' }, icon('user', { size: 36 }));
      const open = () => openProfileModal(card);
      const likeBtn = s.is_super ? el('button', { type: 'button', class: 'btn super-accept-btn', testid: 'super-accept' }, icon('heart', { size: 18 }), 'Взаимно') : null;
      likeBtn?.addEventListener('click', () => respond(card, likeBtn));
      const photoNode = s.is_super
        ? el('button', { type: 'button', class: 'match-photo super-photo', 'aria-label': 'Открыть анкету', onclick: open },
          photo, el('span', { class: 'super-photo-label' }, icon('star', { size: 15 }), 'Суперлайк'))
        : el('div', { class: 'match-photo incoming-photo', 'aria-label': 'Фото размыто' }, photo);
      return el('div', { class: `match-tile incoming-tile${s.is_super ? ' incoming-super-tile' : ''}`, testid: 'super-item' },
        photoNode,
        el('div', { class: 'match-info' },
          el('div', { class: 'row-line' }, el('b', {}, `${card.display_name}, ${card.age}`)),
          s.is_super ? el('div', { class: 'quote super-quote' }, icon('star', { size: 16 }), s.message || 'Суперлайк')
            : el('div', { class: 'muted' }, 'Найдите анкету в ленте'),
          s.is_super ? el('button', { type: 'button', class: 'btn ghost', onclick: open }, 'Открыть анкету') : null,
          likeBtn));
    }
    const supers = incomingLikes.filter((s) => s.is_super);
    const ordinaryLikes = incomingLikes.filter((s) => !s.is_super);
    function incomingGroup(likes, isSuper) {
      if (!likes.length) return null;
      return el('section', { class: 'incoming-group' },
        el('div', { class: 'card-head' },
          el('h2', { class: isSuper ? 'super-heading' : '' }, icon(isSuper ? 'star' : 'heart', { size: 20 }), isSuper ? 'Суперлайки' : 'Обычные лайки'),
          el('span', { class: 'count-badge' }, likes.length)),
        el('p', { class: 'muted' }, isSuper ? 'Откройте анкету и ответьте взаимностью прямо здесь.' : 'Ответить на обычный лайк можно только при встрече анкеты в ленте.'),
        el('div', { class: 'match-grid incoming-grid' }, likes.map(incomingTile)));
    }
    const superSection = incomingLikes.length
      ? el('section', { class: 'card incoming-groups', testid: 'super-likes' }, incomingGroup(supers, true), incomingGroup(ordinaryLikes, false))
      : emptyState({ iconName: 'heart', title: 'Пока нет входящих лайков', text: 'Новые симпатии появятся здесь.' });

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
      el('div', { class: 'page-head' }, el('h1', {}, 'Лайки')),
      el('div', { class: 'likes-tabs' },
        el('a', { href: '#/likes', class: `btn ${likesPage ? '' : 'ghost'}`, 'aria-current': likesPage ? 'page' : null }, `Вас лайкнули (${incomingLikes.length})`),
        el('a', { href: '#/matches', class: `btn ${likesPage ? 'ghost' : ''}`, 'aria-current': likesPage ? null : 'page' }, `Мэтчи (${matches.length})`)),
      likesPage ? superSection : grid));
    if (likesPage) markSeen();
  }
  await draw();
  const refresh = () => { if (active()) draw().catch(() => {}); };
  const off = onChatEvent((event) => {
    if (['like', 'match', 'matching_changed', 'connected'].includes(event.type)) refresh();
  });
  const timer = setInterval(() => { if (!document.hidden) refresh(); }, 20000);
  window.addEventListener('focus', refresh);
  return () => { alive = false; off(); clearInterval(timer); window.removeEventListener('focus', refresh); };
}
