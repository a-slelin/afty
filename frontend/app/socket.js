// WebSocket чата: одно соединение на вкладку, автопереподключение, подписка на события.
import { refreshAccess, session } from './api.js';

const listeners = new Set();
function emit(event) {
  for (const listener of listeners) {
    try { listener(event); } catch (error) { console.error('Ошибка обработки события', error); }
  }
}
let ws = null;
let stopped = true;
let retryDelay = 1000;
let retryTimer = null;
let heartbeat = null;
let socketUser = null;

export function onChatEvent(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function connectSocket() {
  const owner = session.user?.id;
  if (ws && socketUser !== owner) disconnectSocket();
  stopped = false;
  if (ws && ws.readyState <= WebSocket.OPEN) return;
  if (!session.access) return;
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const socket = new WebSocket(`${proto}://${location.host}/api/chat/ws?token=${encodeURIComponent(session.access)}`);
  ws = socket;
  socketUser = owner;
  socket.onopen = () => {
    if (ws !== socket) return;
    retryDelay = 1000;
    clearInterval(heartbeat);
    socket.send(JSON.stringify({ type: "ping" }));
    heartbeat = setInterval(() => { if (ws === socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "ping" })); }, 15000);
    emit({ type: 'connected' });
  };
  socket.onmessage = (e) => {
    if (ws !== socket || session.user?.id !== owner) return;
    let event;
    try { event = JSON.parse(e.data); } catch { return; }
    emit(event);
  };
  socket.onclose = async (e) => {
    if (ws !== socket) return;
    ws = null;
    clearInterval(heartbeat);
    if (stopped) return;
    // токен мог истечь — обновляем и переподключаемся
    if (e.code === 4401 || e.code === 1006) await refreshAccess();
    if (stopped || !session.access) return;
    clearTimeout(retryTimer);
    retryTimer = setTimeout(connectSocket, retryDelay);
    retryDelay = Math.min(retryDelay * 2, 15000);
  };
}

export function disconnectSocket() {
  stopped = true;
  clearTimeout(retryTimer);
  clearInterval(heartbeat);
  socketUser = null;
  if (ws) ws.close();
  ws = null;
}

export function sendChatEvent(event) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(event));
    return true;
  }
  return false;
}
