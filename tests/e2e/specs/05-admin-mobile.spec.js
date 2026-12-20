// Администратор, мобильная вёрстка и общие правила интерфейса.
const { test, expect, loginAs, loginViaForm, tid, toast, choose, hasCyrillic, ADMIN, PASSWORD } = require('../fixtures');

test('жалобы с именами, отклонение, фильтр по статусу', async ({ page, stand }) => {
    const anna = await stand.user({ name: 'Анна' });
    const spammer = await stand.user({ name: 'Спамер', gender: 'male' });
    await stand.json(anna, 'POST', '/chat/reports', { target_id: spammer.id, reason: `Спам ${stand.runId}` });
    await loginViaForm(page, ADMIN.email, ADMIN.password);
    await expect(page).toHaveURL(/#\/admin$/);
    await expect(page).toHaveTitle('Администрирование — Affinity');

    const row = tid(page, 'report-row').filter({ hasText: `Спам ${stand.runId}` });
    await expect(row).toHaveCount(1);
    await expect(row).toContainText('Спамер');
    await expect(row).toContainText('Анна');
    await row.getByTestId('report-reject').click();
    await tid(page, 'confirm-ok').click();
    await expect(toast(page, 'Жалоба отклонена')).toBeVisible();
    await expect(row).toHaveCount(0);

    await choose(page, 'reports-filter', 'Отклонённые');
    await expect(row).toHaveCount(1);
    await expect(row.locator('.badge.ok')).toHaveText('Отклонена');
    await choose(page, 'reports-filter', 'Все');
    await expect(row).toHaveCount(1);
  })

test.describe('мобильная вёрстка', () => {
  test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });

  test('нижняя навигация, нет горизонтальной прокрутки, модальные окна помещаются на экран', async ({ page, stand }) => {
    const anna = await stand.user({ name: 'Анна', seeks: 'male', bio: 'Оченьдлинноесловобезпробелов'.repeat(12) });
    const boris = await stand.user({ name: 'Борис', gender: 'male', bio: 'Оченьдлинноесловобезпробелов'.repeat(12) });
    const gleb = await stand.user({ name: 'Глеб', gender: 'male' });
    const chatId = await stand.match(anna, boris);
    await stand.json(boris, 'POST', `/chat/chats/${chatId}/messages`, { text: 'Сообщениебезпробелов'.repeat(30) });
    await stand.like(gleb, anna, { is_super: true, message: 'Длинноесообщениебезпробелов'.repeat(10) });
    await loginAs(page, anna);

    const noOverflow = async (where) => {
      const [scroll, width] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
      expect(scroll, `горизонтальная прокрутка: ${where}`).toBeLessThanOrEqual(width);
    };
    for (const [route, ready] of [['feed', 'feed-card'], ['matches', 'match-tile'], ['chats', 'chat-item'], [`chats/${chatId}`, 'msg'], ['profile', 'profile-form']]) {
      await page.goto(`/#/${route}`);
      await expect(tid(page, ready).first()).toBeVisible();
      await noOverflow(route);
    }
    // навигация закреплена внизу экрана
    const nav = await page.locator('#nav').boundingBox();
    expect(nav.y + nav.height).toBeGreaterThan(830);
    await tid(page, 'nav-feed').click();
    await expect(page).toHaveURL(/#\/feed$/);

    await tid(page, 'filters-btn').click();
    const box = await tid(page, 'filters-modal').boundingBox();
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(390);
    await tid(page, 'filter-city').click();
    const panel = await page.locator('.dd-panel:visible').boundingBox();
    expect(panel.x).toBeGreaterThanOrEqual(0);
    expect(panel.x + panel.width).toBeLessThanOrEqual(390);
    expect(panel.y).toBeGreaterThanOrEqual(0);
    expect(panel.y + panel.height).toBeLessThanOrEqual(844);
  })
});


test('при уменьшении десктопного окна навигация остаётся сверху', async ({ page, stand }) => {
    const anna = await stand.user({ name: 'Анна' });
    await loginAs(page, anna);
    await expect(tid(page, 'nav-feed')).toBeVisible();
    await page.setViewportSize({ width: 700, height: 900 });
    const nav = page.locator('#nav');
    await expect(nav).toHaveCSS('position', 'static');
    const box = await nav.boundingBox();
    expect(box.y + box.height).toBeLessThan(80);
    await expect(tid(page, 'nav-support')).toBeVisible();
    await expect(tid(page, 'logout-btn')).toBeVisible();
  })
