// Общая обвязка e2e-тестов: пользователи через API, вход, автоматические проверки каждой страницы.
const path = require('path');
const fs = require('fs');
const { test: base, expect, request } = require('@playwright/test');

const PASSWORD = 'Test-pass-123';
const PHOTO = path.join(__dirname, '..', 'postman', 'fixtures', 'photo.jpg');
const SMALL_PHOTO = path.join(__dirname, '..', 'postman', 'fixtures', 'too-small.png');
const NOT_IMAGE = path.join(__dirname, '..', 'postman', 'fixtures', 'not-an-image.jpg');
const GIF = path.join(__dirname, '..', 'postman', 'fixtures', 'unsupported.gif');
const ADMIN = { email: process.env.ADMIN_EMAIL || 'admin@affinity.local', password: process.env.ADMIN_PASSWORD || 'change-me-admin' };

class Stand {
  constructor(baseURL) {
    this.baseURL = baseURL;
    this.runId = Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
    this.city = `Тестоград-${this.runId}`;
    this.users = [];
  }

  async init() {
    this.http = await request.newContext({ baseURL: this.baseURL });
  }

  email(tag = '') {
    return `e2e-${this.runId}-${this.users.length}${tag}@example.com`;
  }

  async call(user, method, url, data, extra = {}) {
    const response = await this.http.fetch(`/api${url}`, {
      method, data, headers: user ? { Authorization: `Bearer ${user.access}` } : {}, ...extra,
    });
    return response;
  }

  async json(user, method, url, data) {
    const response = await this.call(user, method, url, data);
    expect(response.ok(), `${method} ${url} -> ${response.status()} ${await response.text()}`).toBeTruthy();
    return response.status() === 204 ? null : response.json();
  }

  // Пользователь; с name — анкета, с complete — ещё фото и тест (виден в ленте)
  async user({ name = '', gender = 'female', complete = true, answers = null, seeks = 'any', bio = 'Анкета для автотестов', interests = ['кино'] } = {}) {
    const email = this.email();
    const created = await this.json(null, 'POST', '/auth/register', { email, password: PASSWORD, birth_date: '1996-05-20', consent: true });
    const tokens = await this.json(null, 'POST', '/auth/login', { email, password: PASSWORD });
    const user = { id: created.user_id, email, password: PASSWORD, name, access: tokens.access_token, refresh: tokens.refresh_token };
    this.users.push(user);
    if (name) {
      await this.json(user, 'PUT', '/profiles/me', { display_name: name, birth_date: '1996-05-20', gender, city: this.city, bio, interests });
      await this.json(user, 'PUT', '/profiles/me/preferences', { min_age: 18, max_age: 100, gender: seeks, city: this.city });
      if (complete) {
        await this.photo(user);
        const values = answers || Array(10).fill(4);
        await this.json(user, 'PUT', '/profiles/me/test', { answers: values.map((answer, i) => ({ question_id: i + 1, answer })) });
      }
    }
    return user;
  }

  async photo(user) {
    const response = await this.call(user, 'POST', '/profiles/me/photos', undefined, {
      multipart: { file: { name: 'photo.jpg', mimeType: 'image/jpeg', buffer: fs.readFileSync(PHOTO) } },
    });
    expect(response.status()).toBe(201);
  }

  like(from, to, extra = {}) {
    return this.json(from, 'POST', '/matching/likes', { to_user: to.id, ...extra });
  }

  // Взаимные лайки; возвращает id чата
  async match(a, b) {
    await this.like(a, b);
    const feed = await this.json(b, 'GET', '/matching/feed?limit=50');
    expect(feed.map((c) => c.user_id)).toContain(a.id);
    const result = await this.like(b, a);
    expect(result.matched).toBe(true);
    const chat = await this.json(a, 'POST', `/chat/chats/by-match/${result.match.id}`);
    return chat.id;
  }

  async adminUser() {
    const tokens = await this.json(null, 'POST', '/auth/login', ADMIN);
    return { ...ADMIN, access: tokens.access_token, refresh: tokens.refresh_token };
  }

  async cleanup() {
    let admin = null;
    for (const user of this.users) {
      let response = await this.call(user, 'DELETE', '/auth/me');
      if (response.status() === 401) {
        // токен отозван (выход, блокировка) — снимаем блокировку и входим заново
        try {
          admin = admin || await this.adminUser();
          await this.call(admin, 'POST', `/auth/admin/users/${user.id}/unblock`);
        } catch { /* администратор недоступен */ }
        const login = await this.call(null, 'POST', '/auth/login', { email: user.email, password: user.password });
        if (login.ok()) {
          response = await this.call({ access: (await login.json()).access_token }, 'DELETE', '/auth/me');
        }
      }
    }
    await this.http.dispose();
  }
}

const test = base.extend({
  // Стенд с автоуборкой пользователей
  stand: async ({ baseURL }, use) => {
    const stand = new Stand(baseURL);
    await stand.init();
    await use(stand);
    await stand.cleanup();
  },

  // Каждая страница: никаких нативных alert/confirm/prompt и никаких ошибок JavaScript
  page: async ({ page }, use, testInfo) => {
    const problems = watch(page);
    await use(page);
    expect(problems, `Проблемы на странице в тесте «${testInfo.title}»`).toEqual([]);
  },
});

// Следит за страницей: нативные диалоги и необработанные ошибки — это дефекты
function watch(page) {
  const problems = [];
  page.on('dialog', async (dialog) => {
    problems.push(`нативный диалог ${dialog.type()}: ${dialog.message()}`);
    await dialog.dismiss().catch(() => {});
  });
  page.on('pageerror', (error) => problems.push(`ошибка JavaScript: ${error.message}`));
  page.on('console', (message) => {
    // 4xx/5xx от API браузер сам пишет в консоль — это ожидаемые ответы, а не ошибки кода
    if (message.type() === 'error' && !/Failed to load resource|WebSocket connection/.test(message.text())) {
      problems.push(`console.error: ${message.text()}`);
    }
  });
  return problems;
}

// Вход без формы: токены кладутся в хранилище (форма входа проверяется отдельными тестами)
async function loginAs(page, user, route = 'feed') {
  await page.goto('/#/login');
  await page.evaluate(([access, refresh]) => {
    localStorage.setItem('access_token', access);
    localStorage.setItem('refresh_token', refresh);
  }, [user.access, user.refresh]);
  await page.goto(`/#/${route}`);
  await page.reload();
}

async function loginViaForm(page, email, password) {
  await page.goto('/#/login');
  await page.getByTestId('login-email').fill(email);
  await page.getByTestId('login-password').fill(password);
  await page.getByTestId('login-submit').click();
}

const tid = (page, id) => page.getByTestId(id);
const toast = (page, text) => page.getByTestId('toast').filter({ hasText: text });
// Текст без латиницы (кроме разрешённых слов) — грубая проверка «всё на русском»
const hasCyrillic = (text) => /[А-Яа-яЁё]/.test(text);

// Выбор значения в выпадающем списке приложения
async function choose(page, testid, label, { search } = {}) {
  await tid(page, testid).click();
  if (search) await page.locator('.dd-panel:visible .dd-search').fill(search);
  await page.locator('.dd-panel:visible .dd-option', { hasText: new RegExp(`^${label}$`) }).click();
}

module.exports = { test, expect, Stand, watch, loginAs, loginViaForm, tid, toast, choose, hasCyrillic, PASSWORD, PHOTO, SMALL_PHOTO, NOT_IMAGE, GIF, ADMIN };
