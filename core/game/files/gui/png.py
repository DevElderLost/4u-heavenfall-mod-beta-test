"""Minimal PNG reader and writer (any non-interlaced PNG in, 8-bit RGBA out), so icons need no image library.

Pixels are RGBA bytes, row by row from the top-left corner.
"""

import struct
import zlib
from collections.abc import Iterable, Iterator
from typing import BinaryIO

SIGNATURE = b"\x89PNG\r\n\x1a\n"
# Colour type -> (channels, allowed bit depths): grey, RGB, palette, grey + alpha, RGBA.
COLOUR_TYPES = {0: (1, (1, 2, 4, 8, 16)), 2: (3, (8, 16)), 3: (1, (1, 2, 4, 8)), 4: (2, (8, 16)), 6: (4, (8, 16))}


class PngFormatError(ValueError):
    pass


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def write_png(width: int, height: int, rgba: bytes) -> bytes:
    if len(rgba) != width * height * 4:
        raise PngFormatError(f"{len(rgba)} bytes for a {width}x{height} RGBA image")
    stride = width * 4
    raw = b"".join(b"\0" + rgba[y * stride:(y + 1) * stride] for y in range(height))
    return (SIGNATURE + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def _unfiltered(kind: int, row: bytearray, prev: bytearray, bpp: int, stride: int) -> bytearray:
    """A row of `stride` bytes with its filter undone (PNG's five: none, sub, up, average, Paeth), `prev` the row
    above undone. Each filter has its own loop: one loop working out all five for every byte was most of a picture's
    time. A row cut short (the data ends early) raises IndexError, as that loop did."""
    if len(row) < stride:
        raise IndexError(f"a PNG row of {len(row)} bytes, not {stride}")
    if kind == 0:
        return row
    if kind == 1:
        for i in range(bpp, stride):
            row[i] = (row[i] + row[i - bpp]) & 0xFF
    elif kind == 2:
        return bytearray((a + b) & 0xFF for a, b in zip(row, prev))
    elif kind == 3:
        for i in range(stride):
            row[i] = (row[i] + ((row[i - bpp] if i >= bpp else 0) + prev[i]) // 2) & 0xFF
    elif kind == 4:
        for i in range(min(bpp, stride)):
            row[i] = (row[i] + prev[i]) & 0xFF        # Paeth with no left neighbours is the byte above
        for i in range(bpp, stride):
            row[i] = (row[i] + _paeth(row[i - bpp], prev[i], prev[i - bpp])) & 0xFF
    else:
        raise IndexError(f"PNG filter type {kind}")
    return row


def _opaque(rgb: bytearray, width: int) -> bytes:
    """8-bit RGB samples as RGBA, alpha 255."""
    out = bytearray(b"\xff" * (4 * width))
    for channel in range(3):
        out[channel::4] = rgb[channel::3]
    return bytes(out)


def _samples(row: bytes, depth: int, count: int) -> list[int]:
    """`count` samples of a row (1, 2, 4, 8 or 16 bits each, 16 bits keep their high byte)."""
    if depth == 8:
        return list(row[:count])
    if depth == 16:
        return list(row[0:2 * count:2])
    per_byte, mask = 8 // depth, (1 << depth) - 1
    return [(row[i // per_byte] >> (8 - depth * (i % per_byte + 1))) & mask for i in range(count)]


def read_png(data: bytes) -> tuple[int, int, bytes]:
    """(width, height, RGBA bytes) of a PNG: greyscale, RGB, palette, with or without alpha or tRNS, 1 to 16
    bits per sample, not interlaced (what image editors write by default)."""
    width, height, rows = png_rows(data, whole=True)
    return width, height, b"".join(rows)


# The most bytes inflated at once while reading row by row: a run of transparent rows compresses a thousandfold.
INFLATE_STEP = 1 << 20


def _inflated(chunks: list[bytes], whole: bool) -> Iterator[bytes]:
    """The zlib stream split over `chunks`, inflated a piece at a time. `whole`: a stream that ends early raises as
    zlib.decompress does (a reader that stops at the rows it needs never reaches that check)."""
    stream = zlib.decompressobj()
    for chunk in chunks:
        while chunk:
            out = stream.decompress(chunk, INFLATE_STEP)
            chunk = stream.unconsumed_tail
            if out:
                yield out
            if stream.eof:
                return
    tail = stream.flush()
    if tail:
        yield tail
    if whole and not stream.eof:
        raise zlib.error("Error -5 while decompressing data: incomplete or truncated stream")


def png_rows(data: bytes, whole: bool = False) -> tuple[int, int, Iterator[bytes]]:
    """(width, height, its rows): `read_png`'s pixels one row of RGBA bytes at a time, from the top of the file,
    inflated and decoded only as they are asked for, so a big picture never sits in memory whole and a reader that
    needs its first rows stops there. The header is checked at once; a row's error comes with that row. `whole`: the
    stream must also end where the rows do (read_png)."""
    if not data.startswith(SIGNATURE):
        raise PngFormatError("not a PNG file")
    pos, header, idat, palette, trns = len(SIGNATURE), None, [], b"", b""
    while pos + 8 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, pos)
        body = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
        pos += 12 + length
    if header is None:
        raise PngFormatError("no IHDR chunk")
    width, height, depth, colour, _, _, interlace = header
    if colour not in COLOUR_TYPES or depth not in COLOUR_TYPES[colour][1]:
        raise PngFormatError(f"unsupported PNG (colour type {colour}, {depth} bits)")
    if interlace:
        raise PngFormatError("interlaced PNGs are not supported: save it without interlacing")
    if colour == 3 and not palette:
        raise PngFormatError("palette PNG without a palette")
    return width, height, _rows(_inflated(idat, whole), width, height, depth, colour, palette, trns)


def _rows(inflated: Iterator[bytes], width: int, height: int, depth: int, colour: int, palette: bytes,
          trns: bytes) -> Iterator[bytes]:
    channels = COLOUR_TYPES[colour][0]
    bpp = max(1, channels * depth // 8)                 # bytes per pixel for the filters
    stride = (width * channels * depth + 7) // 8
    scale = 255 // ((1 << depth) - 1) if depth < 8 else 1  # greyscale sample -> 0..255
    key = struct.unpack(f">{len(trns) // 2}H", trns) if colour in (0, 2) and trns else None
    prev = bytearray(stride)
    buffer, at = b"", 0
    for _ in range(height):
        while len(buffer) - at < stride + 1:
            piece = next(inflated, None)
            if piece is None:
                break
            buffer, at = buffer[at:] + piece, 0
        kind = buffer[at]                               # no byte left: IndexError, as a short stream always gave
        row = _unfiltered(kind, bytearray(buffer[at + 1:at + stride + 1]), prev, bpp, stride)
        at += stride + 1
        prev = row
        if key is None and depth == 8 and colour in (2, 6):   # the bytes are the pixels already (RGB: alpha added)
            yield bytes(row) if colour == 6 else _opaque(row, width)
            continue
        if key is not None:  # a colour key compares full samples, before 16 bits are cut to 8
            full = (_samples(row, depth, width * channels) if depth < 16
                    else list(struct.unpack(f">{width * channels}H", row)))
        values = _samples(row, depth, width * channels)
        pixels = bytearray()
        for x in range(width):
            v = values[x * channels:(x + 1) * channels]
            if colour == 3:
                index = v[0]
                rgb = palette[3 * index:3 * index + 3]
                alpha = trns[index] if index < len(trns) else 255
            elif colour in (0, 4):
                grey = v[0] * scale
                rgb, alpha = bytes((grey,) * 3), v[1] if colour == 4 else 255
            else:
                rgb, alpha = bytes(v[:3]), v[3] if colour == 6 else 255
            if key is not None and tuple(full[x * channels:(x + 1) * channels]) == key[:channels]:
                alpha = 0
            pixels += rgb + bytes((alpha,))
        yield bytes(pixels)
    for _ in inflated:          # read_png's stream must end too (`whole`); a partial reader never gets here
        pass


def write_png_rows(target: BinaryIO, width: int, height: int, rows: Iterable[bytes], level: int = 9) -> None:
    """`write_png` of `height` RGBA rows given one at a time, written to `target` as they come: a big picture is never
    in memory whole."""
    stride = width * 4
    target.write(SIGNATURE + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)))
    stream, count = zlib.compressobj(level), 0
    pending = bytearray()
    for row in rows:
        if len(row) != stride:
            raise PngFormatError(f"a row of {len(row)} bytes in a {width}x{height} RGBA image")
        pending += stream.compress(b"\0" + row)
        count += 1
        if len(pending) >= INFLATE_STEP:
            target.write(_chunk(b"IDAT", bytes(pending)))
            pending.clear()
    if count != height:
        raise PngFormatError(f"{count} rows for a {width}x{height} RGBA image")
    pending += stream.flush()
    target.write(_chunk(b"IDAT", bytes(pending)) + _chunk(b"IEND", b""))
