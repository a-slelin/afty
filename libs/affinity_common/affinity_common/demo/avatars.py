"""SVG-«фото» для демо-анкет: градиент, узор и инициал. Без внешних зависимостей."""

import hashlib
from xml.sax.saxutils import escape

_PALETTES = [
    ("#6c5ce7", "#a29bfe"), ("#e17055", "#fab1a0"), ("#00b894", "#55efc4"), ("#0984e3", "#74b9ff"),
    ("#d63031", "#ff7675"), ("#e84393", "#fd79a8"), ("#2d3436", "#636e72"), ("#fdcb6e", "#ffeaa7"),
    ("#00cec9", "#81ecec"), ("#6d214f", "#b33771"), ("#218c74", "#33d9b2"), ("#2c2c54", "#706fd3"),
]


def avatar_svg(name: str, variant: int) -> str:
    """Портретная картинка 600x800. variant меняет цвета и узор (у одного человека до 3 фото)."""
    digest = hashlib.sha256(f"{name}:{variant}".encode()).digest()
    start, end = _PALETTES[digest[0] % len(_PALETTES)]
    pattern = digest[1] % 3
    initial = escape(name[:1].upper())
    label = escape(name)

    shapes = []
    if pattern == 0:  # круги
        for i in range(6):
            cx, cy, r = 80 + digest[2 + i] * 2, 60 + digest[8 + i] * 3, 30 + digest[14 + i] % 90
            shapes.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#fff" opacity="0.12"/>')
    elif pattern == 1:  # волны
        for i in range(5):
            y = 150 + i * 130
            shapes.append(
                f'<path d="M0 {y} Q150 {y - 60} 300 {y} T600 {y}" stroke="#fff" stroke-width="18" '
                f'fill="none" opacity="0.13"/>'
            )
    else:  # горы
        shapes.append('<path d="M0 800 L180 430 L300 600 L430 360 L600 650 L600 800 Z" fill="#fff" opacity="0.15"/>')
        shapes.append('<circle cx="470" cy="170" r="70" fill="#fff" opacity="0.2"/>')

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="600" height="800" viewBox="0 0 600 800">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="{start}"/><stop offset="1" stop-color="{end}"/></linearGradient></defs>
<rect width="600" height="800" fill="url(#g)"/>
{''.join(shapes)}
<circle cx="300" cy="330" r="150" fill="#fff" opacity="0.25"/>
<text x="300" y="385" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="170" font-weight="700"
 fill="#fff" text-anchor="middle">{initial}</text>
<text x="300" y="700" font-family="Segoe UI, Roboto, Arial, sans-serif" font-size="46" fill="#fff"
 opacity="0.85" text-anchor="middle">{label}</text>
</svg>
"""



def avatar_jpeg(name: str, variant: int) -> bytes:
    """JPEG-версия демо-аватара. Без сетевых запросов и новых зависимостей."""
    from io import BytesIO
    from pathlib import Path
    from zipfile import ZipFile

    key = hashlib.sha256(f"{name}:{variant}".encode()).hexdigest() + ".jpg"
    with ZipFile(Path(__file__).with_name("avatars_jpeg.zip")) as assets:
        if key in assets.namelist():
            return assets.read(key)
    # Новые демо-имена, которых ещё нет в наборе, получают растровую заглушку.
    from PIL import Image, ImageDraw, ImageOps

    digest = hashlib.sha256(f"{name}:{variant}".encode()).digest()
    start, end = _PALETTES[digest[0] % len(_PALETTES)]
    image = ImageOps.colorize(Image.linear_gradient("L").resize((600, 800)), start, end).convert("RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    for i in range(6):
        cx, cy, radius = 80 + digest[2 + i] * 2, 60 + digest[8 + i] * 3, 30 + digest[14 + i] % 90
        draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), fill=(255, 255, 255, 30))
    draw.ellipse((225, 180, 375, 330), fill=(255, 255, 255, 130))
    draw.rounded_rectangle((140, 350, 460, 610), radius=120, fill=(255, 255, 255, 100))
    buffer = BytesIO()
    image.save(buffer, "JPEG", quality=85, optimize=True)
    return buffer.getvalue()
