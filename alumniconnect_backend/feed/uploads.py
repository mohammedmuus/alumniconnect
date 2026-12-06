import io
import struct
import warnings

from django.core.files.base import ContentFile
from django.utils.text import get_valid_filename
from PIL import Image, ImageOps, UnidentifiedImageError

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

MAX_FILES = 10
MAX_VIDEO_SECONDS = 120
MB = 1024 * 1024
TYPES = {
    "jpg": "image", "jpeg": "image", "png": "image", "webp": "image", "heic": "image", "heif": "image",
    "mp4": "video", "mov": "video", "m4v": "video",
    "pdf": "file",
}
LIMITS = {"image": 10 * MB, "video": 60 * MB, "file": 10 * MB}
LIMIT_TEXT = {"image": "10 MB", "video": "60 MB", "file": "10 MB"}
LONGEST_SIDE = 2560


class UploadError(Exception):
    pass


def _clean_name(name):
    base = get_valid_filename(name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]) or "file"
    return base[-100:]


# ─────────────────────────────────────────────────────────────
# PHOTOS
# Every photo is redrawn by Pillow: this drops hidden data and the
# location the phone wrote into it, turns iPhone HEIC into JPEG and
# keeps large photos to a size that loads quickly.
# ─────────────────────────────────────────────────────────────
def _image(upload, name):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(upload)
            img.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, SyntaxError, ValueError):
        raise UploadError(f"{name} is not a photo we can open.")
    img = ImageOps.exif_transpose(img)
    img.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
    keep_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    out = io.BytesIO()
    if keep_alpha:
        img.convert("RGBA").save(out, "PNG", optimize=True)
        ext, ctype = "png", "image/png"
    else:
        img.convert("RGB").save(out, "JPEG", quality=90, optimize=True, progressive=True)
        ext, ctype = "jpg", "image/jpeg"
    stem = name.rsplit(".", 1)[0]
    return {"kind": "image", "content": ContentFile(out.getvalue(), name=f"photo.{ext}"), "name": f"{stem}.{ext}",
            "content_type": ctype, "width": img.width, "height": img.height}


# ─────────────────────────────────────────────────────────────
# VIDEOS
# The length is read from the MP4 header so a video longer than two
# minutes is refused without any extra software on the server.
# ─────────────────────────────────────────────────────────────
def _boxes(fh, start, end):
    pos = start
    while pos + 8 <= end:
        fh.seek(pos)
        head = fh.read(8)
        if len(head) < 8:
            return
        size, kind = struct.unpack(">I4s", head)
        header = 8
        if size == 1:
            size = struct.unpack(">Q", fh.read(8))[0]
            header = 16
        elif size == 0:
            size = end - pos
        if size < header:
            return
        yield kind, pos + header, pos + size
        pos += size


def mp4_seconds(fh):
    fh.seek(0, 2)
    end = fh.tell()
    for kind, body, box_end in _boxes(fh, 0, end):
        if kind != b"moov":
            continue
        for inner, ibody, _ in _boxes(fh, body, box_end):
            if inner != b"mvhd":
                continue
            fh.seek(ibody)
            version = fh.read(1)[0]
            fh.seek(ibody + (20 if version == 1 else 12))
            if version == 1:
                scale, duration = struct.unpack(">IQ", fh.read(12))
            else:
                scale, duration = struct.unpack(">II", fh.read(8))
            return duration / scale if scale else None
    return None


def _video(upload, name):
    upload.seek(0)
    head = upload.read(12)
    if len(head) < 12 or head[4:8] != b"ftyp":
        raise UploadError(f"{name} is not an MP4 or MOV video.")
    try:
        seconds = mp4_seconds(upload)
    except (struct.error, IndexError, OSError):
        seconds = None
    if seconds is None:
        raise UploadError(f"We could not read the length of {name}. Save it again as MP4 and try once more.")
    if seconds > MAX_VIDEO_SECONDS + 1:
        raise UploadError(f"{name} is longer than 2 minutes.")
    from .faststart import faststart

    # The index goes first, so the video plays at once while it streams.
    return {"kind": "video", "content": faststart(upload), "name": name, "content_type": "video/mp4", "seconds": round(seconds)}


def _pdf(upload, name):
    upload.seek(0)
    if not upload.read(5).startswith(b"%PDF-"):
        raise UploadError(f"{name} is not a PDF file.")
    upload.seek(0)
    return {"kind": "file", "content": upload, "name": name, "content_type": "application/pdf"}


def check(upload):
    """Checks one uploaded file and returns what PostMedia needs, or raises UploadError."""
    name = _clean_name(upload.name)
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    kind = TYPES.get(ext)
    if not kind:
        raise UploadError(f"{name} is not a photo, video (MP4 or MOV) or PDF file.")
    if upload.size > LIMITS[kind]:
        raise UploadError(f"{name} is larger than {LIMIT_TEXT[kind]}.")
    if kind == "image":
        data = _image(upload, name)
    elif kind == "video":
        data = _video(upload, name)
    else:
        data = _pdf(upload, name)
    data["size"] = data["content"].size
    return data
