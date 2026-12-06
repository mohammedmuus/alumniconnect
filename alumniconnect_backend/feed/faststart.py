"""
Moves the index of an MP4 video (the moov box) in front of the picture
data, so a video starts playing while it is still downloading instead of
after the whole file arrives. Phones often save the index at the end.
Pure Python, no extra software on the server. If anything looks unusual
the original file is kept as it is.
"""
import struct
import tempfile

from django.core.files import File

CONTAINERS = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts", b"dinf", b"udta", b"mvex"}
CHUNK = 1024 * 1024


def _top_boxes(fh, total):
    """[(type, start, size)] for the boxes at the top level of the file."""
    boxes, pos = [], 0
    while pos < total:
        fh.seek(pos)
        head = fh.read(8)
        if len(head) < 8:
            return None
        size, kind = struct.unpack(">I4s", head)
        if size == 1:
            size = struct.unpack(">Q", fh.read(8))[0]
        elif size == 0:
            size = total - pos
        if size < 8 or pos + size > total:
            return None
        boxes.append((kind, pos, size))
        pos += size
    return boxes


def _shift(data, delta):
    """Adds delta to every chunk offset inside a moov box. Returns the new bytes, or None if an offset would overflow."""
    data = bytearray(data)

    def walk(start, end):
        pos = start
        while pos + 8 <= end:
            size, kind = struct.unpack(">I4s", bytes(data[pos:pos + 8]))
            head = 8
            if size == 1:
                size = struct.unpack(">Q", bytes(data[pos + 8:pos + 16]))[0]
                head = 16
            if size < head or pos + size > end:
                return False
            if kind in CONTAINERS:
                if not walk(pos + head, pos + size):
                    return False
            elif kind == b"stco":
                count = struct.unpack(">I", bytes(data[pos + head + 4:pos + head + 8]))[0]
                at = pos + head + 8
                for i in range(count):
                    value = struct.unpack(">I", bytes(data[at + i * 4:at + i * 4 + 4]))[0] + delta
                    if value > 0xFFFFFFFF:
                        return False
                    data[at + i * 4:at + i * 4 + 4] = struct.pack(">I", value)
            elif kind == b"co64":
                count = struct.unpack(">I", bytes(data[pos + head + 4:pos + head + 8]))[0]
                at = pos + head + 8
                for i in range(count):
                    value = struct.unpack(">Q", bytes(data[at + i * 8:at + i * 8 + 8]))[0] + delta
                    data[at + i * 8:at + i * 8 + 8] = struct.pack(">Q", value)
            pos += size
        return True

    return bytes(data) if walk(8 if struct.unpack(">I", bytes(data[:4]))[0] != 1 else 16, len(data)) else None


def faststart(upload):
    """Returns a file with the index first, or the upload itself when no change is needed or possible."""
    try:
        result = _faststart(upload)
    except (OSError, struct.error, ValueError):
        result = upload
    if result is upload:
        upload.seek(0)
    return result


def _faststart(upload):
    upload.seek(0, 2)
    total = upload.tell()
    boxes = _top_boxes(upload, total)
    if not boxes:
        return upload
    kinds = [b[0] for b in boxes]
    if b"moov" not in kinds or b"mdat" not in kinds or kinds.index(b"moov") < kinds.index(b"mdat"):
        return upload
    if kinds.count(b"moov") != 1:
        return upload
    _, moov_at, moov_size = boxes[kinds.index(b"moov")]
    upload.seek(moov_at)
    moov = upload.read(moov_size)
    # Everything after ftyp moves back by the size of moov.
    moved = _shift(moov, moov_size)
    if moved is None:
        return upload
    out = tempfile.TemporaryFile()
    first = boxes[0]
    if first[0] == b"ftyp":
        upload.seek(first[1])
        out.write(upload.read(first[2]))
        rest = boxes[1:]
    else:
        rest = boxes
    out.write(moved)
    for kind, start, size in rest:
        if kind == b"moov":
            continue
        upload.seek(start)
        left = size
        while left:
            block = upload.read(min(CHUNK, left))
            if not block:
                return upload
            out.write(block)
            left -= len(block)
    out.seek(0)
    return File(out, name=getattr(upload, "name", "video.mp4"))
