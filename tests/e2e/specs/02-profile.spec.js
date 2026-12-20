// Анкета: форма, выпадающие списки пола и города, фото, тест, видимость, удаление аккаунта.
const { test, expect, loginAs, tid, toast, choose, PASSWORD, PHOTO, SMALL_PHOTO, NOT_IMAGE, GIF } = require('../fixtures');

test('создание анкеты: проверки, пол без варианта «Другой», город из списка', async ({ page, stand }) => {
    const user = await stand.user();
    await loginAs(page, user, 'profile');
    await expect(tid(page, 'profile-form')).toHaveAttribute('novalidate', '');

    await tid(page, 'profile-save').click();
    const errors = page.locator('[data-testid=profile-form] .field-error');
    await expect(errors.filter({ hasText: 'Укажите имя' })).toBeVisible();
    await expect(errors.filter({ hasText: 'Укажите дату рождения' })).toBeVisible();
    await expect(errors.filter({ hasText: 'Выберите пол' })).toBeVisible();
    await expect(errors.filter({ hasText: 'Выберите город из списка' })).toBeVisible();

    await tid(page, 'profile-name-input').fill('Марина');
    await page.getByLabel('День').pressSequentially('20051996');

    // пол: ровно два варианта
    await tid(page, 'profile-gender').click();
    await expect(page.locator('.dd-panel:visible .dd-option')).toHaveText(['Мужской', 'Женский']);
    await page.locator('.dd-panel:visible .dd-option', { hasText: 'Женский' }).click();
    await expect(tid(page, 'profile-gender')).toContainText('Женский');

    // город: список в теме приложения с поиском, а не системный datalist/select
    await expect(page.locator('datalist, select')).toHaveCount(0);
    await tid(page, 'profile-city').click();
    const panel = page.locator('.dd-panel:visible');
    await expect(panel.locator('.dd-option').first()).toBeVisible();
    expect(await panel.locator('.dd-option').count()).toBeGreaterThan(150);
    await panel.locator('.dd-search').fill('яросл');
    await expect(panel.locator('.dd-option')).toHaveText(['Ярославль']);
    await panel.locator('.dd-search').fill('орел'); // «ё» и «е» равнозначны
    await expect(panel.locator('.dd-option')).toHaveText(['Орёл']);
    await panel.locator('.dd-search').fill('zzz');
    await expect(panel.locator('.dd-empty')).toHaveText('Ничего не найдено');
    await panel.locator('.dd-search').fill('каз');
    await expect(panel.locator('.dd-option').first()).toHaveText('Казань');
    await page.keyboard.press('Enter'); // выбор с клавиатуры
    await expect(panel).toBeHidden();
    await expect(tid(page, 'profile-city')).toContainText('Казань');

    await tid(page, 'profile-bio').fill('Люблю горы и кофе');
    await expect(page.locator('.counter').first()).toHaveText('17/500');
    for (const interest of ['кино', 'горы', 'кофе']) {
      await choose(page, 'interest-input', interest);
    }
    await tid(page, 'profile-save').click();

    await expect(toast(page, 'Анкета создана')).toBeVisible();
    await expect(page.getByRole('heading', { name: /^Марина, \d+$/ })).toBeVisible();
    await expect(tid(page, 'feed-status')).toHaveText('Пока не показывается в ленте');
    const saved = await stand.json(user, 'GET', '/profiles/me');
    expect(saved).toMatchObject({ display_name: 'Марина', gender: 'female', city: 'Казань', bio: 'Люблю горы и кофе', birth_date: '1996-05-20' });
    expect(saved.interests.sort()).toEqual(['горы', 'кино', 'кофе']);
  })

test('редактирование: теги интересов, ограничение в 10, сохранение', async ({ page, stand }) => {
    const user = await stand.user({ name: 'Марина', interests: ['кино', 'горы'] });
    await loginAs(page, user, 'profile');
    const tags = page.locator('.interest-picker .tag');
    await expect(tags).toHaveCount(2);
    await tags.filter({ hasText: 'кино' }).getByRole('button').click();
    for (const interest of ['кофе', 'настолки', 'бег', 'йога', 'фотография', 'сериалы', 'аниме', 'книги', 'джаз']) {
      await choose(page, 'interest-input', interest);
    }
    await expect(tags).toHaveCount(10);
    await expect(tid(page, 'interest-input')).toHaveCount(0);
    await tid(page, 'profile-name-input').fill('Марина В.');
    await tid(page, 'profile-save').click();
    await expect(toast(page, 'Анкета сохранена')).toBeVisible();
    const saved = await stand.json(user, 'GET', '/profiles/me');
    expect(saved.display_name).toBe('Марина В.');
    expect(saved.interests).toHaveLength(10);
    expect(saved.interests).not.toContain('кино');
  })

test('фото: проверки формата и размера на русском, загрузка, удаление с подтверждением', async ({ page, stand }) => {
    const user = await stand.user({ name: 'Марина', complete: false });
    await loginAs(page, user, 'profile');
    const input = tid(page, 'photo-input');
    const error = page.locator('section', { has: page.getByRole('heading', { name: 'Фото' }) }).getByTestId('form-error');

    await input.setInputFiles(SMALL_PHOTO);
    await expect(error).toHaveText('Минимальный размер фото — 540×540 пикселей (у вашего фото 100×100)');
    await input.setInputFiles(GIF);
    await expect(error).toHaveText('Подходят только фото в формате JPEG, PNG или WebP');
    await input.setInputFiles(NOT_IMAGE);
    await expect(error).toHaveText('Не удалось прочитать изображение');
    await input.setInputFiles({ name: 'big.jpg', mimeType: 'image/jpeg', buffer: Buffer.alloc(5 * 1024 * 1024 + 1) });
    await expect(error).toHaveText('Файл слишком большой: максимум 5 МБ');
    await expect(tid(page, 'photo')).toHaveCount(0);

    for (let count = 1; count <= 3; count += 1) {
      await tid(page, 'photo-input').setInputFiles(PHOTO);
      await expect(tid(page, 'photo')).toHaveCount(count);
    }
    await expect(tid(page, 'photo-add')).toHaveCount(0); // максимум три фото
    await expect(page.locator('.photo-main')).toHaveText('Главное');

    // просмотр фото целиком
    await tid(page, 'photo').first().locator('img').click();
    await expect(tid(page, 'photo-viewer')).toBeVisible();
    await expect(page.locator('.viewer-counter')).toHaveText('1 / 3');
    await page.keyboard.press('ArrowRight');
    await expect(page.locator('.viewer-counter')).toHaveText('2 / 3');
    await page.keyboard.press('Escape');

    await tid(page, 'photo-remove').first().click();
    await expect(tid(page, 'confirm').locator('.modal-title')).toHaveText('Удалить фото?');
    await tid(page, 'confirm-cancel').click();
    await expect(tid(page, 'photo')).toHaveCount(3);
    await tid(page, 'photo-remove').first().click();
    await tid(page, 'confirm-ok').click();
    await expect(tid(page, 'photo')).toHaveCount(2);
    await expect(tid(page, 'photo-add')).toBeVisible();
    expect((await stand.json(user, 'GET', '/profiles/me')).photos).toHaveLength(2);
  })

test('подтверждённое удаление стирает аккаунт и данные', async ({ page, stand }) => {
    const user = await stand.user({ name: 'Марина' });
    const partner = await stand.user({ name: 'Олег', gender: 'male' });
    await stand.match(user, partner);
    await loginAs(page, user, 'profile');

    await tid(page, 'delete-account').click();
    await tid(page, 'confirm-ok').click();
    await tid(page, 'delete-agree').check();
    await tid(page, 'delete-final').click();

    await expect(page).toHaveURL(/#\/login$/);
    await expect(toast(page, 'Аккаунт и все данные удалены')).toBeVisible();
    expect(await page.evaluate(() => localStorage.getItem('access_token'))).toBeNull();
    expect((await stand.call(null, 'POST', '/auth/login', { email: user.email, password: PASSWORD })).status()).toBe(401);
    expect(await stand.json(partner, 'GET', '/matching/matches')).toEqual([]);
    expect(await stand.json(partner, 'GET', '/chat/chats')).toEqual([]);
    expect((await stand.call(partner, 'GET', `/profiles/${user.id}`)).status()).toBe(404);
    stand.users.splice(stand.users.indexOf(user), 1);
  })
