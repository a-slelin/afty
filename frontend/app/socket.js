// WebSocket чата: одно соединение на вкладку, автопереподключение, подписка на события.
import { refreshAccess, session } from './api.js';

const listeners = new Set();
let ws = null;
let stopped = true;
let retryDelay = 1000;
let retryTimer = null;

export function onChatEvent(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function connectSocket() {
  stopped = false;
  if (ws && ws.readyState <= WebSocket.OPEN) return;
  if (!session.access) return;
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const socket = new WebSocket(`${proto}://${location.host}/api/chat/ws?token=${encodeURIComponent(session.access)}`);
  ws = socket;
  socket.onopen = () => {
    if (ws !== socket) return;
    retryDelay = 1000;
    listeners.forEach((fn) => fn({ type: 'connected' }));
  };
  socket.onmessage = (e) => {
    if (ws !== socket) return;
    let event;
    try { event = JSON.parse(e.data); } catch { return; }
    listeners.forEach((fn) => fn(event));
  };
  socket.onclose = async (e) => {
    if (ws !== socket) return;
    ws = null;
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
