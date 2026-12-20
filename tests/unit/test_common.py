"""Общая библиотека: возраст 18+, статус «был в сети», перевод ошибок валидации, JWT."""

import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from affinity_common import presence
from affinity_common.errors import AppError, describe_validation_errors
from affinity_common.security import ACCESS, REFRESH, TokenCodec
from affinity_common.validation import age_on, ensure_adult

TZ = "Europe/Moscow"


# --- возраст ---

def years_ago(years: int, shift_days: int = 0) -> date:
    today = date.today()
    try:
        base = today.replace(year=today.year - years)
    except ValueError:  # 29 февраля
        base = today.replace(year=today.year - years, day=28)
    return base + timedelta(days=shift_days)


def test_age_counts_full_years():
    assert age_on(date(2000, 6, 15), date(2018, 6, 14)) == 17
    assert age_on(date(2000, 6, 15), date(2018, 6, 15)) == 18
    assert age_on(date(2000, 2, 29), date(2018, 2, 28)) == 17
    assert age_on(date(2000, 2, 29), date(2018, 3, 1)) == 18








# --- «был в сети» (ФТ-4.5, §3.3: по календарной дате в часовом поясе сервиса) ---

def ts(dt: datetime) -> int:
    return int(dt.timestamp())


def test_presence_statuses():
    now = datetime.now(ZoneInfo(TZ))
    assert presence.status_from_timestamp(ts(now), TZ, online=True) == "online"
    assert presence.status_from_timestamp(ts(now), TZ) == "today"
    assert presence.status_from_timestamp(ts(now - timedelta(days=1)), TZ) == "yesterday"
    assert presence.status_from_timestamp(ts(now - timedelta(days=2)), TZ) == "long_ago"
    assert presence.status_from_timestamp(ts(now - timedelta(days=40)), TZ) == "long_ago"
    assert presence.status_from_timestamp(None, TZ) == "long_ago"




# --- ошибки валидации на русском (НФТ-14) ---

def err(kind, loc, msg="", **ctx):
    return {"type": kind, "loc": loc, "msg": msg, "ctx": ctx}


@pytest.mark.parametrize("error, expected", [
    (err("missing", ("body", "email")), "Email: обязательное поле"),
    (err("string_too_short", ("body", "password"), min_length=8), "Пароль: не короче 8 символов"),
    (err("string_too_long", ("body", "bio"), max_length=500), "О себе: не длиннее 500 символов"),
    (err("string_too_long", ("body", "x"), max_length=1), "x: не длиннее 1 символа"),
    (err("string_too_long", ("body", "x"), max_length=22), "x: не длиннее 22 символов"),
    (err("string_too_short", ("body", "text"), min_length=1), "Сообщение: не может быть пустым"),
    (err("too_long", ("body", "interests"), max_length=10), "Интересы: не более 10 элементов"),
    (err("greater_than_equal", ("body", "min_age"), ge=18), "Минимальный возраст: не меньше 18"),
    (err("less_than_equal", ("body", "answers", 0, "answer"), le=4), "Ответ: не больше 4"),
    (err("literal_error", ("body", "gender")), "Пол: недопустимое значение"),
    (err("uuid_parsing", ("path", "user_id")), "Пользователь: некорректный идентификатор"),
    (err("date_from_datetime_parsing", ("body", "birth_date")), "Дата рождения: некорректная дата (ожидается ГГГГ-ММ-ДД)"),
    (err("int_parsing", ("query", "limit")), "Параметр limit: должно быть целым числом"),
    (err("bool_parsing", ("body", "consent")), "Согласие на обработку персональных данных: должно быть true или false"),
    (err("value_error", ("body", "birth_date"), "Value error, Сервис доступен только с 18 лет"), "Сервис доступен только с 18 лет"),
    (err("value_error", ("body", "email"), "value is not a valid email address: An email address must have an @-sign."),
     "Email: некорректный адрес электронной почты"),
    (err("json_invalid", ("body", 12), "JSON decode error"), "Некорректный JSON в теле запроса"),
    (err("some_future_pydantic_type", ("body", "city")), "Город: некорректное значение"),
])
def test_validation_messages_are_russian(error, expected):
    detail, _ = describe_validation_errors([error])
    assert detail == expected






# --- JWT ---

def test_token_roundtrip_and_type_check():
    codec = TokenCodec("secret-secret-secret-secret-secret", "HS256")
    token, jti = codec.encode("user-1", ACCESS, 900, role="user", scopes=["user"])
    payload = codec.decode(token, ACCESS)
    assert payload["sub"] == "user-1" and payload["jti"] == jti and payload["scopes"] == ["user"]
    assert payload["exp"] - payload["iat"] == 900
    with pytest.raises(AppError) as wrong_type:
        codec.decode(token, REFRESH)
    assert wrong_type.value.status_code == 401 and "тип токена" in wrong_type.value.detail


def test_expired_and_forged_tokens_are_rejected():
    codec = TokenCodec("secret-secret-secret-secret-secret", "HS256")
    expired, _ = codec.encode("user-1", ACCESS, -10)
    with pytest.raises(AppError) as exc:
        codec.decode(expired, ACCESS)
    assert exc.value.status_code == 401 and "истёк" in exc.value.detail
    forged, _ = TokenCodec("another-secret-another-secret-12345", "HS256").encode("user-1", ACCESS, 900)
    with pytest.raises(AppError) as exc:
        codec.decode(forged, ACCESS)
    assert exc.value.status_code == 401 and "Недействительный" in exc.value.detail




def test_demo_avatars_are_jpeg():
    from io import BytesIO

    from PIL import Image
    from affinity_common.demo.avatars import avatar_jpeg

    for name in ("Алиса", "Артём"):
        with Image.open(BytesIO(avatar_jpeg(name, 1))) as photo:
            assert photo.format == "JPEG"
            assert photo.size == (600, 800)
            photo.verify()
