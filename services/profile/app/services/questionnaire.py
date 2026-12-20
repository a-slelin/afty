"""Мини-тест на совместимость: ответы по шкале из 5 вариантов («да» … «нет»).

Каждый ответ кодируется «термометром» из 4 бит (значение v -> v единиц), и все ответы
складываются в одну битовую маску в Redis. Расстояние Хэмминга между масками равно сумме
|a_i - b_i| по вопросам, поэтому «да» и «скорее да» почти совпадают, а «да» и «нет» — нет.
"""

QUESTIONS: list[dict] = [
    {"id": 1, "text": "Вы скорее «сова», чем «жаворонок»?"},
    {"id": 2, "text": "Любите активный отдых больше, чем отдых дома?"},
    {"id": 3, "text": "Хотите в будущем детей?"},
    {"id": 4, "text": "Вы относитесь к курению спокойно?"},
    {"id": 5, "text": "Любите путешествовать?"},
    {"id": 6, "text": "Домашние животные — это обязательно?"},
    {"id": 7, "text": "Предпочитаете шумные компании уютным встречам вдвоём?"},
    {"id": 8, "text": "Спорт — важная часть вашей жизни?"},
    {"id": 9, "text": "Готовы к переезду в другой город?"},
    {"id": 10, "text": "Ищете серьёзные отношения?"},
]

# Шкала ответа: значение -> подпись
SCALE: list[dict] = [
    {"value": 4, "label": "Да"},
    {"value": 3, "label": "Скорее да"},
    {"value": 2, "label": "Нейтрально"},
    {"value": 1, "label": "Скорее нет"},
    {"value": 0, "label": "Нет"},
]
MAX_ANSWER = 4

QUESTION_IDS: list[int] = [q["id"] for q in QUESTIONS]


def to_bitmask(answers: dict[int, int]) -> int:
    """Вопрос с индексом i занимает биты [4i, 4i+4); ответ v даёт v младших единиц."""
    mask = 0
    for index, question_id in enumerate(QUESTION_IDS):
        value = answers.get(question_id, 0)
        mask |= ((1 << value) - 1) << (index * MAX_ANSWER)
    return mask


def compatibility_percent(mask_a: int, mask_b: int) -> int:
    hamming = bin(mask_a ^ mask_b).count("1")
    return round((1 - hamming / (MAX_ANSWER * len(QUESTION_IDS))) * 100)
