import { del, get, post, session } from '../api.js';
import { el, formatClock, formatDay, formatTime, icon, PRESENCE } from '../dom.js';
import { busy, confirmDialog, emptyState, errorBox, toastError } from '../ui.js';
import { onChatEvent, sendChatEvent } from '../socket.js';
import { blockDialog, reportDialog } from './actions.js';
import { avatar, profileName } from './cards.js';

const PAGE = 50;
const MESSAGE_MAX = 2000;

export async function renderChats(app) {
  let alive = true;
  async function draw() {
    const chats = await get('/chat/chats');
    if (!alive) return;
    const me = session.user?.id;
    const list = chats.length
      ? el('div', { class: 'list' }, chats.map((c) => {
        const last = c.last_message;
        const preview = last ? `${last.sender_id === me ? 'Вы: ' : ''}${last.text}` : 'Нет сообщений — напишите первым!';
        return el('a', { class: `list-item ${c.status === 'archived' ? 'archived' : ''}`, href: `#/chats/${c.id}`, testid: 'chat-item' },
          el('div', { class: 'avatar-wrap' }, avatar(c.partner), c.partner_status === 'today' ? el('span', { class: 'online-dot', title: 'Был(а) в сети сегодня' }) : null),
          el('div', { class: 'grow' },
            el('div', { class: 'row-line' },
              el('b', { class: 'ellipsis' }, c.partner ? c.partner.display_name : 'Анкета удалена'),
              c.status === 'archived' ? el('span', { class: 'badge muted-badge' }, icon('archive', { size: 12 }), 'архив') : null),
            el('div', { class: `muted ellipsis ${last ? '' : 'accent'}` }, preview)),
          c.last_message_at ? el('span', { class: 'muted time' }, formatTime(c.last_message_at)) : null);
      }))
      : emptyState({
        iconName: 'message', title: 'Чатов пока нет',
        text: 'Чат открывается после мэтча — когда симпатия взаимна.',
        action: el('a', { class: 'btn', href: '#/matches' }, 'К мэтчам'),
      });
    app.replaceChildren(el('div', { class: 'page' }, el('div', { class: 'page-head' }, el('h1', {}, 'Чаты')),
      chats.length ? el('div', { class: 'card flush' }, list) : list));
  }
  await draw();
  // Обновляем список при новых сообщениях
  const off = onChatEvent((event) => { if (event.type === 'message') draw().catch(() => {}); });
  return () => { alive = false; off(); };
}

export async function renderChat(app, chatId) {
  const me = session.user.id;
  const [chat, history] = await Promise.all([get(`/chat/chats/${chatId}`), get(`/chat/chats/${chatId}/messages?limit=${PAGE}`)]);
  const partnerName = chat.partner ? chat.partner.display_name : 'Собеседник';
  const error = errorBox();
  const seen = new Set();
  let oldest = history.length ? history[0].sent_at : null;
  let hasMore = history.length === PAGE;
  let lastDay = '';

  const messages = el('div', { class: 'messages', testid: 'messages' });
  const typing = el('div', { class: 'typing', testid: 'typing', 'aria-live': 'polite' });
  const statusLine = el('div', { class: 'muted', testid: 'presence' }, PRESENCE[chat.partner_status]);
  const input = el('textarea', { placeholder: 'Сообщение…', maxlength: MESSAGE_MAX, rows: 1, 'aria-label': 'Сообщение', testid: 'chat-input' });
  const sendBtn = el('button', { type: 'submit', class: 'round send', 'aria-label': 'Отправить', title: 'Отправить', testid: 'chat-send' }, icon('send', { size: 20 }));
  const composer = el('form', { class: 'composer', novalidate: true }, input, sendBtn);
  const archived = chat.status === 'archived';

  const bubble = (m) => el('div', { class: `msg ${m.sender_id === me ? 'mine' : ''}`, testid: 'msg' }, m.text, el('time', {}, formatClock(m.sent_at)));
  const dayMark = (iso) => el('div', { class: 'day-mark' }, formatDay(iso));
  const dayKey = (iso) => new Date(iso).toDateString();

  function addMessage(m) {
    if (seen.has(m.id)) return;
    seen.add(m.id);
    messages.querySelector('.empty-state')?.remove();
    if (dayKey(m.sent_at) !== lastDay) {
      lastDay = dayKey(m.sent_at);
      messages.append(dayMark(m.sent_at));
    }
    messages.append(bubble(m));
    messages.scrollTop = messages.scrollHeight;
  }

  // Старые сообщения вставляются сверху, позиция прокрутки сохраняется
  function prependMessages(batch) {
    const nodes = [];
    let day = '';
    for (const m of batch) {
      if (seen.has(m.id)) continue;
      seen.add(m.id);
      if (dayKey(m.sent_at) !== day) { day = dayKey(m.sent_at); nodes.push(dayMark(m.sent_at)); }
      nodes.push(bubble(m));
    }
    // первая отметка дня уже показанных сообщений дублирует последнюю отметку пачки
    const firstMark = messages.querySelector('.day-mark');
    if (firstMark && nodes.length && firstMark.textContent === formatDay(batch[batch.length - 1].sent_at)) firstMark.remove();
    const before = messages.scrollHeight;
    moreBtn.after(...nodes);
    messages.scrollTop += messages.scrollHeight - before;
  }

  const moreBtn = el('button', { type: 'button', class: 'btn ghost small load-more', hidden: !hasMore, testid: 'load-more' }, 'Показать более ранние');
  moreBtn.addEventListener('click', () => busy(moreBtn, async () => {
    try {
      const batch = await get(`/chat/chats/${chatId}/messages?limit=${PAGE}&before=${encodeURIComponent(oldest)}`);
      if (batch.length) {
        oldest = batch[0].sent_at;
        prependMessages(batch);
      }
      hasMore = batch.length === PAGE;
      moreBtn.hidden = !hasMore;
    } catch (err) { toastError(err); }
  }));
  messages.append(moreBtn);

  history.forEach(addMessage);
  if (!history.length) {
    messages.append(emptyState({
      iconName: 'message', title: 'Начните разговор',
      text: archived ? 'В этом чате не было сообщений.' : `Напишите ${partnerName} первым — например, про общий интерес из анкеты.`,
    }));
  }

  if (archived) {
    input.disabled = true;
    sendBtn.disabled = true;
    input.placeholder = 'Чат в архиве';
  }

  const grow = () => {
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight + 2, 140)}px`;
  };

  async function sendMessage() {
    const text = input.value.trim();
    if (!text || archived) return;
    error.show();
    input.value = '';
    grow();
    // Через WebSocket; если соединения нет — через REST
    if (!sendChatEvent({ type: 'message', chat_id: chatId, text })) {
      try {
        addMessage(await post(`/chat/chats/${chatId}/messages`, { text }));
      } catch (err) {
        error.show(err);
        if (!input.value) { input.value = text; grow(); } // не теряем набранный текст
      }
    }
  }
  composer.addEventListener('submit', (e) => { e.preventDefault(); sendMessage(); });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); sendMessage(); }
  });

  let lastTyping = 0;
  input.addEventListener('input', () => {
    grow();
    const now = Date.now();
    if (input.value && now - lastTyping > 2000) {
      lastTyping = now;
      sendChatEvent({ type: 'typing', chat_id: chatId });
    }
  });

  let typingTimer;
  const unsubscribe = onChatEvent((event) => {
    if (event.type === 'error' && !event.chat_id) { error.show(event.detail); return; }
    if (event.chat_id !== chatId) return;
    if (event.type === 'message') {
      addMessage(event.message);
      if (event.message.sender_id !== me) typing.textContent = '';
    } else if (event.type === 'typing' && event.user_id !== me) {
      typing.replaceChildren(el('span', { class: 'typing-dots' }, el('i'), el('i'), el('i')), `${partnerName} печатает…`);
      clearTimeout(typingTimer);
      typingTimer = setTimeout(() => { typing.textContent = ''; }, (event.ttl || 5) * 1000);
    }
  });

  const presenceTimer = setInterval(async () => {
    try {
      const p = await get(`/chat/presence/${chat.partner_id}`);
      statusLine.textContent = PRESENCE[p.status];
    } catch { /* не критично */ }
  }, 60000);

  app.replaceChildren(el('div', { class: 'page chat-page' }, el('div', { class: 'card chat' },
    el('div', { class: 'chat-header' },
      el('a', { class: 'icon-btn', href: '#/chats', 'aria-label': 'К списку чатов', title: 'К списку чатов', testid: 'chat-back' }, icon('arrowLeft', { size: 20 })),
      avatar(chat.partner),
      el('div', { class: 'grow' },
        profileName(chat.partner, chat.partner ? `${chat.partner.display_name}, ${chat.partner.age}` : 'Анкета удалена'), statusLine),
      el('button', {
        type: 'button', class: 'icon-btn', title: 'Пожаловаться', 'aria-label': 'Пожаловаться', testid: 'chat-report',
        onclick: () => reportDialog(chat.partner_id, partnerName),
      }, icon('flag', { size: 19 })),
      el('button', {
        type: 'button', class: 'icon-btn danger-text', title: 'Удалить у себя', 'aria-label': 'Удалить у себя', testid: 'chat-delete',
        onclick: (e) => busy(e.currentTarget, async () => {
          if (!await confirmDialog({
            title: 'Удалить переписку у себя?', danger: true, confirmText: 'Удалить у себя',
            text: 'У собеседника останется вся история. У вас чат появится снова с новым сообщением.',
          })) return;
          try { await del(`/chat/chats/${chatId}`); location.hash = '#/chats'; } catch (err) { toastError(err); }
        }),
      }, icon('trash', { size: 19 })),
      el('button', {
        type: 'button', class: 'icon-btn danger-text', title: 'Заблокировать', 'aria-label': 'Заблокировать', testid: 'chat-block',
        onclick: async () => { if (await blockDialog(chat.partner_id, partnerName)) location.hash = '#/chats'; },
      }, icon('ban', { size: 19 }))),
    archived
      ? el('div', { class: 'banner', testid: 'archived-banner' }, icon('archive', { size: 16 }),
        'Чат перенесён в архив из-за долгой неактивности. Историю можно читать, писать — нельзя.')
      : null,
    messages, typing, composer, error)));
  messages.scrollTop = messages.scrollHeight;
  if (!archived) input.focus();

  return () => {
    unsubscribe();
    clearInterval(presenceTimer);
    clearTimeout(typingTimer);
  };
}
