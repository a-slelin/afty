// HTTP-клиент к API-шлюзу: хранение токенов, автоматическое обновление access-токена, ошибки на русском.
const BASE = '/api';

function read(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

export const session = {
  get access() { return read('access_token'); },
  get refresh() { return read('refresh_token'); },
  save(access, refresh) {
    try {
      localStorage.setItem('access_token', access);
      if (refresh) localStorage.setItem('refresh_token', refresh);
    } catch { /* хранилище недоступно — сессия проживёт до перезагрузки страницы */ }
  },
  clear() {
    try {
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
    } catch { /* нечего очищать */ }
  },
  get user() {
    const token = this.access;
    if (!token) return null;
    try {
      const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
      return { id: payload.sub, role: payload.role, scopes: payload.scopes || [] };
    } catch {
      return null;
    }
  },
};

export class ApiError extends Error {
  constructor(status, message, { code = '', fields = {} } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    // {поле: сообщение} — для ошибок валидации (422)
    this.fields = fields || {};
  }
}

const STATUS_MESSAGES = {
  400: 'Некорректный запрос',
  401: 'Требуется авторизация',
  403: 'Доступ запрещён',
  404: 'Не найдено',
  409: 'Действие сейчас невозможно',
  413: 'Файл слишком большой: максимум 5 МБ',
  422: 'Проверьте правильность введённых данных',
  429: 'Слишком много запросов, попробуйте позже',
  500: 'Внутренняя ошибка сервера. Попробуйте позже',
  502: 'Сервис временно недоступен, попробуйте позже',
  503: 'Сервис временно недоступен, попробуйте позже',
  504: 'Сервер не отвечает, попробуйте позже',
};

export const NETWORK_ERROR = 'Нет соединения с сервером. Проверьте подключение к интернету и попробуйте ещё раз';

function errorMessage(body, status) {
  const fallback = STATUS_MESSAGES[status] || `Ошибка ${status}`;
  if (!body || typeof body !== 'object') return fallback;
  if (Array.isArray(body.detail)) {
    // формат FastAPI по умолчанию (на случай старой версии сервиса)
    return body.detail.map((d) => String(d.msg || d).replace(/^Value error, /, '')).join('; ') || fallback;
  }
  return typeof body.detail === 'string' && body.detail ? body.detail : fallback;
}

// Любую ошибку — в понятный русский текст (в т. ч. сетевые и непредвиденные)
export function describeError(err) {
  if (!err) return '';
  if (typeof err === 'string') return err;
  if (err instanceof ApiError) return err.message;
  // свои ошибки интерфейса (например, «не удалось прочитать изображение») уже написаны по-русски
  if (err instanceof Error && !(err instanceof TypeError) && /[А-Яа-яЁё]/.test(err.message)) return err.message;
  if (err instanceof TypeError && /fetch|network|load/i.test(err.message)) return NETWORK_ERROR;
  return 'Что-то пошло не так. Попробуйте ещё раз';
}

async function request(url, options) {
  try {
    return await fetch(url, options);
  } catch {
    throw new ApiError(0, NETWORK_ERROR, { code: 'network' });
  }
}

async function parse(res) {
  if (res.status === 204) return null;
  const text = await res.text();
  if (!text) return null;
  try { return JSON.parse(text); } catch { return null; }
}

let refreshing = null;

export async function refreshAccess() {
  if (!session.refresh) return false;
  refreshing ??= (async () => {
    try {
      const res = await fetch(`${BASE}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: session.refresh }),
      });
      if (!res.ok) return res.status >= 500 ? null : false;
      session.save((await res.json()).access_token);
      return true;
    } catch {
      return null; // сеть недоступна — это не повод разлогинивать
    } finally {
      setTimeout(() => { refreshing = null; }, 0);
    }
  })();
  return refreshing;
}

const PUBLIC_PATHS = ['/auth/login', '/auth/register', '/auth/refresh', '/auth/logout'];

export async function api(method, path, body, { form = false, retry = true } = {}) {
  const headers = {};
  if (session.access) headers.Authorization = `Bearer ${session.access}`;
  let payload;
  if (form) payload = body;
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  const res = await request(BASE + path, { method, headers, body: payload });
  const isPublic = PUBLIC_PATHS.some((p) => path.startsWith(p));
  if (res.status === 401 && !isPublic) {
    if (retry && session.refresh) {
      const refreshed = await refreshAccess();
      if (refreshed) return api(method, path, body, { form, retry: false });
      if (refreshed === null) throw new ApiError(0, NETWORK_ERROR, { code: 'network' });
    }
    session.clear();
    window.dispatchEvent(new CustomEvent('auth:logout', { detail: { expired: true } }));
    throw new ApiError(401, 'Сессия истекла — войдите снова', { code: 'unauthorized' });
  }
  const data = await parse(res);
  if (!res.ok) {
    throw new ApiError(res.status, errorMessage(data, res.status), { code: data?.error, fields: data?.fields });
  }
  return data;
}

export const get = (path) => api('GET', path);
export const post = (path, body) => api('POST', path, body);
export const put = (path, body) => api('PUT', path, body);
export const del = (path) => api('DELETE', path);
