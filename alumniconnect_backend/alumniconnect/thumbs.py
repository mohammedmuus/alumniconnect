"""
Small copies of photos for lists, made the first time they are asked for
and kept next to the original. Lists load the small copy; the full photo
loads only when it is opened. Copies are JPEG, without location data.
"""
import io
import threading

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

# Avatars, cards in lists, photos in the feed and a sharp copy for high
# density phone and laptop screens.
SIZES = {"avatar": 240, "card": 480, "feed": 900, "cover": 1280, "hd": 1600}
_lock = threading.Lock()


def size_for(name):
    return SIZES.get(name or "", 0)


def thumb_name(name, width):
    stem = name.rsplit(".", 1)[0]
    return f"{stem}.w{width}.jpg"


def thumbnail(fieldfile, width):
    """The stored name of a copy at most width pixels wide, or the original's name if it cannot be made."""
    if not fieldfile or not width:
        return fieldfile.name if fieldfile else ""
    storage, name = fieldfile.storage, thumb_name(fieldfile.name, width)
    if storage.exists(name):
        return name
    with _lock:
        if storage.exists(name):
            return name
        try:
            with storage.open(fieldfile.name, "rb") as fh:
                img = Image.open(fh)
                img.load()
        except (FileNotFoundError, UnidentifiedImageError, OSError, ValueError):
            return fieldfile.name
        img = ImageOps.exif_transpose(img)
        if img.width <= width:
            return fieldfile.name
        img.thumbnail((width, width * 4))
        out = io.BytesIO()
        img.convert("RGB").save(out, "JPEG", quality=86 if width >= 900 else 82, optimize=True, progressive=True, subsampling=0 if width >= 1280 else 2)
        storage.save(name, ContentFile(out.getvalue()))
    return name


def thumb_url(fieldfile, width):
    """Public address of a small copy, for photos kept in the public media folder."""
    if not fieldfile:
        return ""
    return fieldfile.storage.url(thumbnail(fieldfile, width))


def remove(fieldfile):
    """Deletes the small copies of a photo that is being deleted."""
    if not fieldfile:
        return
    for width in SIZES.values():
        name = thumb_name(fieldfile.name, width)
        if fieldfile.storage.exists(name):
            fieldfile.storage.delete(name)
