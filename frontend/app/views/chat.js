import { del, get, post, session } from '../api.js';
import { el, formatClock, formatDay, formatTime, icon, presenceText } from '../dom.js';
import { busy, confirmDialog, emptyState, errorBox, toastError } from '../ui.js';
import { onChatEvent, sendChatEvent } from '../socket.js';
import { blockDialog, reportDialog } from './actions.js';
import { avatar, profileName } from './cards.js';

const PAGE = 50;

// ISO-время сервера содержит микросекунды; Date.parse округляет их до миллисекунд.
function compareMessages(a, b) {
  const millis = Date.parse(a.sent_at) - Date.parse(b.sent_at);
  if (millis) return millis;
  const fraction = (value) => (value.match(/\.(\d+)/)?.[1] || '').padEnd(6, '0');
  const sub = fraction(a.sent_at).localeCompare(fraction(b.sent_at));
  return sub || a.id.localeCompare(b.id);
}
const MESSAGE_MAX = 2000;

export async function renderChats(app) {
  let alive = true;
  let revision = 0;
  async function draw() {
    const request = ++revision;
    const chats = await get('/chat/chats');
    if (!alive || request !== revision) return;
    const me = session.user?.id;
    const list = chats.length
      ? el('div', { class: 'list' }, chats.map((c) => {
        const last = c.last_message;
        const preview = last ? `${last.sender_id === me ? 'Вы: ' : ''}${last.text}` : 'Начните разговор';
        return el('a', { class: `list-item ${c.status === 'archived' ? 'archived' : ''}`, href: `#/chats/${c.id}`, testid: 'chat-item' },
          el('div', { class: 'avatar-wrap', title: presenceText(c.partner_status, c.partner?.gender, c.partner_last_seen_at) }, avatar(c.partner), c.partner_status === 'online'
            ? el('span', { class: 'online-dot', title: 'В сети' }) : null),
          el('div', { class: 'grow' },
            el('div', { class: 'row-line' },
              el('b', { class: 'ellipsis' }, c.partner ? c.partner.display_name : 'Анкета удалена'),
              c.status === 'archived' ? el('span', { class: 'badge muted-badge' }, icon('archive', { size: 12 }), 'архив') : null),
            el('div', { class: `muted ellipsis ${last ? '' : 'accent'}` }, preview)),
          el('div', { class: 'chat-list-meta' },
            el('span', { class: 'muted time' }, formatTime(c.last_message_at || c.created_at)),
            c.unread_count ? el('span', { class: 'unread-badge', 'aria-label': `Непрочитанных: ${c.unread_count}` }, c.unread_count) : null));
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
  const off = onChatEvent((event) => {
    if (['message', 'connected', 'read', 'match', 'matching_changed'].includes(event.type)) draw().catch(() => {});
  });
  const refresh = () => { if (alive && !document.hidden) draw().catch(() => {}); };
  const timer = setInterval(refresh, 5000);
  window.addEventListener('focus', refresh);
  document.addEventListener('visibilitychange', refresh);
  return () => { alive = false; off(); clearInterval(timer); window.removeEventListener('focus', refresh); document.removeEventListener('visibilitychange', refresh); };
}

export async function renderChat(app, chatId) {
  const [chat, history] = await Promise.all([get(`/chat/chats/${chatId}`), get(`/chat/chats/${chatId}/messages?limit=${PAGE}`)]);
  const partnerName = chat.partner ? chat.partner.display_name : 'Собеседник';
  const actions = [
    el('button', {
      type: 'button', class: 'icon-btn', title: 'Пожаловаться', 'aria-label': 'Пожаловаться', testid: 'chat-report',
      onclick: () => reportDialog(chat.partner_id, partnerName),
    }, icon('flag', { size: 19 })),
    el('button', {
      type: 'button', class: 'icon-btn danger-text', title: 'Заблокировать', 'aria-label': 'Заблокировать', testid: 'chat-block',
      onclick: async () => { if (await blockDialog(chat.partner_id, partnerName)) location.hash = '#/chats'; },
    }, icon('ban', { size: 19 })),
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
  ];
  const status = el('div', { class: 'muted presence-status', testid: 'presence' });
  const dot = el('span', { class: 'online-dot', title: 'В сети', hidden: true });
  function updatePresence(value, lastSeen) {
    const online = value === 'online' && chat.status !== 'blocked';
    status.textContent = chat.status === 'blocked' ? 'Пользователь недоступен' : presenceText(value, chat.partner?.gender, lastSeen);
    status.classList.toggle('is-online', online);
    dot.hidden = !online;
  }
  updatePresence(chat.partner_status, chat.partner_last_seen_at);
  const header = [el('div', { class: 'avatar-wrap' }, avatar(chat.partner), dot), el('div', { class: 'grow' },
    profileName(chat.partner, chat.partner ? `${partnerName}, ${chat.partner.age}` : chat.status === 'blocked' ? 'Пользователь недоступен' : 'Анкета удалена'), status), ...actions];
  const cleanup = conversation(app, { chatId, history, base: `/chat/chats/${chatId}`, header,
    partnerName, partnerId: chat.partner_id, partnerRead: chat.partner_read, back: '#/chats',
    archived: chat.status === 'archived', blocked: chat.status === 'blocked' });
  let alive = true;
  let refreshing = false;
  async function refreshPresence() {
    if (!alive || refreshing || document.hidden || chat.status === 'blocked') return;
    refreshing = true;
    try {
      const current = await get(`/chat/presence/${chat.partner_id}`);
      if (alive) updatePresence(current.status, current.last_seen_at);
    } catch (err) {
      // При потере связи или доступа не оставляем устаревший зелёный статус.
      if (alive) { status.textContent = 'Статус недоступен'; status.classList.remove('is-online'); dot.hidden = true; }
    } finally { refreshing = false; }
  }
  const timer = setInterval(refreshPresence, 5000);
  window.addEventListener('focus', refreshPresence);
  document.addEventListener('visibilitychange', refreshPresence);
  const offPresence = onChatEvent((event) => {
    if (event.type === 'connected' || event.type === 'matching_changed' || (event.type === 'message' && event.chat_id === chatId)) refreshPresence();
  });
  return () => { alive = false; cleanup(); offPresence(); clearInterval(timer); window.removeEventListener('focus', refreshPresence); document.removeEventListener('visibilitychange', refreshPresence); };
}

export async function renderSupport(app, owner) {
  const admin = Boolean(owner);
  const base = admin ? `/chat/admin/support/${owner}` : '/chat/support';
  const [history, partnerRead] = await Promise.all([get(`${base}/messages?limit=${PAGE}`), get(`${base}/read`)]);
  const header = [icon('message'), el('div', { class: 'grow' }, el('b', {}, 'Чат поддержки'),
    admin ? el('div', {}, el('a', { class: 'user-id', href: `#/admin/users/${owner}` }, owner)) : null)];
  return conversation(app, { base, history, header, partnerRead, supportAdmin: admin, supportOwner: owner || session.user.id,
    back: admin ? '#/admin/support' : '#/feed', partnerName: admin ? 'Пользователь' : 'Поддержка' });
}

export async function renderReviewChat(app, owner, chatId) {
  const base = `/chat/admin/users/${owner}/chats/${chatId}`;
  const history = await get(`${base}/messages?limit=${PAGE}`);
  const header = [el('div', { class: 'grow' }, el('b', {}, 'История диалога'), el('div', { class: 'muted' }, 'Только просмотр'))];
  return conversation(app, { chatId, base, history, header, back: `#/admin/users/${owner}`, reviewOwner: owner });
}

function conversation(app, { chatId, base, history, header, back, partnerName, partnerId, partnerRead = null, supportOwner, supportAdmin = false, reviewOwner, archived = false, blocked = false }) {
  const me = reviewOwner || session.user.id;
  const ordinary = !supportOwner && !reviewOwner;
  const error = errorBox();
  const seen = new Set();
  const rendered = new Map();
  let oldest = history[0] || null;
  let hasMore = history.length === PAGE;
  let lastDay = '';

  const messages = el('div', { class: 'messages', testid: 'messages' });
  const typing = el('div', { class: 'typing', testid: 'typing', 'aria-live': 'polite' });
  const input = el('textarea', { placeholder: 'Сообщение…', maxlength: MESSAGE_MAX, rows: 1, 'aria-label': 'Сообщение', testid: 'chat-input' });
  const sendBtn = el('button', { type: 'submit', class: 'round send', 'aria-label': 'Отправить', title: 'Отправить', testid: 'chat-send' }, icon('send', { size: 20 }));
  const composer = el('form', { class: 'composer', novalidate: true }, input, sendBtn);
  const mine = (m) => supportAdmin ? m.sender_id !== supportOwner : m.sender_id === me;

  function paintReceipt(node, message) {
    const read = Boolean(partnerRead && compareMessages(message, partnerRead) <= 0);
    const label = read ? (supportOwner ? (supportAdmin ? 'Прочитано пользователем' : 'Прочитано поддержкой') : 'Прочитано собеседником') : 'Отправлено';
    node.classList.toggle('is-read', read);
    node.setAttribute('aria-label', label);
    node.title = label;
    node.replaceChildren(icon(read ? 'checkDouble' : 'check', { size: 15 }));
  }
  function receiptBadge(m) {
    if (reviewOwner || !mine(m)) return null;
    const node = el('span', { class: 'message-receipt', role: 'img', testid: 'message-receipt' });
    paintReceipt(node, m);
    return node;
  }
  function updatePartnerRead(receipt) {
    if (!receipt || (partnerRead && compareMessages(receipt, partnerRead) <= 0)) return;
    partnerRead = receipt;
    for (const { message, node } of rendered.values()) {
      const badge = node.querySelector('.message-receipt');
      if (badge) paintReceipt(badge, message);
    }
  }

  const bubble = (m) => el('div', { class: `msg ${mine(m) ? 'mine' : ''}`, testid: 'msg' },
    reviewOwner ? el('a', { class: 'msg-author', href: `#/admin/users/${m.sender_id}` },
      m.sender_id === reviewOwner ? 'Пользователь' : 'Собеседник', ' · ', m.sender_id) : null,
    m.text, el('div', { class: 'message-meta' }, el('time', {}, formatClock(m.sent_at)), receiptBadge(m)));
  const dayMark = (iso) => el('div', { class: 'day-mark' }, formatDay(iso));
  const dayKey = (iso) => new Date(iso).toDateString();

  function addMessage(m) {
    if (seen.has(m.id)) return;
    seen.add(m.id);
    const atBottom = messages.scrollHeight - messages.clientHeight - messages.scrollTop < 50;
    messages.querySelector('.empty-state')?.remove();
    if (dayKey(m.sent_at) !== lastDay) {
      lastDay = dayKey(m.sent_at);
      messages.append(dayMark(m.sent_at));
    }
    const node = bubble(m);
    rendered.set(m.id, { message: m, node });
    messages.append(node);
    if (atBottom || mine(m)) messages.scrollTop = messages.scrollHeight;
    if (mounted) scheduleRead();
  }

  // Старые сообщения вставляются сверху, позиция прокрутки сохраняется
  function prependMessages(batch) {
    const nodes = [];
    let day = '';
    for (const m of batch) {
      if (seen.has(m.id)) continue;
      seen.add(m.id);
      if (dayKey(m.sent_at) !== day) { day = dayKey(m.sent_at); nodes.push(dayMark(m.sent_at)); }
      const node = bubble(m);
      rendered.set(m.id, { message: m, node });
      nodes.push(node);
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
      const batch = await get(`${base}/messages?limit=${PAGE}&before=${encodeURIComponent(oldest.sent_at)}&before_id=${oldest.id}`);
      if (batch.length) {
        oldest = batch[0];
        prependMessages(batch);
      }
      hasMore = batch.length === PAGE;
      moreBtn.hidden = !hasMore;
    } catch (err) { toastError(err); }
  }));
  messages.append(moreBtn);

  let mounted = false;
  history.forEach(addMessage);
  if (!history.length) {
    messages.append(emptyState({
      iconName: 'message', title: reviewOwner || archived ? 'Сообщений пока нет' : 'Начните разговор',
      text: reviewOwner || archived ? 'В этом чате не было сообщений.'
        : supportOwner ? 'Здесь можно написать сообщение.' : 'Отправьте первое сообщение. Спросите об общем интересе из анкеты.',
    }));
  }

  const stateBanner = el('div', { class: 'banner', hidden: true });
  function updateComposer() {
    input.disabled = archived || blocked;
    sendBtn.disabled = archived || blocked;
    input.placeholder = blocked ? 'Общение заблокировано' : archived ? 'Чат в архиве' : 'Сообщение…';
    stateBanner.hidden = !archived && !blocked;
    stateBanner.textContent = blocked ? 'Общение недоступно, пока действует блокировка.' :
      'Чат перенесён в архив из-за долгой неактивности. Историю можно читать, писать — нельзя.';
  }
  updateComposer();

  const grow = () => {
    input.style.height = 'auto';
    input.style.height = `${Math.min(input.scrollHeight + 2, 140)}px`;
  };

  let sending = false;
  async function sendMessage() {
    const text = input.value.trim();
    if (!text || archived || blocked || reviewOwner || sending) return;
    error.show();
    input.value = '';
    grow();
    // REST подтверждает запись в БД; WebSocket доставляет событие получателю.
    sending = true;
    try {
      await post(`${base}/messages`, { text });
      if (!closed) await syncHistory();
    } catch (err) {
      error.show(err);
      if (!input.value) { input.value = text; grow(); }
    } finally { sending = false; }
  }
  composer.addEventListener('submit', (e) => { e.preventDefault(); sendMessage(); });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); sendMessage(); }
  });

  let lastTyping = 0;
  input.addEventListener('input', () => {
    grow();
    const now = Date.now();
    if (ordinary && !archived && !blocked && input.value && now - lastTyping > 2000) {
      lastTyping = now;
      sendChatEvent({ type: 'typing', chat_id: chatId });
    }
  });

  // После разрыва WebSocket подгружаем все пропущенные ответы по серверному времени.
  let cursor = history.at(-1) || null;
  let syncing = false;
  let requested = false;
  let closed = false;
  let readTimer;
  let readInFlight = false;
  let lastRead = null;
  const canRead = () => !closed && mounted && app.isConnected && !document.hidden && document.hasFocus() &&
    !document.querySelector('dialog[open]') && !reviewOwner &&
    location.hash === (ordinary ? `#/chats/${chatId}` : supportAdmin ? `#/admin/support/${supportOwner}` : '#/support');
  function scheduleRead() {
    clearTimeout(readTimer);
    if (canRead()) readTimer = setTimeout(markVisibleRead, 200);
  }
  async function markVisibleRead() {
    if (!canRead() || readInFlight) return;
    const area = messages.getBoundingClientRect();
    let latest = null;
    for (const { message, node } of rendered.values()) {
      if (supportOwner && mine(message)) continue;
      const rect = node.getBoundingClientRect();
      if (rect.top < Math.min(area.bottom, window.innerHeight) && rect.bottom > Math.max(area.top, 0)) {
        if (!latest || compareMessages(message, latest) > 0) latest = message;
      }
    }
    if (!latest || (lastRead && compareMessages(latest, lastRead) <= 0)) return;
    readInFlight = true;
    try {
      await post(`${base}/read`, { message_id: latest.id });
      lastRead = latest;
      window.dispatchEvent(new Event('notifications:refresh'));
    } catch { /* счётчик останется непрочитанным; повторим при следующей синхронизации */ }
    finally { readInFlight = false; }
  }
  async function syncState() {
    if (reviewOwner || closed) return;
    try {
      if (supportOwner) {
        const receipt = await get(`${base}/read`);
        if (!closed) updatePartnerRead(receipt);
        return;
      }
      const state = await get(base);
      if (closed) return;
      archived = state.status === 'archived';
      blocked = state.status === 'blocked';
      if (!blocked) updatePartnerRead(state.partner_read);
      updateComposer();
    } catch { /* при отправке сервер всё равно проверяет доступ */ }
  }
  async function syncHistory() {
    requested = true;
    if (syncing) return;
    syncing = true;
    try {
      while (requested && !closed) {
        requested = false;
        const after = cursor ? `&after=${encodeURIComponent(cursor.sent_at)}&after_id=${cursor.id}` : '&after=1970-01-01T00%3A00%3A00Z';
        const batch = await get(`${base}/messages?limit=${PAGE}${after}`);
        if (closed) return;
        batch.forEach(addMessage);
        if (batch.length) cursor = batch.at(-1);
        if (batch.length === PAGE) requested = true;
      }
    } catch (err) { if (!closed) error.show(err); }
    finally { syncing = false; scheduleRead(); }
  }

  let typingTimer;
  const unsubscribe = reviewOwner ? null : onChatEvent((event) => {
    if (event.type === 'connected') { syncHistory(); syncState(); return; }
    if (event.type === 'matching_changed' && ordinary) { syncState(); return; }
    if (supportOwner) {
      if (event.user_id !== supportOwner) return;
      if (event.type === 'support') syncHistory();
      if (event.type === 'support_read_receipt' && event.reader_role === (supportAdmin ? 'user' : 'admin')) {
        updatePartnerRead(event.receipt);
      }
      return;
    }
    if (event.type === 'error' && !event.chat_id) { error.show(event.detail); return; }
    if (event.chat_id !== chatId) return;
    if (event.type === 'message') {
      syncHistory();
      if (event.message.sender_id !== me) typing.textContent = '';
    } else if (event.type === 'read_receipt' && event.reader_id === partnerId && !blocked) {
      updatePartnerRead(event.receipt);
    } else if (event.type === 'typing' && event.user_id !== me) {
      typing.replaceChildren(el('span', { class: 'typing-dots' }, el('i'), el('i'), el('i')), `${partnerName} печатает…`);
      clearTimeout(typingTimer);
      typingTimer = setTimeout(() => { typing.textContent = ''; }, (event.ttl || 5) * 1000);
    }
  });

  app.replaceChildren(el('div', { class: 'page chat-page' }, el('div', { class: 'card chat' },
    el('div', { class: 'chat-header' },
      el('a', { class: 'icon-btn', href: back, 'aria-label': 'Назад', testid: 'chat-back' }, icon('arrowLeft', { size: 20 })),
      ...header),
    stateBanner,
    messages, reviewOwner ? null : [typing, composer], error)));
  messages.scrollTop = messages.scrollHeight;
  if (reviewOwner) return;
  mounted = true;
  if (!archived && !blocked && document.hasFocus()) input.focus();
  messages.addEventListener('scroll', scheduleRead, { passive: true });
  window.addEventListener('focus', scheduleRead);
  document.addEventListener('visibilitychange', scheduleRead);
  scheduleRead();
  syncHistory();
  syncState();
  const resumeState = () => { if (!document.hidden) syncState(); };
  window.addEventListener('focus', resumeState);
  document.addEventListener('visibilitychange', resumeState);
  const fallback = setInterval(() => { syncHistory(); syncState(); }, 15000);

  return () => {
    closed = true;
    clearInterval(fallback);
    clearTimeout(readTimer);
    messages.removeEventListener('scroll', scheduleRead);
    window.removeEventListener('focus', scheduleRead);
    document.removeEventListener('visibilitychange', scheduleRead);
    window.removeEventListener('focus', resumeState);
    document.removeEventListener('visibilitychange', resumeState);
    unsubscribe?.();
    clearTimeout(typingTimer);
  };
}
