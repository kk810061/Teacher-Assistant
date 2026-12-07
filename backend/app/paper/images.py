"""Basic clean-up of page photos before they are read: upright, RGB, not too large, JPEG."""
from __future__ import annotations

import io

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_PAGES = 10
MAX_SIDE = 2000      # px; enough for handwriting, keeps uploads small


class ImageError(ValueError):
    pass


def _open(data: bytes) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise ImageError("This file isn't a photo the app can read (use JPG or PNG).") from exc
    return ImageOps.exif_transpose(img)  # phones store rotation as a tag, not in the pixels


def _jpeg(img: Image.Image, side: int, quality: int) -> bytes:
    img = img.convert("RGB")
    img.thumbnail((side, side), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=quality, optimize=True)
    return out.getvalue()


def prepare(data: bytes, rotate: int = 0) -> bytes:
    """Photo ready for the model: EXIF-upright, rotated by `rotate` degrees clockwise
    (multiples of 90), long side at most MAX_SIDE px, JPEG."""
    img = _open(data)
    if rotate % 360:
        img = img.rotate(-rotate, expand=True)
    return _jpeg(img, MAX_SIDE, 85)
