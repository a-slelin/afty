from datetime import date

MIN_AGE = 18


def age_on(birth_date: date, today: date | None = None) -> int:
    today = today or date.today()
    return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))


def ensure_adult(birth_date: date) -> date:
    """Валидатор для pydantic: отказ, если возраст меньше 18."""
    if birth_date > date.today():
        raise ValueError("Дата рождения не может быть в будущем")
    if age_on(birth_date) < MIN_AGE:
        raise ValueError("Сервис доступен только с 18 лет")
    if age_on(birth_date) > 120:
        raise ValueError("Некорректная дата рождения")
    return birth_date
