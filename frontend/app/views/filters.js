// Модальное окно «Фильтры» (предпочтения поиска) для ленты.
import { get, put } from '../api.js';
import { el, formValues } from '../dom.js';
import { busy, cityDropdown, dropdown, errorBox, field, openModal, toast, validate } from '../ui.js';

const GENDER_OPTIONS = [
  { value: 'any', label: 'Любой' },
  { value: 'female', label: 'Женский' },
  { value: 'male', label: 'Мужской' },
];

function ageError(raw) {
  if (raw === '') return 'Укажите возраст';
  const n = Number(raw);
  if (!Number.isInteger(n)) return 'Возраст — целое число';
  if (n < 18) return 'Не меньше 18';
  if (n > 100) return 'Не больше 100';
  return '';
}

export async function openFiltersDialog(onSaved) {
  const pref = await get('/profiles/me/preferences');
  const error = errorBox();
  const minAge = field('Возраст от', el('input', { name: 'min_age', type: 'number', inputmode: 'numeric', min: 18, max: 100, value: pref.min_age, testid: 'filter-min-age' }));
  const maxAge = field('до', el('input', { name: 'max_age', type: 'number', inputmode: 'numeric', min: 18, max: 100, value: pref.max_age, testid: 'filter-max-age' }));
  const gender = field('Пол', dropdown({ name: 'gender', options: GENDER_OPTIONS, value: pref.gender, testid: 'filter-gender' }));
  const city = field('Город', await cityDropdown('city', pref.city || '', { emptyLabel: 'Любой город', placeholder: 'Любой город', testid: 'filter-city' }));
  const submit = el('button', { type: 'submit', class: 'btn', testid: 'filter-apply' }, 'Применить');
  const form = el('form', { novalidate: true },
    el('div', { class: 'grid-2' }, minAge, maxAge),
    gender, city, error,
    el('div', { class: 'modal-actions' },
      el('button', { type: 'button', class: 'btn ghost', onclick: () => dialog.close() }, 'Отмена'),
      submit));
  const dialog = openModal({ title: 'Фильтры', text: 'Кого показывать в ленте', kind: 'brand', iconName: 'sliders', body: form, testid: 'filters-modal' });

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    error.show();
    const data = formValues(form);
    const ok = validate([
      [minAge, () => ageError(data.min_age)],
      [maxAge, () => ageError(data.max_age) || (Number(data.min_age) > Number(data.max_age) ? 'Меньше минимального возраста' : '')],
    ]);
    if (!ok) return;
    busy(submit, async () => {
      try {
        await put('/profiles/me/preferences', {
          min_age: Number(data.min_age), max_age: Number(data.max_age), gender: data.gender, city: data.city || null,
        });
        dialog.close();
        toast('Фильтры применены');
        onSaved();
      } catch (err) { error.show(err); }
    });
  });
  return dialog;
}
