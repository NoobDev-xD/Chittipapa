import os
import textwrap
from io import BytesIO

import aiohttp
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from config import YOUTUBE_IMG_URL

# Custom thumbnail background (nee photo)
CUSTOM_THUMB = "ShrutixMusic/assets/thumb.jpg"

_SOURCES = ("maxresdefault", "sddefault", "hqdefault", "mqdefault")
_MIN_WIDTH = 300
_BAR_LIMIT = 24


def _trim_bars(image):
    width, height = image.size
    bar = int(height * 0.125)
    if bar < 1:
        return image, False
    top = image.crop((0, 0, width, bar)).convert("L").getextrema()[1]
    bottom = image.crop((0, height - bar, width, height)).convert("L").getextrema()[1]
    if top < _BAR_LIMIT and bottom < _BAR_LIMIT:
        return image.crop((0, bar, width, height - bar)), True
    return image, False


async def _fetch(session, videoid, name):
    url = f"https://i.ytimg.com/vi/{videoid}/{name}.jpg"
    try:
        async with session.get(url) as resp:
            if resp.status != 200:
                return None
            raw = await resp.read()
    except Exception:
        return None
    try:
        image = Image.open(BytesIO(raw))
        image.load()
    except Exception:
        return None
    if image.width < _MIN_WIDTH:
        return None
    return raw, image


def _get_font(size: int):
    """Try assets fonts first, then system fonts."""
    candidates = [
        "ShrutixMusic/assets/font.ttf",
        "ShrutixMusic/assets/font2.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _fit_text(draw, text, font, max_width):
    """Reduce font size until text fits in max_width."""
    size = font.size
    while size > 18:
        font = _get_font(size)
        bbox = draw.textbbox((0, 0), text, font=font)
        if bbox[2] - bbox[0] <= max_width:
            return font
        size -= 2
    return _get_font(18)


def _create_custom_thumb(title: str, videoid: str) -> str:
    """
    Custom thumbnail:
    - Background = nee birthday photo
    - Bottom dark box lo song name perfect ga
    """
    path = f"cache/{videoid}.jpg"
    os.makedirs("cache", exist_ok=True)

    if not os.path.isfile(CUSTOM_THUMB):
        return None

    # Load base image
    base = Image.open(CUSTOM_THUMB).convert("RGB")
    W, H = base.size  # 1672 x 941

    # Target size (Telegram friendly)
    TARGET_W, TARGET_H = 1280, 720
    base = base.resize((TARGET_W, TARGET_H), Image.LANCZOS)
    W, H = TARGET_W, TARGET_H

    draw = ImageDraw.Draw(base)

    # ========== BOTTOM BOX (song name area) ==========
    # Box dimensions (bottom center)
    box_margin_x = 80
    box_height = 90
    box_y = H - box_height - 25          # 25px from bottom
    box_x1 = box_margin_x
    box_x2 = W - box_margin_x
    box_y1 = box_y
    box_y2 = box_y + box_height

    # Semi-transparent dark rounded box
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(overlay)

    # Dark pink/black gradient-ish box
    overlay_draw.rounded_rectangle(
        [box_x1, box_y1, box_x2, box_y2],
        radius=25,
        fill=(20, 0, 30, 210),           # dark purple-black
    )
    # Thin glowing border
    overlay_draw.rounded_rectangle(
        [box_x1, box_y1, box_x2, box_y2],
        radius=25,
        outline=(255, 80, 180, 180),
        width=3,
    )

    base = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(base)

    # ========== SONG TITLE ==========
    title = title.strip()
    if len(title) > 55:
        title = title[:52] + "..."

    # Font size based on length
    if len(title) <= 25:
        font_size = 42
    elif len(title) <= 40:
        font_size = 34
    else:
        font_size = 28

    font = _get_font(font_size)
    font = _fit_text(draw, title, font, max_width=(box_x2 - box_x1 - 60))

    # Center the text inside the box
    bbox = draw.textbbox((0, 0), title, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]

    text_x = (W - text_w) // 2
    text_y = box_y1 + (box_height - text_h) // 2 - 4

    # Soft shadow for readability
    shadow_offset = 2
    draw.text(
        (text_x + shadow_offset, text_y + shadow_offset),
        title,
        font=font,
        fill=(0, 0, 0),
    )
    # Main text (bright white-pink)
    draw.text(
        (text_x, text_y),
        title,
        font=font,
        fill=(255, 240, 255),
    )

    # Save
    base.save(path, "JPEG", quality=95)
    return path


async def get_thumb(videoid, title: str = None):
    """
    Main function.
    title istha → custom thumbnail with song name
    title lekapothe → normal YouTube thumb
    """
    path = f"cache/{videoid}.jpg"

    # Already cached
    if os.path.isfile(path) and os.path.getsize(path) > 0:
        return path

    # Custom thumbnail with song name (preferred)
    if title and os.path.isfile(CUSTOM_THUMB):
        try:
            result = _create_custom_thumb(title, videoid)
            if result:
                return result
        except Exception:
            pass

    # Fallback → normal YouTube thumbnail
    try:
        os.makedirs("cache", exist_ok=True)
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for name in _SOURCES:
                got = await _fetch(session, videoid, name)
                if not got:
                    continue
                raw, image = got
                image, trimmed = _trim_bars(image)
                if trimmed:
                    image.convert("RGB").save(path, "JPEG", quality=95)
                else:
                    with open(path, "wb") as f:
                        f.write(raw)
                return path
    except Exception:
        pass

    return YOUTUBE_IMG_URL
