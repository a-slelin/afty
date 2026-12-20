// Вход, регистрация, выход: проверки форм на русском, модальное окно выхода в теме приложения.
const { test, expect, loginAs, loginViaForm, tid, toast, PASSWORD } = require('../fixtures');

test('неверный пароль — ошибка сервера на русском', async ({ page, stand }) => {
    const user = await stand.user();
    await loginViaForm(page, user.email, 'wrong-password');
    await expect(tid(page, 'form-error').first()).toHaveText('Неверный email или пароль');
    await expect(page).toHaveURL(/#\/login$/);
  })

test('вход через форму и показ/скрытие пароля', async ({ page, stand }) => {
    const user = await stand.user({ name: 'Вера' });
    await page.goto('/#/login');
    await tid(page, 'login-email').fill(user.email);
    await tid(page, 'login-password').fill(PASSWORD);
    await expect(tid(page, 'login-password')).toHaveAttribute('type', 'password');
    await page.getByRole('button', { name: 'Показать пароль' }).click();
    await expect(tid(page, 'login-password')).toHaveAttribute('type', 'text');
    await tid(page, 'login-password').press('Enter');
    await expect(page).toHaveURL(/#\/feed$/);
    await expect(page.locator('#nav')).toBeVisible();
    await expect(tid(page, 'nav-admin')).toHaveCount(0);
  })

test('успешная регистрация ведёт к анкете с подставленной датой рождения', async ({ page, stand }) => {
    const email = stand.email('-new');
    await page.goto('/#/login');
    await tid(page, 'tab-register').click();
    await tid(page, 'reg-email').fill(email);
    await tid(page, 'reg-password').fill(PASSWORD);
    // ввод слева направо с автопереходом между полями
    await page.getByLabel('День').pressSequentially('20051996');
    await tid(page, 'reg-consent').check();
    await tid(page, 'reg-submit').click();
    await expect(page).toHaveURL(/#\/profile$/);
    await expect(page.getByRole('heading', { name: 'Давайте знакомиться' })).toBeVisible();
    await expect(page.getByLabel('День')).toHaveValue('20');
    await expect(page.getByLabel('Месяц')).toHaveValue('05');
    await expect(page.getByLabel('Год')).toHaveValue('1996');
    await expect(tid(page, 'account-email')).toContainText(email);
    // регистрируем пользователя в стенде, чтобы его удалили после теста
    const tokens = await page.evaluate(() => [localStorage.getItem('access_token'), localStorage.getItem('refresh_token')]);
    const payload = JSON.parse(Buffer.from(tokens[0].split('.')[1], 'base64url').toString());
    stand.users.push({ id: payload.sub, email, password: PASSWORD, access: tokens[0], refresh: tokens[1] });
  })

test('истёкшая сессия возвращает на вход', async ({ page, stand }) => {
    const user = await stand.user({ name: 'Вера' });
    await loginAs(page, user);
    await expect(tid(page, 'likes-left')).toBeVisible();
    await page.evaluate(() => {
      localStorage.setItem('access_token', 'broken.token.value');
      localStorage.setItem('refresh_token', 'broken.token.value');
    });
    await page.goto('/#/matches');
    await expect(page).toHaveURL(/#\/login$/);
  })
