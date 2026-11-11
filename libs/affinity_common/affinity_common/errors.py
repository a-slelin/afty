"""Единый формат ошибок API: {"error": <код>, "detail": <описание на русском>}."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Ошибка бизнес-логики, превращается в JSON-ответ {"error": code, "detail": message}."""

    def __init__(self, status_code: int, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.status_code = status_code
        self.code = code
        self.detail = detail or code


class NotFound(AppError):
    def __init__(self, detail: str = "Не найдено") -> None:
        super().__init__(404, "not_found", detail)


class Conflict(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(409, "conflict", detail)


class BadRequest(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(400, "bad_request", detail)


class Forbidden(AppError):
    def __init__(self, detail: str = "Доступ запрещён") -> None:
        super().__init__(403, "forbidden", detail)


class Unauthorized(AppError):
    def __init__(self, detail: str = "Требуется авторизация") -> None:
        super().__init__(401, "unauthorized", detail)


class TooManyRequests(AppError):
    def __init__(self, detail: str = "Слишком много запросов") -> None:
        super().__init__(429, "too_many_requests", detail)


class ServiceUnavailable(AppError):
    def __init__(self, detail: str = "Зависимый сервис недоступен") -> None:
        super().__init__(503, "service_unavailable", detail)


# --- перевод ошибок валидации pydantic на русский ---

FIELD_LABELS = {
    "email": "Email",
    "password": "Пароль",
    "birth_date": "Дата рождения",
    "consent": "Согласие на обработку персональных данных",
    "refresh_token": "Refresh-токен",
    "display_name": "Имя",
    "gender": "Пол",
    "city": "Город",
    "bio": "О себе",
    "interests": "Интересы",
    "looking_for": "Что ищу",
    "min_age": "Минимальный возраст",
    "max_age": "Максимальный возраст",
    "is_hidden": "Скрытие анкеты",
    "answers": "Ответы теста",
    "answer": "Ответ",
    "question_id": "Номер вопроса",
    "file": "Файл",
    "to_user": "Пользователь",
    "user_id": "Пользователь",
    "target_id": "Пользователь",
    "is_super": "Супер-лайк",
    "message": "Сообщение",
    "text": "Сообщение",
    "reason": "Причина",
    "limit": "Параметр limit",
    "offset": "Параметр offset",
    "before": "Параметр before",
    "status": "Параметр status",
    "banned": "Параметр banned",
}

_HTTP_DETAILS = {
    400: ("bad_request", "Некорректный запрос"),
    401: ("unauthorized", "Требуется авторизация"),
    403: ("forbidden", "Доступ запрещён"),
    404: ("not_found", "Не найдено"),
    405: ("method_not_allowed", "Метод не поддерживается"),
    413: ("payload_too_large", "Слишком большой запрос"),
    415: ("unsupported_media_type", "Неподдерживаемый тип содержимого"),
    429: ("too_many_requests", "Слишком много запросов"),
}


def _genitive(n: int, one: str, many: str) -> str:
    """Родительный падеж после «не длиннее / не более»: 1 символа, 21 символа, 5 символов."""
    return one if n % 10 == 1 and n % 100 != 11 else many


def _chars(n: int) -> str:
    return f"{n} {_genitive(n, 'символа', 'символов')}"


def _items(n: int) -> str:
    return f"{n} {_genitive(n, 'элемента', 'элементов')}"


def _translate(error: dict[str, Any]) -> tuple[str, bool]:
    """Русский текст ошибки и признак «сообщение самодостаточно» (не нужно имя поля)."""
    kind = str(error.get("type", ""))
    ctx = error.get("ctx") or {}
    msg = str(error.get("msg", ""))

    if kind == "value_error":
        text = msg.removeprefix("Value error, ")
        if "email" in text.lower() and not any("а" <= ch <= "я" for ch in text.lower()):
            return "некорректный адрес электронной почты", False
        return text, True
    if kind == "missing":
        return "обязательное поле", False
    if kind == "string_too_short":
        if ctx.get("min_length") == 1:
            return "не может быть пустым", False
        return f"не короче {_chars(int(ctx.get('min_length', 0)))}", False
    if kind == "string_too_long":
        return f"не длиннее {_chars(int(ctx.get('max_length', 0)))}", False
    if kind == "too_long":
        return f"не более {_items(int(ctx.get('max_length', 0)))}", False
    if kind == "too_short":
        return f"не менее {_items(int(ctx.get('min_length', 0)))}", False
    if kind == "greater_than_equal":
        return f"не меньше {ctx.get('ge')}", False
    if kind == "less_than_equal":
        return f"не больше {ctx.get('le')}", False
    if kind == "greater_than":
        return f"больше {ctx.get('gt')}", False
    if kind == "less_than":
        return f"меньше {ctx.get('lt')}", False
    if kind.startswith("int_") or kind == "finite_number":
        return "должно быть целым числом", False
    if kind.startswith("float_"):
        return "должно быть числом", False
    if kind.startswith("bool_"):
        return "должно быть true или false", False
    if kind.startswith("uuid_"):
        return "некорректный идентификатор", False
    if kind.startswith("datetime_") or kind == "timezone_aware" or kind == "timezone_naive":
        return "некорректные дата и время", False
    if kind.startswith("date_"):
        return "некорректная дата (ожидается ГГГГ-ММ-ДД)", False
    if kind in {"literal_error", "enum"}:
        return "недопустимое значение", False
    if kind.startswith("string_"):
        return "должно быть строкой", False
    if kind.startswith("list_") or kind in {"tuple_type", "set_type"}:
        return "должно быть списком", False
    if kind in {"dict_type", "model_attributes_type", "model_type", "dataclass_type"}:
        return "должно быть объектом", False
    if kind == "json_invalid":
        return "Некорректный JSON в теле запроса", True
    if kind == "extra_forbidden":
        return "лишнее поле", False
    return "некорректное значение", False


def _field_name(loc: tuple[Any, ...] | list[Any]) -> str:
    parts = [p for p in loc if p not in ("body", "query", "path", "header", "cookie")]
    for part in reversed(parts):
        if isinstance(part, str):
            return part
    return ""


def describe_validation_errors(errors: list[dict[str, Any]]) -> tuple[str, dict[str, str]]:
    """(общее описание, {поле: сообщение}) для списка ошибок pydantic."""
    messages: list[str] = []
    fields: dict[str, str] = {}
    for error in errors:
        text, standalone = _translate(error)
        name = _field_name(error.get("loc", ()))
        if not name and not standalone:
            text = "Тело запроса: " + text
        elif name and not standalone:
            text = f"{FIELD_LABELS.get(name, name)}: {text}"
        if name and name not in fields:
            fields[name] = text
        if text not in messages:
            messages.append(text)
    return "; ".join(messages) or "Некорректные данные", fields


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.code, "detail": exc.detail})

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        detail, fields = describe_validation_errors(list(exc.errors()))
        return JSONResponse(
            status_code=422, content={"error": "validation_error", "detail": detail, "fields": fields}
        )

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code, detail = _HTTP_DETAILS.get(exc.status_code, ("error", f"Ошибка {exc.status_code}"))
        return JSONResponse(
            status_code=exc.status_code, content={"error": code, "detail": detail}, headers=exc.headers
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
        return JSONResponse(
            status_code=500, content={"error": "internal_error", "detail": "Внутренняя ошибка сервера"}
        )
