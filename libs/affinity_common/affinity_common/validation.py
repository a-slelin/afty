from datetime import date

MIN_AGE = 18
MAX_AGE = 100


def years_ago(today: date, years: int) -> date:
    try:
        return today.replace(year=today.year - years)
    except ValueError:  # 29 февраля в невисокосном году
        return today.replace(year=today.year - years, day=28)


def age_on(birth_date: date, today: date | None = None) -> int:
    today = today or date.today()
    return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))


def ensure_adult(birth_date: date) -> date:
    """Допустимы даты от 100 до 18 лет назад включительно."""
    today = date.today()
    if birth_date > today:
        raise ValueError("Дата рождения не может быть в будущем")
    if birth_date > years_ago(today, MIN_AGE):
        raise ValueError("Сервис доступен только с 18 лет")
    if birth_date < years_ago(today, MAX_AGE):
        raise ValueError("Возраст не может превышать 100 лет")
    return birth_date
