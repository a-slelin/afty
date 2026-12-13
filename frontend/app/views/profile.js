import { api, ApiError, del, get, put } from '../api.js';
import {
  dateField, el, formValues, GENDERS, icon, LOOKING_FOR, LOOKING_FOR_EXCLUSIVE, PHOTO_MAX_BYTES, PHOTO_MIN_SIZE, PHOTO_TYPES,
  readImageSize, textareaWithCounter,
} from '../dom.js';
import {
  applyFieldErrors, busy, cityDropdown, confirmDialog, dropdown, errorBox, field, openModal, openPhotoViewer, switchField, toast,
  toastError, validate,
} from '../ui.js';
import { deleteAccountDialog, logoutDialog } from './actions.js';
import { avatar, openProfileModal, profileCard as publicCard } from './cards.js';

const MAX_PHOTOS = 3;
const MAX_INTERESTS = 10;
const INTEREST_MAX_LENGTH = 30;

export async function renderProfile(app) {
  let profile = null;
  try {
    profile = await get('/profiles/me');
  } catch (err) {
    if (!(err instanceof ApiError && err.status === 404)) throw err;
  }
  const [questions, answers, blocks, account] = await Promise.all([
    get('/profiles/test/questions'),
    profile ? get('/profiles/me/test').then((r) => r.answers) : [],
    get('/matching/blocks').catch(() => []),
    get('/auth/me').catch(() => null),
  ]);

  const root = el('div', { class: 'page profile-page' },
    el('div', { class: 'page-head' }, el('h1', {}, 'Анкета')),
    statusCard(profile),
    await profileForm(profile));
  if (profile) {
    root.append(
      lookingForCard(profile),
      photosCard(profile),
      testCard(questions, answers),
      privacyCard(profile, blocks));
  }
  root.append(accountCard(account));
  app.replaceChildren(root);
}

function rerender() {
  // пока шёл запрос, пользователь мог уйти на другой экран — его не трогаем
  if (location.hash !== '#/profile') return Promise.resolve();
  const app = document.getElementById('app');
  const scroll = window.scrollY;
  return renderProfile(app).then(() => window.scrollTo(0, scroll)).catch(toastError);
}

function statusCard(profile) {
  if (!profile) {
    return el('section', { class: 'card hero-card', testid: 'profile-status' },
      el('div', { class: 'hero-icon' }, icon('user', { size: 28 })),
      el('div', {},
        el('h2', {}, 'Давайте знакомиться'),
        el('p', { class: 'muted' }, 'Три шага — и вас увидят в ленте: заполните анкету, загрузите хотя бы одно фото и пройдите короткий тест.')));
  }
  const steps = [
    ['Анкета заполнена', true],
    ['Есть фото', profile.photos.length > 0],
    ['Тест пройден', profile.test_completed],
  ];
  let badge;
  if (profile.is_visible_in_feed) badge = el('span', { class: 'badge ok', testid: 'feed-status' }, icon('check', { size: 14 }), 'Показывается в ленте');
  else if (profile.is_hidden && steps.every(([, done]) => done)) badge = el('span', { class: 'badge warn', testid: 'feed-status' }, icon('eyeOff', { size: 14 }), 'Скрыта из ленты');
  else badge = el('span', { class: 'badge warn', testid: 'feed-status' }, icon('alert', { size: 14 }), 'Пока не показывается в ленте');
  const card = { ...profile, photos: profile.photos.map((p) => p.url) };
  return el('section', { class: 'card status-card', testid: 'profile-status' },
    avatar(card, 'xl'),
    el('div', { class: 'grow' },
      el('h2', {}, `${profile.display_name}, ${profile.age}`),
      badge,
      el('ul', { class: 'steps' }, steps.map(([label, done]) => el('li', { class: done ? 'done' : '' },
        el('span', { class: 'step-mark' }, done ? icon('check', { size: 12 }) : null), label)))),
    el('button', { type: 'button', class: 'btn ghost', testid: 'preview-btn', onclick: () => openPreview(profile) }, icon('eye', { size: 18 }), 'Предпросмотр'));
}

// Анкета так, как её видят другие в ленте (без кнопок действий)
function openPreview(profile) {
  const card = { ...profile, photos: profile.photos.map((p) => p.url), compatibility: null };
  openModal({
    title: 'Так вашу анкету видят другие', cls: 'profile-modal', testid: 'preview-modal',
    body: el('div', {}, publicCard(card),
      profile.photos.length ? null : el('p', { class: 'muted' }, 'Без фото анкета не попадёт в ленту.')),
  });
}

// Интересы: ввод тегами (Enter или запятая добавляют тег)
function tagsInput(initial, testid) {
  const values = [...initial];
  const input = el('input', { type: 'text', maxlength: INTEREST_MAX_LENGTH, placeholder: 'Например: кино', 'aria-label': 'Новый интерес', testid });
  const box = el('div', { class: 'tags-input' });
  const paint = () => {
    box.replaceChildren(
      ...values.map((value, i) => el('span', { class: 'tag removable' }, value,
        el('button', { type: 'button', 'aria-label': `Убрать «${value}»`, onclick: () => { values.splice(i, 1); paint(); input.focus(); } }, icon('x', { size: 12 })))),
      input);
    input.placeholder = values.length >= MAX_INTERESTS ? 'Максимум 10 интересов' : (values.length ? 'Ещё интерес' : 'Например: кино');
    input.disabled = values.length >= MAX_INTERESTS;
  };
  const commit = () => {
    for (const raw of input.value.split(',')) {
      const tag = raw.trim().toLowerCase();
      if (tag && !values.includes(tag) && values.length < MAX_INTERESTS) values.push(tag);
    }
    input.value = '';
    paint();
  };
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ',') {
      e.preventDefault();
      if (input.value.trim()) { commit(); input.focus(); }
    } else if (e.key === 'Backspace' && !input.value && values.length) {
      values.pop();
      paint();
      input.focus();
    }
  });
  input.addEventListener('blur', () => { if (input.value.trim()) commit(); });
  box.addEventListener('click', (e) => { if (e.target === box) input.focus(); });
  paint();
  box.getValues = () => { if (input.value.trim()) commit(); return [...values]; };
  return box;
}

async function profileForm(profile) {
  const p = profile || {};
  const error = errorBox();
  let pendingBirthDate = '';
  try { pendingBirthDate = sessionStorage.getItem('pending_birth_date') || ''; } catch { /* хранилище недоступно */ }
  const birthDate = dateField('birth_date', p.birth_date || pendingBirthDate);
  const interests = tagsInput(p.interests || [], 'interest-input');
  const bio = textareaWithCounter('bio', p.bio, 500, { placeholder: 'Чем увлекаетесь, что цените в людях, как любите проводить время' });
  bio.area.dataset.testid = 'profile-bio';

  const fields = {
    display_name: field('Имя *', el('input', { name: 'display_name', maxlength: 50, value: p.display_name || '', autocomplete: 'given-name', testid: 'profile-name-input' })),
    birth_date: field('Дата рождения *', birthDate),
    gender: field('Пол *', dropdown({
      name: 'gender', value: GENDERS[p.gender] ? p.gender : '', placeholder: 'Выберите пол', testid: 'profile-gender',
      options: Object.entries(GENDERS).map(([value, label]) => ({ value, label })),
    })),
    city: field('Город *', await cityDropdown('city', p.city || '', { testid: 'profile-city' })),
    bio: field('О себе', bio),
    interests: field('Интересы', interests, { hint: 'До 10 интересов. Нажмите Enter или запятую, чтобы добавить.' }),
  };
  const submit = el('button', { type: 'submit', class: 'btn', testid: 'profile-save' }, profile ? 'Сохранить изменения' : 'Создать анкету');
  const form = el('form', { novalidate: true, testid: 'profile-form' },
    el('div', { class: 'grid-2' }, fields.display_name, fields.birth_date),
    el('div', { class: 'grid-2' }, fields.gender, fields.city),
    fields.bio, fields.interests, error,
    el('div', { class: 'actions' }, submit));

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    error.show();
    const data = formValues(form);
    const ok = validate([
      [fields.display_name, () => (data.display_name.trim() ? '' : 'Укажите имя')],
      [fields.birth_date, () => birthDate.validate()],
      [fields.gender, () => (data.gender ? '' : 'Выберите пол')],
      [fields.city, () => (data.city ? '' : 'Выберите город из списка')],
    ]);
    if (!ok) return;
    busy(submit, async () => {
      try {
        await put('/profiles/me', {
          display_name: data.display_name.trim(), birth_date: formValues(form).birth_date, gender: data.gender, city: data.city,
          bio: data.bio, interests: interests.getValues(),
        });
        try { sessionStorage.removeItem('pending_birth_date'); } catch { /* хранилище недоступно */ }
        toast(profile ? 'Анкета сохранена' : 'Анкета создана — теперь добавьте фото и пройдите тест');
        await rerender();
      } catch (err) {
        if (!applyFieldErrors(err, fields)) error.show(err);
      }
    });
  });
  return el('section', { class: 'card' }, el('h2', {}, 'О себе'), form);
}

// «Что ищешь?» — кнопки-переключатели, можно выбрать несколько; сохраняется сразу
function lookingForCard(profile) {
  const selected = new Set(profile.looking_for);
  const chips = new Map();
  const paint = () => chips.forEach((chip, key) => {
    chip.classList.toggle('on', selected.has(key));
    chip.setAttribute('aria-pressed', String(selected.has(key)));
  });
  let saving = Promise.resolve();
  Object.entries(LOOKING_FOR).forEach(([key, label]) => {
    const chip = el('button', { type: 'button', class: 'chip', testid: `goal-${key}` }, label);
    chip.addEventListener('click', () => {
      const before = new Set(selected);
      if (selected.has(key)) {
        selected.delete(key);
      } else if (key === LOOKING_FOR_EXCLUSIVE) {
        selected.clear();
        selected.add(key);
      } else {
        selected.delete(LOOKING_FOR_EXCLUSIVE);
        selected.add(key);
      }
      paint();
      const wanted = [...selected];
      // запросы уходят строго по очереди, чтобы быстрые клики не перезаписали друг друга
      saving = saving.then(async () => {
        try {
          const updated = await put('/profiles/me/looking-for', { looking_for: wanted });
          profile.looking_for = updated.looking_for;
        } catch (err) {
          selected.clear();
          before.forEach((k) => selected.add(k));
          paint();
          toastError(err);
        }
      });
    });
    chips.set(key, chip);
  });
  paint();
  return el('section', { class: 'card' },
    el('h2', {}, 'Что ищете?'),
    el('p', { class: 'muted' }, 'Можно выбрать несколько вариантов — их увидят в вашей анкете. «Пока не знаю» выбирается отдельно. Сохраняется сразу.'),
    el('div', { class: 'chips' }, [...chips.values()]));
}

function photosCard(profile) {
  const error = errorBox();
  const input = el('input', { type: 'file', accept: PHOTO_TYPES.join(','), hidden: true, testid: 'photo-input' });
  const addTile = el('button', { type: 'button', class: 'photo add', testid: 'photo-add', onclick: () => input.click() },
    icon('plus', { size: 26 }), el('span', {}, 'Добавить фото'));
  input.addEventListener('change', async () => {
    const file = input.files[0];
    input.value = ''; // чтобы можно было выбрать тот же файл повторно
    if (!file) return;
    error.show();
    // Быстрая проверка в браузере; окончательно формат и размер проверяет сервер
    if (file.type && !PHOTO_TYPES.includes(file.type)) { error.show('Подходят только фото в формате JPEG, PNG или WebP'); return; }
    if (file.size > PHOTO_MAX_BYTES) { error.show('Файл слишком большой: максимум 5 МБ'); return; }
    await busy(addTile, async () => {
      try {
        const { width, height } = await readImageSize(file);
        if (width < PHOTO_MIN_SIZE || height < PHOTO_MIN_SIZE) {
          error.show(`Минимальный размер фото — ${PHOTO_MIN_SIZE}×${PHOTO_MIN_SIZE} пикселей (у вашего фото ${width}×${height})`);
          return;
        }
        const body = new FormData();
        body.append('file', file);
        await api('POST', '/profiles/me/photos', body, { form: true });
        toast('Фото загружено');
        await rerender();
      } catch (err) { error.show(err); }
    });
  });
  const urls = profile.photos.map((p) => p.url);
  const photos = profile.photos.map((photo, i) => el('div', { class: 'photo', testid: 'photo' },
    el('img', { src: photo.url, alt: `Фото ${i + 1}`, onclick: () => openPhotoViewer(urls, i) }),
    i === 0 ? el('span', { class: 'photo-main' }, 'Главное') : null,
    el('button', {
      type: 'button', class: 'photo-remove', title: 'Удалить фото', 'aria-label': 'Удалить фото', testid: 'photo-remove',
      onclick: async () => {
        const last = profile.photos.length === 1;
        const ok = await confirmDialog({
          danger: true, iconName: 'trash', title: 'Удалить фото?',
          text: last ? 'Это единственное фото: без него анкета перестанет показываться в ленте.' : 'Фото исчезнет из вашей анкеты.',
          confirmText: 'Удалить',
        });
        if (!ok) return;
        try { await del(`/profiles/me/photos/${photo.id}`); toast('Фото удалено'); await rerender(); } catch (err) { error.show(err); }
      },
    }, icon('trash', { size: 16 }))));
  return el('section', { class: 'card' },
    el('div', { class: 'card-head' }, el('h2', {}, 'Фото'), el('span', { class: 'count-badge' }, `${profile.photos.length}/${MAX_PHOTOS}`)),
    el('p', { class: 'muted' }, `От 1 до ${MAX_PHOTOS} фото. JPEG, PNG или WebP, не меньше ${PHOTO_MIN_SIZE}×${PHOTO_MIN_SIZE} пикселей, до 5 МБ.`),
    el('div', { class: 'photo-grid' }, photos, profile.photos.length < MAX_PHOTOS ? addTile : null),
    input, error);
}

function testCard(questions, answers) {
  const current = Object.fromEntries(answers.map((a) => [a.question_id, a.answer]));
  const error = errorBox();
  const blocks = new Map();
  const submit = el('button', { type: 'submit', class: 'btn', testid: 'test-save' }, answers.length ? 'Сохранить ответы' : 'Завершить тест');
  const form = el('form', { novalidate: true, testid: 'test-form' },
    questions.map((q) => {
      const block = el('fieldset', { class: 'question', dataset: { question: q.id } },
        el('legend', {}, el('span', { class: 'q-num' }, q.id), q.text),
        el('div', { class: 'scale', role: 'radiogroup' }, q.options.map((o) => el('label', { class: 'scale-option' },
          el('input', { type: 'radio', name: `q${q.id}`, value: String(o.value), checked: current[q.id] === o.value }),
          el('span', {}, o.label)))));
      blocks.set(q.id, block);
      return block;
    }),
    error,
    el('div', { class: 'actions' }, submit));
  form.addEventListener('change', (e) => { e.target.closest('.question')?.classList.remove('invalid'); error.show(); });
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    error.show();
    const data = formValues(form);
    const missing = questions.filter((q) => data[`q${q.id}`] === undefined);
    blocks.forEach((block, id) => block.classList.toggle('invalid', missing.some((q) => q.id === id)));
    if (missing.length) {
      error.show(`Ответьте на все вопросы — осталось: ${missing.length}`);
      blocks.get(missing[0].id).scrollIntoView({ behavior: 'smooth', block: 'center' });
      return;
    }
    const payload = questions.map((q) => ({ question_id: q.id, answer: Number(data[`q${q.id}`]) }));
    busy(submit, async () => {
      try {
        await put('/profiles/me/test', { answers: payload });
        toast('Ответы сохранены — совместимость пересчитана');
        await rerender();
      } catch (err) { error.show(err); }
    });
  });
  return el('section', { class: 'card' },
    el('div', { class: 'card-head' }, el('h2', {}, 'Тест на совместимость'),
      answers.length ? el('span', { class: 'badge ok' }, icon('check', { size: 14 }), 'пройден') : el('span', { class: 'badge warn' }, 'не пройден')),
    el('p', { class: 'muted' }, answers.length
      ? 'Ответы можно изменить в любой момент — процент совместимости пересчитается.'
      : `${questions.length} вопросов о вашем образе жизни. По ответам считается процент совместимости с другими людьми.`),
    form);
}

function privacyCard(profile, blocks) {
  const visibility = switchField('Скрыть мою анкету из ленты', profile.is_hidden, async (checked, input) => {
    try {
      await put('/profiles/me/visibility', { is_hidden: checked });
      toast(checked ? 'Анкета скрыта из ленты' : 'Анкета снова в ленте', checked ? 'info' : 'success');
      await rerender();
    } catch (err) {
      input.checked = !checked;
      toastError(err);
    }
  }, { hint: 'Новые люди не увидят вас, мэтчи и чаты сохранятся', testid: 'visibility-switch' });

  const list = blocks.length
    ? el('div', { class: 'list' }, blocks.map((b) => {
      const name = b.user ? `${b.user.display_name}, ${b.user.age}` : 'Анкета удалена';
      const unblock = el('button', { type: 'button', class: 'btn ghost small', testid: 'unblock-btn' }, 'Разблокировать');
      unblock.addEventListener('click', async () => {
        const ok = await confirmDialog({
          kind: 'info', iconName: 'ban', title: 'Разблокировать?', testid: 'unblock-modal',
          text: `${b.user ? b.user.display_name : 'Пользователь'} снова сможет видеть вашу анкету в ленте. Прежние мэтч и переписка не восстановятся.`,
          confirmText: 'Разблокировать',
        });
        if (!ok) return;
        try {
          await del(`/matching/blocks/${b.user_id}`);
          toast('Пользователь разблокирован');
          await rerender();
        } catch (err) { toastError(err); }
      });
      return el('div', { class: 'list-item', testid: 'blocked-item' },
        avatar(b.user),
        el('div', { class: 'grow' },
          b.user ? el('button', { type: 'button', class: 'name-link', onclick: () => openProfileModal(b.user) }, name) : el('b', {}, name)),
        unblock);
    }))
    : el('p', { class: 'muted' }, 'Вы никого не блокировали.');

  return el('section', { class: 'card' },
    el('h2', {}, 'Приватность'),
    visibility,
    el('h3', { class: 'sub' }, 'Заблокированные', blocks.length ? el('span', { class: 'count-badge' }, blocks.length) : null),
    list);
}

function accountCard(account) {
  return el('section', { class: 'card' },
    el('h2', {}, 'Аккаунт'),
    account ? el('p', { class: 'muted', testid: 'account-email' }, 'Вы вошли как ', el('b', {}, account.email)) : null,
    el('div', { class: 'actions' },
      el('button', { type: 'button', class: 'btn ghost', testid: 'logout-btn-profile', onclick: logoutDialog }, icon('logout', { size: 18 }), 'Выйти'),
      el('button', { type: 'button', class: 'btn danger-outline', testid: 'delete-account', onclick: deleteAccountDialog }, icon('trash', { size: 18 }), 'Удалить аккаунт')),
    el('p', { class: 'muted small' }, 'Удаление аккаунта безвозвратно стирает анкету, фото, лайки, мэтчи и переписку.'));
}
