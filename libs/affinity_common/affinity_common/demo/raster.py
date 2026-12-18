"""JPEG-«фото» заданного размера для демо-данных (нужен Pillow — есть в profile-service).

На картинке подписан её размер, а по краю нарисована рамка — так сразу видно,
как интерфейс обрезает или масштабирует фото нестандартных пропорций.
"""

import hashlib
import io

_PALETTES = [
    ((108, 92, 231), (162, 155, 254)), ((225, 112, 85), (250, 177, 160)), ((0, 184, 148), (85, 239, 196)),
    ((9, 132, 227), (116, 185, 255)), ((232, 67, 147), (253, 121, 168)), ((45, 52, 54), (99, 110, 114)),
]


def photo_jpeg(seed: str, width: int, height: int) -> bytes:
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    digest = hashlib.sha256(seed.encode()).digest()
    start, end = _PALETTES[digest[0] % len(_PALETTES)]
    gradient = Image.linear_gradient("L").rotate(90 * (digest[1] % 4)).resize((width, height))
    image = ImageOps.colorize(gradient, start, end).convert("RGB")
    draw = ImageDraw.Draw(image)

    short = min(width, height)
    for i in range(8):
        r = short * (0.05 + (digest[2 + i] % 20) / 100)
        cx, cy = width * digest[10 + i] / 255, height * digest[18 + i] / 255
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255))
    image = Image.blend(ImageOps.colorize(gradient, start, end).convert("RGB"), image, 0.18)
    draw = ImageDraw.Draw(image)

    # рамка и уголки — видно, где обрезано
    border = max(6, short // 60)
    draw.rectangle((0, 0, width - 1, height - 1), outline=(255, 255, 255), width=border)
    mark = short // 6
    for x, y, dx, dy in ((0, 0, 1, 1), (width - 1, 0, -1, 1), (0, height - 1, 1, -1), (width - 1, height - 1, -1, -1)):
        draw.line((x, y + dy * mark, x, y, x + dx * mark, y), fill=(255, 214, 102), width=border * 2)

    label = f"{width} x {height}"
    font = ImageFont.load_default(size=max(18, short // 9))
    box = draw.textbbox((0, 0), label, font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    pad = th // 2
    x, y = (width - tw) / 2, (height - th) / 2
    draw.rounded_rectangle((x - pad, y - pad, x + tw + pad, y + th + pad * 1.6), radius=pad, fill=(0, 0, 0))
    draw.text((x, y), label, font=font, fill=(255, 255, 255))

    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=82, optimize=True)
    return buffer.getvalue()
