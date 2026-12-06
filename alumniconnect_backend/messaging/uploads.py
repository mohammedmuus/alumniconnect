import zipfile

from feed.uploads import UploadError, _clean_name, check as check_feed_file

MB = 1024 * 1024
DOCS = {
    "pdf": "application/pdf",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ppt": "application/vnd.ms-powerpoint",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "txt": "text/plain",
    "csv": "text/csv",
}
AUDIO = {"webm": "audio/webm", "ogg": "audio/ogg", "m4a": "audio/mp4", "mp4": "audio/mp4", "mp3": "audio/mpeg", "aac": "audio/aac"}
IMAGES = {"jpg", "jpeg", "png", "webp", "heic", "heif"}
DOC_LIMIT, VOICE_LIMIT = 15 * MB, 10 * MB
MAX_VOICE_SECONDS = 300
OFFICE_PARTS = {"docx": "word/", "xlsx": "xl/", "pptx": "ppt/"}


# ─────────────────────────────────────────────────────────────
# CHAT FILES
# Every file is checked by what is inside it, not only by its name:
# photos are redrawn, Office files must be real Office files and voice
# notes must be real audio, so nothing else slips in with a new name.
# ─────────────────────────────────────────────────────────────
def _head(upload, n=16):
    upload.seek(0)
    data = upload.read(n)
    upload.seek(0)
    return data


def _document(upload, name, ext):
    head = _head(upload, 8)
    if ext == "pdf":
        ok = head.startswith(b"%PDF-")
    elif ext in OFFICE_PARTS:
        ok = head.startswith(b"PK\x03\x04")
        if ok:
            try:
                with zipfile.ZipFile(upload) as z:
                    names = z.namelist()
                ok = "[Content_Types].xml" in names and any(n.startswith(OFFICE_PARTS[ext]) for n in names) and not any(n.lower().endswith(".bin") and "vbaproject" in n.lower() for n in names)
            except zipfile.BadZipFile:
                ok = False
            upload.seek(0)
    elif ext in ("doc", "xls", "ppt"):
        ok = head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    else:
        sample = _head(upload, 4096)
        try:
            sample.decode("utf-8")
            ok = b"\x00" not in sample
        except UnicodeDecodeError:
            ok = False
    if not ok:
        raise UploadError(f"{name} could not be opened as a {ext.upper()} file.")
    return {"kind": "file", "content": upload, "name": name, "content_type": DOCS[ext]}


def _voice(upload, name, ext, seconds):
    head = _head(upload, 12)
    ok = (head.startswith(b"\x1a\x45\xdf\xa3") or head.startswith(b"OggS") or head[4:8] == b"ftyp"
          or head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"\xff\xf1", b"\xff\xf9"))
    if not ok:
        raise UploadError("The voice note could not be read. Please record it again.")
    if seconds is not None and seconds > MAX_VOICE_SECONDS:
        raise UploadError("Voice notes can be up to 5 minutes.")
    ctype = AUDIO[ext]
    if head[4:8] == b"ftyp":
        ctype = "audio/mp4"
    elif head.startswith(b"\x1a\x45\xdf\xa3"):
        ctype = "audio/webm"
    elif head.startswith(b"OggS"):
        ctype = "audio/ogg"
    return {"kind": "voice", "content": upload, "name": name, "content_type": ctype}


def check(upload, voice=False, seconds=None):
    """Checks one chat file. Returns kind, content, name and content type, or raises UploadError."""
    name = _clean_name(upload.name)
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if voice:
        if ext not in AUDIO:
            raise UploadError("The voice note could not be read. Please record it again.")
        if upload.size > VOICE_LIMIT:
            raise UploadError("The voice note is too long.")
        return _voice(upload, name, ext, seconds)
    if ext in IMAGES:
        data = check_feed_file(upload)
        return {"kind": "image", "content": data["content"], "name": data["name"], "content_type": data["content_type"]}
    if ext in DOCS:
        if upload.size > DOC_LIMIT:
            raise UploadError(f"{name} is larger than 15 MB.")
        return _document(upload, name, ext)
    raise UploadError("Send a photo, a document (PDF, Word, Excel, PowerPoint or text) or a voice note.")
