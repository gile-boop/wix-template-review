"""Set a JPEG or PNG to 72 dpi by changing only its tags. The compressed image data is copied as it is."""
import struct
import zlib

DPI = 72


def _exif(block):
    """EXIF stores its own resolution. Set it too, or some apps would still read the old value."""
    tiff = 6
    order = {b"II": "<", b"MM": ">"}.get(bytes(block[tiff:tiff + 2]))
    if not order:
        return
    start = tiff + struct.unpack_from(order + "I", block, tiff + 4)[0]
    for n in range(struct.unpack_from(order + "H", block, start)[0]):
        entry = start + 2 + 12 * n
        tag, kind = struct.unpack_from(order + "HH", block, entry)
        if tag in (0x011A, 0x011B) and kind == 5:
            struct.pack_into(order + "II", block, tiff + struct.unpack_from(order + "I", block, entry + 8)[0], DPI, 1)
        elif tag == 0x0128 and kind == 3:
            struct.pack_into(order + "H", block, entry + 8, 2)  # inches


def _photoshop(block):
    """Photoshop keeps a third copy, in its resolution resource (0x03ED)."""
    at = len(b"Photoshop 3.0\0")
    while block[at:at + 4] == b"8BIM":
        kind = struct.unpack_from(">H", block, at + 4)[0]
        name = at + 6
        size_at = name + (block[name] + 2) // 2 * 2
        size = struct.unpack_from(">I", block, size_at)[0]
        if kind == 0x03ED and size >= 16:
            struct.pack_into(">IHHIHH", block, size_at + 4, DPI << 16, 1, 1, DPI << 16, 1, 1)
        at = size_at + 4 + (size + 1) // 2 * 2


def jpeg(data):
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    out, at, tagged = [], 2, False
    while True:
        while data[at + 1] == 0xFF:  # fill bytes before a marker
            at += 1
        marker = data[at + 1]
        if data[at] != 0xFF:
            raise ValueError("unreadable JPEG header")
        if marker == 0xDA:
            break
        end = at + 2 + struct.unpack_from(">H", data, at + 2)[0]
        block = bytearray(data[at + 4:end])
        if marker == 0xE0 and block[:5] == b"JFIF\0":
            struct.pack_into(">BHH", block, 7, 1, DPI, DPI)
            tagged = True
        elif marker == 0xE1 and block[:6] == b"Exif\0\0":
            _exif(block)
        elif marker == 0xED and block[:14] == b"Photoshop 3.0\0":
            _photoshop(block)
        out.append(data[at:at + 4] + bytes(block))
        at = end
    if not tagged:
        out.insert(0, b"\xff\xe0" + struct.pack(">H5sBBBHHBB", 16, b"JFIF\0", 1, 1, 1, DPI, DPI, 0, 0))
    return b"\xff\xd8" + b"".join(out) + data[at:]


def png(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    body = b"pHYs" + struct.pack(">IIB", round(DPI / .0254), round(DPI / .0254), 1)
    tag = struct.pack(">I", 9) + body + struct.pack(">I", zlib.crc32(body))
    out, at = [data[:8]], 8
    while at < len(data):
        end = at + 12 + struct.unpack_from(">I", data, at)[0]
        if data[at + 4:at + 8] != b"pHYs":
            out.append(data[at:end])
        if data[at + 4:at + 8] == b"IHDR":
            out.append(tag)
        at = end
    return b"".join(out)
