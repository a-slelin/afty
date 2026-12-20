"""Хранение файлов фото на диске (общий volume, который раздаёт шлюз)."""

import io
import uuid
from pathlib import Path

from affinity_common.errors import BadRequest
from PIL import Image, UnidentifiedImageError

# Защита от «бомб» — картинок с гигантским числом пикселей при маленьком файле
Image.MAX_IMAGE_PIXELS = 50_000_000

# формат, определённый Pillow -> расширение файла
_EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


class PhotoStorage:
    def __init__(self, root: str, url_prefix: str, min_width: int, min_height: int) -> None:
        self.root = Path(root)
        self.url_prefix = url_prefix.rstrip("/")
        self.min_width = min_width
        self.min_height = min_height

    def inspect(self, content: bytes) -> str:
        """Проверяет формат и минимальный размер; возвращает расширение файла."""
        try:
            with Image.open(io.BytesIO(content)) as image:
                fmt = image.format
                width, height = image.size
                image.verify()
        except Image.DecompressionBombError as exc:
            raise BadRequest("Слишком большое изображение") from exc
        except (UnidentifiedImageError, OSError, SyntaxError) as exc:
            raise BadRequest("Файл не похож на изображение") from exc
        ext = _EXTENSIONS.get(fmt or "")
        if ext is None:
            raise BadRequest("Допустимы только JPEG, PNG или WebP")
        if width < self.min_width or height < self.min_height:
            raise BadRequest(
                f"Минимальный размер фото — {self.min_width}×{self.min_height} пикселей "
                f"(у вашего фото {width}×{height})"
            )
        return ext

    def save(self, content: bytes) -> str:
        """Проверяет и сохраняет файл, возвращает его публичный URL."""
        ext = self.inspect(content)
        self.root.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}{ext}"
        (self.root / name).write_bytes(content)
        return f"{self.url_prefix}/{name}"

    def delete(self, url: str) -> None:
        name = url.rsplit("/", 1)[-1]
        if name:
            (self.root / name).unlink(missing_ok=True)
