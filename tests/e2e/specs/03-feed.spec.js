// Лента: пропуск, лайки и лимиты, входящие симпатии, мэтч и блокировка.
const { test, expect, loginAs, tid, toast, choose } = require('../fixtures');

test('«Пропустить» убирает анкету из ленты, лайки при этом не тратятся', async ({ page, stand }) => {
    const { viewer, first } = await trio(stand);
    await stand.like(first, viewer);
    await loginAs(page, viewer);
    await expect(cardName(page)).toHaveText(/^Первый/);
    await tid(page, 'act-skip').click();
    await expect(tid(page, 'missed-match')).toBeVisible();
    await expect(tid(page, 'missed-match')).toContainText('Вы пропустили мэтч');
    await expect(cardName(page)).toHaveText(/^Второй/);
    await expect(tid(page, 'feed-card').getByTestId('compat')).toHaveText('80%');
    await expect(tid(page, 'likes-left')).toHaveText('20 из 20');
    await page.reload();
    await expect(cardName(page)).toHaveText(/^Второй/); // пропущенный не вернулся после обновления
    const feed = await stand.json(viewer, 'GET', '/matching/feed?limit=50');
    expect(feed.map((c) => c.user_id)).not.toContain(first.id);
  })

test('«Нравится»: счётчик уменьшается, взаимный лайк даёт уведомление и открывает чат', async ({ page, stand }) => {
    const { viewer, first, second } = await trio(stand);
    await stand.like(second, viewer);
    await loginAs(page, viewer);
    await tid(page, 'act-like').click();
    await expect(cardName(page)).toHaveText(/^Второй/);
    await expect(tid(page, 'likes-left')).toHaveText('19 из 20');
    expect(await stand.json(viewer, 'GET', '/matching/matches')).toEqual([]); // односторонний лайк — без мэтча

    await tid(page, 'act-like').click();
    const notice = toast(page, 'У вас новый мэтч: Второй!');
    await expect(notice).toBeVisible();
    await notice.click();
    await expect(tid(page, 'match-tile').getByTestId('compat')).toHaveText('80%');
    await tid(page, 'match-chat').click();
    await expect(page).toHaveURL(/#\/chats\/[0-9a-f-]{36}$/);
    await expect(page.getByTestId('profile-name')).toHaveText(/^Второй, \d+$/);
    expect((await stand.json(first, 'GET', '/matching/matches'))).toEqual([]);
  })

test('входящие лайки: супер-лайк первым, обычное фото размыто, ответ взаимностью создаёт мэтч', async ({ page, stand }) => {
    const { viewer, first, second } = await trio(stand);
    await stand.like(second, viewer);
    await stand.like(first, viewer, { is_super: true, message: 'Ты мне нравишься!' });
    await loginAs(page, viewer);
    await expect(tid(page, 'super-note')).toContainText('Вам отправили супер-лайк');
    await expect(tid(page, 'super-note')).toContainText('Ты мне нравишься!');

    await tid(page, 'nav-likes').click();
    await expect(tid(page, 'super-item')).toHaveCount(2);
    const fromFirst = tid(page, 'super-item').first();
    const fromSecond = tid(page, 'super-item').last();
    await expect(fromFirst).toContainText('Первый');
    await expect(fromFirst.locator('.quote')).toContainText('Ты мне нравишься!');
    await expect(fromFirst.locator('img')).toHaveCSS('filter', 'none');
    await expect(fromSecond).toContainText('Второй');
    await expect(fromSecond.locator('img')).toHaveCSS('filter', 'blur(22px)');
    await expect(fromSecond.getByTestId('super-accept')).toHaveCount(0);
    await fromFirst.getByRole('button', { name: 'Открыть анкету' }).last().click();
    await expect(tid(page, 'profile-modal')).toBeVisible();
    await page.keyboard.press('Escape');

    await fromFirst.getByTestId('super-accept').click();
    await expect(toast(page, 'У вас новый мэтч: Первый!')).toBeVisible();
    await expect(tid(page, 'super-item')).toHaveCount(1);
    await page.getByRole('link', { name: /^Мэтчи/ }).click();
    await expect(tid(page, 'match-tile')).toHaveCount(1);
    await expect(tid(page, 'match-tile').getByTestId('compat')).toHaveText('100%');
    await tid(page, 'match-chat').click();
    await expect(page).toHaveURL(/#\/chats\/[0-9a-f-]{36}$/);
  })

test('блокировка убирает анкету; в «Анкете» есть список заблокированных и разблокировка', async ({ page, stand }) => {
    const { viewer, first } = await trio(stand);
    await loginAs(page, viewer);
    await tid(page, 'card-menu').click();
    await tid(page, 'card-block').click();
    const modal = tid(page, 'block-modal');
    await expect(modal.locator('.modal-title')).toHaveText('Заблокировать аккаунт «Первый»?');
    await tid(page, 'confirm-cancel').click();
    await expect(cardName(page)).toHaveText(/^Первый/);

    await tid(page, 'card-menu').click();
    await tid(page, 'card-block').click();
    await tid(page, 'confirm-ok').click();
    await expect(toast(page, 'Пользователь заблокирован')).toBeVisible();
    await expect(cardName(page)).toHaveText(/^Второй/);
    const feedOfBlocked = await stand.json(first, 'GET', '/matching/feed?limit=50');
    expect(feedOfBlocked.map((c) => c.user_id)).not.toContain(viewer.id);

    await page.goto('/#/profile');
    const item = tid(page, 'blocked-item');
    await expect(item).toHaveCount(1);
    await expect(item).toContainText('Первый');
    await item.getByTestId('unblock-btn').click();
    await expect(tid(page, 'unblock-modal').locator('.modal-title')).toHaveText('Разблокировать?');
    await tid(page, 'confirm-ok').click();
    await expect(toast(page, 'Пользователь разблокирован')).toBeVisible();
    await expect(tid(page, 'blocked-item')).toHaveCount(0);
    await expect(page.getByText('Вы никого не блокировали.')).toBeVisible();
    await page.goto('/#/feed');
    await expect(cardName(page)).toHaveText(/^Первый/);
  })


// Разная совместимость нужна для однозначного порядка карточек в ленте.
async function trio(stand) {
  const viewer = await stand.user({ name: 'Анна', seeks: 'male' });
  const first = await stand.user({ name: 'Первый', gender: 'male' });
  const second = await stand.user({ name: 'Второй', gender: 'male', answers: [3, 3, 3, 3, 3, 3, 3, 3, 4, 4] });
  return { viewer, first, second };
}

const cardName = (page) => tid(page, 'feed-card').locator('.card-name');
