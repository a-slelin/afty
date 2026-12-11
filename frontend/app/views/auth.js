import { post, session } from '../api.js';
import { dateField, el, formValues, icon } from '../dom.js';
import { applyFieldErrors, busy, errorBox, field, validate } from '../ui.js';

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

function emailError(value) {
  if (!value) return 'Введите email';
  if (!EMAIL_RE.test(value)) return 'Некорректный email — пример: name@mail.ru';
  return '';
}

function passwordInput(name, autocomplete, testid) {
  const input = el('input', { name, type: 'password', autocomplete, maxlength: 64, testid });
  const toggle = el('button', { type: 'button', class: 'input-action', 'aria-label': 'Показать пароль', tabindex: '-1' }, icon('eye', { size: 18 }));
  toggle.addEventListener('click', () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    toggle.replaceChildren(icon(show ? 'eyeOff' : 'eye', { size: 18 }));
    toggle.setAttribute('aria-label', show ? 'Скрыть пароль' : 'Показать пароль');
  });
  return el('div', { class: 'input-with-action' }, input, toggle);
}

export async function renderAuth(app) {
  const error = errorBox();

  async function login(email, password) {
    const tokens = await post('/auth/login', { email, password });
    session.save(tokens.access_token, tokens.refresh_token);
  }

  // --- вход ---
  const loginEmail = field('Email', el('input', { name: 'email', type: 'email', autocomplete: 'email', inputmode: 'email', placeholder: 'name@mail.ru', testid: 'login-email' }));
  const loginPassword = field('Пароль', passwordInput('password', 'current-password', 'login-password'));
  const loginBtn = el('button', { type: 'submit', class: 'btn block', testid: 'login-submit' }, 'Войти');
  const loginForm = el('form', { novalidate: true, testid: 'login-form' }, loginEmail, loginPassword, loginBtn);

  loginForm.addEventListener('submit', (e) => {
    e.preventDefault();
    error.show();
    const { email, password } = formValues(loginForm);
    const ok = validate([
      [loginEmail, () => emailError(email.trim())],
      [loginPassword, () => (password ? '' : 'Введите пароль')],
    ]);
    if (!ok) return;
    busy(loginBtn, async () => {
      try {
        await login(email.trim(), password);
        location.hash = '#/feed';
      } catch (err) { error.show(err); }
    });
  });

  // --- регистрация ---
  const birthDate = dateField('birth_date');
  const regEmail = field('Email', el('input', { name: 'email', type: 'email', autocomplete: 'email', inputmode: 'email', placeholder: 'name@mail.ru', testid: 'reg-email' }));
  const regPassword = field('Пароль', passwordInput('password', 'new-password', 'reg-password'), { hint: 'От 8 до 64 символов' });
  const regBirth = field('Дата рождения', birthDate, { hint: 'Сервис только для совершеннолетних (18+)' });
  const consent = el('input', { name: 'consent', type: 'checkbox', testid: 'reg-consent' });
  const regConsent = field('', el('label', { class: 'check' }, consent, el('span', {}, 'Я даю согласие на обработку персональных данных')));
  const regBtn = el('button', { type: 'submit', class: 'btn block', testid: 'reg-submit' }, 'Создать аккаунт');
  const registerForm = el('form', { hidden: true, novalidate: true, testid: 'register-form' }, regEmail, regPassword, regBirth, regConsent, regBtn);

  registerForm.addEventListener('submit', (e) => {
    e.preventDefault();
    error.show();
    const data = formValues(registerForm);
    const ok = validate([
      [regEmail, () => emailError(data.email.trim())],
      [regPassword, () => {
        if (!data.password) return 'Придумайте пароль';
        if (data.password.length < 8) return 'Пароль должен быть не короче 8 символов';
        if (data.password.length > 64) return 'Пароль должен быть не длиннее 64 символов';
        return '';
      }],
      [regBirth, () => birthDate.validate()],
      [regConsent, () => (consent.checked ? '' : 'Без согласия на обработку персональных данных регистрация невозможна')],
    ]);
    if (!ok) return;
    busy(regBtn, async () => {
      try {
        await post('/auth/register', { email: data.email.trim(), password: data.password, birth_date: data.birth_date, consent: true });
        await login(data.email.trim(), data.password);
        // Подставим дату рождения в форму анкеты, чтобы не вводить её повторно
        try { sessionStorage.setItem('pending_birth_date', data.birth_date); } catch { /* хранилище недоступно */ }
        location.hash = '#/profile';
      } catch (err) {
        const shown = applyFieldErrors(err, { email: regEmail, password: regPassword, birth_date: regBirth, consent: regConsent });
        if (!shown) error.show(err);
      }
    });
  });

  // --- переключение вкладок ---
  const loginTab = el('button', { type: 'button', role: 'tab', testid: 'tab-login' }, 'Вход');
  const registerTab = el('button', { type: 'button', role: 'tab', testid: 'tab-register' }, 'Регистрация');
  function switchTo(mode) {
    loginForm.hidden = mode !== 'login';
    registerForm.hidden = mode !== 'register';
    loginTab.classList.toggle('on', mode === 'login');
    registerTab.classList.toggle('on', mode === 'register');
    loginTab.setAttribute('aria-selected', String(mode === 'login'));
    registerTab.setAttribute('aria-selected', String(mode === 'register'));
    error.show();
  }
  loginTab.addEventListener('click', () => switchTo('login'));
  registerTab.addEventListener('click', () => switchTo('register'));
  switchTo('login');

  const feature = (name, title, text) => el('li', {}, el('span', { class: 'feature-icon' }, icon(name, { size: 20 })),
    el('div', {}, el('b', {}, title), el('span', {}, text)));

  app.replaceChildren(el('div', { class: 'auth' },
    el('section', { class: 'auth-hero' },
      el('div', { class: 'auth-hero-inner' },
        el('h1', {}, 'Находите тех, с кем действительно по пути'),
        el('p', {}, 'Affinity подбирает людей по анкете и короткому тесту на совместимость. Взаимная симпатия открывает чат.'),
        el('ul', { class: 'features' },
          feature('target', 'Совместимость в процентах', 'Десять вопросов о жизни — и видно, насколько вы похожи'),
          feature('star', 'Супер-лайк с сообщением', 'Его увидят сразу, ещё до взаимной симпатии'),
          feature('message', 'Живой чат', 'Сообщения приходят мгновенно, видно, когда собеседник печатает'),
          feature('shield', 'Только 18+', 'Жалобы, блокировки и полное удаление данных по запросу')))),
    el('section', { class: 'auth-panel' },
      el('div', { class: 'card auth-card' },
        el('h2', {}, 'Добро пожаловать'),
        el('p', { class: 'muted' }, 'Войдите или создайте аккаунт — это займёт минуту.'),
        el('div', { class: 'segmented', role: 'tablist' }, loginTab, registerTab),
        loginForm, registerForm, error))));
}
