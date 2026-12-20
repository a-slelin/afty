// Чат: доставка в реальном времени между двумя браузерами, «печатает…», история, непрочитанные и уведомления.
const { test, expect, loginAs, tid, toast, watch } = require('../fixtures');

test('сообщения и «печатает…» приходят собеседнику без перезагрузки', async ({ page, browser, stand }) => {
    const { anna, boris, chatId } = await pair(stand);
    const context = await browser.newContext({ locale: 'ru-RU', timezoneId: 'Europe/Moscow' });
    const other = await context.newPage();
    const problems = watch(other);
    await loginAs(page, anna, `chats/${chatId}`);
    await loginAs(other, boris, `chats/${chatId}`);
    await expect(page.getByTestId('profile-name')).toHaveText(/^Борис, \d+$/);
    await expect(tid(page, 'presence')).toHaveText('В сети');
    await expect(tid(page, 'messages')).toContainText('Начните разговор');

    // «печатает…» появляется у собеседника и пропадает после сообщения
    await tid(page, 'chat-input').pressSequentially('Привет');
    await expect(tid(other, 'typing')).toContainText('Анна печатает…');
    await expect(tid(page, 'typing')).toHaveText('');
    await tid(page, 'chat-input').press('Enter');
    await expect(tid(other, 'msg')).toHaveText([/^Привет/]);
    await expect(tid(other, 'typing')).toHaveText('');
    await expect(tid(page, 'msg').first()).toHaveClass(/mine/);
    await expect(tid(other, 'msg').first()).not.toHaveClass(/mine/);
    await expect(tid(page, 'chat-input')).toHaveValue('');

    // Shift+Enter — перенос строки, отправка кнопкой
    await tid(other, 'chat-input').fill('Привет!');
    await tid(other, 'chat-input').press('Shift+Enter');
    await tid(other, 'chat-input').pressSequentially('Как дела?');
    await tid(other, 'chat-send').click();
    await expect(tid(page, 'msg')).toHaveCount(2);
    await expect(tid(page, 'msg').nth(1)).toContainText('Привет!\nКак дела?');

    // пустое сообщение не отправляется; разметка не исполняется
    await tid(page, 'chat-input').fill('   ');
    await tid(page, 'chat-send').click();
    await tid(page, 'chat-input').fill('<img src=x onerror=alert(1)> <b>жирный</b>');
    await tid(page, 'chat-input').press('Enter');
    await expect(tid(other, 'msg')).toHaveCount(3);
    await expect(tid(other, 'msg').nth(2)).toContainText('<img src=x onerror=alert(1)> <b>жирный</b>');
    await expect(tid(other, 'msg').nth(2).locator('img, b')).toHaveCount(0);

    // история сохраняется после перезагрузки, есть отметка дня
    await page.reload();
    await expect(tid(page, 'msg')).toHaveCount(3);
    await expect(page.locator('.day-mark')).toHaveText(['Сегодня']);
    expect(problems).toEqual([]);
    await context.close();
  })

test('длинная история подгружается по кнопке «Показать более ранние»', async ({ page, stand }) => {
    const { anna, boris, chatId } = await pair(stand);
    for (let i = 1; i <= 30; i += 1) {
      await stand.json(anna, 'POST', `/chat/chats/${chatId}/messages`, { text: `Сообщение ${2 * i - 1}` });
      await stand.json(boris, 'POST', `/chat/chats/${chatId}/messages`, { text: `Сообщение ${2 * i}` });
    }
    await loginAs(page, anna, `chats/${chatId}`);
    await expect(tid(page, 'msg')).toHaveCount(50);
    await expect(tid(page, 'msg').first()).toContainText('Сообщение 11');
    await expect(tid(page, 'msg').last()).toContainText('Сообщение 60');
    await tid(page, 'load-more').click();
    await expect(tid(page, 'msg')).toHaveCount(60);
    await expect(tid(page, 'msg').first()).toContainText('Сообщение 1');
    await expect(tid(page, 'load-more')).toBeHidden();
    await expect(page.locator('.day-mark')).toHaveCount(1); // отметка дня не задвоилась
    const texts = await tid(page, 'msg').allInnerTexts();
    expect(texts.map((t) => Number(t.match(/Сообщение (\d+)/)[1]))).toEqual(Array.from({ length: 60 }, (_, i) => i + 1));
  })


test('новое сообщение в списке чатов: уведомление, счётчик и прочтение', async ({ page, stand }) => {
    const { anna, boris, chatId } = await pair(stand);
    await loginAs(page, anna, 'chats');
    await reloadWithSocket(page);
    const item = tid(page, 'chat-item').filter({ hasText: 'Борис' });
    const badge = tid(page, 'nav-chats').locator('.nav-count');
    await expect(item).toBeVisible();
    await expect(badge).toBeHidden();

    await stand.json(boris, 'POST', `/chat/chats/${chatId}/messages`, { text: 'Привет, Анна!' });
    await expect(toast(page, 'Новое сообщение от пользователя Борис')).toBeVisible();
    await expect(badge).toHaveText('1');
    await expect(item.locator('.unread-badge')).toHaveText('1');
    await page.reload();
    await expect(badge).toHaveText('1'); // не сбрасывается, пока чат не открыт
    await page.bringToFront();
    await item.click();
    await expect(tid(page, 'msg')).toContainText('Привет, Анна!');
    await expect(badge).toBeHidden();
    await expect.poll(async () => (await stand.json(boris, 'GET', `/chat/chats/${chatId}`)).partner_read).not.toBeNull();
  })

async function pair(stand) {
  const anna = await stand.user({ name: 'Анна' });
  const boris = await stand.user({ name: 'Борис', gender: 'male' });
  const chatId = await stand.match(anna, boris);
  return { anna, boris, chatId };
}

test('ответ поддержки: красная точка, уведомление и переход в чат', async ({ page, stand }) => {
    const anna = await stand.user({ name: 'Анна' });
    const admin = await stand.adminUser();
    await stand.json(anna, 'POST', '/chat/support/messages', { text: 'Нужна помощь' });
    await loginAs(page, anna);
    await reloadWithSocket(page);
    const dot = tid(page, 'nav-support').locator('.nav-dot');
    await expect(dot).toBeHidden();
    await stand.json(admin, 'POST', `/chat/admin/support/${anna.id}/messages`, { text: 'Чем помочь?' });
    const notice = toast(page, 'Вам пришло сообщение от администратора');
    await expect(notice).toBeVisible();
    await expect(dot).toBeVisible();
    await page.bringToFront();
    await notice.click();
    await expect(page).toHaveURL(/#\/support$/);
    await expect(tid(page, 'msg').last()).toContainText('Чем помочь?');
    await expect(dot).toBeHidden();
  })

// Не отправляем REST-сообщение до того, как браузер получил первый pong.
async function reloadWithSocket(page) {
  const pong = page.waitForEvent('websocket').then((ws) => ws.waitForEvent('framereceived', {
    predicate: (frame) => JSON.parse(frame.payload.toString()).type === 'pong',
  }));
  await page.reload();
  await pong;
}
