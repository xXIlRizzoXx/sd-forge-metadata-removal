# -*- coding: utf-8 -*-
"""Offline tests for scripts/metadata_stripper.py.

Run from the repository root with the Python of the host web UI (it provides Pillow):
    python -m unittest discover -s tests -v
Nothing is downloaded and nothing is written outside the system temp folder.
"""
from __future__ import annotations

import base64
import contextlib
import copy
import errno
import gc
import gzip
import html
import importlib
import inspect
import io
import os
import random
import re
import shutil
import sqlite3
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import tracemalloc
import types
import unittest
import warnings
import zlib
from unittest import mock

import PIL
from PIL import (Image, ImageChops, ImageDraw, ImageFile, ImageOps, ImageStat, JpegImagePlugin, PngImagePlugin,
                 TiffImagePlugin, features)

import forge_stubs

SECRET = "SECRET-PROMPT-a-red-fox-in-the-snow"
SECRET_B = SECRET.encode()
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# --------------------------------------------------------------------------- helpers
def png_info(**text):
    info = PngImagePlugin.PngInfo()
    for key, value in text.items():
        info.add_text(key, value)
    return info


def gradient(mode="RGB", size=(48, 32)):
    img = Image.new("RGB", size)
    img.putdata([((x * 5) % 256, (y * 7) % 256, (x + y) % 256)
                 for y in range(size[1]) for x in range(size[0])])
    if mode == "RGBA":
        alpha = Image.new("L", size)
        alpha.putdata([(x * 5) % 256 for y in range(size[1]) for x in range(size[0])])
        img.putalpha(alpha)
    return img


def noise(mode="RGB", size=(48, 32), seed=1):
    """A noisy image: unlike a smooth gradient, it changes visibly in a lossy re-encode."""
    rnd = random.Random(seed)
    return Image.frombytes(mode, size, bytes(rnd.randrange(256) for _ in range(size[0] * size[1] * len(mode))))


def exif_bytes(description=SECRET):
    exif = Image.Exif()
    exif[0x010E] = description  # ImageDescription
    exif[0x013B] = "artist-" + description  # Artist
    return exif.tobytes()


def user_comment_exif(text):
    """The EXIF both hosts write into a JPG or WEBP: the infotext as a UTF-16 UserComment."""
    exif = Image.Exif()
    exif[0x8769] = {0x9286: b"UNICODE\0" + text.encode("utf-16-be")}
    return exif.tobytes()


def raw(path):
    with open(path, "rb") as fh:
        return fh.read()


def png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def png_chunks(path):
    """(type, data) of every chunk of a PNG file."""
    data, pos, chunks = raw(path), 8, []
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunks.append((kind, data[pos + 8:pos + 8 + length]))
        pos += 12 + length
    return chunks


def png16_rows(w, h, bytes_per_pixel, interlace, rnd):
    """Random filter-0 scanlines of a 16-bit PNG (the seven Adam7 passes when interlaced)."""
    passes = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2),
              (0, 1, 1, 2)) if interlace else ((0, 0, 1, 1),)
    rows = b""
    for x0, y0, dx, dy in passes:
        pw, ph = (w - x0 + dx - 1) // dx, (h - y0 + dy - 1) // dy
        if pw > 0 and ph > 0:
            rows += b"".join(b"\x00" + bytes(rnd.randrange(256) for _ in range(pw * bytes_per_pixel))
                             for _ in range(ph))
    return rows


def bmp_v4(img):
    """A 32-bit BMP whose BITMAPV4 header declares the alpha channel (Pillow cannot write one)."""
    w, h = img.size
    pixels = img.transpose(Image.FLIP_TOP_BOTTOM).tobytes("raw", "BGRA")  # rows bottom-up
    header = struct.pack("<IiiHHIIiiII", 108, w, h, 1, 32, 3, len(pixels), 2835, 2835, 0, 0)
    header += struct.pack("<4I", 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000) + b"BGRs" + bytes(48)
    offset = 14 + len(header)
    return b"BM" + struct.pack("<IHHI", offset + len(pixels), 0, 0, offset) + header + pixels


def bmp_rle(bits, size, data):
    """An RLE-compressed BMP (bits: 8 or 4 per pixel; size: width, height; data: its commands), whose
    colour number i is (0, 0, i). Pillow cannot write one."""
    colours = 1 << bits
    offset = 54 + 4 * colours
    header = struct.pack("<IiiHHIIiiII", 40, *size, 1, bits, 1 if bits == 8 else 2, len(data), 0, 0, colours, 0)
    palette = b"".join(bytes([i, 0, 0, 0]) for i in range(colours))
    return b"BM" + struct.pack("<IHHI", offset + len(data), 0, 0, offset) + header + palette + data


def tiff_rgb(samples, bits=(16,), size=(4, 2), description=SECRET):
    """A TIFF whose pages (one per entry of bits) store that many bits per sample: RGB, or
    RGBA with samples=4; uncompressed, little-endian, one strip per page. Pillow cannot write
    16-bit colour TIFF (it reads it as 8 bits per sample)."""
    w, h = size
    data = bytearray(b"II*\x00" + struct.pack("<I", 8))
    desc = description.encode() + b"\x00"
    for page, depth in enumerate(bits):
        count = w * h * samples
        pixels = struct.pack(f"<{count}{'H' if depth == 16 else 'B'}",
                             *[(i * 4099 + page * 257) % (1 << depth) for i in range(count)])
        tags = [(256, 3, 1, w), (257, 3, 1, h), (258, 3, samples, None), (259, 3, 1, 1), (262, 3, 1, 2),
                (270, 2, len(desc), None), (273, 4, 1, None), (277, 3, 1, samples), (278, 3, 1, h),
                (279, 4, 1, len(pixels)), (284, 3, 1, 1)] + ([(338, 3, 1, 2)] if samples == 4 else [])
        bits_at = len(data) + 2 + 12 * len(tags) + 4
        desc_at = bits_at + 2 * samples
        pixels_at = desc_at + len(desc) + len(desc) % 2
        end = pixels_at + len(pixels) + len(pixels) % 2
        places = {258: bits_at, 270: desc_at, 273: pixels_at}  # values that do not fit in the entry
        data += struct.pack("<H", len(tags))
        for tag, kind, count, value in tags:
            if tag in places:
                data += struct.pack("<HHII", tag, kind, count, places[tag])
            elif kind == 3:
                data += struct.pack("<HHIHH", tag, kind, count, value, 0)
            else:
                data += struct.pack("<HHII", tag, kind, count, value)
        data += struct.pack("<I", end if page < len(bits) - 1 else 0)  # the next page
        data += struct.pack(f"<{samples}H", *[depth] * samples) + desc + bytes(len(desc) % 2)
        data += pixels + bytes(len(pixels) % 2)
    return bytes(data)


def tiff_grey(*pages, description=SECRET):
    """A little-endian, uncompressed grey TIFF, one strip per page. pages: (bits per sample, value
    of PhotometricInterpretation, 0 = zero is white or 1 = zero is black, rows of values and, if
    not the usual one, the value of SampleFormat: 1 unsigned, 2 signed, 0 no such tag); 32 bits
    are floats, 12 bits are packed two to three bytes, 24 stands for an 8-bit RGB page (each value
    written three times). Pillow writes no 12-bit and no "zero is white" page."""
    data = bytearray(b"II*\x00" + struct.pack("<I", 8))
    desc = description.encode() + b"\x00"
    for page, (bits, photometric, rows, *form) in enumerate(pages):
        w, h, samples = len(rows[0]), len(rows), 3 if bits == 24 else 1
        form = form[0] if form else 3 if bits == 32 else 1
        pixels = b""
        for row in rows:
            if bits == 12:
                packed = "".join(f"{v:012b}" for v in row)
                packed += "0" * (-len(packed) % 8)  # a row ends on a whole byte
                pixels += int(packed, 2).to_bytes(len(packed) // 8, "big")
            else:
                code = "f" if form == 3 else {8: "B", 16: "H", 24: "B", 32: "I"}[bits]
                pixels += struct.pack(f"<{w * samples}{code.lower() if form == 2 else code}",
                                      *[v for v in row for _ in range(samples)])
        tags = [(256, 3, 1, w), (257, 3, 1, h), (258, 3, samples, 8 if bits == 24 else bits), (259, 3, 1, 1),
                (262, 3, 1, photometric), (270, 2, len(desc), None), (273, 4, 1, None), (277, 3, 1, samples),
                (278, 3, 1, h), (279, 4, 1, len(pixels))] + ([(339, 3, 1, form)] if form else [])
        desc_at = len(data) + 2 + 12 * len(tags) + 4
        bits_at = desc_at + len(desc) + len(desc) % 2
        pixels_at = bits_at + 6
        end = pixels_at + len(pixels) + len(pixels) % 2
        places = {270: desc_at, 273: pixels_at}
        if samples == 3:
            places[258] = bits_at
        data += struct.pack("<H", len(tags))
        for tag, kind, count, value in tags:
            if tag in places or kind == 4:
                data += struct.pack("<HHII", tag, kind, count, places.get(tag, value))
            else:
                data += struct.pack("<HHIHH", tag, kind, count, value, 0)
        data += struct.pack("<I", end if page < len(pages) - 1 else 0)  # the next page
        data += desc + bytes(len(desc) % 2) + struct.pack("<3H", 8, 8, 8) + pixels + bytes(len(pixels) % 2)
    return bytes(data)


def tiff_channels(*pages, description=SECRET):
    """A little-endian, uncompressed 8-bit TIFF of 3x2 pixels, one strip per page, whose pages may
    hold channels beside the colours. pages: (value of PhotometricInterpretation: 1 grey, 2 RGB,
    3 palette, 5 CMYK; samples per pixel; values of ExtraSamples: 0 = unspecified, e.g. a mask,
    2 = transparency, none = no such tag). A page of one sample has no SamplesPerPixel tag."""
    data, link = bytearray(b"II*\x00" + bytes(4)), 4  # link: where the offset of the next page goes
    for photometric, samples, extra in pages:
        strip, size = len(data), 3 * 2 * samples
        data += bytes(i * 37 % 256 for i in range(size))
        tags = [(256, "H", [3]), (257, "H", [2]), (258, "H", [8] * samples), (259, "H", [1]),
                (262, "H", [photometric]), (270, "B", description.encode() + b"\x00"), (273, "I", [strip]),
                (277, "H", [samples]), (278, "H", [2]), (279, "I", [size]), (284, "H", [1]),
                (320, "H", [v * 257 for v in range(256)] * 3), (338, "H", extra)]
        absent = {277: samples == 1, 320: photometric != 3, 338: not extra}
        entries = b""
        for tag, code, values in tags:
            if absent.get(tag):
                continue
            packed = struct.pack(f"<{len(values)}{code}", *values)
            if len(packed) > 4:  # a value that does not fit in the entry
                at = len(data)
                data += packed + bytes(len(packed) % 2)
                packed = struct.pack("<I", at)
            entries += struct.pack("<HHI", tag, {"B": 2, "H": 3, "I": 4}[code], len(values)) + packed.ljust(4, b"\x00")
        struct.pack_into("<I", data, link, len(data))
        data += struct.pack("<H", len(entries) // 12) + entries
        link = len(data)
        data += bytes(4)
    return bytes(data)


def tiff_thumbnail(*pages, description=SECRET):
    """A little-endian, uncompressed 8-bit grey TIFF, one strip per image. pages: (value of
    NewSubfileType: 1 = a reduced version of another image, 0 = a full one, size, size of the image
    kept in a SubIFD of the page or None), e.g. a thumbnail with the photo behind it, as raw photo
    files (TIFF/EP, NEF, DNG) are built."""
    data = bytearray(b"II*\x00" + bytes(4))

    def add(reduced, size, sub, link):
        """Append one image, put its offset at link; returns where the offset of the next one goes."""
        w, h = size
        strip, desc = len(data), description.encode() + b"\x00"
        data.extend(bytes(i * 37 % 256 for i in range(w * h)))
        desc_at = len(data)
        data.extend(desc + bytes((len(data) + len(desc)) % 2))
        tags = [(254, 4, 1, reduced), (256, 4, 1, w), (257, 4, 1, h), (258, 3, 1, 8), (259, 3, 1, 1),
                (262, 3, 1, 1), (270, 2, len(desc), desc_at), (273, 4, 1, strip), (277, 3, 1, 1),
                (278, 4, 1, h), (279, 4, 1, w * h)] + ([(330, 4, 1, 0)] if sub else [])
        struct.pack_into("<I", data, link, len(data))
        data.extend(struct.pack("<H", len(tags)) + b"".join(struct.pack("<HHII", *tag) for tag in tags))
        following = len(data)
        data.extend(bytes(4))
        if sub:
            add(1 - reduced, sub, None, following - 4)
        return following

    link = 4
    for page in pages:
        link = add(*page, link)
    return bytes(data)


def tiff_shown(path):
    """(bits per sample, how bright each pixel is shown, from 0 black to 1 white) of every page of
    a grey TIFF, floats from 0 to 1. Pillow turns the values of an 8-bit "zero is white" page itself,
    but not those of a 16-bit or float one: there the tag must be read with the values."""
    im = Image.open(path)
    try:
        found = []
        for i in range(getattr(im, "n_frames", 1)):
            im.seek(i)
            white, bits = im.tag_v2[262] == 0 and im.mode != "L", im.tag_v2[258][0]
            top = 1 if im.mode == "F" else (1 << bits) - 1
            values = [im.getpixel((x, y)) for y in range(im.size[1]) for x in range(im.size[0])]
            values = [v[0] if isinstance(v, tuple) else v for v in values]
            found.append((bits, [(top - v if white else v) / top for v in values]))
        return found
    finally:
        im.close()


def mean_diff(a, b):
    """Mean absolute difference per sample of two RGB images of the same size."""
    return sum(ImageStat.Stat(ImageChops.difference(a.convert("RGB"), b.convert("RGB"))).mean) / 3


def stealth(img, text, rgb=False, compressed=True):
    """img with text hidden in the lowest bit of its pixel values, as the "stealth pnginfo"
    writers do (NovelAI, the sd-webui-stealth-pnginfo extension, some Forge versions): a
    signature, the length in bits, the data; one bit per pixel in the alpha value (three, in
    R, G and B, for the RGB variant), column by column."""
    data = gzip.compress(text.encode()) if compressed else text.encode()
    sig = "stealth_" + ("rgb" if rgb else "png") + ("comp" if compressed else "info")
    bits = [int(b) for b in "".join(f"{c:08b}" for c in sig.encode() + struct.pack(">I", len(data) * 8) + data)]
    out = img.convert("RGB" if rgb else "RGBA")
    px, (w, h), i = out.load(), out.size, 0
    for x in range(w):
        for y in range(h):
            value = list(px[x, y])
            for band in ((0, 1, 2) if rgb else (3,)):
                if i < len(bits):
                    value[band] = (value[band] & ~1) | bits[i]
                    i += 1
            px[x, y] = tuple(value)
    return out


def pages(path, mode=None):
    """(mode, size, pixels) of every page or frame of an image file (converted to mode, if
    given). The file is closed afterwards: an image still open can keep the file
    memory-mapped (Windows then refuses to replace or delete it)."""
    im = Image.open(path)
    try:
        found = []
        for i in range(getattr(im, "n_frames", 1)):
            im.seek(i)
            frame = im.convert(mode) if mode else im
            found.append((frame.mode, frame.size, frame.tobytes()))
        return found
    finally:
        im.close()


def loop_and_durations(path):
    """The loop count of an animation (None: it holds none) and the duration of each frame."""
    with Image.open(path) as im:
        loop, durations = im.info.get("loop"), []
        for i in range(im.n_frames):
            im.seek(i)
            im.load()  # Pillow updates the duration of a WebP frame only here
            durations.append(im.info.get("duration"))
        return loop, durations


def gif_file(size, frames, comment=b"", disposal=2):
    """The bytes of an animated GIF written by hand: Pillow 9.5's writer (AUTOMATIC1111) writes
    a frame with nothing visible after the first one broken, so the source is written by hand,
    the same on both hosts. frames: (palette indices of
    the whole canvas, palette as RGB values, duration in ms), and (left, top, width, height) for
    a frame that is not the whole canvas; index 0 is see-through, every
    frame is cleared to the background (disposal 2) or left in place (1)."""
    w, h = size
    out = bytearray(b"GIF89a" + struct.pack("<HHBBB", w, h, 0, 0, 0))
    out += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"
    if comment:
        out += b"\x21\xfe" + bytes([len(comment)]) + comment + b"\x00"
    for pixels, palette, duration, *box in frames:
        out += b"\x21\xf9\x04" + struct.pack("<BHB", (disposal << 2) | 1, duration // 10, 0) + b"\x00"
        out += b"\x2c" + struct.pack("<HHHHB", *(box[0] if box else (0, 0, w, h)), 0x87) + bytes(palette).ljust(768, b"\0")
        # LZW with 9-bit codes only: a clear code every 254 pixels keeps the table from growing.
        codes = [c for k, v in enumerate(pixels) for c in ((256, v) if k % 254 == 0 else (v,))] + [257]
        bits = sum(c << (9 * i) for i, c in enumerate(codes))
        data = bits.to_bytes((9 * len(codes) + 7) // 8, "little")
        out += b"\x08" + b"".join(bytes([len(data[i:i + 255])]) + data[i:i + 255] for i in range(0, len(data), 255))
        out += b"\x00"
    return bytes(out + b"\x3b")


def gif_layout(data):
    """Read the blocks of a GIF file as a strict decoder (e.g. a web browser) does: the canvas
    size and the (left, top, width, height) of every frame, or an AssertionError naming where
    the file is broken (a block that is not one, data that ends before the end of the file)."""
    w, h = struct.unpack("<HH", data[6:10])

    def table(flags):
        return 3 << ((flags & 7) + 1) if flags & 0x80 else 0

    def sub_blocks(pos):
        while data[pos]:
            pos += 1 + data[pos]
        return pos + 1

    pos, frames = 13 + table(data[10]), []
    try:
        while data[pos] != 0x3B:
            if data[pos] == 0x2C:
                frames.append(struct.unpack("<HHHH", data[pos + 1:pos + 9]))
                pos = sub_blocks(pos + 10 + table(data[pos + 9]) + 1)
            elif data[pos] == 0x21:
                pos = sub_blocks(pos + 2)
            else:
                raise AssertionError(f"not a GIF block at byte {pos} (0x{data[pos]:02x}), after {len(frames)} frame(s)")
    except IndexError:
        raise AssertionError(f"the GIF data ends early, after {len(frames)} frame(s)") from None
    if pos != len(data) - 1:
        raise AssertionError(f"the GIF ends at byte {pos}, {len(data) - pos - 1} more byte(s) after it")
    return (w, h), frames


def cp1252_console():
    """stdout as a console that is not UTF-8 (e.g. the web UI's output redirected to a file on Windows)."""
    return contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))


def add_jpeg_xmp(path, text=SECRET):
    """Insert an XMP APP1 segment right after SOI (Pillow 9.5 cannot write XMP)."""
    data = raw(path)
    payload = b"http://ns.adobe.com/xap/1.0/\x00" + f"<x:xmpmeta>{text}</x:xmpmeta>".encode()
    seg = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    with open(path, "wb") as fh:
        fh.write(data[:2] + seg + data[2:])


def remove_link(link):
    """Remove a folder link itself, never what it points to."""
    try:
        (os.rmdir if os.name == "nt" else os.unlink)(link)
    except OSError:
        pass


def dir_link(test, target, link, kind=None):
    """Make `link` point to the folder `target` until the end of the test: a directory
    symlink, or an NTFS junction (Windows). kind=None: a junction on Windows, else a symlink.
    Skips the test when this system cannot make that link."""
    kind = kind or ("junction" if os.name == "nt" else "symlink")
    target = os.path.realpath(target)
    try:
        if kind == "junction":
            import _winapi  # Windows only
            _winapi.CreateJunction(target, link)
        else:
            os.symlink(target, link, target_is_directory=True)
    except (ImportError, AttributeError, NotImplementedError, OSError) as e:
        test.skipTest(f"cannot make a {kind} here: {e}")
    test.addCleanup(remove_link, link)  # runs before the temp folder is removed
    return link


def whole_drive():
    """The root of the drive that holds the temp folder (C:\\ on Windows, / elsewhere)."""
    if os.name == "nt":
        return os.path.splitdrive(os.path.realpath(tempfile.gettempdir()))[0] + os.sep
    return os.sep


def files_in(folder):
    """Every file under folder, as sorted relative paths with "/"."""
    found = []
    for root, _dirs, names in os.walk(folder):
        found += [os.path.relpath(os.path.join(root, n), folder).replace(os.sep, "/") for n in names]
    return sorted(found)


@contextlib.contextmanager
def no_file_ids():
    """os.stat as on a drive that reports no file ids (st_ino 0, e.g. some network, cloud or
    virtual drives); every other field is the real one."""
    real = os.stat

    class Stat:
        def __init__(self, st):
            self._st = st

        def __getattr__(self, name):
            return 0 if name == "st_ino" else getattr(self._st, name)

    with mock.patch.object(os, "stat", lambda *args, **kwargs: Stat(real(*args, **kwargs))):
        yield


def repo_text(*parts):
    """A text file of the repository (README.md, CHANGELOG.md, a source file)."""
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return fh.read()


def unreleased(changelog):
    """The part of CHANGELOG.md above 1.0.0: what changed since then, also once it has its number."""
    return changelog.split("\n## [1.0.0]")[0]


def text_blocks(text):
    """Paragraphs and list items of a Markdown text or a docstring."""
    return re.split(r"\n\s*\n|\n(?=\s*(?:- |\d+[.)] ))", text)


class HostP(types.SimpleNamespace):
    """The part of the hosts' StableDiffusionProcessing used here: p.comment() collects the
    lines that Processed(p, ...) shows under the image gallery."""

    def __init__(self):
        super().__init__(comments={})

    def comment(self, text):
        self.comments[text] = 1


class Result(types.SimpleNamespace):
    """The part of the hosts' Processed used here. A plain class there, so unlike a
    SimpleNamespace it can be referenced weakly."""


class ForgeSave:
    """Mimics the hosts' images.save_image for the callbacks the extension uses:
    before_image_saved -> the file written from params.pnginfo (under the "-N" name of the
    number-suffix replace action), the export_for_4chan JPG copy and the save_txt sidecar
    -> image_saved.

    host="a1111" follows AUTOMATIC1111 1.10: its keep-the-name action is "Replace", and
    image.already_saved_as, the JPG copy and the .txt keep the name without the suffix."""

    exif = staticmethod(exif_bytes)  # plain text, easy to look for; the hosts': user_comment_exif

    def __init__(self, mod, host="forge"):
        self.mod, self.host = mod, host

    @staticmethod
    def write(image, filename, geninfo, pnginfo, section="parameters"):
        """images.save_image_with_geninfo, into a temporary file then os.replace (as the hosts do)."""
        stem, ext = os.path.splitext(filename)
        tmp = stem + ".tmp"
        if ext.lower() == ".png":
            existing = pnginfo or {}
            existing[section] = geninfo
            meta = PngImagePlugin.PngInfo()
            for key, value in existing.items():
                meta.add_text(key, str(value))
            image.save(tmp, format="PNG", pnginfo=meta)
        else:
            kwargs = {}
            if geninfo is not None:
                kwargs = {"comment": geninfo} if ext.lower() == ".gif" else {"exif": ForgeSave.exif(geninfo)}
            image.save(tmp, format=Image.registered_extensions()[ext.lower()], quality=85, **kwargs)
        os.replace(tmp, filename)

    def free_name(self, stem, ext):
        """The name _atomically_save_image ends up writing."""
        keep = "Replace" if self.host == "a1111" else "Override"
        filename, n = stem + ext, 0
        if getattr(forge_stubs.OPTS, "save_images_replace_action", keep) != keep:
            while os.path.exists(filename):
                n += 1
                filename = f"{stem}-{n}{ext}"
        return filename

    def __call__(self, image, path, p, info=SECRET, section="parameters", existing=None):
        """section, existing: the host's pnginfo_section_name and existing_info arguments."""
        opts = forge_stubs.OPTS
        pnginfo = existing or {}
        if info is not None:
            pnginfo[section] = info
        params = forge_stubs.ImageSaveParams(image, p, path, pnginfo)
        for fn in forge_stubs.REGISTERED.get("on_before_image_saved", []):
            fn(params)
        image = params.image  # both hosts save the image the callbacks left there
        geninfo = params.pnginfo.get(section, None)
        stem, ext = os.path.splitext(params.filename)
        written = self.free_name(stem, ext)
        self.write(image, written, geninfo, params.pnginfo, section)
        if self.host != "a1111":
            stem = os.path.splitext(written)[0]  # Forge goes on with the suffixed name
        image.already_saved_as = stem + ext
        side = getattr(opts, "target_side_length", 4096)
        big = os.path.getsize(stem + ext) > getattr(opts, "img_downscale_threshold", 4.0) * 1024 * 1024
        if getattr(opts, "export_for_4chan", False) and (image.width > side or image.height > side or big):
            self.write(image, self.free_name(stem, ".jpg"), geninfo, params.pnginfo, section)
        if getattr(opts, "save_txt", False) and geninfo is not None:
            with open(stem + ".txt", "w", encoding="utf8") as fh:
                fh.write(f"{geninfo}\n")
        for fn in forge_stubs.REGISTERED.get("on_image_saved", []):
            fn(params)
        return image.already_saved_as


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="mr_test_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "outputs")
        os.makedirs(self.root)
        self.mr = forge_stubs.load_extension(self.root)
        self.opts = forge_stubs.OPTS

    def path(self, *parts):
        p = os.path.join(self.tmp, *parts)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        return p

    def assertNoSecret(self, path):
        self.assertTrue(os.path.isfile(path), path)
        self.assertNotIn(SECRET_B, raw(path), f"prompt bytes still inside {path}")
        self.assertEqual(self.mr._residual_metadata(path), [], path)


# --------------------------------------------------------------------------- core
class CoreCleaning(Base):
    def test_png_text_removed_pixels_and_alpha_kept(self):
        src = self.path("in", "a.png")
        img = gradient("RGBA")
        img.save(src, pnginfo=png_info(parameters=SECRET, workflow=SECRET, Software=SECRET))
        dst = self.path("out", "a.png")
        self.mr.strip_file(src, dst)
        self.assertNoSecret(dst)
        with Image.open(dst) as out:
            self.assertEqual(out.mode, "RGBA")
            self.assertEqual(out.tobytes(), img.tobytes())

    def test_jpeg_exif_xmp_comment_removed(self):
        src = self.path("in", "a.jpg")
        gradient().save(src, quality=90, exif=exif_bytes(), comment=SECRET_B)
        add_jpeg_xmp(src)
        self.assertIn(SECRET_B, raw(src))
        dst = self.path("out", "a.jpg")
        self.mr.strip_file(src, dst)
        self.assertNoSecret(dst)
        with Image.open(dst) as out:
            self.assertEqual(out.format, "JPEG")
            self.assertEqual(out.size, (48, 32))

    def test_webp_exif_removed(self):
        src = self.path("in", "a.webp")
        gradient().save(src, exif=exif_bytes())
        self.assertIn(SECRET_B, raw(src))
        dst = self.path("out", "a.webp")
        self.mr.strip_file(src, dst)
        self.assertNoSecret(dst)
        self.assertTrue(b"VP8L" not in raw(dst), "a lossy WebP must stay lossy")

    def test_lossy_webp_is_encoded_at_quality_95(self):
        # The documented quality (README, module docstring, tab text): a lower one would cost
        # more detail at every cleaning, and for ever in the overwrite mode.
        src = self.path("in", "q.webp")
        noise(size=(64, 48)).save(src, quality=80, exif=exif_bytes())
        dst = self.path("out", "q.webp")
        self.mr.strip_file(src, dst)
        self.assertNoSecret(dst)
        with Image.open(src) as im:
            im.load()
            decoded = im.copy()
        want = self.path("out", "want.webp")
        decoded.save(want, quality=95, method=6)
        self.assertEqual(raw(dst), raw(want))

    def test_lossy_webp_keeps_its_transparency(self):
        # e.g. stickers and cut-outs, still or animated: the lossless tests below do not cover
        # them. Only the colours are lossy, the alpha channel must come out as it was.
        frames = []
        for k in range(3):
            alpha = Image.new("L", (64, 48), 0)
            ImageDraw.Draw(alpha).ellipse((6 + 6 * k, 6, 40 + 6 * k, 40), fill=255, outline=128)
            frame = noise(size=(64, 48), seed=k)
            frame.putalpha(alpha)
            frames.append(frame)
        animation = {"save_all": True, "append_images": frames[1:], "duration": 100, "loop": 0}
        for name, kwargs in (("still.webp", {}), ("anim.webp", animation)):
            src = self.path("in", name)
            frames[0].save(src, quality=80, exif=exif_bytes(), **kwargs)
            self.assertFalse(self.mr._webp_is_lossless(src))
            before = [pixels[3::4] for _, _, pixels in pages(src, "RGBA")]
            self.assertEqual(before, [f.getchannel("A").tobytes() for f in frames[:len(before)]])
            self.assertEqual(len(before), 3 if kwargs else 1)
            for dst in (self.path("out", name), src):  # a copy, then in place
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                with Image.open(dst) as out:
                    self.assertEqual(out.mode, "RGBA", dst)
                self.assertTrue([pixels[3::4] for _, _, pixels in pages(dst, "RGBA")] == before, dst)

    def test_animated_webp_keeps_its_timings_and_loop(self):
        frames = [noise(seed=k) for k in (1, 2, 3)]
        for name, kwargs in (("lossy.webp", {"quality": 80}), ("lossless.webp", {"lossless": True})):
            src = self.path("in", name)
            frames[0].save(src, save_all=True, append_images=frames[1:], duration=[100, 900, 300], loop=3,
                           exif=exif_bytes(), **kwargs)
            for dst in (self.path("out", name), src):  # a copy, then in place
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                self.assertEqual(loop_and_durations(dst), (3, [100, 900, 300]), dst)

    def test_lossless_webp_stays_lossless(self):
        # e.g. Forge's "Lossless WebP" setting: pixels and transparency must not change.
        for name, frames in (("still.webp", [noise("RGBA")]), ("anim.webp", [noise(), noise(seed=2)])):
            src = self.path("in", name)
            frames[0].save(src, lossless=True, exif=exif_bytes(), save_all=True,
                           append_images=frames[1:], duration=100)
            self.assertTrue(b"VP8L" in raw(src))
            with Image.open(src) as im:
                before = []
                for i in range(getattr(im, "n_frames", 1)):
                    im.seek(i)
                    before.append(im.convert("RGBA").tobytes())
            for dst in (self.path("out", name), src):  # a copy, then in place (auto-clean)
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                self.assertTrue(b"VP8L" in raw(dst) and b"VP8 " not in raw(dst), f"{dst} is not lossless")
                with Image.open(dst) as out:
                    self.assertEqual(getattr(out, "n_frames", 1), len(before))
                    for i, pixels in enumerate(before):
                        out.seek(i)
                        self.assertEqual(out.convert("RGBA").tobytes(), pixels, f"{dst} frame {i}")
        # A still image saved with "exact" (e.g. a texture or a mask): the colours under its
        # fully see-through pixels are kept too (save_all above ignores "exact", so its sources
        # hold none). Without it the rewrite set them to other values.
        img = Image.new("RGBA", (64, 64))
        img.putdata([(x * 4, y * 4, (x * y) % 256, 0 if (x + y) % 3 else 255) for y in range(64) for x in range(64)])
        src = self.path("in", "exact.webp")
        img.save(src, lossless=True, exact=True, exif=exif_bytes())
        with Image.open(src) as im:
            self.assertEqual(im.convert("RGBA").tobytes(), img.tobytes())  # the source keeps them
        for dst in (self.path("out", "exact.webp"), src):
            self.mr.strip_file(src, dst)
            self.assertNoSecret(dst)
            self.assertTrue(b"VP8L" in raw(dst), f"{dst} is not lossless")
            with Image.open(dst) as out:
                self.assertEqual(out.convert("RGBA").tobytes(), img.tobytes(), f"{dst}: colours under see-through pixels changed")

    def test_mixed_webp_animation_keeps_its_lossless_frames(self):
        # A "mixed" animation (gif2webp -mixed, Pillow allow_mixed: a lossy first frame, lossless
        # others) was taken for lossy from its first frame alone and every frame was re-encoded
        # lossy at quality 95: the exact frames changed in every pixel, by up to 112 per channel.
        def frame_kinds(path):  # the image chunk of each frame
            data, kinds = raw(path), []

            def walk(pos, end):
                while pos + 8 <= end:
                    kind, n = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
                    if kind == b"ANMF":
                        walk(pos + 24, pos + 8 + n)
                    elif kind in (b"VP8 ", b"VP8L"):
                        kinds.append(kind)
                    pos += 8 + n + (n & 1)
            walk(12, len(data))
            return kinds

        flat = Image.new("RGB", (64, 48), (10, 200, 30))
        flat.paste((200, 10, 10), (10, 10, 30, 30))
        mixed = self.path("in", "mixed.webp")
        noise(size=(64, 48)).save(mixed, save_all=True, append_images=[flat, flat.transpose(Image.FLIP_LEFT_RIGHT)],
                                  duration=100, loop=0, allow_mixed=True, quality=80, exif=exif_bytes())
        self.assertEqual(frame_kinds(mixed), [b"VP8 ", b"VP8L", b"VP8L"])
        before = pages(mixed, "RGBA")
        for dst in (self.path("out", "mixed.webp"), mixed):  # a copy, then in place (auto-clean)
            self.mr.strip_file(mixed, dst)
            self.assertNoSecret(dst)
            self.assertEqual(set(frame_kinds(dst)), {b"VP8L"}, dst)
            self.assertTrue(pages(dst, "RGBA") == before, dst)  # also the lossy frame, as decoded
        # An animation with lossy frames only stays lossy; a still lossy WebP too.
        lossy = self.path("in", "lossy.webp")
        noise(size=(64, 48)).save(lossy, save_all=True, append_images=[noise(size=(64, 48), seed=2)],
                                  duration=100, loop=0, quality=80, exif=exif_bytes())
        self.assertEqual(frame_kinds(lossy), [b"VP8 ", b"VP8 "])
        self.assertFalse(self.mr._webp_is_lossless(lossy))
        self.mr.strip_file(lossy, self.path("out", "lossy.webp"))
        self.assertEqual(frame_kinds(self.path("out", "lossy.webp")), [b"VP8 ", b"VP8 "])
        still = self.path("in", "still.webp")
        noise().save(still, quality=80)
        self.assertFalse(self.mr._webp_is_lossless(still))

    def test_animated_webp_keeps_its_transparency(self):
        # The WebP encoder crops the first frame of an animation to what differs from its
        # transparent canvas: with an opaque rectangle there, no frame it wrote held transparency
        # and the file lost its alpha flag, so it was read without alpha (the see-through part black).
        frames = []
        for k in range(3):
            frame = Image.new("RGBA", (64, 48), (255, 255, 255, 0))  # a colour under the see-through part
            frame.paste((30, 120, 200, 255), (16, 8, 48, 40))  # an even corner, as the encoder places frames
            frame.paste((250, 200, 0, 255), (20 + 6 * k, 12, 26 + 6 * k, 18))
            frames.append(frame)
        src = self.path("in", "banner.webp")
        frames[0].save(src, save_all=True, append_images=frames[1:], duration=100, loop=0, lossless=True,
                       exact=True, exif=exif_bytes())
        before = pages(src, "RGBA")
        with Image.open(src) as im:
            self.assertEqual(im.mode, "RGBA")
        for dst in (self.path("out", "banner.webp"), src):  # a copy, then in place
            self.mr.strip_file(src, dst)
            self.assertNoSecret(dst)
            with Image.open(dst) as out:
                self.assertEqual(out.mode, "RGBA", dst)
            self.assertTrue(pages(dst, "RGBA") == before, dst)
        self.assertFalse(self.mr.strip_file(src, src))  # clean now: left as it is
        # An opaque animation is not given the flag.
        opaque = self.path("in", "opaque.webp")
        noise().save(opaque, save_all=True, append_images=[noise(seed=2)], duration=100, lossless=True,
                     exif=exif_bytes())
        self.mr.strip_file(opaque, self.path("out", "opaque.webp"))
        with Image.open(self.path("out", "opaque.webp")) as out:
            self.assertEqual((out.mode, getattr(out, "n_frames", 1)), ("RGB", 2))

    def test_jpeg_keeps_its_quality_settings(self):
        # Re-encoding a quality-85 JPEG at 95 made it bigger and added a second loss.
        for name, img, kwargs in (("q85.jpg", noise(), {"quality": 85}),
                                  ("q70-444.jpg", noise(), {"quality": 70, "subsampling": 0}),
                                  ("gray.jpg", noise("L"), {"quality": 85})):
            src = self.path("in", name)
            img.save(src, exif=exif_bytes(), **kwargs)
            dst = self.path("out", name)
            self.mr.strip_file(src, dst)
            self.assertNoSecret(dst)
            with Image.open(src) as a, Image.open(dst) as b:
                self.assertEqual(b.quantization, a.quantization, name)
                self.assertEqual(JpegImagePlugin.get_sampling(b), JpegImagePlugin.get_sampling(a), name)
                self.assertEqual(b.mode, a.mode, name)
        # A file that is not a JPEG saved under a .jpg name is still written.
        src = self.path("in", "not-a-jpeg.png")
        noise().save(src, pnginfo=png_info(parameters=SECRET))
        self.mr.strip_file(src, self.path("out", "not-a-jpeg.jpg"))
        self.assertNoSecret(self.path("out", "not-a-jpeg.jpg"))

    def test_jpeg_colour_detail_is_not_halved_again(self):
        # A 4:2:2 JPEG (as many cameras write) turned upright by its EXIF Orientation 5-8 was
        # written 4:2:2 again: the colour detail the source kept whole along one axis was halved
        # (1-pixel colour rows lost their colours). 4:2:0 and 4:4:4 are the same both ways.
        rows = Image.new("RGB", (64, 48))
        rows.putdata([(255, 0, 0) if y % 2 else (0, 0, 255) for y in range(48) for x in range(64)])
        for o, sampling, want in ((5, 1, 0), (6, 1, 0), (7, 1, 0), (8, 1, 0), (1, 1, 1), (3, 1, 1),
                                  (6, 2, 2), (6, 0, 0)):
            exif = Image.Exif()
            exif[0x0112], exif[0x010E] = o, SECRET
            src = self.path("in", f"o{o}-{sampling}.jpg")
            rows.save(src, quality=95, subsampling=sampling, exif=exif.tobytes())
            dst = self.path("out", os.path.basename(src))
            with self.subTest(orientation=o, sampling=sampling):
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                with Image.open(src) as a, Image.open(dst) as b:
                    tables = {k: [v[(i % 8) * 8 + i // 8] for i in range(64)] if o >= 5 else list(v)
                              for k, v in a.quantization.items()}  # turned with the pixels
                    self.assertEqual({k: list(v) for k, v in b.quantization.items()}, tables)
                    self.assertEqual(JpegImagePlugin.get_sampling(b), want)
                    if sampling != 2:  # 4:2:0 lost these colours in the source already
                        self.assertLess(mean_diff(b, ImageOps.exif_transpose(a)), 2)
        # 4:4:0 (a 4:2:2 file turned losslessly) and 4:1:1: Pillow can neither read their layout
        # nor write it, and the encoder's default 4:2:0 was used. Made from Pillow files by
        # changing the luma sampling factors and the size (the same number of blocks: still valid).
        for name, sampling, size, factors in (("440.jpg", 1, (32, 64), 0x12), ("411.jpg", 2, (128, 16), 0x41)):
            src = self.path("in", name)
            noise(size=(64, 32)).save(src, quality=90, subsampling=sampling, exif=exif_bytes())
            data = bytearray(raw(src))
            sof = data.index(b"\xff\xc0")  # length, precision, height, width, 3 components
            struct.pack_into(">HH", data, sof + 5, size[1], size[0])
            data[sof + 11] = factors  # the luma component's horizontal and vertical factors
            with open(src, "wb") as fh:
                fh.write(data)
            dst = self.path("out", name)
            with self.subTest(name):
                with Image.open(src) as a:
                    self.assertEqual((a.size, JpegImagePlugin.get_sampling(a)), (size, -1))
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                with Image.open(src) as a, Image.open(dst) as b:
                    self.assertEqual(b.quantization, a.quantization)
                    self.assertEqual(JpegImagePlugin.get_sampling(b), 0)  # 4:4:4: every colour sample
                    self.assertLess(mean_diff(b, a), 7)

    def test_jpeg_with_unusual_quantization_table_numbers_keeps_its_tables(self):
        # A JPEG may give its tables any number from 0 to 3 and use them in any order: Pillow was
        # handed them by number, so a file using 2 and 3 was refused ("None or too many
        # quantization tables", the prompt stayed), luma 1 + chroma 0 came out swapped and
        # with 0 + 2 the colour lost its own table, all reported as cleaned.
        def renumber(path, numbers, unused=None):
            """Give the tables 0, 1, ... of a JPEG other numbers; add a table no component uses."""
            data, pos = bytearray(raw(path)), 2
            while data[pos + 1] != 0xDA:  # up to the start of the scan
                kind, size = data[pos + 1], struct.unpack(">H", data[pos + 2:pos + 4])[0]
                if kind == 0xDB:
                    for at in range(pos + 4, pos + 2 + size, 65):  # number, 64 values
                        data[at] = numbers[data[at]]
                elif kind == 0xC0:
                    for c in range(data[pos + 9]):  # id, sampling factors, table number
                        data[pos + 12 + 3 * c] = numbers[data[pos + 12 + 3 * c]]
                pos += 2 + size
            if unused is not None:
                data[2:2] = b"\xff\xdb" + struct.pack(">HB", 67, unused) + bytes([99] * 64)
            with open(path, "wb") as fh:
                fh.write(data)

        def used(im):  # the table of each component, in order
            return [list(im.quantization[c[3]]) for c in im.layer]

        colour, sideways = Image.Exif(), Image.Exif()
        colour[0x010E] = sideways[0x010E] = SECRET
        sideways[0x0112] = 6  # turned a quarter: the tables are turned too
        cases = [(mode, exif, numbers, unused)
                 for mode, exif in (("RGB", colour), ("RGB", sideways))
                 for numbers, unused in (((1, 0), None), ((0, 2), None), ((1, 2), None), ((2, 3), None), ((0, 1), 2))]
        cases += [("L", colour, (1,), None), ("L", sideways, (3,), 0)]
        for n, (mode, exif, numbers, unused) in enumerate(cases):
            with self.subTest(mode=mode, turned=exif is sideways, numbers=numbers, unused=unused):
                plain, src = self.path("in", f"{n}-plain.jpg"), self.path("in", f"{n}.jpg")
                for path in (plain, src):
                    gradient(size=(64, 48)).convert(mode).save(path, quality=85, exif=exif.tobytes())
                renumber(src, numbers, unused)
                with Image.open(plain) as a, Image.open(src) as b:
                    self.assertEqual(used(b), used(a))
                    self.assertEqual(b.tobytes(), a.tobytes())  # the same picture
                self.mr.strip_file(plain, self.path("out", f"{n}-plain.jpg"))
                dst = self.path("out", f"{n}.jpg")
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                with Image.open(self.path("out", f"{n}-plain.jpg")) as a, Image.open(dst) as b:
                    self.assertEqual(used(b), used(a))
                    self.assertTrue(b.tobytes() == a.tobytes(), "not the pixels of the usual numbers")
        # The first and the last component share a table the middle one does not use.
        src = self.path("in", "010.jpg")
        gradient(size=(64, 48)).save(src, quality=85, exif=colour.tobytes())
        data = bytearray(raw(src))
        data[data.index(b"\xff\xc0") + 18] = 0  # the table of the third component (it used 1)
        with open(src, "wb") as fh:
            fh.write(data)
        self.mr.strip_file(src, self.path("out", "010.jpg"))
        with Image.open(src) as a, Image.open(self.path("out", "010.jpg")) as b:
            self.assertEqual([c[3] for c in a.layer], [0, 1, 0])
            self.assertEqual(used(b), used(a))

    def test_optimized_or_progressive_jpeg_does_not_grow(self):
        # JPEGs from a camera, a phone, the web or an image editor have Huffman tables made for
        # the image and are often progressive: they were rewritten with the standard tables as
        # baseline JPEGs, up to about 10 % bigger than the same image without its metadata.
        img = Image.effect_mandelbrot((256, 192), (-2.0, -1.2, 0.8, 1.2), 100).convert("RGB")
        for name, image, kwargs in (("opt.jpg", img, {"optimize": True}),
                                    ("prog.jpg", img, {"optimize": True, "progressive": True}),
                                    ("grey-prog.jpg", img.convert("L"), {"progressive": True}),
                                    ("q75-444-prog.jpg", img, {"quality": 75, "subsampling": 0, "progressive": True})):
            kwargs = dict({"quality": 85}, **kwargs)
            src = self.path("in", name)
            image.save(src, exif=exif_bytes(), **kwargs)
            bare = io.BytesIO()  # the same image as the source, without its metadata
            image.save(bare, format="JPEG", **kwargs)
            dst = self.path("out", name)
            self.mr.strip_file(src, dst)
            self.assertNoSecret(dst)
            self.assertLessEqual(os.path.getsize(dst), len(bare.getvalue()) * 1.01, name)
            with Image.open(src) as a, Image.open(dst) as b:
                self.assertEqual(b.quantization, a.quantization, name)
                self.assertEqual(JpegImagePlugin.get_sampling(b), JpegImagePlugin.get_sampling(a), name)
                self.assertEqual(bool(b.info.get("progressive")), bool(a.info.get("progressive")), name)
                # Only how the coefficients are stored changed: the pixels of a plain re-encode.
                plain = io.BytesIO()
                sampling = JpegImagePlugin.get_sampling(a)
                a.save(plain, format="JPEG", qtables=a.quantization,
                       **({"subsampling": sampling} if sampling != -1 else {}))
                with Image.open(plain) as c:
                    self.assertEqual(b.tobytes(), c.tobytes(), name)
            # Cleaned again in place (the overwrite mode run twice): left as it is, no more loss.
            before = raw(dst)
            self.assertFalse(self.mr.strip_file(dst, dst), name)
            self.assertTrue(raw(dst) == before, name)

    def test_jpeg_too_big_for_an_optimized_encode_is_still_cleaned(self):
        # An optimized (or progressive) JPEG is encoded in one buffer of about 2 bytes per pixel:
        # pure noise at quality 100 does not fit in it, and must still lose its metadata.
        src = self.path("in", "noise.jpg")
        noise(size=(256, 256)).save(src, quality=100, subsampling=0, exif=exif_bytes())
        self.assertGreater(os.path.getsize(src), 2 * 256 * 256)
        for dst in (self.path("out", "noise.jpg"), src):  # a copy, then in place
            self.mr.strip_file(src, dst)
            self.assertNoSecret(dst)
            with Image.open(dst) as out:
                self.assertEqual((out.format, out.size), ("JPEG", (256, 256)))
        # A progressive one gets the standard coding too (Pillow cannot write a progressive source
        # that big: the failure is forced); any other format's error is not retried.
        prog, png = self.path("in", "prog.jpg"), self.path("in", "a.png")
        gradient().save(prog, quality=90, progressive=True, exif=exif_bytes())
        gradient().save(png, pnginfo=png_info(parameters=SECRET))
        real, calls = self.mr._save_static, []

        def save(img, tmp, out_format, save_kwargs):
            calls.append(("optimize" in save_kwargs, "progressive" in save_kwargs))
            if len(calls) == 1:
                raise OSError("broken data stream when writing image file")
            real(img, tmp, out_format, save_kwargs)

        with mock.patch.object(self.mr, "_save_static", save):
            self.mr.strip_file(prog, self.path("out", "prog.jpg"))
            self.assertEqual(calls, [(True, True), (False, False)])
            self.assertNoSecret(self.path("out", "prog.jpg"))
            calls.clear()
            with self.assertRaises(OSError):
                self.mr.strip_file(png, self.path("out", "a.png"))
            self.assertEqual(len(calls), 1)
        self.assertFalse(os.path.exists(self.path("out", "a.png")))

    def test_gif_comment_removed_frames_kept(self):
        src = self.path("in", "a.gif")
        frames = [Image.new("P", (16, 16), i) for i in range(3)]
        for f in frames:
            f.putpalette([v for i in range(256) for v in (i, 255 - i, (i * 3) % 256)])
        frames[0].save(src, save_all=True, append_images=frames[1:], duration=80, loop=0,
                       comment=SECRET_B)
        self.assertIn(SECRET_B, raw(src))
        dst = self.path("out", "a.gif")
        self.mr.strip_file(src, dst)
        self.assertNoSecret(dst)
        with Image.open(dst) as out:
            self.assertEqual(getattr(out, "n_frames", 1), 3)

    def test_gif_that_plays_once_is_not_made_to_loop(self):
        # A GIF without a NETSCAPE loop block plays once: it became an endless loop.
        frames = [Image.new("P", (16, 16), i) for i in range(3)]
        for f in frames:
            f.putpalette([v for i in range(256) for v in (i, 255 - i, (i * 3) % 256)])
        for name, loop in (("once.gif", None), ("three-times.gif", 3)):
            src = self.path("in", name)
            frames[0].save(src, save_all=True, append_images=frames[1:], duration=[70, 130, 200],
                           comment=SECRET_B, **({} if loop is None else {"loop": loop}))
            self.assertEqual(b"NETSCAPE2.0" in raw(src), loop is not None)
            dst = self.path("out", name)
            self.mr.strip_file(src, dst)
            self.assertNoSecret(dst)
            self.assertEqual(b"NETSCAPE2.0" in raw(dst), loop is not None, name)
            self.assertEqual(loop_and_durations(dst), (loop, [70, 130, 200]), name)

    def test_gif_loop_block_pillow_does_not_read_is_kept(self):
        # Pillow reads the loop count only from a NETSCAPE2.0 block before the first frame: an
        # endless GIF whose loop block comes later, or is the ANIMEXTS1.0 variant, played once.
        palette = bytes((0, 0, 0, 255, 0, 0, 0, 255, 0, 0, 0, 255))  # 4 colours (flags 0xF1)
        head = b"GIF89a" + struct.pack("<HH", 4, 4) + bytes((0xF1, 0, 0)) + palette

        def loop_block(name=b"NETSCAPE2.0", count=0):
            return b"\x21\xff\x0b" + name + b"\x03\x01" + struct.pack("<H", count) + b"\x00"

        def frame(colour):  # a 20 ms graphic control block and a 4x4 image, 3-bit LZW codes
            codes, acc, bits, out = [c for _ in range(16) for c in (4, colour)] + [5], 0, 0, bytearray()
            for code in codes:
                acc, bits = acc | code << bits, bits + 3
                while bits >= 8:
                    out.append(acc & 255)
                    acc, bits = acc >> 8, bits - 8
            out += bytes((acc,)) if bits else b""
            return (b"\x21\xf9\x04\x04\x14\x00\x00\x00" + b"\x2c" + struct.pack("<HHHH", 0, 0, 4, 4)
                    + b"\x00\x02" + bytes((len(out),)) + bytes(out) + b"\x00")

        comment = b"\x21\xfe" + bytes((len(SECRET_B),)) + SECRET_B + b"\x00"
        cases = {  # name: file, loop count of the clean copy (None: no loop block, plays once)
            "late-netscape.gif": (head + comment + frame(1) + loop_block() + frame(2) + b"\x3b", 0),
            "animexts.gif": (head + loop_block(b"ANIMEXTS1.0") + comment + frame(1) + frame(2) + b"\x3b", 0),
            "late-five-times.gif": (head + comment + frame(1) + loop_block(count=5) + frame(2) + b"\x3b", 5),
            "first-netscape.gif": (head + loop_block() + comment + frame(1) + frame(2) + b"\x3b", 0),
            "no-loop.gif": (head + comment + frame(1) + frame(2) + b"\x3b", None),
        }
        for name, (data, loop) in cases.items():
            src, dst = self.path("in", name), self.path("out", name)
            with open(src, "wb") as fh:
                fh.write(data)
            self.mr.strip_file(src, dst)
            self.assertNoSecret(dst)
            self.assertEqual(b"NETSCAPE2.0" in raw(dst), loop is not None, name)
            with Image.open(dst) as out:
                self.assertEqual((out.n_frames, out.info.get("loop")), (2, loop), name)
            self.assertEqual(self.mr._gif_extra_blocks(dst), [], name)

    def test_gif_animation_keeps_its_colours_and_size(self):
        # Every frame reached the GIF encoder as RGBA, which it re-quantizes with a lossy octree
        # (colours shifted even with 200 colours), and "restore to background" made it store
        # every frame whole: an optimized GIF with a small moving element grew about ten times.
        rnd = random.Random(5)
        back = Image.new("P", (160, 120))
        back.putpalette([rnd.randrange(256) for _ in range(768)])
        back.putdata([(x // 8 + y // 6 * 20) % 200 for y in range(120) for x in range(160)])
        frames = []
        for i in range(10):
            frames.append(back.copy())
            frames[-1].paste(250, (i * 8, 40, i * 8 + 16, 56))
        # Control: an animation with a transparent background keeps its transparency.
        pal = [0, 0, 0] + [v for i in range(1, 256) for v in (i, 255 - i, (i * 7) % 256)]
        sprites = []
        for i in range(3):
            sprites.append(Image.new("P", (32, 32), 0))
            sprites[-1].putpalette(pal)
            sprites[-1].paste(10 + i * 20, (i * 8, 8, i * 8 + 12, 20))
        for name, imgs, kwargs in (("moving.gif", frames, {}), ("sprite.gif", sprites, {"transparency": 0, "disposal": 2})):
            src = self.path("in", name)
            imgs[0].save(src, save_all=True, append_images=imgs[1:], duration=50, loop=0,
                         comment=SECRET_B, **kwargs)
            dst = self.path("out", name)
            self.mr.strip_file(src, dst)
            self.assertNoSecret(dst)
            with Image.open(src) as a, Image.open(dst) as b:
                self.assertEqual(b.n_frames, a.n_frames, name)
                for i in range(a.n_frames):
                    a.seek(i)
                    b.seek(i)
                    fa, fb = a.convert("RGBA"), b.convert("RGBA")
                    self.assertTrue(fa.getchannel("A").tobytes() == fb.getchannel("A").tobytes(), f"{name} {i}")
                    if not kwargs:
                        self.assertTrue(fa.tobytes() == fb.tobytes(), f"{name} frame {i}: colours changed")
            if not kwargs:
                self.assertLess(os.path.getsize(dst), 2 * os.path.getsize(src), name)

    def test_transparent_gif_animation_keeps_pixels_of_its_see_through_colour(self):
        # Pillow 9.5 (AUTOMATIC1111) compares GIF frames whose palettes differ by their colours
        # only: an opaque pixel of the colour see-through ones have counted as unchanged. A
        # sticker lost the black outline at the edges of its frames from the second frame on,
        # blinking text of the see-through colour became one still frame, and the see-through
        # areas of the frames after an opaque first frame read as opaque, all reported as cleaned
        # (for good in overwrite mode). Pillow 12.3 (Forge Neo) writes the first two right.
        from PIL import ImageDraw

        def frame(paint, key=(0, 0, 0)):
            # One palette for every frame of a source, and no blank frame after the first: both
            # writers then compare indices and write the source right. 0 is see-through (black
            # or white), 1 opaque black, 2 opaque white, the rest shades.
            f = Image.new("P", (40, 30), 0)
            f.putpalette(list(key) + [0, 0, 0, 255, 255, 255]
                         + [v for i in range(3, 256) for v in (255 - i // 2, i, (i * 5) % 256)])
            paint(ImageDraw.Draw(f))
            return f

        def sticker(k):
            def paint(d):
                x = 2 + 4 * k
                for r in range(12, 0, -1):  # a disc in shades that change from frame to frame
                    d.ellipse((x + 13 - r, 15 - r, x + 13 + r, 15 + r), fill=2 + 9 * r + 3 * k)
                d.ellipse((x, 2, x + 26, 28), outline=1, width=2)  # the black outline
            return frame(paint)

        def dot(d):
            d.point((0, 0), fill=1)

        def text(d):
            dot(d)
            d.rectangle((4, 8, 35, 21), outline=2, width=3)  # blinking white text
            d.line((10, 14, 30, 14), fill=2, width=2)

        white = (255, 255, 255)
        cases = {  # name: frames, all with a see-through background
            "sticker": [sticker(k) for k in range(4)],
            "blink": [frame(text, white), frame(dot, white), frame(text, white), frame(dot, white)],
            "blank first": [frame(lambda d: None), sticker(1), sticker(3)],
            "opaque first": [frame(lambda d: d.rectangle((0, 0, 39, 29), fill=1)), sticker(1), sticker(2)],
            # The visible part of each frame is a full rectangle: cropped to it, a frame uses no
            # see-through entry, and Pillow 9.5 did not declare one when it shrank the palettes.
            # The area cleared around it then read as opaque, and a second cleaning made it so.
            "slider": [frame(lambda d, k=k: d.rectangle((2 + 4 * k, 5, 15 + 4 * k, 20), fill=40)) for k in range(5)],
            "growing band": [frame(lambda d, k=k: d.rectangle((0, 5 + k, 39, 29), fill=40 + k)) for k in range(5)],
            "opaque between": [sticker(0), frame(lambda d: d.rectangle((0, 0, 39, 29), fill=50)), sticker(2),
                               frame(lambda d: d.rectangle((0, 0, 39, 29), fill=60)), sticker(3)],
        }

        def read(path):
            with Image.open(path) as im:
                out = []
                for i in range(im.n_frames):
                    im.seek(i)
                    out.append((im.convert("RGBA").tobytes(), im.info.get("duration")))
                return out

        for name, frames in cases.items():
            src = self.path("gif", name.replace(" ", "_") + ".gif")
            frames[0].save(src, save_all=True, append_images=frames[1:], duration=200, loop=0,
                           transparency=0, disposal=2, optimize=False, comment=SECRET_B)
            before = read(src)
            self.assertEqual(len(before), len(frames), name)  # the source itself is right
            for f, (data, _) in zip(frames, before):
                clear = Image.frombytes("RGBA", f.size, data).getchannel("A").histogram()[0]
                self.assertEqual(clear, f.histogram()[0], name)
            # A copy, in place, then the clean file cleaned again: Pillow 12.3's own writer
            # gave an opaque first frame no see-through entry, so Pillow (and any viewer that
            # clears to the background colour) read the later see-through areas as opaque,
            # and a second cleaning (e.g. overwrite mode again) made them opaque for good.
            for dst in (self.path("out", os.path.basename(src)), src, src):
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                after = read(dst)
                self.assertEqual([d for _, d in after], [d for _, d in before], f"{name}: frames merged")
                for i, ((a, _), (b, _)) in enumerate(zip(before, after)):
                    fa, fb = Image.frombytes("RGBA", (40, 30), a), Image.frombytes("RGBA", (40, 30), b)
                    self.assertTrue(fa.getchannel("A").tobytes() == fb.getchannel("A").tobytes(),
                                    f"{name} frame {i}: pixels lost or gained")
                    seen = Image.new("RGBA", fa.size)
                    seen.paste(fa, (0, 0), fa.getchannel("A"))
                    shown = Image.new("RGBA", fb.size)
                    shown.paste(fb, (0, 0), fb.getchannel("A"))
                    self.assertTrue(seen.tobytes() == shown.tobytes(), f"{name} frame {i}: colours changed")

    def test_gif_with_transparency_keeps_its_exact_shades(self):
        # A GIF with see-through pixels reached the GIF encoder as RGBA, which it reduces with a
        # lossy octree: a gradient of 200 shades came out as 13 bands, also in a still GIF. With
        # at most 255 visible colours the palette is now built exactly.
        w, h = 200, 20
        palette = [0, 0, 0] + [v for i in range(1, 201) for v in (i, 255 - i, (i * 3) % 256)]
        shades = [1 + x for y in range(h) for x in range(w)]
        holed = [0 if y < 5 else 1 + (x + 7) % 200 for y in range(h) for x in range(w)]
        holed_low = [0 if y >= 15 else 1 + (x + 3) % 200 for y in range(h) for x in range(w)]

        def visible(path):
            found = []
            for _, size, data in pages(path, "RGBA"):
                f = Image.frombytes("RGBA", size, data)
                v = Image.new("RGBA", size)
                v.paste(f, (0, 0), f.getchannel("A"))  # see-through pixels: (0, 0, 0, 0)
                found.append(v.tobytes())
            return found

        cases = [("still.gif", [holed]),
                 ("opaque_first.gif", [shades, holed, holed_low]),
                 # An animated sticker: on Forge Neo (Pillow 12 or later) it was still reduced.
                 ("clear_first.gif", [holed, holed_low, shades, holed])]
        for name, frames in cases:
            src = self.path("gif", name)
            with open(src, "wb") as fh:
                fh.write(gif_file((w, h), [(f, palette, 100) for f in frames], SECRET_B))
            before = visible(src)
            self.assertEqual(len(before), len(frames), name)
            self.assertIn(b"\0\0\0\0", before[-1 if name == "opaque_first.gif" else 0], name)
            for dst in (self.path("out", name), src, src):  # a copy, in place, then cleaned again
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                after = visible(dst)
                self.assertEqual(len(after), len(before), name)
                for i, (a, b) in enumerate(zip(before, after)):
                    self.assertTrue(a == b, f"{name} frame {i}: shades or transparency changed")

    def test_gif_frame_that_goes_past_the_canvas_is_cropped_to_it(self):
        # Pillow 13 (Forge Neo) enlarges the image from a frame that goes past the canvas on: the
        # frames then had different sizes, and the GIF was refused with a message about HEIC files
        # and kept its prompt. A browser (and Pillow 9.5) shows the canvas only.
        w, h = 40, 30
        palette = [0, 0, 0, 255, 0, 0, 0, 0, 255, 0, 255, 0]
        full, half = [1] * (w * h), [0] * (w * 15) + [1] * (w * 15)
        patch = [2] * 50 + [3] * 50  # 10x10
        rgba = {0: (0, 0, 0, 0), 1: (255, 0, 0, 255), 2: (0, 0, 255, 255), 3: (0, 255, 0, 255)}
        for name, first, box, disposal in (("right", full, (35, 5, 10, 10), 1), ("below", full, (3, 25, 10, 10), 1),
                                           ("corner", half, (35, 25, 10, 10), 1), ("clear", half, (35, 5, 10, 10), 2)):
            second = list(first) if disposal == 1 else [0] * (w * h)  # 2: drawn on a cleared canvas
            for i, v in enumerate(patch):
                x, y = box[0] + i % 10, box[1] + i // 10
                if x < w and y < h:
                    second[y * w + x] = v
            shown = [bytes(c for v in f for c in rgba[v]) for f in (first, second, full)]
            src = self.path("gif", name + ".gif")
            with open(src, "wb") as fh:
                fh.write(gif_file((w, h), [(first, palette, 100), (patch, palette, 200, box), (full, palette, 300)],
                                  SECRET_B, disposal))
            for dst in (self.path("out", name + ".gif"), src):  # a copy, then in place
                with self.subTest(dst):
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    self.assertEqual(gif_layout(raw(dst))[0], (w, h))
                    self.assertEqual([size for _, size, _ in pages(dst)], [(w, h)] * 3)
                    for i, (_, size, data) in enumerate(pages(dst, "RGBA")):
                        f, seen = Image.frombytes("RGBA", size, data), Image.new("RGBA", size)
                        seen.paste(f, (0, 0), f.getchannel("A"))  # see-through pixels: (0, 0, 0, 0)
                        self.assertTrue(seen.tobytes() == shown[i], f"frame {i}")
                    with Image.open(dst) as out:
                        self.assertEqual(out.info.get("loop"), 0)
                        for i, duration in enumerate((100, 200, 300)):
                            out.seek(i)
                            self.assertEqual(out.info.get("duration"), duration)

    def test_transparent_gif_animation_with_blank_frames_is_written_whole(self):
        # A blinking sticker: every second frame has nothing visible. For the writer of Pillow
        # 9.5 (AUTOMATIC1111), which compares colours only, such a frame must get a see-through
        # colour of its own: with the one of the other frames it found the frame equal to its
        # background and wrote a broken file (frame boxes outside the canvas, data ending early).
        # Pillow still reads that file; a strict decoder (e.g. a web browser) does not.
        from PIL import ImageDraw

        def sticker(x):
            f = Image.new("RGBA", (48, 40), (0, 0, 0, 0))
            ImageDraw.Draw(f).ellipse((x, 4, x + 30, 34), fill=(250, 200, 30, 255), outline=(0, 0, 0, 255), width=3)
            return f

        blank = Image.new("RGBA", (48, 40), (0, 0, 0, 0))
        palette_frames = self.mr._gif_keyed_frames([sticker(4), blank, sticker(14), blank])
        keys = [tuple(p.getpalette()[:3]) for p in palette_frames]  # entry 0 is the see-through one
        self.assertEqual([p.info.get("transparency") for p in palette_frames], [0, 0, 0, 0])
        self.assertEqual(keys[0], keys[2])
        self.assertEqual(keys[1], keys[3])
        self.assertNotEqual(keys[1], keys[0], "a blank frame has the see-through colour of the others")
        for p in palette_frames[::2]:  # neither colour is the colour of a visible pixel
            visible = {tuple(p.getpalette()[3 * i:3 * i + 3]) for i in set(p.getdata()) if i}
            self.assertFalse(visible & {keys[0], keys[1]}, visible)

        # The same animation as a file, through strip_file.
        def indices(x):
            f = Image.new("P", (48, 40), 0)
            ImageDraw.Draw(f).ellipse((x, 4, x + 30, 34), fill=2, outline=1, width=3)
            return list(f.getdata())

        palette = [0, 0, 0, 0, 0, 0, 250, 200, 30]
        src = self.path("gif", "blink.gif")
        with open(src, "wb") as fh:
            fh.write(gif_file((48, 40), [(indices(4), palette, 200), ([0] * 48 * 40, palette, 300),
                                         (indices(14), palette, 200), ([0] * 48 * 40, palette, 300)], SECRET_B))
        self.assertEqual(gif_layout(raw(src)), ((48, 40), [(0, 0, 48, 40)] * 4))  # the source is right
        before = pages(src, "RGBA")
        with Image.open(src) as im:
            durations = []
            for i in range(im.n_frames):
                im.seek(i)
                durations.append(im.info.get("duration"))
        self.assertEqual(len(before), 4)
        self.assertEqual(durations, [200, 300, 200, 300])
        dst = self.path("out", "blink.gif")
        self.mr.strip_file(src, dst)
        self.assertNoSecret(dst)
        canvas, boxes = gif_layout(raw(dst))  # every block readable up to the end of the file
        self.assertEqual(canvas, (48, 40))
        self.assertEqual(len(boxes), 4, boxes)
        for left, top, w, h in boxes:
            self.assertTrue(w > 0 and h > 0 and left + w <= 48 and top + h <= 40, boxes)
        with Image.open(dst) as im:
            got = []
            for i in range(im.n_frames):
                im.seek(i)
                got.append(im.info.get("duration"))
        self.assertEqual(got, durations)
        after = pages(dst, "RGBA")
        self.assertEqual(len(after), 4)
        for i, ((_, _, a), (_, _, b)) in enumerate(zip(before, after)):
            fa, fb = Image.frombytes("RGBA", (48, 40), a), Image.frombytes("RGBA", (48, 40), b)
            self.assertTrue(fa.getchannel("A").tobytes() == fb.getchannel("A").tobytes(), f"frame {i}")
            seen, shown = Image.new("RGBA", fa.size), Image.new("RGBA", fb.size)
            seen.paste(fa, (0, 0), fa.getchannel("A"))
            shown.paste(fb, (0, 0), fb.getchannel("A"))
            self.assertTrue(seen.tobytes() == shown.tobytes(), f"frame {i}: colours changed")

    def test_apng_text_removed_frames_kept(self):
        src = self.path("in", "anim.png")
        frames = [gradient("RGBA"), gradient("RGBA").transpose(Image.FLIP_LEFT_RIGHT)]
        frames[0].save(src, save_all=True, append_images=frames[1:], duration=100, loop=0,
                       pnginfo=png_info(parameters=SECRET))
        dst = self.path("out", "anim.png")
        self.mr.strip_file(src, dst)
        self.assertNoSecret(dst)
        with Image.open(dst) as out:
            self.assertEqual(getattr(out, "n_frames", 1), 2)

    def test_apng_hidden_default_image_stays_hidden(self):
        # An APNG may show a still image only to viewers without APNG support: it became a
        # visible 100 ms frame at the start of every loop.
        poster, red, blue = (Image.new("RGBA", (16, 16), c) for c in ((255, 255, 255, 255),
                                                                      (255, 0, 0, 255), (0, 0, 255, 255)))
        src = self.path("in", "poster.png")
        poster.save(src, save_all=True, append_images=[red, blue], default_image=True,
                    duration=[40, 80], loop=2, pnginfo=png_info(parameters=SECRET))
        with Image.open(src) as im:
            self.assertTrue(im.info.get("default_image"))
        dst = self.path("out", "poster.png")
        self.mr.strip_file(src, dst)
        self.assertNoSecret(dst)
        data = raw(dst)
        actl = data.find(b"acTL")
        self.assertEqual(struct.unpack(">I", data[actl + 4:actl + 8])[0], 2)  # animation frames
        self.assertLess(data.find(b"IDAT"), data.find(b"fcTL"))  # the still image is outside it
        with Image.open(dst) as out:
            self.assertTrue(out.info.get("default_image"))
            self.assertEqual((out.n_frames, out.info.get("loop")), (3, 2))
            seen = []
            for i in (1, 2):
                out.seek(i)
                seen.append((out.convert("RGBA").getpixel((0, 0)), out.info.get("duration")))
            self.assertEqual(seen, [((255, 0, 0, 255), 40), ((0, 0, 255, 255), 80)])

    def test_animation_that_cannot_be_written_is_never_flattened_in_silence(self):
        # An animation the encoder could not write was saved as its first frame alone and reported
        # as cleaned: on AUTOMATIC1111 (Pillow 9.5 cannot write an APNG frame shown for 65.5 seconds
        # or more) such a slideshow lost its animation, for good in overwrite mode. Only a GIF falls
        # back to one clean still frame (as documented); an APNG or a WebP is left as it is.
        def rows(colour):
            return zlib.compress((b"\x00" + bytes(colour) * 4) * 4)

        red, green, blue = (255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255)
        # A 70 s slide; then two identical 40 s slides, which Pillow 9.5 merges into one 80 s frame;
        # then a 70 s slide first, with no hidden still image (the first frame counts as well).
        for name, slides in (("slides.png", ((red, 1), (green, 70), (blue, 1))),
                             ("merged.png", ((red, 1), (green, 40), (green, 40))),
                             ("first.png", ((green, 70), (red, 1), (blue, 1)))):
            data = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 6, 0, 0, 0))
                    + png_chunk(b"acTL", struct.pack(">II", 3, 0)) + png_chunk(b"tEXt", b"parameters\x00" + SECRET_B))
            seq = 0
            for i, (colour, delay) in enumerate(slides):
                data += png_chunk(b"fcTL", struct.pack(">IIIIIHHBB", seq, 4, 4, 0, 0, delay, 1, 0, 0))  # delay/1 s
                seq += 1
                if i:
                    data += png_chunk(b"fdAT", struct.pack(">I", seq) + rows(colour))
                    seq += 1
                else:
                    data += png_chunk(b"IDAT", rows(colour))
            data += png_chunk(b"IEND", b"")
            src = self.path("in", name)
            with open(src, "wb") as fh:
                fh.write(data)
            with Image.open(src) as im:
                self.assertEqual(im.n_frames, 3)
            try:
                self.mr.strip_file(src, src)  # in place, as the overwrite mode
            except ValueError as exc:  # Pillow 9.5: left as it is (listed as an error)
                self.assertTrue(raw(src) == data, name)
                # The reason shown in the report is plain, not Pillow's "'H' format requires ...".
                self.assertEqual(str(exc), self.mr._APNG_DURATION_ERROR, name)
                self.assertIn("65.5 seconds", str(exc))
            else:
                self.assertNoSecret(src)
                if name == "slides.png":
                    with Image.open(src) as out:
                        self.assertEqual(out.n_frames, 3)
                        out.seek(1)
                        self.assertEqual(out.info.get("duration"), 70000)
        # Any animation the encoder cannot write, on every host.
        def cannot_write(*args, **kwargs):
            raise struct.error("the animation cannot be written")

        Image.init()
        frames = [gradient("RGBA"), gradient("RGBA").transpose(Image.FLIP_LEFT_RIGHT)]
        for name, fmt, extra in (("anim.png", "PNG", {"pnginfo": png_info(parameters=SECRET)}),
                                 ("anim.webp", "WEBP", {"lossless": True, "exif": exif_bytes()}),
                                 ("anim.gif", "GIF", {"comment": SECRET_B})):
            src = self.path("anim", name)
            frames[0].save(src, save_all=True, append_images=frames[1:], duration=[100, 150], loop=0, **extra)
            before = raw(src)
            with mock.patch.dict(Image.SAVE_ALL, {fmt: cannot_write}):
                if fmt == "GIF":
                    self.mr.strip_file(src, src)
                    self.assertNoSecret(src)
                    with Image.open(src) as out:
                        self.assertEqual(getattr(out, "n_frames", 1), 1)
                else:
                    with self.assertRaises(struct.error):
                        self.mr.strip_file(src, src)
                    self.assertTrue(raw(src) == before, name)
        self.assertEqual(sorted(os.listdir(os.path.dirname(src))), ["anim.gif", "anim.png", "anim.webp"])

    def test_gif_animation_is_not_flattened_when_the_disk_or_the_memory_is_full(self):
        # Any error while a GIF animation was written made it fall back to its first frame, also a
        # full disk (one frame still fitted) or no free memory: in overwrite mode the animation was
        # lost for good, under a report saying the file was cleaned. Only an animation the encoder
        # cannot write falls back (see the test above).
        def disk_full(im, fp, filename):
            fp.write(b"GIF89a, the first part of the animation")
            raise OSError(errno.ENOSPC, "No space left on device")

        def no_memory(*args, **kwargs):
            raise MemoryError()

        Image.init()
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        opaque = [gradient("RGBA"), gradient("RGBA").transpose(Image.FLIP_LEFT_RIGHT)]
        for f in opaque:
            f.putalpha(255)
        holed = [f.copy() for f in opaque]
        for f in holed:
            f.paste((0, 0, 0, 0), (0, 0, 20, 10))
        disk = (OSError, "No space left on device", mock.patch.dict(Image.SAVE_ALL, {"GIF": disk_full}))
        memory = (MemoryError, "not enough free memory", mock.patch.dict(Image.SAVE_ALL, {"GIF": no_memory}))
        # Called only for an animation with transparency.
        palettes = (MemoryError, "not enough free memory", mock.patch.object(self.mr, "_gif_keyed_frames", no_memory))
        for name, frames, failures in (("opaque.gif", opaque, (disk, memory)),
                                       ("holed.gif", holed, (disk, memory, palettes))):
            for n, (fails, text, patch) in enumerate(failures):
                with self.subTest(name, failure=n):
                    src = self.path("lib", name)
                    frames[0].save(src, save_all=True, append_images=frames[1:], duration=[100, 150], loop=0,
                                   disposal=2, comment=SECRET_B)
                    before = raw(src)
                    with patch, contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                        with self.assertRaises(fails):
                            self.mr.strip_file(src, src)
                        self.assertTrue(raw(src) == before)
                        report = self.mr.clean_directory(os.path.dirname(src), False)
                    self.assertIn("cleaned: 0 — errors: 1", report)
                    self.assertIn(text, report)
                    self.assertTrue(raw(src) == before)
                    self.assertEqual(os.listdir(os.path.dirname(src)), [name])  # nor a temporary file
                    self.mr.strip_file(src, src)  # once there is room again
                    self.assertNoSecret(src)
                    with Image.open(src) as out:
                        self.assertEqual(out.n_frames, 2)
                    os.remove(src)
        # The description at the top of the source file promised one clean frame in every case.
        self.assertRegex(" ".join(self.mr.__doc__.split()),
                         r"only a GIF becomes one clean frame \([^)]*disk or the RAM is full[^)]*error")

    def test_apng_whose_transparency_changes_alone_is_never_flattened_in_silence(self):
        # Pillow 9.5 (AUTOMATIC1111) compares APNG frames by their colours only: a frame that
        # changes only its transparency (a fade) was merged into the one before, and a change of
        # transparency outside the area where the colours change was lost. The cleaned file came
        # out as one still frame, reported as cleaned (for good in overwrite mode). Such a file is
        # now left as it is and listed as an error where the writer is like that; Pillow 12.3
        # (Forge Neo) writes it whole.
        def rows(pixels):
            return zlib.compress(b"\x00" + bytes(v for p in pixels for v in p))

        def apng(frames, still=None):  # frames: one row of RGBA pixels each, SOURCE, no disposal
            w = len(frames[0])
            data = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", w, 1, 8, 6, 0, 0, 0))
                    + png_chunk(b"acTL", struct.pack(">II", len(frames), 0))
                    + png_chunk(b"tEXt", b"parameters\x00" + SECRET_B))
            if still is not None:
                data += png_chunk(b"IDAT", rows(still))
            seq = 0
            for i, pixels in enumerate(frames):
                data += png_chunk(b"fcTL", struct.pack(">IIIIIHHBB", seq, w, 1, 0, 0, 1, 10, 0, 0))
                seq += 1
                if i or still is not None:
                    data += png_chunk(b"fdAT", struct.pack(">I", seq) + rows(pixels))
                    seq += 1
                else:
                    data += png_chunk(b"IDAT", rows(pixels))
            return data + png_chunk(b"IEND", b"")

        # The writer of this host, probed as the extension must probe it.
        buf = io.BytesIO()
        Image.new("RGBA", (1, 1), (255, 255, 255, 255)).save(
            buf, format="PNG", save_all=True, append_images=[Image.new("RGBA", (1, 1), (255, 255, 255, 128))])
        buf.seek(0)
        with Image.open(buf) as probe:
            sees_alpha = probe.n_frames == 2
        self.assertEqual(self.mr._apng_writer_sees_alpha(), sees_alpha)
        red, black, green = (255, 0, 0), (0, 0, 0), (0, 255, 0)
        lost = {  # name: frames whose alpha change the colour-only writer loses
            "fade": [[red + (255,)], [red + (128,)], [red + (40,)]],
            "outside the colour change": [[black + (255,), red + (255,)], [black + (0,), green + (255,)]],
        }
        kept = {  # name: (still image or None, frames) written right by every host
            "soft edges that move": (None, [[red + (255,), red + (128,)], [green + (128,), green + (255,)]]),
            "still image outside the animation": ([red + (255,)], [[red + (128,)], [(0, 0, 255, 128)]]),
        }
        cases = [(n, None, f, not sees_alpha) for n, f in lost.items()] + [(n, s, f, False) for n, (s, f) in kept.items()]
        for name, still, frames, refused in cases:
            data = apng(frames, still)
            src = self.path("alpha", name.replace(" ", "_") + ".png")
            with open(src, "wb") as fh:
                fh.write(data)
            if refused:
                with self.assertRaisesRegex(ValueError, "transparency", msg=name):
                    self.mr.strip_file(src, src)  # in place, as the overwrite mode
                self.assertTrue(raw(src) == data, name)
                continue
            self.mr.strip_file(src, src)
            self.assertNoSecret(src)
            with Image.open(src) as out:
                self.assertEqual(out.n_frames, len(frames) + (still is not None), name)
                seen = []
                for i in range(out.n_frames):
                    out.seek(i)
                    frame = out.convert("RGBA")
                    seen.append([frame.getpixel((x, 0)) for x in range(frame.width)])
            self.assertEqual(seen[1:] if still is not None else seen, frames, name)
        self.assertEqual(len(os.listdir(os.path.dirname(src))), len(cases))  # no temporary file left

    def test_multipage_tiff_keeps_every_page(self):
        # Pages 2..n were dropped, and a 16-bit page became solid white (RGBA conversion).
        pages = [noise(), Image.new("L", (20, 10), 90), Image.new("I;16", (8, 8), 25000),
                 Image.new("I;16", (8, 8), 5000)]
        src = self.path("in", "scan.tif")
        pages[0].save(src, save_all=True, append_images=pages[1:], compression="tiff_lzw",
                      description=SECRET)
        self.assertIn(SECRET_B, raw(src))
        with Image.open(src) as im:
            before = []
            for i in range(im.n_frames):
                im.seek(i)
                before.append((im.mode, im.size, im.tobytes()))
        for dst in (self.path("out", "scan.tif"), src):  # a copy, then in place (overwrite mode)
            self.mr.strip_file(src, dst)
            self.assertNoSecret(dst)
            with Image.open(dst) as out:
                self.assertEqual(out.n_frames, len(before))
                for i, page in enumerate(before):
                    out.seek(i)
                    self.assertEqual((out.mode, out.size, out.tobytes()), page, f"{dst} page {i}")

    def test_palette_tiff_with_alpha_keeps_its_colours(self):
        # A palette TIFF with an alpha channel (Pillow mode "PA") was rebuilt without its palette:
        # only the indexes were left (black on Forge Neo, the grey of the palette index on
        # AUTOMATIC1111), and it was reported as cleaned; in overwrite mode the original was gone.
        def pa(colours, alphas):
            img = Image.new("P", (len(colours), 2))
            img.putpalette([c for rgb in colours for c in rgb])
            img.putdata(list(range(len(colours))) * 2)
            img = img.convert("PA")
            alpha = Image.new("L", img.size)
            alpha.putdata(alphas * 2)
            img.putalpha(alpha)
            return img

        first = pa([(255, 0, 0), (0, 255, 0), (0, 0, 255), (200, 150, 50)], [255, 255, 128, 255])
        second = pa([(10, 20, 30), (240, 230, 220), (90, 0, 160)], [0, 64, 255])
        palette = Image.new("P", (3, 2))
        palette.putpalette([0, 0, 0, 30, 140, 250, 250, 140, 30])
        palette.putdata([0, 1, 2] * 2)
        cases = {"one.tif": [first], "two.tif": [first, second], "mixed.tif": [first, palette]}
        for name, imgs in cases.items():
            src = self.path("in", name)
            imgs[0].save(src, save_all=True, append_images=imgs[1:], description=SECRET)
            with Image.open(src) as im:
                self.assertEqual(im.mode, "PA", name)  # what the hosts' Pillow reads
            before = [p[2] for p in pages(src, "RGBA")]
            self.assertEqual(before, [i.convert("RGBA").tobytes() for i in imgs], name)
            for dst in (self.path("out", name), src):  # a copy, then in place (overwrite mode)
                with self.subTest(name=name, dst=dst):
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    self.assertEqual([p[2] for p in pages(dst, "RGBA")], before)
        # The PNG Info button rebuilds the image it is given the same way.
        clean = self.mr._build_clean_static(first)
        self.assertEqual(clean.convert("RGBA").tobytes(), first.convert("RGBA").tobytes())

    def test_palette_tiff_with_an_8bit_colour_table_keeps_its_colours(self):
        # Some old programs write the colour table of a palette TIFF with values from 0 to 255, not
        # 0 to 65535. Other readers (libtiff, Windows) know it; Pillow divides them by 256 all the
        # same, so the image was rewritten all black and reported as cleaned.
        def image(colours, alphas=None):
            img = Image.new("P", (len(colours), 2))
            img.putpalette([c for rgb in colours for c in rgb])
            img.putdata(list(range(len(colours))) * 2)
            if alphas:
                img = img.convert("PA")
                alpha = Image.new("L", img.size)
                alpha.putdata(alphas * 2)
                img.putalpha(alpha)
            return img

        def colour_tables_in_8_bits(path):
            data = raw(path)
            with Image.open(path) as im:
                for page in range(im.n_frames):
                    im.seek(page)
                    table = im.tag_v2[320]
                    old = struct.pack(f"<{len(table)}H", *table)
                    self.assertEqual(data.count(old), 1)
                    data = data.replace(old, struct.pack(f"<{len(table)}H", *(v // 256 for v in table)))
            with open(path, "wb") as fh:
                fh.write(data)

        one, two = [(200, 30, 40), (20, 180, 60), (30, 60, 220)], [(255, 255, 255), (1, 2, 3), (90, 0, 160)]
        alphas = [255, 128, 0]
        cases = {"still.tif": [(one, None)], "pages.tif": [(one, None), (two, None)],
                 "alpha.tif": [(one, alphas)], "alpha-pages.tif": [(two, alphas), (one, None)]}
        for name, content in cases.items():
            expected = [bytes(v for _row in range(2) for c, a in zip(colours, alpha or [255] * 3) for v in c + (a,))
                        for colours, alpha in content]
            for narrow in (True, False):  # False: the usual 16-bit table, as before
                src = self.path("in", name)
                imgs = [image(*c) for c in content]
                imgs[0].save(src, save_all=True, append_images=imgs[1:], description=SECRET)
                if narrow:
                    colour_tables_in_8_bits(src)
                for dst in (self.path("out", name), src):  # a copy, then in place (overwrite mode)
                    with self.subTest(name=name, narrow=narrow, dst=dst):
                        self.mr.strip_file(src, dst)
                        self.assertNoSecret(dst)
                        self.assertEqual([p[2] for p in pages(dst, "RGBA")], expected)
        # 4 bits per pixel: a table of 16 colours.
        table = [v for band in zip(*one) for v in list(band) + [0] * 13]
        tags = [(256, 3, 1, 3), (257, 3, 1, 1), (258, 3, 1, 4), (259, 3, 1, 1), (262, 3, 1, 3), (273, 4, 1, 8),
                (277, 3, 1, 1), (278, 3, 1, 1), (279, 4, 1, 2), (320, 3, 48, 10)]
        src = self.path("in", "four.tif")
        with open(src, "wb") as fh:
            fh.write(b"II*\0" + struct.pack("<I", 106) + b"\x01\x20" + struct.pack("<48H", *table)
                     + struct.pack("<H", len(tags)) + b"".join(struct.pack("<HHII", *t) for t in tags) + bytes(4))
        self.mr.strip_file(src, src)
        self.assertEqual([p[2] for p in pages(src, "RGB")], [bytes(v for c in one for v in c)])

    def test_16bit_colour_tiff_is_left_as_it_is(self):
        # Pillow reads a TIFF with 16 bits per colour sample (RGB, RGBA) as 8 bits per sample: it
        # was written back with the high byte of each sample only (0/257/1000 -> 0/1/3) and
        # reported as cleaned; in overwrite mode the 16-bit original was gone. It is refused.
        cases = {"rgb.tif": tiff_rgb(3), "rgba.tif": tiff_rgb(4), "pages.tif": tiff_rgb(3, bits=(8, 16))}
        folder = os.path.dirname(self.path("deep", "rgb.tif"))
        out = os.path.dirname(self.path("out", "rgb.tif"))
        for name, data in cases.items():
            src = os.path.join(folder, name)
            with open(src, "wb") as fh:
                fh.write(data)
            with Image.open(src) as im:  # what Pillow makes of it (last page)
                im.seek(im.n_frames - 1)
                self.assertEqual((im.mode, max(im.tag_v2[258])), ("RGBA" if name == "rgba.tif" else "RGB", 16))
            for dst in (os.path.join(out, name), src):  # a copy, then in place
                with self.subTest(name=name, dst=dst):
                    with self.assertRaises(ValueError):
                        self.mr.strip_file(src, dst)
                    self.assertTrue(raw(src) == data)
        self.assertEqual(os.listdir(out), [])
        self.assertEqual(sorted(os.listdir(folder)), sorted(cases))  # no temporary file left
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        report = self.mr.clean_directory(folder, False)
        self.assertIn("cleaned: 0 — errors: 3", report)
        self.assertIn("16-bit colour TIFF", report)
        self.assertTrue({n: raw(os.path.join(folder, n)) for n in cases} == cases)
        # 16-bit grey (see test_multipage_tiff_keeps_every_page) and every other TIFF are cleaned.
        for mode in ("1", "L", "LA", "RGB", "RGBA", "CMYK", "I;16", "I", "F"):
            src = self.path("modes", f"{mode.replace(';', '')}.tif")
            bands = len(Image.new(mode, (1, 1)).getbands())
            Image.new(mode, (6, 4), 100 if bands == 1 else (100,) * bands).save(src, description=SECRET)
            before = pages(src)
            self.mr.strip_file(src, src)
            self.assertNoSecret(src)
            self.assertEqual(pages(src), before, mode)

    def test_tiff_channel_the_image_library_does_not_read_is_never_dropped(self):
        # A channel that ExtraSamples calls "unspecified" (e.g. a mask or an alpha channel added in a
        # photo editor) is skipped by Pillow without a word: the file was written back without it and
        # reported as cleaned, so in overwrite mode it was gone. Pillow 9.5 (AUTOMATIC1111) reads the
        # first one of an RGB image (mode RGBX): there it stays, and the file is cleaned.
        rgb = (2, 3, ())
        cases = {"cmyk.tif": [(5, 5, (0,))], "rgb2.tif": [(2, 5, (0, 0))], "alpha.tif": [(2, 5, (2, 0))],
                 "rgb1.tif": [(2, 4, (0,))], "second.tif": [rgb, (2, 4, (0,))], "grey.tif": [(1, 2, (0,))],
                 "palette.tif": [(3, 2, (0,))], "mask.png": [(5, 5, (0,))]}  # the last one: a TIFF by content
        refused = []
        for name, content in cases.items():
            src, data = self.path("extra", name), tiff_channels(*content)
            with open(src, "wb") as fh:
                fh.write(data)
            stored, read = [samples for _photometric, samples, _extra in content], None
            try:
                read = [len(Image.new(mode, (1, 1)).getbands()) for mode, _size, _pixels in pages(src)]
            except Image.UnidentifiedImageError:
                pass  # Pillow 9.5 cannot open the grey and the palette one
            if name in ("cmyk.tif", "rgb2.tif", "alpha.tif", "mask.png"):
                self.assertNotEqual(read, stored, name)  # on both hosts
            for dst in (self.path("extra_out", name), src):  # a copy, then in place
                with self.subTest(name=name, dst=dst):
                    if read == stored:
                        before = pages(src)
                        self.mr.strip_file(src, dst)
                        self.assertEqual(pages(dst), before)
                        self.assertNoSecret(dst)
                        continue
                    with self.assertRaises((ValueError, Image.UnidentifiedImageError)) as caught:
                        self.mr.strip_file(src, dst)
                    if read is not None:
                        self.assertIn("extra channel", str(caught.exception))
                    self.assertTrue(raw(src) == data)
                    self.assertEqual(os.path.exists(dst), dst == src)
            if read != stored:
                refused.append(name)
        folder = os.path.dirname(self.path("extra", "cmyk.tif"))
        self.assertEqual(sorted(os.listdir(folder)), sorted(cases))  # no temporary file left
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        report = self.mr.clean_directory(folder, False)
        self.assertIn(f"cleaned: {len(cases) - len(refused)} — errors: {len(refused)}", report)
        self.assertIn("TIFF with an extra channel", report)
        # Nothing is lost in these: they are cleaned as before (also without a SamplesPerPixel tag,
        # or with a fourth RGB sample that no ExtraSamples tag describes).
        for name, content in {"rgb.tif": [rgb], "rgba.tif": [(2, 4, (2,))], "premultiplied.tif": [(2, 4, (1,))],
                              "untold.tif": [(2, 4, ())], "cmyk4.tif": [(5, 4, ())], "grey1.tif": [(1, 1, ())],
                              "la.tif": [(1, 2, (2,))], "palette1.tif": [(3, 1, ())],
                              "pages.tif": [rgb, (1, 1, ()), (2, 4, (2,))]}.items():
            with self.subTest(name=name):
                src = self.path("whole", name)
                with open(src, "wb") as fh:
                    fh.write(tiff_channels(*content))
                before = pages(src, "RGBA")
                self.mr.strip_file(src, src)
                self.assertNoSecret(src)
                self.assertEqual(pages(src, "RGBA"), before)

    def test_tiff_thumbnail_never_takes_the_place_of_the_photo_behind_it(self):
        # In a TIFF built as raw photo files are (TIFF/EP, a renamed NEF or DNG) the first image is
        # a thumbnail and the photo lies in a SubIFD, which Pillow neither reads nor counts: only the
        # thumbnail was written back, reported as cleaned, so in overwrite mode the photo was gone.
        small, full = (16, 12), (64, 48)
        cases = {"photo.tif": [(1, small, full)], "second.tif": [(0, full, None), (1, small, full)],
                 "photo.jpg": [(1, small, full)]}  # the last one: a TIFF by content
        for name, content in cases.items():
            src, data = self.path("raw", name), tiff_thumbnail(*content)
            with open(src, "wb") as fh:
                fh.write(data)
            self.assertEqual([size for _mode, size, _pixels in pages(src)], [page[1] for page in content])
            for dst in (self.path("raw_out", name), src):  # a copy, then in place
                with self.subTest(name=name, dst=dst):
                    with self.assertRaisesRegex(ValueError, "thumbnail"):
                        self.mr.strip_file(src, dst)
                    self.assertTrue(raw(src) == data)
                    self.assertEqual(os.path.exists(dst), dst == src)
        folder = os.path.dirname(self.path("raw", "photo.tif"))
        self.assertEqual(sorted(os.listdir(folder)), sorted(cases))  # no temporary file left
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        report = self.mr.clean_directory(folder, False)
        self.assertIn(f"cleaned: 0 — errors: {len(cases)}", report)
        self.assertIn("thumbnail", report)
        self.assertTrue(raw(os.path.join(folder, "photo.tif")) == tiff_thumbnail(*cases["photo.tif"]))
        # Nothing is lost in these: a pyramid (the full image first, smaller versions of it in the
        # SubIFD), a thumbnail that is a page beside the photo, a reduced image on its own.
        for name, content in {"pyramid.tif": [(0, full, small)], "beside.tif": [(0, full, None), (1, small, None)],
                              "pyramids.tif": [(0, full, small), (0, full, small)],
                              "alone.tif": [(1, small, None)]}.items():
            with self.subTest(name=name):
                src = self.path("whole", name)
                with open(src, "wb") as fh:
                    fh.write(tiff_thumbnail(*content))
                before = pages(src)
                self.mr.strip_file(src, src)
                self.assertNoSecret(src)
                self.assertEqual(pages(src), before)

    def test_tiff_whose_zero_is_white_does_not_become_a_negative(self):
        # A 16-bit or float grey TIFF may store white as zero (PhotometricInterpretation 0). Pillow
        # reads its values as they are and always writes "zero is black": the clean file was a
        # negative, reported as cleaned. (Pillow turns the values of an 8-bit one itself.)
        deep = [[0, 1, 300], [33287, 65000, 65535]]
        grey, unit = [[0, 1, 90], [128, 200, 255]], [[0.0, 0.125, 0.25], [0.5, 0.75, 1.0]]
        cases = {"16.tif": [(16, 0, deep)], "16-black.tif": [(16, 1, deep)], "8.tif": [(8, 0, grey)],
                 "float.tif": [(32, 0, unit)], "float-black.tif": [(32, 1, unit)],
                 "pages.tif": [(16, 0, deep), (16, 0, deep[::-1])],
                 "mixed.tif": [(16, 1, deep), (16, 0, deep), (8, 0, grey), (8, 1, grey), (24, 2, grey)],
                 "float-pages.tif": [(32, 0, unit), (8, 1, grey), (32, 0, unit[::-1]), (8, 0, grey)]}
        for name, content in cases.items():
            src = self.path("in", name)
            with open(src, "wb") as fh:
                fh.write(tiff_grey(*content))
            self.assertIn(SECRET_B, raw(src))
            before = tiff_shown(src)
            # A copy, in place (overwrite mode), in place again.
            for n, dst in enumerate((self.path("out", name), src, src)):
                with self.subTest(name, n=n):
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    self.assertEqual(tiff_shown(dst), before)
        # One tag is written for every page of a file: float pages, whose values cannot be turned
        # exactly, next to pages of the other kind that Pillow does not turn are left as they are.
        for name, other in {"a.tif": (32, 1, unit), "b.tif": (24, 2, grey), "c.tif": (16, 1, deep)}.items():
            src = self.path("left", name)
            data = tiff_grey((32, 0, unit), other)
            with open(src, "wb") as fh:
                fh.write(data)
            with self.subTest(left=name):
                with self.assertRaisesRegex(ValueError, "zero is white"):
                    self.mr.strip_file(src, src)
                self.assertTrue(raw(src) == data, "the file was rewritten")
                self.assertEqual(os.listdir(os.path.dirname(src)), [name])  # no temporary file left
                os.remove(src)

    def test_12bit_grey_tiff_keeps_its_brightness(self):
        # Pillow reads a 12-bit grey TIFF as values from 0 to 4095 and writes 16 bits per sample:
        # white came out as 4095 of 65535, an almost black image reported as cleaned.
        rows = [[0, 1, 2048], [2049, 4094, 4095]]
        every = [list(range(k, k + 64)) for k in range(0, 4096, 64)]
        for name, content in {"one.tif": [(12, 1, rows)], "all.tif": [(12, 1, every)],
                              "pages.tif": [(12, 1, rows), (16, 1, rows), (12, 1, rows[::-1])]}.items():
            src = self.path("in", name)
            with open(src, "wb") as fh:
                fh.write(tiff_grey(*content))
            for n, dst in enumerate((self.path("out", name), src, src)):  # a copy, in place, again
                with self.subTest(name, n=n):
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    for (bits, _white, page), (mode, size, data) in zip(content, pages(dst)):
                        self.assertEqual((mode, size), ("I;16", (len(page[0]), len(page))))
                        got = list(struct.unpack(f"<{size[0] * size[1]}H", data))
                        want = [v for row in page for v in row]
                        if bits == 12:
                            self.assertEqual([v >> 4 for v in got], want)  # every shade is kept
                            self.assertTrue(all(abs(g - w * 65535 / 4095) <= 1 for g, w in zip(got, want)))
                        else:  # a real 16-bit page with low values only stays as it is
                            self.assertEqual(got, want)

    def test_grey_tiff_whose_values_would_change_sign_is_left_as_it_is(self):
        # Pillow reads unsigned 32-bit grey as signed (SampleFormat 1, or no such tag) and always
        # writes it as signed: every value from 2147483648 up became negative, reported as cleaned.
        # The same the other way round for signed 8-bit grey, which only the Pillow of Forge Neo
        # opens: -128 became 128.
        full, low = [[0, 1431655765, 2863311530, 4294967295]], [[0, 1, 65536, 2147483647]]
        signed, small = [[-2147483648, -1, 0, 2147483647]], [[0, 1, 90, 255]]
        cases = {"32.tif": [(32, 1, full, 1)], "32-no-tag.tif": [(32, 1, full, 0)],
                 "second-page.tif": [(8, 1, small), (32, 1, full, 1)], "named.png": [(32, 1, full, 1)],
                 "8-signed.tif": [(8, 1, [[-128, -1, 0, 127]], 2)]}
        for name, content in cases.items():
            src, data = self.path("left", name), tiff_grey(*content)
            with open(src, "wb") as fh:
                fh.write(data)
            for dst in (self.path("left_out", name), src):  # a copy, then in place
                with self.subTest(name, dst=dst):
                    with self.assertRaises((ValueError, Image.UnidentifiedImageError)) as caught:
                        self.mr.strip_file(src, dst)
                    if name != "8-signed.tif" or not isinstance(caught.exception, Image.UnidentifiedImageError):
                        self.assertIn("change sign", str(caught.exception))
                    self.assertTrue(raw(src) == data, "the file was rewritten")
                    self.assertEqual(os.path.exists(dst), dst == src)
        folder = os.path.dirname(self.path("left", "32.tif"))
        self.assertEqual(sorted(os.listdir(folder)), sorted(cases))  # no temporary file left
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        report = self.mr.clean_directory(folder, False)
        self.assertIn(f"cleaned: 0 — errors: {len(cases)}", report)
        self.assertIn("change sign", report)
        # The values of these stay the same: they are cleaned.
        for name, content in {"low.tif": [(32, 1, low, 1)], "low-no-tag.tif": [(32, 1, low, 0)],
                              "signed.tif": [(32, 1, signed, 2)], "16-signed.tif": [(16, 1, [[-32768, -1, 0, 9]], 2)],
                              "8.tif": [(8, 1, small)], "8-no-tag.tif": [(8, 1, small, 0)],
                              "pages.tif": [(32, 1, signed, 2), (32, 1, low, 1), (8, 1, small)]}.items():
            src = self.path("whole", name)
            with open(src, "wb") as fh:
                fh.write(tiff_grey(*content))
            for n, dst in enumerate((self.path("whole_out", name), src, src)):  # a copy, in place, again
                with self.subTest(name, n=n):
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    got = [struct.unpack("=4i" if mode == "I" else "4B", data) for mode, _size, data in pages(dst)]
                    self.assertEqual(got, [tuple(rows[0]) for _bits, _white, rows, *_form in content])

    def test_rle_bmp_the_library_misreads_is_left_as_it_is(self):
        # Pillow 9.5 (AUTOMATIC1111) misreads two commands of an RLE-compressed BMP without an error:
        # the jump over some pixels ("delta") and, with 4 bits per pixel, a run of an odd number of
        # single pixels. The clean file had wrong pixels (almost blank ones) and counted as cleaned.
        delta = bmp_rle(8, (6, 2), bytes([0, 2, 2, 0, 4, 3, 0, 0, 6, 9, 0, 0, 0, 1])), [9] * 6 + [0, 0, 3, 3, 3, 3]
        odd = (bmp_rle(4, (8, 2), bytes([0, 3, 0x12, 0x30, 5, 0x77, 0, 0, 0, 5, 0x45, 0x67, 0x80, 0, 3, 0x99, 0, 0, 0, 1])),
               [4, 5, 6, 7, 8, 9, 9, 9, 1, 2, 3, 7, 7, 7, 7, 7])
        plain = bmp_rle(8, (6, 2), bytes([6, 3, 0, 0, 0, 5, 1, 2, 3, 4, 5, 0, 1, 9, 0, 1])), [1, 2, 3, 4, 5, 9] + [3] * 6
        # The same bytes as a delta, but as the pixels of a run: nothing is misread.
        even = (bmp_rle(4, (6, 2), bytes([6, 0x33, 0, 0, 0, 6, 0x00, 0x02, 0x56, 0, 0, 1])), [0, 0, 0, 2, 5, 6] + [3] * 6)
        cases = {"delta.bmp": delta, "odd.bmp": odd, "named.png": delta, "no-file-header.bmp": (delta[0][14:], delta[1])}
        whole = {"plain.bmp": plain, "even.bmp": even}

        def colours(path):
            with Image.open(path) as im:
                return list(im.convert("RGB").getchannel("B").tobytes())

        reads_well = int(Image.__version__.split(".")[0]) >= 13  # Forge Neo's Pillow: nothing to refuse
        for found in (None, False):  # this host's own reader, then one known to misread them
            with mock.patch.object(self.mr, "_bmp_rle_reader", [] if found is None else [found]):
                for name, (data, expected) in {**cases, **whole}.items():
                    src = self.path(f"rle-{found}", name)
                    for dst in (self.path(f"rle_out-{found}", name), src):  # a copy, then in place
                        with self.subTest(name, dst=dst, found=found):
                            with open(src, "wb") as fh:
                                fh.write(data)
                            try:
                                self.mr.strip_file(src, dst)
                            except ValueError as e:
                                self.assertNotIn(name, whole)
                                self.assertTrue(found is False or not reads_well, "refused")
                                self.assertIn("RLE-compressed BMP", str(e))
                                self.assertTrue(raw(src) == data, "the file was rewritten")
                                self.assertEqual(os.path.exists(dst), dst == src)
                            else:
                                self.assertTrue(found is None or name in whole, "not refused")
                                self.assertEqual(colours(dst), expected)
                    with open(src, "wb") as fh:
                        fh.write(data)
                if found is False:
                    self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
                    report = self.mr.clean_directory(os.path.dirname(src), False)
                    self.assertIn(f"cleaned: {len(whole)} — errors: {len(cases)}", report)
                    self.assertIn("RLE-compressed BMP", report)

    def test_rle_bmp_the_library_cannot_read_whole_is_left_as_it_is(self):
        # A row written only as its end, or data that ends before the last row, fails to load on both
        # hosts. The CHANGELOG said that every RLE-compressed BMP not misread is cleaned.
        for name, bits, data in (("empty-row.bmp", 8, [6, 3, 0, 0, 0, 0, 6, 5, 0, 1]),
                                 ("empty-row-4.bmp", 4, [6, 0x33, 0, 0, 0, 0, 6, 0x55, 0, 1]),
                                 ("ends-early.bmp", 8, [6, 3, 0, 0, 6, 5, 0, 1])):
            src = self.path("rle-short", name)
            with open(src, "wb") as fh:
                fh.write(bmp_rle(bits, (6, 3), bytes(data)))
            before = raw(src)
            for dst in (self.path("rle-short_out", name), src):  # a copy, then in place
                with self.subTest(name, dst=dst):
                    with self.assertRaises((OSError, ValueError)):
                        self.mr.strip_file(src, dst)
                    self.assertTrue(raw(src) == before, "the file was rewritten")
                    self.assertEqual(os.path.exists(dst), dst == src)
        found = 0
        for name, text in (("README.md", repo_text("README.md")),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                           ("module docstring", self.mr.__doc__)):
            for block in text_blocks(text):
                block = " ".join(block.split())
                if "RLE-compressed BMP" in block:
                    found += 1
                    self.assertNotIn("Other RLE-compressed BMP files are cleaned.", block, name)
                    self.assertIn("an empty row", block, name)
                    self.assertIn("both web UIs", block, name)
        self.assertGreaterEqual(found, 3)

    def test_multipage_tiff_pages_are_turned_by_their_orientation(self):
        # AUTOMATIC1111 (Pillow 9.5) turns a TIFF page by its EXIF Orientation only when it decodes
        # it, which changes its size: every multi-page TIFF with Orientation 5-8 failed with "images
        # do not match". Forge Neo (Pillow 12.3) decoded an uncompressed grey page with such an
        # orientation into scrambled pixels when it read the file memory-mapped.
        t = getattr(Image, "Transpose", Image)
        for mode, compression in (("RGB", "tiff_lzw"), ("L", "raw")):
            for count in (2, 1):
                upright = [gradient(size=(8, 12)).convert(mode), noise(size=(8, 12)).convert(mode)][:count]
                stored = [p.transpose(t.ROTATE_90) for p in upright]  # Orientation 6 turns them back
                src = self.path("in", f"scan-{mode}-{count}.tif")
                stored[0].save(src, save_all=True, append_images=stored[1:], compression=compression,
                               tiffinfo={0x0112: 6, 0x010E: SECRET})
                for dst in (self.path("out", os.path.basename(src)), src):  # a copy, then in place
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    self.assertEqual(pages(dst), [(p.mode, p.size, p.tobytes()) for p in upright], dst)
        # Palette and CMYK pages are memory-mapped (and were scrambled) the same way on Forge Neo.
        for mode in ("P", "CMYK"):
            upright = gradient(size=(8, 12)).quantize(16) if mode == "P" else gradient(size=(8, 12)).convert(mode)
            src = self.path("in", f"scan-{mode}.tif")
            upright.transpose(t.ROTATE_90).save(src, compression="raw", tiffinfo={0x0112: 6, 0x010E: SECRET})
            seen = "RGB" if mode == "P" else None  # a palette page is written as RGB, same colours
            want = upright.convert(seen) if seen else upright
            for dst in (self.path("out", os.path.basename(src)), src):  # a copy, then in place
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                self.assertEqual(pages(dst, seen), [(want.mode, want.size, want.tobytes())], dst)
        # The source is read through a file object (never memory-mapped): a file that is not an
        # image is still named by its path in the error, not as a file object.
        junk = self.path("in", "junk.tif")
        with open(junk, "wb") as fh:
            fh.write(b"not an image")
        with self.assertRaises(OSError) as caught:
            self.mr.strip_file(junk, junk)
        self.assertEqual(str(caught.exception), f"cannot identify image file {junk!r}")

    def test_exif_orientation_is_applied_to_the_pixels(self):
        # A phone photo is stored sideways with an EXIF Orientation: the tag goes with the rest of
        # the metadata, so the pixels must be turned or the cleaned image displays rotated.
        t = getattr(Image, "Transpose", Image)
        turns = {2: t.FLIP_LEFT_RIGHT, 3: t.ROTATE_180, 4: t.FLIP_TOP_BOTTOM, 5: t.TRANSPOSE,
                 6: t.ROTATE_270, 7: t.TRANSVERSE, 8: t.ROTATE_90}
        stored = gradient()
        stored.paste((255, 0, 0), (0, 0, 12, 12))  # a marker in one corner
        cases = [(".png", o, {}) for o in turns] + [(".jpg", o, {"quality": 95}) for o in (3, 6)]
        cases += [(".webp", o, {"quality": 95}) for o in (6, 8)]
        cases += [(".jpg", 6, {"format": "MPO", "save_all": True, "quality": 95,  # MPF phone JPEG
                               "append_images": [gradient()]})]
        for ext, o, kwargs in cases:
            exif = Image.Exif()
            exif[0x0112] = o
            exif[0x010E] = SECRET
            src = self.path("in", f"o{o}-{kwargs.get('format', '')}{ext}")
            stored.save(src, exif=exif.tobytes(), **kwargs)
            for dst in (self.path("out", os.path.basename(src)), src):  # a copy, then in place
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                expected = stored.transpose(turns[o])
                with Image.open(dst) as out:
                    self.assertNotIn(0x0112, out.getexif(), dst)
                    self.assertEqual(out.size, expected.size, dst)
                    if ext == ".png":
                        self.assertTrue(out.convert("RGB").tobytes() == expected.tobytes(), dst)
                    else:
                        self.assertLess(mean_diff(out, expected), 8, dst)
        # TIFF: Pillow already turns the pixels while decoding (Pillow 9.5 still reports the tag
        # afterwards): the page must not be turned a second time.
        src = self.path("in", "o6.tif")
        stored.save(src, tiffinfo={0x0112: 6})
        dst = self.path("out", "o6.tif")
        self.mr.strip_file(src, dst)
        with Image.open(dst) as out:
            self.assertTrue(out.convert("RGB").tobytes() == stored.transpose(turns[6]).tobytes())

    def test_jpeg_turned_a_quarter_turns_its_quantization_tables_too(self):
        # The tables weigh the horizontal and vertical detail of each 8x8 block differently: a
        # photo turned a quarter (Orientation 5-8) keeps its quality only with its tables turned.
        def flipped(table):
            return [table[(i % 8) * 8 + i // 8] for i in range(64)]

        for o in range(1, 9):
            for kwargs in ({"subsampling": 0}, {"format": "MPO", "save_all": True,
                                                "append_images": [gradient()]}):
                exif = Image.Exif()
                exif[0x0112] = o
                src = self.path("in", f"q{o}-{kwargs.get('format', '')}.jpg")
                gradient().save(src, quality=85, exif=exif.tobytes(), **kwargs)
                with Image.open(src) as im:
                    tables = {k: list(v) for k, v in im.quantization.items()}
                self.assertNotEqual(tables[0], flipped(tables[0]))  # not symmetric
                dst = self.path("out", os.path.basename(src))
                self.mr.strip_file(src, dst)
                with Image.open(dst) as out:
                    got = {k: list(v) for k, v in out.quantization.items()}
                want = {k: flipped(v) if o >= 5 else v for k, v in tables.items()}
                self.assertEqual(got, want, (o, kwargs))

    def test_animation_with_an_exif_orientation_keeps_its_frames_as_stored(self):
        # An APNG or animated WEBP with an EXIF Orientation: the tag goes with the rest of the
        # metadata, but its frames are not turned (the docs say so, see
        # test_orientation_docs_name_the_animation_exception).
        frames = [gradient(size=(40, 20)), noise(size=(40, 20)), gradient(size=(40, 20)).transpose(
            getattr(Image, "Transpose", Image).FLIP_LEFT_RIGHT)]
        for ext, kwargs in ((".png", {}), (".webp", {"lossless": True})):
            exif = Image.Exif()
            exif[0x0112] = 6
            exif[0x010E] = SECRET
            src = self.path("in", f"anim{ext}")
            frames[0].save(src, save_all=True, append_images=frames[1:], duration=100, loop=0,
                           exif=exif.tobytes(), **kwargs)
            dst = self.path("out", f"anim{ext}")
            self.mr.strip_file(src, dst)
            self.assertNoSecret(dst)
            with Image.open(dst) as out:
                self.assertEqual(out.n_frames, 3, ext)
                self.assertNotIn(0x0112, out.getexif(), ext)
                self.assertEqual(out.size, (40, 20), ext)

    def test_avif_rotation_is_applied_to_the_pixels(self):
        # An AVIF photo stored sideways with a rotation box (irot), which browsers always apply,
        # named .jpg/.png/.webp: Pillow's AVIF plugin reports the rotation as the EXIF Orientation
        # and leaves the pixels as stored, so the cleaned image displayed sideways. The AVIF is
        # made by the writer of this host: on AUTOMATIC1111 (pillow_avif) the rotation goes into a
        # rotation box and also into its EXIF, and its reader reports the EXIF value, not the box
        # (see test_avif_rotation_box_alone_as_forge_neo_writes_it).
        try:
            importlib.import_module("pillow_avif")  # AUTOMATIC1111 registers it at startup
        except ImportError:
            pass
        Image.init()
        if "AVIF" not in Image.SAVE:
            self.skipTest("no AVIF writer here")
        stored = Image.new("RGB", (40, 20), "white")
        stored.paste((255, 0, 0), (0, 0, 8, 20))  # a red band on the left
        exif = Image.Exif()
        exif[0x0112] = 6
        expected = stored.transpose(getattr(Image, "Transpose", Image).ROTATE_270)  # the band on top
        for name in ("photo.jpg", "photo.png", "photo.webp"):
            src = self.path("in", name)
            stored.save(src, format="AVIF", exif=exif.tobytes(), quality=95)
            for dst in (self.path("out", name), src):  # a copy, then in place
                with self.subTest(dst):
                    self.mr.strip_file(src, dst)
                    with Image.open(dst) as out:
                        self.assertNotIn(0x0112, out.getexif())
                        self.assertEqual(out.size, (20, 40))
                        self.assertLess(mean_diff(out, expected), 12)

    def test_avif_rotation_box_alone_as_forge_neo_writes_it(self):
        # The same 40x20 photo with Orientation 6 as written by the AVIF writer of Forge Neo
        # (Pillow >= 11.3): only a rotation box (irot), no EXIF. Forge Neo's Pillow reads the box
        # as the Orientation, so the cleaned image stays upright (20x40). The pillow_avif plugin
        # of AUTOMATIC1111 does not read the box: the image is cleaned as it is stored (40x20),
        # as the docs say (see test_avif_rotation_docs_name_the_automatic1111_exception).
        try:
            importlib.import_module("PIL.AvifImagePlugin")
            native = True
        except ImportError:
            native = False
            try:
                importlib.import_module("pillow_avif")  # AUTOMATIC1111 registers it at startup
            except ImportError:
                self.skipTest("no AVIF reader here")
        Image.init()
        if "AVIF" not in Image.OPEN:
            self.skipTest("no AVIF reader here")
        data = base64.b64decode(
            "AAAAIGZ0eXBhdmlmAAAAAGF2aWZtaWYxbWlhZk1BMUIAAAD1bWV0YQAAAAAAAAAhaGRscgAAAAAAAAAAcGljdAAA"
            "AAAAAAAAAAAAAAAAAAAOcGl0bQAAAAAAAQAAAB5pbG9jAAAAAEQAAAEAAQAAAAEAAAEdAAAAKwAAAChpaW5mAAAA"
            "AAABAAAAGmluZmUCAAAAAAEAAGF2MDFDb2xvcgAAAAB0aXBycAAAAFRpcGNvAAAAFGlzcGUAAAAAAAAAKAAAABQA"
            "AAAQcGl4aQAAAAADCAgIAAAADGF2MUOBAAwAAAAAE2NvbHJuY2x4AAEADQAGgAAAAAlpcm90AwAAABhpcG1hAAAA"
            "AAAAAAEAAQUBAoMEhQAAADNtZGF0EgAKCRgVJ5tEBDQaEDIcRIH9/apAIIIPkAAA3KuvJZg1fphYxbDZmR2Jzw==")
        self.assertTrue(b"irot" in data and b"Exif" not in data)
        stored = Image.new("RGB", (40, 20), "white")
        stored.paste((255, 0, 0), (0, 0, 8, 20))  # a red band on the left
        expected = stored.transpose(getattr(Image, "Transpose", Image).ROTATE_270) if native else stored
        for name in ("photo.jpg", "photo.png", "photo.webp"):
            src = self.path("in", name)
            with open(src, "wb") as fh:
                fh.write(data)
            for dst in (self.path("out", name), src):  # a copy, then in place
                with self.subTest(dst):
                    self.mr.strip_file(src, dst)
                    with Image.open(dst) as out:
                        self.assertNotIn(0x0112, out.getexif())
                        self.assertEqual(out.size, expected.size)
                        self.assertLess(mean_diff(out, expected), 12)

    def test_jpeg_xl_made_from_a_turned_jpeg_is_cleaned_upright(self):
        # A phone photo (EXIF Orientation) turned losslessly into JPEG XL, named .jpg/.png/.webp: the
        # plugin rebuilds the JPEG inside, its pixels as stored and its EXIF, so the cleaned image lay
        # on its side. A JPEG XL made from pixels is turned by the decoder: never turned again.
        try:
            importlib.import_module("pillow_jxl")  # Forge Neo registers it at startup
        except ImportError:
            pass
        Image.init()
        if "JXL" not in Image.SAVE:
            self.skipTest("no JPEG XL plugin here")
        t = getattr(Image, "Transpose", Image)
        turns = {1: None, 2: t.FLIP_LEFT_RIGHT, 3: t.ROTATE_180, 4: t.FLIP_TOP_BOTTOM, 5: t.TRANSPOSE,
                 6: t.ROTATE_270, 7: t.TRANSVERSE, 8: t.ROTATE_90}
        stored = Image.new("RGB", (48, 32), "white")
        stored.paste((255, 0, 0), (0, 0, 16, 32))  # a red band on the left, a blue corner at the bottom right
        stored.paste((0, 0, 255), (32, 16, 48, 32))
        for turn, from_jpeg in [(n, True) for n in turns] + [(6, False)]:
            exif = Image.Exif()
            exif[0x0112] = turn
            photo, jxl = self.path("in", "source.jpg"), self.path("in", "source.jxl")
            stored.save(photo, exif=exif.tobytes(), quality=95, subsampling=0)
            with Image.open(photo) as im:
                im.save(jxl, format="JXL", lossless_jpeg=from_jpeg, exif=exif.tobytes(), quality=95)
            with Image.open(jxl) as im:
                self.assertEqual((im.format, bool(im.jpeg)), ("JXL", from_jpeg))
                shown = im.convert("RGB")
            if from_jpeg:
                self.assertEqual(shown.size, (48, 32))  # as stored: the case this test is about
                shown = stored.transpose(turns[turn]) if turns[turn] is not None else stored
            for name in ("photo.jpg", "photo.png", "photo.webp"):
                src = self.path("in", name)
                shutil.copyfile(jxl, src)
                for dst in (self.path("out", name), src):  # a copy, then in place
                    with self.subTest(dst, orientation=turn, from_jpeg=from_jpeg):
                        self.mr.strip_file(src, dst)
                        with Image.open(dst) as out:
                            self.assertNotIn(0x0112, out.getexif())
                            self.assertEqual(out.size, shown.size)
                            self.assertLess(mean_diff(out, shown), 12)

    def test_colour_key_and_bmp_alpha_are_kept(self):
        # Optimized logos store their transparency as a PNG tRNS colour key (RGB or grayscale),
        # not as an alpha channel: it was dropped and the key colour became visible.
        for mode, key, fill in (("RGB", (255, 0, 255), (0, 200, 0)), ("L", 7, 200)):
            img = Image.new(mode, (8, 8), key)
            img.paste(fill, (4, 0, 8, 8))
            src = self.path("in", f"logo-{mode}.png")
            img.save(src, transparency=key, pnginfo=png_info(parameters=SECRET))
            for dst in (self.path("out", f"logo-{mode}.png"), src):  # a copy, then in place
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                with Image.open(dst) as out:
                    self.assertEqual((out.mode, out.info.get("transparency")), (mode, key), dst)
                    self.assertEqual(out.tobytes(), img.tobytes(), dst)
                    rgba = out.convert("RGBA")
                    self.assertEqual((rgba.getpixel((0, 0))[3], rgba.getpixel((7, 0))[3]), (0, 255), dst)
        # A 32-bit BMP with alpha: Pillow writes it with a header that declares no alpha channel.
        img = gradient("RGBA")
        src = self.path("in", "alpha.bmp")
        with open(src, "wb") as fh:
            fh.write(bmp_v4(img))
        with Image.open(src) as im:
            self.assertEqual(im.mode, "RGBA")
        for dst in (self.path("out", "alpha.bmp"), src):
            self.mr.strip_file(src, dst)
            self.assertNoSecret(dst)
            with Image.open(dst) as out:
                self.assertEqual(out.mode, "RGBA", dst)
                self.assertTrue(out.tobytes() == img.tobytes(), dst)

    def test_palette_and_grey_alpha_png_keep_colours_and_transparency(self):
        # A PNG shrunk by pngquant holds one alpha value per palette colour (tRNS as bytes, not
        # as a colour key): it comes out as RGBA, an opaque one as RGB, both with the same pixels.
        palette = Image.new("P", (3, 2))
        palette.putpalette([200, 30, 30, 30, 140, 250, 250, 140, 30])
        palette.putdata([0, 1, 2] * 2)
        grey = Image.new("LA", (3, 2))
        grey.putdata([(200, 0), (90, 128), (30, 255)] * 2)
        for name, img, kwargs, mode in (("pngquant.png", palette, {"transparency": bytes((0, 128, 255))}, "RGBA"),
                                        ("opaque.png", palette, {}, "RGB"), ("grey.png", grey, {}, "LA")):
            src = self.path("in", name)
            img.save(src, pnginfo=png_info(parameters=SECRET), **kwargs)
            with Image.open(src) as im:
                self.assertEqual((im.mode, type(im.info.get("transparency"))),
                                 (img.mode, bytes if kwargs else type(None)))
            before = pages(src, "RGBA")
            self.assertEqual(before[0][2][3::4], bytes((255,) * 6 if name == "opaque.png" else (0, 128, 255) * 2))
            for dst in (self.path("out", name), src):  # a copy, then in place
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                with Image.open(dst) as out:
                    self.assertEqual(out.mode, mode, dst)
                self.assertEqual(pages(dst, "RGBA"), before, dst)

    def test_colour_key_of_a_low_depth_grey_png_is_kept(self):
        # Optimized icons are often 1-, 2- or 4-bit greyscale PNG files with a colour key. Pillow
        # holds their pixels as 8-bit values but keeps the key as stored: copied as it was, it
        # matched no pixel any more (the transparent areas became opaque), and Pillow 12 wrote
        # the key 255 into a 1-bit file, out of that bit depth's range.
        for depth, key, other in ((1, 1, 0), (1, 0, 1), (2, 3, 1), (2, 1, 2), (4, 15, 3), (4, 5, 9)):
            bits = "".join(format(v, f"0{depth}b") for v in [key] * 4 + [other] * 4)
            row = b"\x00" + int(bits, 2).to_bytes(depth, "big")  # filter 0, 8 packed samples
            src = self.path("in", f"icon-{depth}-{key}.png")
            with open(src, "wb") as fh:
                fh.write(b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 2, depth, 0, 0, 0, 0))
                         + png_chunk(b"tRNS", struct.pack(">H", key))
                         + png_chunk(b"tEXt", b"parameters\x00" + SECRET_B)
                         + png_chunk(b"IDAT", zlib.compress(row * 2)) + png_chunk(b"IEND", b""))
            for dst in (self.path("out", os.path.basename(src)), src):  # a copy, then in place
                with self.subTest(dst=dst):
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    chunks = dict(png_chunks(dst))
                    out_depth, (out_key,) = chunks[b"IHDR"][8], struct.unpack(">H", chunks[b"tRNS"])
                    top = (1 << out_depth) - 1
                    self.assertLessEqual(out_key, top, "colour key out of the bit depth's range")
                    with Image.open(dst) as out:  # Pillow reads mode "1" as 0/255, "L" as it is
                        keyed = [out.getpixel((x, y)) == out_key * (255 // top) for y in range(2) for x in range(8)]
                    self.assertEqual(keyed, ([True] * 4 + [False] * 4) * 2, "the colour key marks other pixels")

    def test_colour_key_of_a_low_depth_grey_apng_is_kept(self):
        # The same colour key in an animated PNG: its frames were converted with the key as
        # stored, so it matched no pixel and the transparent areas became opaque.
        def row(depth, keyed, key, other):  # filter 0, then 8 packed samples
            bits = "".join(format(v, f"0{depth}b") for v in [key] * keyed + [other] * (8 - keyed))
            return b"\x00" + int(bits, 2).to_bytes(depth, "big")

        def fctl(seq):  # 8x2 at 0,0, 1/10 s, no disposal, the frame replaces the area (blend "source")
            return png_chunk(b"fcTL", struct.pack(">IIIIIHHBB", seq, 8, 2, 0, 0, 1, 10, 0, 0))

        for depth, key, other in ((1, 1, 0), (1, 0, 1), (2, 3, 1), (2, 1, 2), (4, 15, 3), (4, 5, 9)):
            src = self.path("in", f"anim-{depth}-{key}.png")
            with open(src, "wb") as fh:  # two different frames: 4, then 2 keyed pixels per row
                fh.write(b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 2, depth, 0, 0, 0, 0))
                         + png_chunk(b"acTL", struct.pack(">II", 2, 0)) + png_chunk(b"tRNS", struct.pack(">H", key))
                         + png_chunk(b"tEXt", b"parameters\x00" + SECRET_B)
                         + fctl(0) + png_chunk(b"IDAT", zlib.compress(row(depth, 4, key, other) * 2))
                         + fctl(1) + png_chunk(b"fdAT", struct.pack(">I", 2) + zlib.compress(row(depth, 2, key, other) * 2))
                         + png_chunk(b"IEND", b""))
            for dst in (self.path("out", os.path.basename(src)), src):  # a copy, then in place
                with self.subTest(dst=dst):
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    see_through = [[a == 0 for a in data[3::4]] for _mode, _size, data in pages(dst, "RGBA")]
                    self.assertEqual(see_through, [([True] * 4 + [False] * 4) * 2, ([True] * 2 + [False] * 6) * 2])

    def test_apng_frames_drawn_over_the_previous_one_keep_their_look(self):
        # An APNG frame with fcTL blend_op 1 (OVER) is drawn over the one before. Pillow decodes
        # it as a paste with a mask, which mixes the alpha too: half-transparent pixels came out
        # darker and more see-through, and opaque areas let the background show through. In a
        # greyscale frame with a colour key the keyed pixels became holes instead of showing the
        # frame below. Every frame must look as the PNG specification (and a browser) draws it.
        def over(d, s):  # straight-alpha "source over destination"
            sa, da = s[3] / 255, d[3] / 255
            a = sa + da * (1 - sa)
            if not a:
                return (0, 0, 0, 0)
            return tuple(round((s[k] * sa + d[k] * da * (1 - sa)) / a) for k in range(3)) + (round(a * 255),)

        def fctl(seq, box, dispose, blend):  # box: x, y, width, height; 1/10 s
            x, y, w, h = box
            return png_chunk(b"fcTL", struct.pack(">IIIIIHHBB", seq, w, h, x, y, 1, 10, dispose, blend))

        def rows(depth, samples):  # one row, filter 0; samples are flat channel values
            if depth == 8:
                return b"\x00" + bytes(samples)
            bits = "".join(format(v, f"0{depth}b") for v in samples)
            bits += "0" * (-len(bits) % 8)
            return b"\x00" + int(bits, 2).to_bytes(len(bits) // 8, "big")

        def flat(pixels):
            return [v for p in pixels for v in (p if isinstance(p, tuple) else (p,))]

        clear, red, white = (0, 0, 0, 0), (255, 0, 0, 255), (255, 255, 255, 255)
        green, blue = (0, 255, 0, 128), (0, 0, 255, 128)
        o, k = 255, 0
        solid_green, solid_blue = (0, 255, 0, o), (0, 0, 255, o)
        palette = png_chunk(b"PLTE", bytes((255, 0, 0, 0, 0, 255, 0, 255, 0)))  # red first, no tRNS
        cases = {  # name: (depth, colour type, extra chunks, hidden still image, frames, expected frames)
            "rgba": (8, 6, b"", None,
                     [((0, 0, 2, 1), 0, 0, [clear, red]), ((0, 0, 2, 1), 0, 1, [green, green])],
                     [[clear, red], [green, over(red, green)]]),
            # background disposal, then a part of the canvas drawn over and given back (previous)
            "rgba disposal": (8, 6, b"", None,
                              [((0, 0, 2, 1), 1, 0, [red, red]), ((1, 0, 1, 1), 2, 1, [green]),
                               ((0, 0, 1, 1), 0, 1, [blue])],
                              [[red, red], [clear, green], [blue, clear]]),
            "binary alpha": (8, 6, b"", None,  # already right before: must stay so
                             [((0, 0, 2, 1), 0, 0, [clear, red]), ((0, 0, 2, 1), 0, 1, [(0, 255, 0, 255), clear])],
                             [[clear, red], [(0, 255, 0, 255), red]]),
            "palette": (8, 3, png_chunk(b"PLTE", bytes((0, 0, 0, 255, 0, 0, 0, 255, 0)))
                        + png_chunk(b"tRNS", bytes((0, 255, 128))), None,
                        [((0, 0, 2, 1), 0, 0, [0, 1]), ((0, 0, 2, 1), 0, 1, [2, 2])],
                        [[clear, red], [green, over(red, green)]]),
            "grey key 8-bit": (8, 0, png_chunk(b"tRNS", struct.pack(">H", 200)), None,
                               [((0, 0, 2, 1), 0, 0, [170, 170]), ((0, 0, 2, 1), 0, 1, [200, 85])],
                               [[(170, 170, 170, o)] * 2, [(170, 170, 170, o), (85, 85, 85, o)]]),
            "grey key 2-bit": (2, 0, png_chunk(b"tRNS", struct.pack(">H", 3)), None,
                               [((0, 0, 2, 1), 0, 0, [2, 2]), ((0, 0, 2, 1), 0, 1, [3, 1])],
                               [[(170, 170, 170, o)] * 2, [(170, 170, 170, o), (85, 85, 85, o)]]),
            "rgb key": (8, 2, png_chunk(b"tRNS", struct.pack(">3H", 0, 0, 0)), None,  # already right
                        [((0, 0, 2, 1), 0, 0, [(255, 0, 0), (0, 0, 255)]),
                         ((0, 0, 2, 1), 0, 1, [(k, k, k), (0, 255, 0)])],
                        [[red, (0, 0, 255, o)], [red, (0, 255, 0, o)]]),
            # the animation starts on a clear canvas, not on the still image shown without APNG support
            "hidden still": (8, 6, b"", [white, white],
                             [((0, 0, 2, 1), 0, 1, [green, red]), ((0, 0, 1, 1), 0, 1, [blue])],
                             [[white, white], [green, red], [over(green, blue), red]]),
            # Only SOURCE frames (no frame drawn over): Pillow's own drawing let the still image show
            # where the first frame does not reach, and cleared an area to the first palette colour
            # or to opaque black (background disposal, also previous on the first frame).
            "source hidden still": (8, 6, b"", [white, white],
                                    [((0, 0, 1, 1), 0, 0, [red]), ((1, 0, 1, 1), 0, 0, [solid_blue])],
                                    [[white, white], [red, clear], [red, solid_blue]]),
            "source rgba background": (8, 6, b"", None,  # already right before: must stay so
                                       [((0, 0, 2, 1), 1, 0, [red, red]), ((1, 0, 1, 1), 0, 0, [green])],
                                       [[red, red], [clear, green]]),
            "source palette background": (8, 3, palette, None,
                                          [((0, 0, 2, 1), 1, 0, [2, 2]), ((1, 0, 1, 1), 0, 0, [1])],
                                          [[solid_green] * 2, [clear, solid_blue]]),
            "source palette previous": (8, 3, palette, None,  # previous on the first frame: background
                                        [((0, 0, 2, 1), 2, 0, [2, 2]), ((1, 0, 1, 1), 0, 0, [1])],
                                        [[solid_green] * 2, [clear, solid_blue]]),
            "source grey key 8-bit background": (8, 0, png_chunk(b"tRNS", struct.pack(">H", 200)), None,
                                                 [((0, 0, 2, 1), 1, 0, [170, 170]), ((1, 0, 1, 1), 0, 0, [85])],
                                                 [[(170, 170, 170, o)] * 2, [clear, (85, 85, 85, o)]]),
            "source grey key 2-bit background": (2, 0, png_chunk(b"tRNS", struct.pack(">H", 3)), None,
                                                 [((0, 0, 2, 1), 1, 0, [2, 2]), ((1, 0, 1, 1), 0, 0, [1])],
                                                 [[(170, 170, 170, o)] * 2, [clear, (85, 85, 85, o)]]),
        }
        for name, (depth, ctype, extra, still, frames, want) in cases.items():
            data = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, depth, ctype, 0, 0, 0))
                    + png_chunk(b"acTL", struct.pack(">II", len(frames), 0)) + extra
                    + png_chunk(b"tEXt", b"parameters\x00" + SECRET_B))
            if still:
                data += png_chunk(b"IDAT", zlib.compress(rows(depth, flat(still))))
            seq = 0
            for i, (box, dispose, blend, pixels) in enumerate(frames):
                data += fctl(seq, box, dispose, blend)
                seq += 1
                body = zlib.compress(rows(depth, flat(pixels)))
                if i or still:
                    data += png_chunk(b"fdAT", struct.pack(">I", seq) + body)
                    seq += 1
                else:
                    data += png_chunk(b"IDAT", body)
            src = self.path("in", f"over-{name.replace(' ', '-')}.png")
            with open(src, "wb") as fh:
                fh.write(data + png_chunk(b"IEND", b""))
            for dst in (self.path("out", os.path.basename(src)), src):  # a copy, then in place
                with self.subTest(name, dst=dst):
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    got = [[tuple(px[j:j + 4]) for j in range(0, len(px), 4)] for _m, _s, px in pages(dst, "RGBA")]
                    self.assertEqual(len(got), len(want))
                    for i, (g_frame, w_frame) in enumerate(zip(got, want)):
                        for g, w in zip(g_frame, w_frame):
                            near = abs(g[3] - w[3]) <= 1 and (not w[3] or max(abs(g[c] - w[c]) for c in range(3)) <= 2)
                            self.assertTrue(near, f"frame {i}: {g_frame} instead of {w_frame}")
                    if still:
                        with Image.open(dst) as out:
                            self.assertTrue(out.info.get("default_image"))

    def test_16bit_colour_png_keeps_its_16_bits(self):
        # Pillow holds 16-bit RGB, RGBA and grey+alpha only with 8 bits per sample: the low
        # byte of every sample was lost, although the PNG rewrite is documented as lossless.
        rnd = random.Random(3)
        w, h = 9, 7
        for ctype, bpp, interlace, key in ((2, 6, 0, struct.pack(">3H", 1, 2, 3)), (6, 8, 0, None),
                                           (4, 4, 0, None), (6, 8, 1, None)):
            rows = png16_rows(w, h, bpp, interlace, rnd)
            ihdr = struct.pack(">IIBBBBB", w, h, 16, ctype, 0, 0, interlace)
            src = self.path("in", f"deep-{ctype}-{interlace}.png")
            with open(src, "wb") as fh:
                fh.write(b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr)
                         + png_chunk(b"tEXt", b"parameters\x00" + SECRET_B)
                         + (png_chunk(b"tRNS", key) if key else b"")
                         + png_chunk(b"IDAT", zlib.compress(rows)) + png_chunk(b"IEND", b""))
            for dst in (self.path("out", os.path.basename(src)), src):  # a copy, then in place
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                chunks = png_chunks(dst)
                self.assertEqual(chunks[0], (b"IHDR", ihdr), dst)
                self.assertTrue(zlib.decompress(b"".join(d for k, d in chunks if k == b"IDAT")) == rows, dst)
                self.assertEqual([d for k, d in chunks if k == b"tRNS"], [key] if key else [], dst)
                with Image.open(dst) as out:
                    out.load()

    def test_16bit_grey_png_keeps_its_16_bits(self):
        # A depth map. Unlike 16-bit colour, Pillow holds and rewrites it with all its bits.
        w, h = 9, 7
        values = [i * 4099 % 65536 for i in range(w * h)]  # all different, low byte included
        rows = b"".join(b"\x00" + struct.pack(f">{w}H", *values[y * w:(y + 1) * w]) for y in range(h))
        src = self.path("in", "depth.png")
        with open(src, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 16, 0, 0, 0, 0))
                     + png_chunk(b"tEXt", b"parameters\x00" + SECRET_B)
                     + png_chunk(b"IDAT", zlib.compress(rows)) + png_chunk(b"IEND", b""))
        for dst in (self.path("out", "depth.png"), src):  # a copy, then in place
            with self.subTest(dst=dst):
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                self.assertEqual(struct.unpack(">IIBB", png_chunks(dst)[0][1][:10]), (w, h, 16, 0))
                with Image.open(dst) as out:  # mode I with Pillow 9.5, I;16 with Pillow 13
                    self.assertEqual([out.getpixel((x, y)) for y in range(h) for x in range(w)], values)

    def test_16bit_colour_png_drops_text_put_after_its_header_or_colour_key(self):
        # Pillow reads only the first 13 bytes of IHDR and the first 6 of an RGB tRNS: the 16-bit
        # rewrite copied both chunks whole, so a prompt put after them stayed in the clean file,
        # also in place, and the residual check found nothing. Text after the last pixel, inside the
        # compressed data, would go unnoticed the same way if the data were not cut to its size.
        rows = png16_rows(4, 2, 6, 0, random.Random(11))
        ihdr = struct.pack(">IIBBBBB", 4, 2, 16, 2, 0, 0, 0)
        key = struct.pack(">3H", 1000, 0, 300)
        for name, head, trns, body in (("trns.png", ihdr, key + SECRET_B, rows),
                                       ("ihdr.png", ihdr + SECRET_B, None, rows),
                                       ("idat.png", ihdr, None, rows + SECRET_B)):
            src = self.path("in", name)
            with open(src, "wb") as fh:
                fh.write(b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", head)
                         + (png_chunk(b"tRNS", trns) if trns else b"")
                         + png_chunk(b"IDAT", zlib.compress(body)) + png_chunk(b"IEND", b""))
            with Image.open(src) as im:
                self.assertEqual((im.mode, im.size), ("RGB", (4, 2)), name)
                self.assertEqual(im.info.get("transparency"), (1000, 0, 300) if name == "trns.png" else None, name)
            # The quick check of a file already in the dedicated folder or named as a copy sees it too.
            if name != "idat.png":  # that check does not look inside the compressed pixels
                self.assertNotEqual(self.mr._removable_metadata(src), [], name)
            for dst in (self.path("out", name), src):  # a copy, then in place
                with self.subTest(name=name, dst=dst):
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    chunks = png_chunks(dst)
                    self.assertEqual(chunks[0], (b"IHDR", ihdr))
                    self.assertEqual([d for k, d in chunks if k == b"tRNS"], [key] if name == "trns.png" else [])
                    self.assertTrue(zlib.decompress(b"".join(d for k, d in chunks if k == b"IDAT")) == rows)
                    with Image.open(dst) as out:
                        out.load()
                        self.assertEqual(out.info.get("transparency"), (1000, 0, 300) if name == "trns.png" else None)

    def test_16bit_apng_is_left_as_it_is(self):
        # The frames of an animation are rebuilt as 8-bit RGBA: a 16-bit APNG (e.g. written by
        # ffmpeg with -pix_fmt rgb48be) lost the low byte of every sample under a report saying it
        # was cleaned, for good in overwrite mode, although the PNG rewrite is documented as
        # lossless. It is refused, as a 16-bit colour TIFF; an 8-bit APNG and a 16-bit PNG with a
        # single frame are still cleaned.
        rnd = random.Random(7)
        w, h = 5, 3

        def apng(depth, ctype, frames):
            bpp = {0: 1, 2: 3, 4: 2, 6: 4}[ctype] * depth // 8
            data = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, depth, ctype, 0, 0, 0))
                    + png_chunk(b"acTL", struct.pack(">II", frames, 0)) + png_chunk(b"tEXt", b"parameters\x00" + SECRET_B))
            seq = 0
            for i in range(frames):
                data += png_chunk(b"fcTL", struct.pack(">IIIIIHHBB", seq, w, h, 0, 0, 1, 10, 0, 0))
                seq += 1
                body = zlib.compress(png16_rows(w, h, bpp, 0, rnd))
                if i:
                    data += png_chunk(b"fdAT", struct.pack(">I", seq) + body)
                    seq += 1
                else:
                    data += png_chunk(b"IDAT", body)
            return data + png_chunk(b"IEND", b"")

        folder = os.path.dirname(self.path("deep", "x"))
        out = os.path.dirname(self.path("out", "x"))
        cases = {f"deep-{ctype}.png": apng(16, ctype, 2) for ctype in (2, 6, 4, 0)}
        for name, data in cases.items():
            src = os.path.join(folder, name)
            with open(src, "wb") as fh:
                fh.write(data)
            with Image.open(src) as im:
                self.assertEqual(im.n_frames, 2, name)
            for dst in (os.path.join(out, name), src):  # a copy, then in place
                with self.subTest(name=name, dst=dst):
                    with self.assertRaises(ValueError):
                        self.mr.strip_file(src, dst)
                    self.assertTrue(raw(src) == data)
        self.assertEqual(os.listdir(out), [])
        self.assertEqual(sorted(os.listdir(folder)), sorted(cases))  # no temporary file left
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        report = self.mr.clean_directory(folder, False)
        self.assertIn("cleaned: 0 — errors: 4", report)
        self.assertIn("16-bit animated PNG", report)
        self.assertTrue({n: raw(os.path.join(folder, n)) for n in cases} == cases)
        # Neighbours that are still cleaned: an 8-bit APNG keeps its frames, a 16-bit PNG whose
        # animation has a single frame keeps its 16 bits.
        for name, data, frames in (("anim8.png", apng(8, 6, 2), 2), ("single16.png", apng(16, 2, 1), 1)):
            src = self.path("ok", name)
            with open(src, "wb") as fh:
                fh.write(data)
            self.mr.strip_file(src, src)
            self.assertNoSecret(src)
            with Image.open(src) as im:
                self.assertEqual(getattr(im, "n_frames", 1), frames, name)
            self.assertEqual(png_chunks(src)[0][1][8], 16 if frames == 1 else 8, name)

    def test_16bit_colour_png_with_an_orientation_keeps_its_samples_as_stored(self):
        # Pillow cannot turn 16-bit colour pixels losslessly: such a file keeps every sample bit
        # for bit and loses its orientation tag with the rest, so it displays as stored (the docs
        # name this exception, see PublicTexts).
        rows = png16_rows(6, 3, 6, 0, random.Random(5))
        ihdr = struct.pack(">IIBBBBB", 6, 3, 16, 2, 0, 0, 0)
        exif = Image.Exif()
        exif[0x0112], exif[0x010E] = 6, SECRET
        src = self.path("in", "deep-o6.png")
        with open(src, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) + png_chunk(b"eXIf", exif.tobytes()[6:])
                     + png_chunk(b"IDAT", zlib.compress(rows)) + png_chunk(b"IEND", b""))
        with Image.open(src) as im:
            self.assertEqual(im.getexif().get(0x0112), 6)
        for dst in (self.path("out", "deep-o6.png"), src):  # a copy, then in place
            self.mr.strip_file(src, dst)
            self.assertNoSecret(dst)
            chunks = png_chunks(dst)
            self.assertEqual([k for k, _ in chunks], [b"IHDR", b"IDAT", b"IEND"], dst)
            self.assertEqual(chunks[0], (b"IHDR", ihdr), dst)  # 16 bits, stored size
            self.assertTrue(zlib.decompress(chunks[1][1]) == rows, dst)
            with Image.open(dst) as out:
                self.assertNotIn(0x0112, out.getexif(), dst)

    def test_png_with_huge_compressed_text_is_cleaned(self):
        # Pillow refuses a compressed text chunk larger than 1 MiB once inflated (e.g. a big
        # workflow graph saved compressed): the files with the most metadata could not be
        # cleaned at all. The chunk can also come after the image data.
        big = (SECRET + " ") * (PngImagePlugin.MAX_TEXT_CHUNK // len(SECRET) + 1)
        img, flipped = gradient("RGBA"), gradient("RGBA").transpose(Image.FLIP_LEFT_RIGHT)
        for name in ("ztxt.png", "itxt.png", "after-idat.png", "anim.png", "small.png"):
            info = png_info(parameters=SECRET)
            if name == "itxt.png":
                info.add_itxt("XML:com.adobe.xmp", big, zip=True)
            elif name == "small.png":  # a compressed chunk Pillow reads: nothing changes for it
                info.add_text("workflow", SECRET * 10, zip=True)
            elif name != "after-idat.png":
                info.add_text("workflow", big, zip=True)
            src = self.path("in", name)
            frames = [img, flipped] if name == "anim.png" else [img]
            img.save(src, pnginfo=info, **({"save_all": True, "append_images": [flipped], "duration": [100, 150]}
                                           if name == "anim.png" else {}))
            if name == "after-idat.png":
                data = raw(src)
                end = data.rindex(b"IEND") - 4
                with open(src, "wb") as fh:
                    fh.write(data[:end] + png_chunk(b"zTXt", b"workflow\x00\x00" + zlib.compress(big.encode()))
                             + data[end:])
            before = raw(src)
            dst = self.path("out", name)
            with self.subTest(name):
                self.assertEqual(self.mr._png_without_huge_text(src) is None, name == "small.png")
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                self.assertTrue(raw(src) == before, name)
                self.assertEqual([k for k, _ in png_chunks(dst) if k in (b"tEXt", b"zTXt", b"iTXt")], [], name)
                self.assertTrue(pages(dst) == [("RGBA", f.size, f.tobytes()) for f in frames], name)

    def test_png_with_huge_colour_profile_is_cleaned(self):
        # Pillow inflates a colour profile (iCCP) with the same 1 MiB limit as compressed text
        # (e.g. a calibrated monitor's big profile, embedded in a screenshot): such a file could
        # not be cleaned, it kept its prompt and the error read "Decompressed data too large".
        img = gradient("RGBA")
        for name, profile in (("big.png", bytes(PngImagePlugin.MAX_TEXT_CHUNK + 1)),
                              ("small.png", bytes(range(256)) * 4)):  # one Pillow reads
            src = self.path("in", name)
            img.save(src, pnginfo=png_info(parameters=SECRET))
            data = raw(src)  # the profile right after IHDR, as Pillow writes one
            with open(src, "wb") as fh:
                fh.write(data[:33] + png_chunk(b"iCCP", b"Display profile\x00\x00" + zlib.compress(profile))
                         + data[33:])
            before = raw(src)
            with self.subTest(name):
                self.assertEqual(self.mr._png_without_huge_text(src) is None, name == "small.png")
                for dst in (self.path("out", name), src):  # a copy, then in place
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    self.assertEqual([k for k, _ in png_chunks(dst) if k in (b"tEXt", b"iCCP")], [], dst)
                    self.assertTrue(pages(dst) == [("RGBA", img.size, img.tobytes())], dst)
                    if dst != src:
                        self.assertTrue(raw(src) == before)

    def test_png_chunk_longer_than_the_file_is_not_read_into_memory(self):
        # The check for huge text chunks read as many bytes as a chunk header declares: a crafted
        # PNG of about 100 bytes whose zTXt claims 4 GiB made it reserve 4 GiB of memory (or fail
        # with an empty MemoryError on a machine short of it). Here the claim is 64 MiB.
        good = io.BytesIO()
        gradient().save(good, format="PNG")
        src = self.path("in", "crafted.png")
        with open(src, "wb") as fh:  # signature + IHDR, then a zTXt that says it is 64 MiB long
            fh.write(good.getvalue()[:33] + struct.pack(">I", 64 * 1024 * 1024) + b"zTXt"
                     + b"workflow\x00\x00" + zlib.compress(SECRET_B)[:40])
        tracemalloc.start()
        try:
            self.assertIsNone(self.mr._png_without_huge_text(src))
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 8 * 1024 * 1024)
        dst = self.path("out", "crafted.png")
        with self.assertRaises(OSError):  # the file cannot be read (Pillow: truncated), no MemoryError
            self.mr.strip_file(src, dst)
        self.assertEqual(os.listdir(os.path.dirname(dst)), [])

    def test_mislabeled_file_keeps_its_real_format(self):
        # The output format followed the name, not the content: a transparent PNG saved as .jpg
        # (e.g. a download) became an opaque JPEG showing the hidden colours, an animation
        # named .jpg lost every frame but the first, a PNG named .gif lost colours.
        sticker = Image.new("RGBA", (16, 16), (3, 0, 4, 0))
        sticker.paste((200, 10, 10, 255), (4, 4, 12, 12))
        frames = [noise("RGBA", seed=i) for i in (1, 2, 3)]
        gifs = [Image.new("P", (16, 16), i) for i in range(3)]
        for f in gifs:
            f.putpalette([v for i in range(256) for v in (i, 255 - i, (i * 3) % 256)])
        cases = (("sticker.jpg", "PNG", [sticker], {"pnginfo": png_info(parameters=SECRET)}),
                 ("anim.jpg", "WEBP", frames, {"lossless": True, "exif": exif_bytes(), "duration": 100}),
                 ("clip.jpeg", "GIF", gifs, {"comment": SECRET_B, "duration": 80, "loop": 0}),
                 ("photo.gif", "PNG", [noise()], {"pnginfo": png_info(parameters=SECRET)}))
        for name, fmt, imgs, kwargs in cases:
            src = self.path("in", name)
            if len(imgs) > 1:
                kwargs = dict(kwargs, save_all=True, append_images=imgs[1:])
            imgs[0].save(src, format=fmt, **kwargs)
            expected = pages(src, "RGBA")
            self.assertEqual(len(expected), len(imgs))
            for dst in (self.path("out", name), src):  # a copy, then in place (overwrite mode)
                with self.subTest(dst):
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    with Image.open(dst) as out:
                        self.assertEqual(out.format, fmt)
                    self.assertTrue(pages(dst, "RGBA") == expected, f"{dst}: pixels, frames or transparency changed")

    def test_mislabeled_file_in_a_format_not_written_here_keeps_alpha_and_frames(self):
        # A file in a format the extension does not write (e.g. an AVIF, HEIC, ICO or TGA image
        # saved as .jpg) followed its name: a transparent one became an opaque JPEG, an animation
        # kept one frame. Such a file becomes a PNG under the same name; an opaque one still
        # follows its name, also when it is stored with an alpha channel that is 255 everywhere
        # (it became a PNG several times the size of a JPEG, for no transparency at all).
        sticker = Image.new("RGBA", (16, 16), (3, 0, 4, 0))
        sticker.paste((200, 10, 10, 255), (4, 4, 12, 12))
        opaque = noise().convert("RGBA")
        nearly = opaque.copy()
        nearly.putpixel((0, 0), (1, 2, 3, 254))  # one pixel only slightly see-through
        # A GIF keeps only fully see-through or fully opaque pixels: a half-transparent edge
        # (e.g. an AVIF sticker saved as .gif) became opaque in a GIF.
        soft = sticker.copy()
        soft.paste((200, 10, 10, 128), (2, 2, 4, 14))
        cases = [("sticker.jpg", "TGA", [sticker], {"id_section": SECRET_B}, "PNG"),
                 ("icon.jpeg", "ICO", [sticker], {}, "PNG"),
                 ("photo.jpg", "TGA", [noise()], {"id_section": SECRET_B}, "JPEG"),
                 ("opaque.jpg", "TGA", [opaque], {"id_section": SECRET_B}, "JPEG"),
                 ("opaque-icon.jpg", "ICO", [opaque], {}, "JPEG"),
                 ("nearly.jpg", "TGA", [nearly], {"id_section": SECRET_B}, "PNG"),
                 ("soft.gif", "TGA", [soft], {"id_section": SECRET_B}, "PNG"),
                 ("soft-grey.gif", "TGA", [soft.convert("LA")], {"id_section": SECRET_B}, "PNG"),
                 ("soft-icon.gif", "ICO", [soft], {}, "PNG"),
                 ("cutout.gif", "TGA", [sticker], {"id_section": SECRET_B}, "GIF")]  # 0 or 255 only
        try:
            importlib.import_module("pillow_avif")  # AUTOMATIC1111 registers it at startup
        except ImportError:
            pass
        Image.init()
        if "AVIF" in Image.SAVE:  # Pillow 12 (Forge Neo), pillow_avif (AUTOMATIC1111)
            frames = [sticker, sticker.copy()]
            frames[1].paste((10, 10, 200, 255), (0, 0, 6, 6))
            cases.append(("anim.jpg", "AVIF", frames, {"exif": exif_bytes(), "duration": 100}, "PNG"))
            cases.append(("soft-anim.gif", "AVIF", [soft, frames[1]], {"exif": exif_bytes(), "duration": 100}, "PNG"))
            # ... also when only a later frame is half-transparent (e.g. a fade from an opaque one)
            cases.append(("fade.gif", "AVIF", [opaque, soft.resize(opaque.size)],
                          {"exif": exif_bytes(), "duration": 100}, "PNG"))
            cases.append(("clip.bmp", "AVIF", [noise(seed=1), noise(seed=2)], {"exif": exif_bytes()}, "PNG"))
        for name, fmt, imgs, kwargs, out_fmt in cases:
            src = self.path("in", name)
            if len(imgs) > 1:
                kwargs = dict(kwargs, save_all=True, append_images=imgs[1:])
            imgs[0].save(src, format=fmt, **kwargs)
            expected = pages(src, "RGBA")
            self.assertEqual(len(expected), len(imgs))
            for dst in (self.path("out", name), src):  # a copy, then in place (overwrite mode)
                with self.subTest(dst):
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    with Image.open(dst) as out:
                        self.assertEqual(out.format, out_fmt)
                    if out_fmt == "PNG":
                        self.assertTrue(pages(dst, "RGBA") == expected, f"{dst}: pixels, frames or transparency changed")

    def test_animation_in_a_format_not_written_here_named_gif_keeps_looping(self):
        # Pillow does not tell how often an AVIF or HEIF sequence repeats. Without a number a GIF
        # plays once (a PNG or a WebP repeats for ever): the clean copy of an endless AVIF animation
        # named .gif stopped after one round.
        try:
            importlib.import_module("pillow_avif")  # AUTOMATIC1111 registers it at startup
        except ImportError:
            pass
        Image.init()
        if "AVIF" not in Image.SAVE:
            self.skipTest("this image library cannot write an AVIF")
        shots = [noise(seed=n) for n in (1, 2, 3)]
        for name, fmt in (("clip.gif", "GIF"), ("clip.png", "PNG"), ("clip.webp", "WEBP")):
            src = self.path("in", name)
            shots[0].save(src, format="AVIF", save_all=True, append_images=shots[1:], duration=100,
                          exif=exif_bytes())
            for dst in (self.path("out", name), src):  # a copy, then in place (overwrite mode)
                with self.subTest(dst):
                    self.mr.strip_file(src, dst)
                    self.assertNoSecret(dst)
                    with Image.open(dst) as out:
                        self.assertEqual((out.format, out.n_frames, out.info.get("loop")), (fmt, 3, 0))
                    if fmt == "GIF":
                        self.assertIn(b"NETSCAPE2.0", raw(dst))

    def test_mislabeled_image_whose_transparency_is_only_in_its_info_becomes_a_png(self):
        # The same rule for an image whose mode has no alpha channel: an XPM icon with a "None"
        # (transparent) colour opens as a palette image that marks its transparency only in
        # info["transparency"]. Named .jpg, it must become a PNG too, not an opaque JPEG.
        src = self.path("in", "icon.jpg")
        with open(src, "wb") as fh:
            fh.write(b'/* XPM */\n/* ' + SECRET_B + b' */\nstatic char *icon[] = {\n"4 2 3 1",\n"  c None",\n'
                     b'". c #C80A0A",\n"# c #0A0AC8",\n"  ..",\n"##.."\n};\n')
        try:
            expected = pages(src, "RGBA")
        except ValueError:  # Pillow 12 (Forge Neo) cannot decode an XPM whose pixels use "None"
            self.skipTest("this image library cannot read an XPM icon with a transparent colour")
        with Image.open(src) as im:
            self.assertEqual((im.format, im.mode), ("XPM", "P"))
            self.assertIn("transparency", im.info)
        self.assertEqual(Image.frombytes(*expected[0]).getchannel("A").getextrema(), (0, 255))
        for dst in (self.path("out", "icon.jpg"), src):  # a copy, then in place (overwrite mode)
            with self.subTest(dst):
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                with Image.open(dst) as out:
                    self.assertEqual(out.format, "PNG")
                self.assertTrue(pages(dst, "RGBA") == expected, f"{dst}: pixels or transparency changed")

    def test_in_place_rewrite_keeps_no_temp_files(self):
        src = self.path("in", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        self.mr.strip_file(src, src)
        self.assertNoSecret(src)
        self.assertEqual(sorted(os.listdir(os.path.dirname(src))), ["a.png"])

    def test_empty_save_never_replaces_a_file(self):
        # A save that writes nothing (a full disk, a failing encoder) must not become the file:
        # an original rewritten in place (overwrite mode, auto-clean) or a file at the target.
        def empty_save(img, tmp, out_format, save_kwargs):
            open(tmp, "wb").close()

        src = self.path("in", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        target = self.path("out", "a.png")
        noise().save(target)
        before = {path: raw(path) for path in (src, target)}
        with mock.patch.object(self.mr, "_save_static", empty_save):
            for dst in (src, target):
                with self.subTest(dst=dst), self.assertRaisesRegex(OSError, "0 bytes"):
                    self.mr.strip_file(src, dst)
        for path, data in before.items():
            self.assertTrue(raw(path) == data, f"{path} was replaced")
            self.assertEqual(os.listdir(os.path.dirname(path)), ["a.png"])  # no temporary file left

    @unittest.skipUnless(os.name == "nt", "the 259-character limit is Windows' own")
    def test_temporary_name_fits_where_the_image_does_in_a_deep_folder(self):
        # With long paths off (the default) Windows opens no path of 260 characters or more: in a
        # folder of 225 or more, the temporary name passed that limit while the image's own did not,
        # so the image was not cleaned and the error spoke of a missing .tmp file. Such a Windows
        # makes no folder of 248 characters or more, so none is made here.
        def folder_of(length):
            path = os.path.join(self.tmp, "d" * 40)
            path = os.path.join(path, "e" * (length - len(path) - 1))
            os.makedirs(path, exist_ok=True)
            return path

        for length, suffix, end in ((224, ".png.tmp", ".png.tmp"), (225, ".png.tmp", ".tmp"),
                                    (240, ".tmp", ".tmp"), (247, ".jpeg.tmp", ".tmp"),
                                    (247, ".mpeg", ".mpeg")):  # ffmpeg picks a video's container from it
            with self.subTest(length=length, suffix=suffix):
                folder = folder_of(length)
                made = [self.mr._mkstemp(folder, suffix) for _ in range(3)]
                for fd, path in made:
                    os.close(fd)
                    self.assertLessEqual(len(os.path.abspath(path)), 259)
                    self.assertTrue(path.endswith(end), path)
                    self.assertFalse(self.mr._is_supported(path), path)
                    if length == 224:  # there is room: the name says what made it
                        self.assertIn("metadata-removal", os.path.basename(path))
                self.assertEqual(len({path for _fd, path in made}), 3)
                shutil.rmtree(folder)
        # Cleaned there, in place and as a copy, with every temporary path inside the limit.
        folder, made, real_mkstemp = folder_of(240), [], self.mr._mkstemp

        def mkstemp(where, suffix):
            fd, path = real_mkstemp(where, suffix)
            made.append(len(os.path.abspath(path)))
            return fd, path

        src = os.path.join(folder, "1.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        with mock.patch.object(self.mr, "_mkstemp", mkstemp):
            self.mr.strip_file(src, os.path.join(folder, "1_clean.png"))
            self.mr.strip_file(src, src)
        self.assertEqual(sorted(os.listdir(folder)), ["1.png", "1_clean.png"])  # no temporary file left
        self.assertNoSecret(src)
        self.assertNoSecret(os.path.join(folder, "1_clean.png"))
        self.assertEqual(len(made), 2)
        self.assertLessEqual(max(made), 259)

    def test_temporary_file_left_by_a_killed_run_is_not_taken_for_an_image(self):
        # Closing the console while a file is written leaves its temporary file behind (no
        # cleanup runs): it was named tmpXXXXXXXX.png, so the next Batch from Directory run took
        # it for an image ("errors: 1" for a file the user never made) and the Image Browser
        # listed it.
        folder = os.path.dirname(self.path("day", "00001-1.png"))
        src = os.path.join(folder, "00001-1.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        made, real_mkstemp = [], self.mr._mkstemp

        def mkstemp(where, suffix):
            fd, path = real_mkstemp(where, suffix)
            made.append(path)
            return fd, path

        with mock.patch.object(self.mr, "_mkstemp", mkstemp):
            self.mr.strip_file(src, src)  # in place (overwrite mode, automatic cleaning)
            self.mr.ib_delete_metadata(src)  # into the dedicated folder
        self.assertEqual(len(made), 3)
        for path in made:
            self.assertFalse(self.mr._is_supported(path), path)
            self.assertIn("metadata-removal", os.path.basename(path))  # says what made it
        with Image.open(os.path.join(self.root, "Metadata Removal", "00001-1.png")) as im:
            self.assertEqual(im.format, "PNG")
        # What a killed run leaves next to the image: the start of the temporary file.
        with open(made[0], "wb") as fh:
            fh.write(raw(src)[:300])
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        report = self.mr.clean_directory(folder, False)
        self.assertIn("Images found: 1 — cleaned: 1 — errors: 0", report)
        self.assertNoSecret(src)

    def test_in_place_rewrite_of_memory_mapped_sources(self):
        # Pillow memory-maps uncompressed 8-bit BMP and TIFF files (grey, palette, RGBA,
        # 16-bit): the mapping of the source stayed alive, and on Windows it blocked the
        # in-place replace (overwrite mode: "Access is denied", the prompt stayed).
        gray = gradient().convert("L")
        cases = (("gray.bmp", [gray]), ("gray.tif", [gray]), ("rgba.tif", [gradient("RGBA")]),
                 ("deep.tif", [Image.new("I;16", (48, 32), 25000)]),
                 ("pages.tif", [gray, gray.transpose(Image.FLIP_LEFT_RIGHT)]))
        for name, imgs in cases:
            src = self.path("in", name)
            kwargs = {} if name.endswith(".bmp") else {"description": SECRET}
            if len(imgs) > 1:
                kwargs.update(save_all=True, append_images=imgs[1:])
            imgs[0].save(src, **kwargs)
            self.mr.strip_file(src, src)
            self.assertNoSecret(src)
            self.assertEqual(pages(src), [(im.mode, im.size, im.tobytes()) for im in imgs], name)
        self.assertEqual(sorted(os.listdir(os.path.dirname(src))), sorted(name for name, _ in cases))
        # The same, portably (a mapping blocks the replace on Windows only): nothing stays mapped.
        opened, real_open = [], Image.open
        with mock.patch.object(Image, "open", lambda *a, **k: opened.append(real_open(*a, **k)) or opened[-1]):
            self.mr.strip_file(self.path("in", "gray.bmp"), self.path("out", "gray.bmp"))
        self.assertTrue(opened)
        mapped = [getattr(im, "map", None) is not None for im in opened]
        for im in opened:
            im.close()
        self.assertEqual(mapped, [False] * len(opened))

    def test_oversized_image_is_refused_without_output(self):
        # A PNG header that declares one pixel more than 16384 x 16384 (the cap, ~268 Mpx): a
        # decompression bomb. The refusal must be the extension's own: Pillow's global limit is
        # changed at run time (None after an X/Y/Z plot, 1 gigapixel with some extensions), and a
        # test that accepted any error passed on Pillow's own refusal of a bigger header alone.
        # No pixel data: were the check gone, nothing could be decoded (a quick OSError, no
        # huge allocation) and the test fails.
        src = self.path("in", "bomb.png")
        ihdr = struct.pack(">IIBBBBB", 16385, 16385, 8, 2, 0, 0, 0)
        with open(src, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) + png_chunk(b"IEND", b""))
        dst = self.path("out", "bomb.png")
        old = Image.MAX_IMAGE_PIXELS
        self.addCleanup(setattr, Image, "MAX_IMAGE_PIXELS", old)
        for value in (None, 1_000_000_000):
            Image.MAX_IMAGE_PIXELS = value
            with self.subTest(pillow_limit=value), self.assertRaisesRegex(ValueError, "too large"):
                self.mr.strip_file(src, dst)
        Image.MAX_IMAGE_PIXELS = 89478485  # Pillow's default: Pillow itself refuses it first
        with self.assertRaises((ValueError, Image.DecompressionBombError)):
            self.mr.strip_file(src, dst)
        self.assertEqual(os.listdir(os.path.dirname(dst)), [])  # no output, no temporary file

    def test_oversized_image_is_refused_by_the_pnginfo_button(self):
        # The PNG Info button gets an image object, not a file: the same cap. A stand-in that
        # has only a size (nothing could be built from it, were the check gone).
        download, status = self.mr.pnginfo_clean(types.SimpleNamespace(size=(16385, 16385)), "bomb.png")
        self.assertIn("too large", status)
        self.assertFalse(download.get("visible"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "Metadata Removal")))

    def test_pixel_cap_does_not_depend_on_other_extensions(self):
        # The cap was Pillow's global limit, which other code changes at run time: an extension
        # raising it to 1 gigapixel let a crafted file of a few MB through, the X/Y/Z plot
        # script resetting it made large grids and upscales (over ~89 Mpx) fail to clean.
        old = Image.MAX_IMAGE_PIXELS
        self.addCleanup(setattr, Image, "MAX_IMAGE_PIXELS", old)
        for value in (old, None, 1_000_000_000):
            Image.MAX_IMAGE_PIXELS = value
            self.mr._check_bomb((12288, 7680))  # a ~94 Mpx grid
            self.mr._check_bomb((16384, 16384))  # an 8x upscale of 2048 x 2048
            with self.assertRaises(ValueError):
                self.mr._check_bomb((30000, 30000))

    def test_animation_with_too_many_frames_is_refused_without_output(self):
        # A file of a few tens of KB can declare thousands of frames, each decoded whole: the
        # frame cap refuses it before any frame is decoded. Consecutive frames differ, so the
        # image library keeps them all.
        frames = [Image.new("P", (2, 2), i % 2) for i in range(self.mr._MAX_FRAMES + 1)]
        for f in frames:
            f.putpalette([255, 0, 0, 0, 0, 255])
        src = self.path("in", "many.gif")
        frames[0].save(src, save_all=True, append_images=frames[1:], duration=20, loop=0, comment=SECRET_B)
        with Image.open(src) as im:
            self.assertEqual(im.n_frames, self.mr._MAX_FRAMES + 1)
        before = raw(src)
        dst = self.path("out", "many.gif")
        # Every frame is turned into RGBA as it is decoded: no conversion at all proves the
        # refusal comes before the frames, not after all of them have been held in memory.
        with mock.patch.object(Image.Image, "convert", autospec=True, side_effect=Image.Image.convert) as conv, \
                self.assertRaisesRegex(ValueError, "too many frames"):
            self.mr.strip_file(src, dst)
        self.assertEqual(conv.call_count, 0)
        self.assertEqual(os.listdir(os.path.dirname(dst)), [])  # no output, no temporary file
        self.assertTrue(raw(src) == before)

    def test_animation_over_the_total_pixel_budget_is_refused_without_output(self):
        # Below the frame cap, the pixels of all frames together are capped too (a big canvas in
        # every frame). A lower budget stands in for the real one, which only a decode of about
        # 1 GB could reach.
        frames = [Image.new("P", (16, 16), i % 2) for i in range(3)]
        for f in frames:
            f.putpalette([255, 0, 0, 0, 0, 255])
        src = self.path("in", "big.gif")
        frames[0].save(src, save_all=True, append_images=frames[1:], duration=20, loop=0, comment=SECRET_B)
        before = raw(src)
        dst = self.path("out", "big.gif")
        # The frame that goes over the budget is refused before it is decoded: at most the two
        # frames that fit are turned into RGBA.
        with mock.patch.object(self.mr, "_MAX_ANIM_TOTAL_PIXELS", 2 * 16 * 16), \
                mock.patch.object(Image.Image, "convert", autospec=True, side_effect=Image.Image.convert) as conv, \
                self.assertRaisesRegex(ValueError, "total-pixel"):
            self.mr.strip_file(src, dst)
        self.assertLessEqual(conv.call_count, 2)
        self.assertEqual(os.listdir(os.path.dirname(dst)), [])  # no output, no temporary file
        self.assertTrue(raw(src) == before)
        with mock.patch.object(self.mr, "_MAX_ANIM_TOTAL_PIXELS", 3 * 16 * 16):  # just enough
            self.mr.strip_file(src, dst)
        self.assertNoSecret(dst)
        with Image.open(dst) as out:
            self.assertEqual(out.n_frames, 3)

    def test_animation_over_the_total_limit_is_refused_before_its_frames_are_decoded(self):
        # Every frame of a GIF, APNG or WebP is as big as its canvas: one over the limit summed over
        # all its frames is refused at once, not after the frames that fit have been decoded.
        frames = [noise("RGB", (16, 16), seed) for seed in range(6)]
        for fmt, ext in (("GIF", ".gif"), ("PNG", ".png"), ("WEBP", ".webp")):
            src, dst = self.path("in", "many" + ext), self.path("out", "many" + ext)
            frames[0].save(src, fmt, save_all=True, append_images=frames[1:], duration=20)
            with self.subTest(fmt=fmt), mock.patch.object(self.mr, "_MAX_ANIM_TOTAL_PIXELS", 5 * 16 * 16), \
                    mock.patch.object(Image.Image, "convert", autospec=True, side_effect=Image.Image.convert) as conv:
                with self.assertRaisesRegex(ValueError, "total-pixel"):
                    self.mr.strip_file(src, dst)
                conv.assert_not_called()
            with self.subTest(fmt=fmt, limit="just enough"), \
                    mock.patch.object(self.mr, "_MAX_ANIM_TOTAL_PIXELS", 6 * 16 * 16):
                self.mr.strip_file(src, dst)
                with Image.open(dst) as out:
                    self.assertEqual(out.n_frames, 6)

    def test_gif_with_a_huge_frame_is_refused_before_the_image_library_fills_it(self):
        # A GIF of a few tens of bytes can declare a 44000 x 44000 frame on a 1 x 1 screen. The
        # image library fills a buffer as big as a frame (disposal 2) when it reads it, the first
        # one already when it opens the file, a later one when it seeks to it, and checks it only
        # against its own global limit, which other extensions raise (to 1 gigapixel) or turn off
        # (the X/Y/Z plot script). Every fill is recorded and a big one refused: nothing is taken.
        fills, real_fill = [], Image.core.fill

        def fill(mode, size, *args):
            if size[0] * size[1] > 20_000_000:
                fills.append((mode, tuple(size)))
                raise MemoryError("big fill")
            return real_fill(mode, size, *args)

        def gce(disposal):
            return b"\x21\xf9\x04" + bytes((disposal << 2,)) + b"\x0a\x00\x00\x00"

        def frame(w, h):
            return b"\x2c" + struct.pack("<HHHHB", 0, 0, w, h, 0) + b"\x02\x02\x4c\x01\x00"

        head = b"GIF89a" + struct.pack("<HHBBB", 1, 1, 0x80, 0, 0) + b"\x00\x00\x00\xff\xff\xff"
        loop = b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"
        folder = os.path.dirname(self.path("bombs", "x"))
        # The image library skips a byte it does not know between the blocks and reads on: one
        # (or a run of them) before a frame must not hide it from the check.
        bombs = {"first.gif": head + gce(2) + frame(44000, 44000) + b"\x3b",
                 "second.gif": head + loop + gce(1) + frame(1, 1) + gce(2) + frame(44000, 44000) + b"\x3b",
                 "junk-first.gif": head + gce(2) + b"\x00" + frame(44000, 44000) + b"\x3b",
                 "junk-second.gif": head + loop + gce(1) + frame(1, 1) + gce(2) + b"\x00\x07\x00"
                                    + frame(44000, 44000) + b"\x3b"}
        # Past an extension's first sub-block, even an empty one, the image library reads more
        # sub-blocks up to an empty one (and one more for a NETSCAPE2.0 block before the first
        # frame): a ";" in them is skipped, not the end of the file.
        hidden = b"\x05;;;;;\x00"
        bombs.update({
            "empty-sub-first.gif": head + b"\x21\x01\x00" + hidden + gce(2) + frame(44000, 44000) + b"\x3b",
            "empty-sub-second.gif": head + loop + gce(1) + frame(1, 1) + b"\x21\x01\x00" + hidden + gce(2)
                                    + frame(44000, 44000) + b"\x3b",
            "empty-gce.gif": head + b"\x21\xf9\x00" + hidden + gce(2) + frame(44000, 44000) + b"\x3b",
            "netscape-no-data.gif": head + b"\x21\xff\x0bNETSCAPE2.0\x00" + hidden + gce(2)
                                    + frame(44000, 44000) + b"\x3b",
            # ... and after the first frame a NETSCAPE2.0 block has no extra sub-block
            "netscape-after-first-frame.gif": head + gce(1) + frame(1, 1) + b"\x21\xff\x0bNETSCAPE2.0\x00"
                                              + gce(2) + frame(44000, 44000) + b"\x3b"})
        if int(PIL.__version__.split(".")[0]) < 10:
            for name in ("empty-gce.gif", "netscape-no-data.gif"):
                del bombs[name]  # Pillow 9.5 cannot read them: refused as unreadable, nothing filled
        for name, data in bombs.items():
            with open(os.path.join(folder, name), "wb") as fh:
                fh.write(data)
        # A normal animation cleared to the background after every frame still cleans.
        red, blue = [0, 0, 0, 255, 0, 0], [0, 0, 0, 0, 0, 255]
        normal = os.path.join(folder, "normal.gif")
        with open(normal, "wb") as fh:
            fh.write(gif_file((8, 8), [([1] * 64, red, 100), ([0] * 32 + [1] * 32, blue, 100)], SECRET_B))
        # An upload whose name lost its extension (the web UI cuts a long one to 200 bytes) has its
        # format read from the file before any cleaning: that read must not fill the frame either.
        nameless = []
        for name in ("bomb", "00012-1234-a red fox in the snow, highly detailed.gi"):
            nameless.append(self.path("bomb-uploads", name))
            with open(nameless[-1], "wb") as fh:
                fh.write(bombs["first.gif"])
        before = {n: raw(os.path.join(folder, n)) for n in os.listdir(folder)}
        out = self.mr._extension_dir()
        for limit in (1_000_000_000, None):  # ADetailer's limit, and none after an X/Y/Z plot
            with self.subTest(limit=limit), mock.patch.object(Image, "MAX_IMAGE_PIXELS", limit), \
                    mock.patch.object(Image.core, "fill", fill), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                del fills[:]
                for name in bombs:
                    src = os.path.join(folder, name)
                    with self.assertRaisesRegex(ValueError, "too large"):
                        self.mr.strip_file(src, self.path("out", name))
                    self.mr._removable_metadata(src)  # its list of blocks may be all that is read
                    self.mr._residual_metadata(src)
                    self.assertFalse(self.mr._stealth_in_file(src), name)
                    self.assertEqual(self.mr._read_geninfo(src), "", name)
                    self.assertFalse(self.mr._holds_text(src, SECRET), name)
                    status = self.mr.ib_delete_metadata(src)[1]
                    self.assertRegex(status, r"was NOT cleaned: Image too large .* memory use\.</", name)
                    self.assertIn("Image too large", self.mr.clean_single(src)[0], name)
                    self.assertIn("Image too large", self.mr.clean_batch([src])[0], name)
                for src in nameless:
                    self.assertIsNone(self.mr._upload_name(src), src)
                    self.assertIn("Unsupported image format.", self.mr.clean_single(src)[0], src)
                    self.assertIn("No images in a supported format.", self.mr.clean_batch([src])[0], src)
                report = self.mr.clean_directory(folder, False)
                self.assertIn("cleaned: 1", report)
                self.assertEqual(fills, [])
                self.assertNoSecret(os.path.join(out, "normal.gif"))
                with Image.open(os.path.join(out, "normal.gif")) as im:
                    self.assertEqual(im.n_frames, 2)
                self.assertIn("comment", self.mr._removable_metadata(normal))
            self.assertEqual(sorted(os.listdir(os.path.dirname(self.path("out", "x")))), [])
            self.assertEqual({n: raw(os.path.join(folder, n)) for n in os.listdir(folder)}, before)
            self.assertEqual(os.listdir(out), ["normal.gif"])  # nothing written for the uploads
            for src in nameless:
                self.assertEqual(raw(src), bombs["first.gif"])

    def test_image_the_library_decodes_while_opening_is_refused_before(self):
        # The image library decodes an icon while it opens the file: a 33 KB ICO named .jpg that says
        # 16x16 and holds a 16500x16500 PNG filled up to 1 GB before the refusal, with the library's
        # own limit raised by another extension. An animated WebP has its canvas reserved there too,
        # and a Mac icon (ICNS), whose size is the one its list tells, has its image decoded whole
        # after the check of that size.
        # A BLP game texture and an IPTC file hold a JPEG the same way, a DCX a page with a size of its
        # own. Pillow asks its own size check before it decodes any of them: the extension's limit must
        # count there too. The limit is lowered here: no buffer over it may be asked for.
        def data(img, fmt, **kwargs):
            out = io.BytesIO()
            img.save(out, fmt, **kwargs)
            return out.getvalue()

        def ico(*images):  # (side written in the list, image data); a later one may be the one read
            head, body = struct.pack("<HHH", 0, 1, len(images)), b""
            for side, image in images:
                head += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 24, len(image),
                                    6 + 16 * len(images) + len(body))
                body += image
            return head + body

        def icns(*blocks):  # (type, which stands for a size: ic07 is 128x128, icp4 16x16; data)
            body = b"".join(kind + struct.pack(">I", 8 + len(block)) + block for kind, block in blocks)
            return b"icns" + struct.pack(">I", 8 + len(body)) + body

        big, small = data(gradient(size=(40, 30)), "PNG"), data(gradient(size=(16, 16)), "PNG")
        text_first = big[:8] + png_chunk(b"tEXt", b"note\0" + b"x" * 40) + big[8:]  # before IHDR
        frames = [gradient(size=(40, 30)), gradient(size=(40, 30)).transpose(Image.FLIP_LEFT_RIGHT)]
        refused = {"png.jpg": ico((16, big)), "png.png": ico((16, big)), "text.jpg": ico((16, text_first)),
                   "second.jpg": ico((16, small), (32, big)), "broken-first.jpg": ico((16, b"?" * 60), (32, big)),
                   # an icon's bitmap is stored twice as high: the picture, then its mask
                   "bitmap.jpg": ico((16, data(gradient(size=(40, 60)), "DIB"))),
                   "canvas.webp": data(frames[0], "WEBP", save_all=True, append_images=frames[1:]),
                   "mac.png": icns((b"ic07", big)), "mac.jpg": icns((b"ic07", big)),
                   "mac-second.png": icns((b"icp4", small), (b"TOC ", b"?" * 16), (b"ic07", big))}
        jpeg2000 = features.check("jpg_2000")
        if jpeg2000:
            refused["mac-jp2.png"] = icns((b"ic07", data(gradient(size=(40, 30)), "JPEG2000")))
            refused["mac-j2k.png"] = icns((b"ic07", data(gradient(size=(40, 30)), "JPEG2000", no_jp2=True)))
        jpeg = data(gradient(size=(40, 30)), "JPEG")

        def blp(picture, split=0, offset=None):  # says 16x16; split: bytes kept as the shared JPEG header
            return (b"BLP1" + struct.pack("<iIIIii", 0, 0, 16, 16, 5, 0)
                    + struct.pack("<16I", 160 + split if offset is None else offset, *[0] * 15)
                    + struct.pack("<16I", len(picture) - split, *[0] * 15) + struct.pack("<I", split) + picture)

        def iptc(picture):  # says 16x16, one grey channel stored as a JPEG
            fields = ((3, 60, b"\1\0"), (3, 20, b"\0\x10"), (3, 30, b"\0\x10"), (3, 120, b"\5"), (8, 10, picture), (9, 10, b""))
            return b"".join(bytes((0x1C, a, b)) + struct.pack(">H", len(d)) + d for a, b, d in fields)

        refused.update({"texture.png": blp(jpeg), "texture.jpg": blp(jpeg), "texture-split.png": blp(jpeg, 20),
                        "texture-offset.png": blp(jpeg, offset=0)})
        if int(PIL.__version__.split(".")[0]) >= 10:  # Pillow 9.5 cannot read such a file at all
            refused["iptc.png"] = iptc(data(gradient("RGB", (40, 30)).convert("L"), "JPEG"))
        asked = []

        def spy(real):
            def call(mode, size, *args):
                asked.append(size[0] * size[1])
                return real(mode, size, *args)
            return call

        folder = os.path.dirname(self.path("icons", "x"))
        for name, content in refused.items():
            with open(os.path.join(folder, name), "wb") as fh:
                fh.write(content)
        limits = mock.patch.object(self.mr, "_MAX_IMAGE_PIXELS", 1000)
        for name, content in refused.items():
            src = os.path.join(folder, name)
            del asked[:]
            for limit in (1_000_000_000, None):  # Pillow's own: ADetailer's, and none after an X/Y/Z plot
                with self.subTest(name=name, limit=limit), limits, mock.patch.object(Image, "MAX_IMAGE_PIXELS", limit), \
                        mock.patch.object(Image.core, "new", spy(Image.core.new)), \
                        mock.patch.object(Image.core, "fill", spy(Image.core.fill)):
                    with self.assertRaisesRegex(ValueError, "too large"):
                        self.mr.strip_file(src, self.path("out", name))
                    self.assertNotEqual(self.mr._removable_metadata(src), [])  # never "nothing to remove"
                    self.mr._residual_metadata(src)
                    self.assertFalse(self.mr._stealth_in_file(src))
                    self.assertEqual(self.mr._read_geninfo(src), "")
                    self.mr._unrewritable_metadata(src)
                    self.mr._browser_shows(src)
                    self.assertLessEqual(max(asked, default=0), 1000)
            self.assertEqual(raw(src), content)
        self.assertEqual(os.listdir(os.path.dirname(self.path("out", "x"))), [])
        # Within the limit they are cleaned as before, with the same pixels.
        bitmap = Image.new("RGB", (20, 40))  # an icon's bitmap counts with its mask, as in Pillow
        bitmap.paste(gradient(size=(20, 20)), (0, 20))  # its lower half: the picture; the mask is all 0
        planes = b"".join(band.tobytes() for band in gradient(size=(16, 16)).split())
        within = [("small.png", ico((16, small)), (16, 16)),
                  ("bitmap.png", ico((20, data(bitmap, "DIB"))), (20, 20)),
                  ("unused.png", ico((16, b"?"), (20, data(bitmap, "DIB"))), (20, 20)),
                  ("mac-small.png", icns((b"icp4", small)), (16, 16)),
                  # an old icon: packed colour planes (runs of up to 128 plain bytes) and a mask
                  ("mac-old.png", icns((b"is32", b"".join(b"\x7f" + planes[i:i + 128] for i in range(0, 768, 128))),
                                       (b"s8mk", b"\xff" * 256)), (16, 16))]
        if jpeg2000:
            within.append(("mac-small-jp2.png", icns((b"icp4", data(gradient(size=(16, 16)), "JPEG2000"))), (16, 16)))
        for name, content, size in within:
            src, dst = os.path.join(folder, name), self.path("out", name)
            with open(src, "wb") as fh:
                fh.write(content)
            with self.subTest(name=name), limits:
                self.mr.strip_file(src, dst)
                with Image.open(dst) as im:
                    self.assertEqual((im.format, im.size), ("PNG", size))
                    self.assertEqual(im.convert("RGB").tobytes(), gradient(size=size).tobytes())
        src = os.path.join(folder, "texture-small.png")  # a JPEG inside: its pixels are only close
        with open(src, "wb") as fh:
            fh.write(blp(data(gradient(size=(16, 16)), "JPEG")))
        with limits:
            self.mr.strip_file(src, self.path("out", "texture-small.png"))
        with Image.open(src) as im, Image.open(self.path("out", "texture-small.png")) as out:
            self.assertEqual((out.format, out.convert("RGB").tobytes()), ("PNG", im.convert("RGB").tobytes()))
        # A file that only starts like one is left to the image library's own error.
        for name, content in (("cut.png", ico((16, big))[:15]), ("nowhere.png", ico((16, b""))),
                              ("cut.webp", refused["canvas.webp"][:20]), ("mac-cut.png", refused["mac.png"][:60]),
                              ("mac-list.png", refused["mac.png"][:12]), ("mac-odd.png", icns((b"ic07", b"?" * 40)))):
            src = os.path.join(folder, name)
            with open(src, "wb") as fh:
                fh.write(content)
            with self.subTest(name=name), self.assertRaises(Exception) as caught:
                self.mr.strip_file(src, self.path("out", name))
            self.assertNotIn("too large", str(caught.exception))

    def test_gif_frame_check_reads_odd_blocks_as_the_image_library_does(self):
        # The same check against the real image library of this host, on GIFs built from odd
        # pieces (extensions with any label and an empty first sub-block, empty or data-less
        # control and NETSCAPE blocks, stray bytes, sub-blocks holding ";", "," and "!"): a file
        # the check lets through must not make the library fill a huge buffer, and a file it
        # refuses must be one that does (stray bytes can make a huge frame too), one the library
        # cannot read, or an animation over the total limit. Huge: over the extension's own limit
        # (a frame of tens of megapixels is allowed, as the web UI's grids are).
        fills, real_fill, real_new = [], Image.core.fill, Image.core.new
        cap = self.mr._pixel_cap()

        def guard(real):
            def call(mode, size, *args):
                if size[0] * size[1] > cap:
                    fills.append((mode, tuple(size)))
                    raise MemoryError("big buffer")
                return real(mode, size, *args)
            return call

        def gce(disposal):
            return b"\x21\xf9\x04" + bytes((disposal << 2,)) + b"\x0a\x00\x00\x00"

        def frame(w, h):
            return b"\x2c" + struct.pack("<HHHHB", 0, 0, w, h, 0) + b"\x02\x02\x4c\x01\x00"

        head = b"GIF89a" + struct.pack("<HHBBB", 1, 1, 0x80, 0, 0) + b"\x00\x00\x00\xff\xff\xff"
        tricky = [b";;;;;", b",", b"!\x01", b"\x2c\x00\x00\x00\x00\x01\x00\x01\x00\x00", b"NETSCAPE2.0"]
        labels = [0x00, 0x01, 0x21, 0x2C, 0x3B, 0xF9, 0xFE, 0xFF, 0x99]
        stray = [b for b in range(256) if b not in (0x21, 0x2C, 0x3B)]
        rnd = random.Random(1309)

        def piece():
            kind = rnd.randrange(8)
            if kind == 0:
                return gce(rnd.choice((0, 1, 2))) + frame(1, 1)
            if kind == 1:  # some followed by sub-blocks only the library's reading skips
                return rnd.choice((b"\x21\xf9\x00", b"\x21\xff\x0bNETSCAPE2.0\x00",
                                   b"\x21\xff\x0bNETSCAPE2.0\x00\x05;;;;;\x00",
                                   b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"))
            if kind == 2:
                return bytes(rnd.choice(stray) for _ in range(rnd.randrange(1, 4)))
            if kind == 3:
                return b"".join(bytes((len(t),)) + t for t in rnd.sample(tricky, rnd.randrange(1, 3))) + b"\x00"
            first = b"\x00" if rnd.random() < 0.6 else b"\x03abc"
            more = b"".join(bytes((len(t),)) + t for t in rnd.sample(tricky, rnd.randrange(0, 3)))
            end = b"\x00" if rnd.random() < 0.8 else b""
            return b"\x21" + bytes((rnd.choice(labels),)) + first + more + end

        folder = os.path.dirname(self.path("odd", "x"))
        files = []
        for n in range(400):
            parts = [piece() for _ in range(rnd.randrange(1, 6))]
            if rnd.random() < 0.5:
                parts.insert(rnd.randrange(len(parts) + 1), gce(2) + frame(44000, 44000))
            path = os.path.join(folder, f"{n}.gif")
            with open(path, "wb") as fh:
                fh.write(head + b"".join(parts) + b"\x3b")
            files.append(path)
        refused = 0
        with mock.patch.object(Image, "MAX_IMAGE_PIXELS", None), \
                mock.patch.object(Image.core, "fill", guard(real_fill)), \
                mock.patch.object(Image.core, "new", guard(real_new)), warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for path in files:
                try:
                    self.mr.strip_file(path, self.path("odd-out", "x.gif"))
                except Exception as e:
                    refused += "too large" in str(e)
                self.mr._removable_metadata(path)
                self.mr._residual_metadata(path)
                self.assertEqual(fills, [], f"{os.path.basename(path)}: {raw(path)!r}")
        self.assertGreater(refused, 100)  # the huge frames are really there

    def test_size_limit_inside_the_image_library_is_only_the_extensions_own(self):
        # The extension's limit is added to Pillow's own size check only while the extension holds an
        # image open, in that thread: the web UI (e.g. an X/Y/Z grid saved meanwhile) keeps Pillow's.
        big, small = self.path("in", "big.png"), self.path("in", "small.png")
        gradient(size=(40, 30)).save(big)
        gradient(size=(16, 16)).save(small)
        seen = []

        def other():
            with Image.open(big) as im:
                im.load()
                seen.append(im.size)

        before = Image.MAX_IMAGE_PIXELS
        with mock.patch.object(self.mr, "_MAX_IMAGE_PIXELS", 1000):
            with self.mr._open_image(small):
                thread = threading.Thread(target=other)
                thread.start()
                thread.join()
                with self.assertRaisesRegex(ValueError, "too large"):
                    Image.open(big)
            self.assertEqual(seen, [(40, 30)])
            for _ in range(2):  # also after a refusal: nothing stays switched on
                with self.assertRaisesRegex(ValueError, "too large"):
                    self.mr.strip_file(big, self.path("out", "big.png"))
            other()
        self.assertEqual(len(seen), 2)
        self.assertEqual(Image.MAX_IMAGE_PIXELS, before)
        # "Reload UI" loads the extension again: its check takes the place of the old one.
        real = Image._decompression_bomb_check._mr_real
        again = forge_stubs.load_extension(self.root)
        with again._open_image(small):
            pass
        self.assertIs(Image._decompression_bomb_check._mr_real, real)
        self.assertFalse(hasattr(real, "_mr_real"))

    def test_size_limit_ends_when_the_extension_has_closed_its_images(self):
        # Afterwards other code in the same thread has only Pillow's own limit, however the images
        # were closed, e.g. by a check of text at the end of a JPEG: it holds two images and closes
        # first the one opened first.
        big, small, broken = (self.path("in", name) for name in ("big.png", "small.png", "broken.png"))
        gradient(size=(40, 30)).save(big)
        gradient(size=(16, 16)).save(small)
        with open(broken, "wb") as fh:
            fh.write(b"not an image")
        tail = b"a red fox, snow."
        self.assertEqual(len(tail), 16)
        buf = io.BytesIO()
        noise("RGB", (16, 16)).save(buf, "JPEG", quality=85)
        text = self.path("in", "text.jpg")
        with open(text, "wb") as fh:
            fh.write(buf.getvalue()[:-2] + tail + b"\xff\xd9")

        def limited():
            """True when an Image.open of other code in this thread has the extension's limit."""
            try:
                with Image.open(big) as im:
                    im.load()
            except ValueError as e:
                self.assertIn("Image too large", str(e))
                return True
            return False

        def bare():
            with mock.patch.object(self.mr, "_not_image_data", wraps=self.mr._not_image_data) as check:
                self.assertFalse(self.mr._bare_jpeg_or_webp(text))
            self.assertEqual(check.call_count, 1)

        def two(first, second):
            images = [self.mr._open_image(small) for _ in range(2)]
            for im in images:
                im.__enter__()
            images[first].__exit__(None, None, None)
            self.assertTrue(limited())  # the other one is still open
            images[second].__exit__(None, None, None)

        def error_inside():
            with self.assertRaises(KeyError), self.mr._open_image(small):
                with self.mr._open_image(small):
                    raise KeyError("stop")

        def not_opened():
            with self.assertRaises(Image.UnidentifiedImageError), self.mr._open_image(broken):
                pass
            with self.mr._open_image(small):
                with self.assertRaises(Image.UnidentifiedImageError), self.mr._open_image(broken):
                    pass
                self.assertTrue(limited())  # the first one is still open

        def refused():
            with self.assertRaisesRegex(ValueError, "too large"):
                list(self.mr._decoded_frames(raw(big)))

        def frames():
            left = [self.mr._decoded_frames(raw(small)) for _ in range(2)]
            for each in left:
                next(each)
            self.assertTrue(limited())
            return left

        def abandoned():
            left = frames()
            del left[0]
            gc.collect()
            self.assertTrue(limited())
            left.clear()
            gc.collect()

        def closed_in_another_thread():
            left, seen = frames(), []

            def run():
                for each in left:
                    each.close()
                seen.append(limited())

            thread = threading.Thread(target=run)
            thread.start()
            thread.join()
            self.assertEqual(seen, [False])

        cases = {"text at the end of a JPEG": bare, "first opened, first closed": lambda: two(0, 1),
                 "last opened, first closed": lambda: two(1, 0), "error inside": error_inside,
                 "not opened": not_opened, "refused": refused, "abandoned": abandoned,
                 "closed in another thread": closed_in_another_thread}
        for name, case in cases.items():
            problems, seen = [], []

            def run():  # each case in a thread of its own: nothing left by the one before
                try:
                    seen.append(limited())
                    case()
                    seen.append(limited())
                    with mock.patch.object(Image, "MAX_IMAGE_PIXELS", 500), \
                            self.assertRaises(Image.DecompressionBombError):
                        Image.open(big)  # Pillow's own limit still counts
                except BaseException as e:
                    problems.append(e)

            with self.subTest(case=name), mock.patch.object(self.mr, "_MAX_IMAGE_PIXELS", 1000):
                thread = threading.Thread(target=run)
                thread.start()
                thread.join()
                if problems:
                    raise problems[0]
                self.assertEqual(seen, [False, False])

    def test_metadata_of_an_image_declared_over_the_limit_is_still_read(self):
        # An image whose own size is over the limit is refused by a cleaning, but nothing is decoded
        # when it is opened: what only reads its metadata still tells it (a clean one is not called
        # unreadable) and a nameless upload is refused for its size, not as an unsupported format.
        exif = Image.Exif()
        exif[270] = "a prompt"
        limits = mock.patch.object(self.mr, "_MAX_IMAGE_PIXELS", 1000)
        for fmt, ext in (("PNG", ".png"), ("JPEG", ".jpg"), ("TIFF", ".tif"), ("BMP", ".bmp"), ("GIF", ".gif")):
            for tagged in (False, True) if ext in (".png", ".jpg", ".tif") else (False,):
                src, upload = self.path("in", f"big{tagged}{ext}"), self.path("in", f"upload-{fmt}-{tagged}")
                for path in (src, upload):
                    gradient(size=(40, 30)).save(path, fmt, **({"exif": exif} if tagged else {}))
                with self.subTest(fmt=fmt, tagged=tagged), limits, mock.patch.object(Image, "MAX_IMAGE_PIXELS", None), \
                        mock.patch.object(ImageFile.ImageFile, "load", side_effect=AssertionError("decoded")):
                    self.assertEqual(bool(self.mr._removable_metadata(src)), tagged)
                    self.assertIsNotNone(self.mr._removable_metadata(src))
                    self.assertEqual(self.mr._upload_name(upload), os.path.basename(upload) + ext)
                    self.assertTrue(self.mr._unrewritable_metadata(src))  # never called clean unseen
                    with self.assertRaisesRegex(ValueError, "too large"):
                        self.mr.strip_file(src, self.path("out", "x" + ext))

    def test_every_image_file_is_opened_through_the_guarded_function(self):
        # The size limit holds only for files opened by _open_image. The two other calls read a
        # small image the extension itself has just built in memory (probes of the image library).
        source = inspect.getsource(self.mr)
        calls = [line.strip() for line in source.splitlines() if re.search(r"(?<!`with )Image\.open\(", line)]
        self.assertEqual(calls, ["im = Image.open(source, **kwargs)", "with Image.open(buf) as im:",
                                 "with Image.open(io.BytesIO(head + colours + data)) as im:"])

    def photoshop_file(self, mode=3, planes=(200, 100, 50), bits=8, layers=0, version=1):
        """A 6x4 Photoshop file with XMP. mode: 0 Bitmap, 1 greyscale, 3 RGB, 4 CMYK. planes: the value
        of each channel of its merged image, any transparency or saved selection last. layers: their
        number, negative when the first further channel is the transparency."""
        w, h = 6, 4
        record = (struct.pack(">4iH", 0, 0, h, w, 1) + struct.pack(">hI", 0, 2 + w * h) + b"8BIMnorm"
                  + bytes((255, 0, 0, 0)) + struct.pack(">III", 12, 0, 0) + b"\x02L1\0")
        info = (struct.pack(">h", layers) + record * abs(layers)
                + (struct.pack(">H", 0) + bytes(w * h)) * abs(layers))
        section = struct.pack(">I", len(info)) + info + struct.pack(">I", 0) if layers else b""
        xmp = SECRET_B + b"\0" * (len(SECRET_B) % 2)
        resources = b"8BIM" + struct.pack(">HHI", 1060, 0, len(xmp)) + xmp
        row = (w * bits + 7) // 8
        return (b"8BPS" + struct.pack(">H6xHIIHH", version, len(planes), h, w, bits, mode) + struct.pack(">I", 0)
                + struct.pack(">I", len(resources)) + resources
                + struct.pack(">I" if version == 1 else ">Q", len(section)) + section
                + struct.pack(">H", 0) + b"".join(bytes([v]) * (row * h) for v in planes))

    def test_photoshop_file_under_another_name_is_left_as_it_is(self):
        # The image library reads only the merged image of a Photoshop file, and not faithfully: a saved
        # selection became transparency, the transparency of a greyscale one was lost, soft edges kept
        # the white they are stored blended with, a Bitmap one came out as its negative. Its layers would
        # go too. Every one is refused, also those that library cannot open, before it sees them.
        files = {"grey": (1, (200,)), "rgb": (3, (200, 100, 50)), "selection": (3, (200, 100, 50, 0)),
                 "rgb 2 layers": (3, (200, 100, 50), 8, 2), "transparent": (3, (227, 177, 152, 128), 8, -1),
                 "grey transparent": (1, (200, 128), 8, -2), "cmyk": (4, (255, 155, 55, 255)),
                 "bitmap": (0, (255,), 1), "16 bits": (3, (200, 100, 50), 16),
                 "large document": (3, (200, 100, 50), 8, 0, 2)}
        for name, args in files.items():
            data = self.photoshop_file(*args)
            for ext in (".png", ".jpg", ".webp", ".gif", ".tif", ".bmp"):
                src = self.path(name, "drawing" + ext)
                with open(src, "wb") as fh:
                    fh.write(data)
                out = self.path("out", "drawing" + ext)
                for dst in (src, out):  # in place, then a copy
                    with self.subTest(name, dst=dst):
                        with mock.patch.object(Image, "open", side_effect=AssertionError("opened")), \
                                self.assertRaisesRegex(ValueError, "Photoshop file .*Export it as a PNG or JPEG"):
                            self.mr.strip_file(src, dst)
                        self.assertEqual(raw(src), data)
                        self.assertEqual(os.listdir(os.path.dirname(src)), ["drawing" + ext])
                        self.assertEqual(os.listdir(os.path.dirname(out)), [])
                os.remove(src)

    def test_pictures_of_different_sizes_are_not_written_as_an_animation(self):
        # A HEIC file with several photos (Forge Neo) under another name: Pillow counts them as
        # frames, each with its own size. Written as an animation, a photo larger than the first one
        # was cropped (or a smaller one drawn over it) and reported as cleaned.
        small, large = gradient(size=(40, 20)), gradient(size=(60, 40))
        names = ("a.jpg", "a.png", "a.gif", "a.bmp", "a.webp")

        def refused(src):
            before = raw(src)
            with self.assertRaisesRegex(ValueError, "different sizes"):
                self.mr.strip_file(src, src)
            self.assertEqual(raw(src), before)
            self.assertEqual(os.listdir(os.path.dirname(src)), [os.path.basename(src)])

        # On both web UIs, with the frames such a file gives (a GIF stands in for a format that is
        # not written here).
        for n, photos in enumerate(((small, large), (large, small))):
            src = self.path(f"frames{n}", "a.gif")
            small.save(src, save_all=True, append_images=[small.transpose(Image.ROTATE_180)
                                                          if hasattr(Image, "ROTATE_180") else small.rotate(180)])
            frames = [im.convert("RGBA") for im in photos]
            with mock.patch.object(self.mr, "_clean_frames", return_value=(frames, [100, 100])), \
                    mock.patch.dict(self.mr._FORMAT_EXT):
                del self.mr._FORMAT_EXT["GIF"]
                refused(src)
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
        except ImportError:
            return  # AUTOMATIC1111 opens no HEIC file
        for n, photos in enumerate(((small, large), (large, small), (small, small.rotate(180)))):
            for name in names + ("a.tif",):
                with self.subTest(name, sizes=[im.size for im in photos]):
                    src = self.path(f"heic{n}{name[2:]}", name)
                    photos[0].save(src, format="HEIF", save_all=True, append_images=list(photos[1:]))
                    with Image.open(src) as im:
                        self.assertEqual((im.format, im.n_frames), ("HEIF", 2))
                    if n < 2 and name != "a.tif":
                        refused(src)
                        continue
                    # A page each in a TIFF; photos of one size lose nothing in an animation.
                    self.mr.strip_file(src, src)
                    with Image.open(src) as out:
                        self.assertEqual(out.n_frames, 2)
                        for i, photo in enumerate(photos):
                            out.seek(i)
                            self.assertEqual(out.size, photo.size)

    def test_residual_check_detects_metadata(self):
        src = self.path("in", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        self.assertIn("parameters", self.mr._residual_metadata(src))

    def test_residual_check_detects_every_kind_of_metadata(self):
        # The check after a cleaning is the last safety net: each file holds one kind only.
        from PIL import TiffImagePlugin

        def after_pixels(kind, data):  # a chunk Pillow reads only once the pixels are decoded
            src = self.path("in", "still.png")
            gradient().save(src)
            return raw(src)[:-12] + png_chunk(kind, data) + raw(src)[-12:]  # before IEND

        def tiff(tag):
            ifd = TiffImagePlugin.ImageFileDirectory_v2()
            if tag in (700, 33723, 37510):  # XMP, IPTC, UserComment: bytes, not text
                ifd.tagtype[tag] = 1 if tag == 700 else 7
            ifd[tag] = SECRET_B if tag in ifd.tagtype else SECRET
            return {"tiffinfo": ifd}

        samples = [
            ("exif.jpg", "exif", {"exif": exif_bytes()}),
            ("exif.webp", "exif", {"exif": exif_bytes()}),
            ("comment.jpg", "comment", {"comment": SECRET_B}),
            ("comment.gif", "comment", {"comment": SECRET_B}),
            ("xmp.webp", "xmp", {"xmp": f"<x:xmpmeta>{SECRET}</x:xmpmeta>".encode()}),
            ("text.png", "note", after_pixels(b"tEXt", b"note\0" + SECRET_B)),  # not in _LEAK_KEYS
            ("exif.png", "exif", after_pixels(b"eXIf", exif_bytes()[6:])),  # seen by getexif() only
        ] + [(f"{tag}.tif", f"tiff:{tag}", tiff(tag)) for tag in (270, 305, 315, 33432, 700, 33723, 37510)]
        for name, key, content in samples:
            with self.subTest(name=name):
                src = self.path("in", name)
                if isinstance(content, bytes):
                    with open(src, "wb") as fh:
                        fh.write(content)
                else:
                    gradient().save(src, **content)
                self.assertIn(key, self.mr._residual_metadata(src))
        for ext in ("png", "jpg", "webp", "gif", "tif"):
            with self.subTest(clean=ext):
                src = self.path("in", "clean." + ext)
                gradient().save(src)
                self.assertEqual(self.mr._residual_metadata(src), [])


# --------------------------------------------------------------------------- auto-clean
class AutoClean(Base):
    def make_p(self, enabled):
        p = type("P", (), {})()
        script = self.mr.MetadataRemovalScript()
        script.process(p, enabled)
        return p, script

    def test_enabled_generation_is_saved_clean(self):
        p, script = self.make_p(True)
        path = os.path.join(self.root, "txt2img-images", "00001-123.png")
        os.makedirs(os.path.dirname(path))
        ForgeSave(self.mr)(gradient(), path, p)
        script.postprocess(p, type("Processed", (), {"images": [], "comments": ""})(), True)
        self.assertNoSecret(path)

    def test_disabled_generation_keeps_metadata(self):
        p, script = self.make_p(False)
        path = os.path.join(self.root, "txt2img-images", "00002-123.png")
        os.makedirs(os.path.dirname(path))
        ForgeSave(self.mr)(gradient(), path, p)
        self.assertIn(SECRET_B, raw(path))

    def test_save_without_processing_object_is_untouched(self):
        path = os.path.join(self.root, "extras-images", "00003.png")
        os.makedirs(os.path.dirname(path))
        ForgeSave(self.mr)(gradient(), path, None)
        self.assertIn(SECRET_B, raw(path))

    # ---- helpers for the save paths below
    TS = "20260919120000"

    def start_job(self, ts=TS, start=1000.0):
        """What shared.state.begin() does when the web UI starts a job."""
        state = forge_stubs.STATE
        state.job, state.job_timestamp, state.job_count, state.time_start = "task(1)", ts, -1, start

    def end_job(self):
        forge_stubs.STATE.job, forge_stubs.STATE.job_count = "", 0

    def out(self, *parts):
        path = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def done(self, p, script):
        script.postprocess(p, types.SimpleNamespace(images=[], comments=""), True)

    def assertNoPromptBytes(self, path):
        self.assertTrue(os.path.isfile(path), path)
        self.assertNotIn(SECRET_B, raw(path), f"prompt bytes still inside {path}")

    def write_text(self, path, text):
        with open(path, "w", encoding="utf8") as fh:
            fh.write(text)

    def read_text(self, path):
        with open(path, encoding="utf8") as fh:
            return fh.read()

    # ---- X/Y/Z grid, PiD, SD Upscale "Save to Extras": the save's p is not the marked one
    def test_xyz_grid_saved_with_the_processed_object_is_cleaned(self):
        # X/Y/Z plot saves its grid with p=<Processed>: no script attributes, only job_timestamp.
        self.start_job()
        self.make_p(True)
        processed = types.SimpleNamespace(job_timestamp=self.TS)
        for name in ("xyz_grid-0000-123.png", "xyz_grid-0001-123.jpg"):
            path = self.out("txt2img-grids", name)
            ForgeSave(self.mr)(gradient(), path, processed)
            self.assertNoSecret(path)

    def test_save_without_script_attributes_inside_the_enabled_job_is_cleaned(self):
        # SD Upscale "Save to Extras folder" (no p) and PiD (its own processing object).
        self.start_job()
        self.make_p(True)
        for name, p in (("00000.png", None), ("00001-123-pid.png", types.SimpleNamespace())):
            path = self.out("extras-images", name)
            ForgeSave(self.mr)(gradient(), path, p)
            self.assertNoSecret(path)

    def test_grid_of_a_disabled_job_keeps_metadata(self):
        self.start_job()
        self.make_p(False)
        path = self.out("txt2img-grids", "xyz_grid-0000-123.png")
        ForgeSave(self.mr)(gradient(), path, types.SimpleNamespace(job_timestamp=self.TS))
        self.assertIn(SECRET_B, raw(path))

    def test_disabled_job_started_in_the_same_second_keeps_metadata(self):
        # job_timestamp has a 1-second resolution: a second job can share it.
        self.start_job(start=1000.0)
        self.make_p(True)
        self.end_job()
        self.start_job(start=1000.5)
        self.make_p(False)
        for name, p in (("xyz_grid-0000-123.png", types.SimpleNamespace(job_timestamp=self.TS)),
                        ("00000.png", None)):
            path = self.out("txt2img-grids", name)
            ForgeSave(self.mr)(gradient(), path, p)
            self.assertIn(SECRET_B, raw(path))

    def test_save_without_p_after_the_enabled_job_is_untouched(self):
        # e.g. an Extras job, once the generation is over
        self.start_job()
        self.make_p(True)
        self.end_job()
        path = self.out("extras-images", "00000.png")
        ForgeSave(self.mr)(gradient(), path, None)
        self.assertIn(SECRET_B, raw(path))

    def test_save_without_p_from_another_thread_during_the_job_is_untouched(self):
        # e.g. another extension's button saving an image while a generation runs
        self.start_job()
        self.make_p(True)
        path = self.out("library", "photo.png")
        worker = threading.Thread(target=ForgeSave(self.mr), args=(gradient(), path, None))
        worker.start()
        worker.join()
        self.assertIn(SECRET_B, raw(path))

    def test_a_host_button_that_resets_the_job_state_does_not_stop_auto_clean(self):
        # wrap_gradio_call of both hosts ends every button it wraps with job = "" and job_count = 0,
        # also while a generation runs (Agent Scheduler's Save and Zip, "Load from" in the Extensions
        # tab): from then on the images saved without the job's p (SD Upscale's "Save to Extras",
        # PiD, the copy of the init image) kept the prompt, without a warning.
        task, lock = forge_stubs.progress, forge_stubs.call_queue.queue_lock._lock
        lock.acquire()  # held by the web UI for the whole generation
        self.start_job()
        task.current_task = "task(1)"
        p, script = self.make_p(True)
        self.end_job()  # what such a button does: the generation is still running
        for name, other in (("00000.png", None), ("00001-123-pid.png", types.SimpleNamespace())):
            path = self.out("extras-images", name)
            ForgeSave(self.mr)(gradient(), path, other)
            with self.subTest(name):
                self.assertNoSecret(path)
        failed = self.out("extras-images", "00002.png")
        with mock.patch.object(self.mr, "strip_file", side_effect=OSError("file locked")), \
                contextlib.redirect_stdout(io.StringIO()):
            ForgeSave(self.mr)(gradient(), failed, None)
        self.assertEqual(p._mr_failed, [failed])  # listed below the gallery with the job's others
        # A save from another thread is still not the job's.
        path = self.out("library", "photo.png")
        worker = threading.Thread(target=ForgeSave(self.mr), args=(gradient(), path, None))
        worker.start()
        worker.join()
        self.assertIn(SECRET_B, raw(path))
        # Nor is one made once the generation is over, or on a host without modules.progress.
        task.current_task = None
        lock.release()
        path = self.out("extras-images", "00003.png")
        ForgeSave(self.mr)(gradient(), path, None)
        self.assertIn(SECRET_B, raw(path))
        with mock.patch.dict(sys.modules, {"modules.progress": None}), \
                mock.patch.object(forge_stubs.modules, "progress", None):
            path = self.out("extras-images", "00004.png")
            ForgeSave(self.mr)(gradient(), path, None)
            self.assertIn(SECRET_B, raw(path))
            self.start_job()
            path = self.out("extras-images", "00005.png")
            ForgeSave(self.mr)(gradient(), path, None)
            self.assertNoSecret(path)

    def test_save_without_p_after_an_api_generation_that_failed_is_untouched(self):
        # The API of both hosts skips finish_task when the generation stops with an error: the id of
        # its task stays until the next generation. A rating given meanwhile in the Image Browser
        # ("Save ranking in image's pnginfo" on), from the same worker thread, then lost the prompt
        # of the user's own image.
        task, queue = forge_stubs.progress, forge_stubs.call_queue
        with queue.queue_lock._lock:
            self.start_job()
            task.current_task = "task(1)"
            p, script = self.make_p(True)
            path = self.out("extras-images", "00000.png")
            ForgeSave(self.mr)(gradient(), path, None)
            self.assertNoSecret(path)
            self.end_job()
        path = self.out("library", "photo.png")
        ForgeSave(self.mr)(gradient(), path, None)
        self.assertIn(SECRET_B, raw(path))
        self.assertIsNone(self.mr._running_job_p())
        # A host whose lock is a plain threading.Lock.
        queue.queue_lock = threading.Lock()
        path = self.out("library", "photo2.png")
        ForgeSave(self.mr)(gradient(), path, None)
        self.assertIn(SECRET_B, raw(path))
        with queue.queue_lock:
            self.assertIs(self.mr._running_job_p(), p)
        # Where the lock cannot be read the task id alone decides: no prompt of a running job escapes.
        queue.queue_lock = object()
        path = self.out("extras-images", "00001.png")
        ForgeSave(self.mr)(gradient(), path, None)
        self.assertNoSecret(path)
        with mock.patch.dict(sys.modules, {"modules.call_queue": None}), \
                mock.patch.object(forge_stubs.modules, "call_queue", None):
            path = self.out("extras-images", "00002.png")
            ForgeSave(self.mr)(gradient(), path, None)
            self.assertNoSecret(path)

    def upscale_then_save(self, first_on, upscale_on):
        """txt2img, then the hires-fix Upscale button on one image, then the gallery's Save of
        the upscaled image and of another image of the first generation. The Upscale button
        replaces only the infotexts of the gallery: the Save copies keep the first job's
        timestamp. Returns (upscaled copy, first-generation copy)."""
        n = self.upscales = getattr(self, "upscales", 0) + 1
        first, upscaled = SECRET + f"\nSteps: 20, Seed: {n}", SECRET + f"\nSteps: 20, Seed: {n}, Hires upscale: 2"
        self.start_job(ts=f"202609191{n}0000", start=1000.0 * n)
        self.make_p(first_on)
        self.end_job()
        self.start_job(ts=f"202609191{n}0100", start=1000.0 * n + 60)
        p = type("P", (), {"txt2img_upscale": True})()
        script = self.mr.MetadataRemovalScript()
        script.process(p, upscale_on)
        script.postprocess(p, types.SimpleNamespace(images=[], extra_images=[], infotexts=[upscaled],
                                                    info=upscaled, comments=""), upscale_on)
        self.end_job()
        gallery = types.SimpleNamespace(job_timestamp=f"202609191{n}0000", infotexts=[first, upscaled])
        saved = []
        for n, info in enumerate((upscaled, first)):
            path = self.out("log", "images", f"{first_on}-{upscale_on}-{n}.png")
            ForgeSave(self.mr)(gradient(), path, gallery, info=info)
            saved.append(path)
        return saved

    def test_save_copy_of_an_upscaled_image_follows_the_upscale_checkbox(self):
        copy, other = self.upscale_then_save(first_on=False, upscale_on=True)
        self.assertNoSecret(copy)
        self.assertIn(SECRET_B, raw(other))  # the first generation had the checkbox off
        copy, other = self.upscale_then_save(first_on=False, upscale_on=False)
        self.assertIn(SECRET_B, raw(copy))
        self.assertIn(SECRET_B, raw(other))
        copy, other = self.upscale_then_save(first_on=True, upscale_on=False)
        self.assertNoSecret(copy)  # still cleaned: it belongs to a generation with the checkbox on
        self.assertNoSecret(other)

    def test_save_copies_after_two_upscale_clicks_are_both_clean(self):
        # Two images upscaled one after the other with the checkbox on, saved only then: the gallery
        # still has the timestamp of the first generation (checkbox off), so each copy is recognised
        # by the text of its own click, not of the last one only.
        first_ts = "20260919160000"
        self.start_job(ts=first_ts, start=6000.0)
        self.make_p(False)
        self.end_job()
        infos = [SECRET + f"\nSteps: 20, Seed: {n}, Hires upscale: 2" for n in (1, 2)]
        for n, info in enumerate(infos, 1):
            self.start_job(ts=f"20260919160{n}00", start=6000.0 + 60 * n)
            p, script = type("P", (), {"txt2img_upscale": True})(), self.mr.MetadataRemovalScript()
            script.process(p, True)
            script.postprocess(p, types.SimpleNamespace(images=[], extra_images=[], infotexts=[info], info=info,
                                                        comments=""), True)
            self.end_job()
        gallery = types.SimpleNamespace(job_timestamp=first_ts, infotexts=infos + [SECRET])
        for n, info in enumerate(infos):
            with self.subTest(n=n):
                self.assertNoSecret(ForgeSave(self.mr)(gradient(), self.out("log", "images", f"{n}.png"), gallery,
                                                       info=info))
        # An image neither click made still follows its own generation (checkbox off).
        path = ForgeSave(self.mr)(gradient(), self.out("log", "images", "other.png"), gallery, info=SECRET)
        self.assertIn(SECRET_B, raw(path))

    def test_save_copies_of_every_image_of_an_upscale_click_with_a_script_are_clean(self):
        # The Upscale button runs the script selected in txt2img (X/Y/Z plot, Prompts from file) on
        # copies of its p, one per cell or line: each copy's postprocess replaced the infotexts
        # recorded before, so with the checkbox on just for that click the gallery's Save copies of
        # every cell or line but the last kept the prompt. So did the X/Y/Z grid's on Forge Neo: its
        # own infotext, saved with the job's result as p, never reaches postprocess.
        first_ts, upscale_ts = "20260919150000", "20260919150100"
        self.start_job(ts=first_ts, start=5000.0)
        self.make_p(False)
        self.end_job()
        self.start_job(ts=upscale_ts, start=5060.0)
        p, script = type("P", (), {"txt2img_upscale": True})(), self.mr.MetadataRemovalScript()
        cells = [SECRET + f"\nSteps: 20, Seed: 7, Hires steps: {n}" for n in (5, 10, 15)]
        for n, info in enumerate(cells):
            cell = copy.copy(p)
            script.process(cell, True)
            self.assertNoSecret(ForgeSave(self.mr)(gradient(), self.out("txt2img-images", f"{n}.png"), cell, info=info))
            script.postprocess(cell, types.SimpleNamespace(images=[], extra_images=[], infotexts=[info], info=info,
                                                           comments=""), True)
        grid = SECRET + "\nSteps: 20, Seed: 7, Script: X/Y/Z plot, X Type: Hires steps, X Values: 5,10,15"
        result = types.SimpleNamespace(job_timestamp=upscale_ts, comments="")
        self.assertNoSecret(ForgeSave(self.mr)(gradient(), self.out("txt2img-grids", "xyz_grid-0000.png"), result,
                                               info=grid))
        self.end_job()
        gallery = types.SimpleNamespace(job_timestamp=first_ts, infotexts=[grid] + cells)
        for n, info in enumerate([grid] + cells):
            with self.subTest(n=n):
                self.assertNoSecret(ForgeSave(self.mr)(gradient(), self.out("log", "images", f"{n}.png"), gallery,
                                                       info=info))
        # An image the click did not make still follows its own generation (checkbox off).
        path = ForgeSave(self.mr)(gradient(), self.out("log", "images", "other.png"), gallery, info=SECRET)
        self.assertIn(SECRET_B, raw(path))

    def interrupted_job(self, n, enabled, p=None):
        """A job whose timestamp changes while it runs, as AUTOMATIC1111's «Interrogate CLIP» button
        does (it calls state.begin() and state.end() without waiting for the generation): the result
        made at the end gets the new one. Returns (p, script, the result's timestamp)."""
        first, second = f"202609191{n}0000", f"202609191{n}0007"
        self.start_job(ts=first, start=1000.0 * n)
        p, script = p or HostP(), self.mr.MetadataRemovalScript()
        script.process(p, enabled)
        self.start_job(ts=second, start=1000.0 * n + 7)  # Interrogate CLIP starts...
        self.end_job()  # ...and ends
        info = SECRET + f"\nSteps: 20, Seed: {n}"
        script.postprocess(p, Result(images=[], extra_images=[], infotexts=[info], info=info, comments="",
                                     job_timestamp=second), enabled)
        return p, script, second

    def test_save_copy_is_clean_when_the_job_timestamp_changed_during_the_generation(self):
        for n, enabled in enumerate((True, False)):
            with self.subTest(enabled=enabled):
                ts = self.interrupted_job(n, enabled)[2]
                gallery = types.SimpleNamespace(job_timestamp=ts)
                path = ForgeSave(self.mr, "a1111")(gradient(), self.out("log", "images", f"{n}.png"), gallery)
                if enabled:
                    self.assertNoSecret(path)
                else:
                    self.assertIn(SECRET_B, raw(path))
        # The new timestamp never makes a save of another thread, without a p, look like the job's.
        self.interrupted_job(2, True)
        forge_stubs.STATE.job = "task(1)"  # e.g. still in a script's own loop
        path = self.out("extras-images", "other.png")
        worker = threading.Thread(target=lambda: ForgeSave(self.mr, "a1111")(gradient(), path, None))
        worker.start()
        worker.join()
        self.assertIn(SECRET_B, raw(path))
        self.end_job()
        # A result with a timestamp of neither job is not recorded, nor one without a timestamp.
        for n, other in ((3, "20260919999999"), (4, None), (5, "0")):
            p, script, _ts = self.interrupted_job(n, True)
            known = set(self.mr._MR_JOBS)
            script.postprocess(p, Result(images=[], comments="", job_timestamp=other), True)
            self.assertEqual(set(self.mr._MR_JOBS), known)
        for n in range(6, 40):  # the list of recent jobs stays short
            self.interrupted_job(n, True)
        self.assertLessEqual(len(self.mr._MR_JOBS), self.mr._MR_JOBS_MAX)

    def test_save_copy_of_an_upscaled_image_is_clean_when_the_job_timestamp_changed(self):
        # The gallery of an Upscale click keeps the first generation's timestamp (checkbox off here).
        p = HostP()
        p.txt2img_upscale = True
        self.interrupted_job(1, True, p)
        gallery = types.SimpleNamespace(job_timestamp="20260919000000")
        path = self.out("log", "images", "upscaled.png")
        ForgeSave(self.mr, "a1111")(gradient(), path, gallery, info=SECRET + "\nSteps: 20, Seed: 1")
        self.assertNoSecret(path)

    def test_processing_object_marked_off_keeps_metadata(self):
        self.start_job()
        self.make_p(True)
        p = types.SimpleNamespace(_mr_enabled=False, job_timestamp=self.TS)
        path = self.out("txt2img-images", "00001-123.png")
        ForgeSave(self.mr)(gradient(), path, p)
        self.assertIn(SECRET_B, raw(path))

    # ---- export_for_4chan: the host writes a JPG copy of large images with the same infotext
    def test_export_for_4chan_jpg_copy_is_saved_clean(self):
        self.opts.export_for_4chan, self.opts.target_side_length = True, 16
        p, script = self.make_p(True)
        path = self.out("txt2img-images", "00004-123.png")
        ForgeSave(self.mr)(gradient(), path, p)
        self.done(p, script)
        self.assertNoSecret(path)
        self.assertNoSecret(self.out("txt2img-images", "00004-123.jpg"))

    def test_export_for_4chan_copy_of_a_suffixed_jpg_is_saved_clean(self):
        # With a .jpg main file and the number suffix the copy becomes "<name>-1.jpg".
        self.opts.export_for_4chan, self.opts.target_side_length = True, 16
        self.opts.save_images_replace_action = "Number Suffix"
        p, script = self.make_p(True)
        path = self.out("txt2img-images", "00005-123.jpg")
        ForgeSave(self.mr)(gradient(), path, p)
        self.done(p, script)
        self.assertNoSecret(path)
        self.assertNoSecret(self.out("txt2img-images", "00005-123-1.jpg"))

    def test_export_for_4chan_copy_keeps_metadata_when_disabled(self):
        self.opts.export_for_4chan, self.opts.target_side_length = True, 16
        p, script = self.make_p(False)
        ForgeSave(self.mr)(gradient(), self.out("txt2img-images", "00006-123.png"), p)
        self.assertIn(SECRET_B, raw(self.out("txt2img-images", "00006-123.jpg")))

    # ---- JPEG / WEBP the web UI writes without metadata: not encoded a second time
    def test_jpeg_and_webp_saved_without_metadata_are_not_encoded_again(self):
        p, script = self.make_p(True)
        saved = []
        for n, ext in enumerate((".jpg", ".jpeg", ".webp")):
            image = noise("RGB", (96, 96), seed=n)
            path = self.out("txt2img-images", f"0002{n}-123{ext}")
            ForgeSave(self.mr)(image, path, p)
            ref = self.out("reference", f"{n}{ext}")
            ForgeSave.write(image, ref, None, {})  # what the web UI writes with no infotext
            self.assertTrue(raw(path) == raw(ref), f"{ext} was encoded again")
            self.assertNoSecret(path)
            saved.append(path)
        self.done(p, script)
        self.assertEqual((p._mr_failed, p._mr_stripped), ([], saved))

    def test_jpeg_and_webp_with_metadata_put_back_are_still_cleaned(self):
        # Another extension's hooks: one puts the infotext back before the web UI writes the
        # file, one adds an XMP segment to the written JPEG before this extension sees it.
        forge_stubs.REGISTERED["on_before_image_saved"].append(
            lambda params: params.pnginfo.__setitem__("parameters", SECRET))
        p, script = self.make_p(True)
        for ext in (".jpg", ".webp"):
            path = self.out("txt2img-images", f"00030-123{ext}")
            ForgeSave(self.mr)(noise(), path, p)
            self.assertNoSecret(path)
        forge_stubs.REGISTERED["on_before_image_saved"].pop()
        forge_stubs.REGISTERED["on_image_saved"].insert(0, lambda params: add_jpeg_xmp(params.filename))
        path = self.out("txt2img-images", "00031-123.jpg")
        ForgeSave(self.mr)(noise(), path, p)
        self.assertNoSecret(path)
        self.assertEqual(p._mr_failed, [])

    def test_only_a_jpeg_or_webp_without_any_metadata_counts_as_bare(self):
        bare = self.mr._bare_jpeg_or_webp
        img = noise("RGB", (32, 32))
        icc = b"\x00" * 128  # any bytes: Pillow stores the profile as given
        cases = {"plain.jpg": {}, "plain.webp": {}, "exif.jpg": {"exif": exif_bytes()},
                 "icc.jpg": {"icc_profile": icc}, "comment.jpg": {"comment": SECRET_B},
                 "exif.webp": {"exif": exif_bytes()}, "icc.webp": {"icc_profile": icc}}
        for name, kwargs in cases.items():
            path = self.path("bare", name)
            img.save(path, quality=85, **kwargs)
            self.assertEqual(bare(path), not kwargs, name)
        xmp = self.path("bare", "xmp.jpg")
        img.save(xmp, quality=85)
        add_jpeg_xmp(xmp)
        tails = []
        for n, extra in enumerate((SECRET_B, SECRET_B + b"\xff\xd9")):  # data after the image's end
            tails.append(self.path("bare", f"tail{n}.jpg"))
            img.save(tails[-1], quality=85)
            with open(tails[-1], "ab") as fh:
                fh.write(extra)
        png = self.path("bare", "png.jpg")
        img.save(png, format="PNG")
        for path in [xmp, png, self.path("bare", "missing.jpg")] + tails:
            self.assertFalse(bare(path), path)
        # What strip_file writes for a CMYK JPEG, a lossy WEBP with transparency, an animation.
        frames = [noise("RGBA", (32, 32), seed=s) for s in (1, 2)]
        layouts = {"cmyk.jpg": (noise("CMYK", (32, 32)), {"quality": 85}),
                   "alpha.webp": (frames[0], {"quality": 80}),
                   "anim.webp": (frames[0], {"quality": 80, "save_all": True, "append_images": frames[1:]}),
                   "anim-rgb.webp": (frames[0].convert("RGB"), {"quality": 80, "save_all": True,
                                                                "append_images": [frames[1].convert("RGB")]})}
        for name, (image, kwargs) in layouts.items():
            for extra in ({}, {"exif": exif_bytes()}):
                path = self.path("bare", ("exif-" if extra else "") + name)
                image.save(path, **kwargs, **extra)
                self.assertEqual(bare(path), not extra, path)
        # Anything else is not bare: an unknown chunk (also inside a frame), data after the image,
        # an ANIM chunk, a JFIF header or an Adobe segment longer than its fixed 6, 14 or 12 bytes,
        # an APP0 segment of 14 bytes that is not a JFIF header.
        extra = b"PRMT" + struct.pack("<I", len(SECRET_B)) + SECRET_B + b"\0" * (len(SECRET_B) & 1)

        def riff(chunks):
            return b"RIFF" + struct.pack("<I", len(chunks) + 4) + b"WEBP" + chunks

        alpha, anim, cmyk = (raw(self.path("bare", n)) for n in ("alpha.webp", "anim.webp", "cmyk.jpg"))
        frame = anim.index(b"ANMF")
        size = struct.unpack("<I", anim[frame + 4:frame + 8])[0]
        adobe = cmyk.index(b"\xff\xee")
        head = anim.index(b"ANIM")
        plain = raw(self.path("bare", "plain.jpg"))
        self.assertEqual(plain[2:11], b"\xff\xe0\x00\x10JFIF\x00")  # the header's data: bytes 6 to 20
        variants = {"chunk.webp": riff(alpha[12:] + extra), "tail.webp": alpha + SECRET_B,
                    "flag.webp": anim[:20] + bytes([anim[20] | 0x08]) + anim[21:],  # says it has EXIF
                    "frame.webp": riff(anim[12:frame + 4] + struct.pack("<I", size + len(extra))
                                       + anim[frame + 8:frame + 8 + size] + extra + anim[frame + 8 + size:]),
                    "anim-grown.webp": riff(anim[12:head + 4] + struct.pack("<I", 6 + len(extra))
                                            + anim[head + 8:head + 14] + extra + anim[head + 14:]),  # still plays
                    "jfif.jpg": plain[:4] + struct.pack(">H", 16 + len(SECRET_B)) + plain[6:20] + SECRET_B + plain[20:],
                    "app0.jpg": plain[:6] + SECRET_B[:14] + plain[20:],
                    "adobe.jpg": (cmyk[:adobe + 2] + struct.pack(">H", 14 + len(SECRET_B)) + cmyk[adobe + 4:adobe + 16]
                                  + SECRET_B + cmyk[adobe + 16:])}
        for name, data in variants.items():
            path = self.path("bare", name)
            with open(path, "wb") as fh:
                fh.write(data)
            self.assertFalse(bare(path), name)
        self.assertEqual(len(pages(self.path("bare", "anim-grown.webp"))), 2)  # the players skip the extra bytes
        for name in ("jfif.jpg", "app0.jpg"):  # a bare file would be left as it is in overwrite mode
            path = self.path("bare", name)
            self.assertIn(SECRET_B[:14], raw(path))
            self.mr.strip_file(path, path)
            self.assertNotIn(SECRET_B[:14], raw(path), name)
        # A progressive JPEG (several scans, tables between them), as strip_file writes one from a
        # progressive source; a comment or an APP segment between two scans is not bare.
        prog = self.path("bare", "prog.jpg")
        img.save(prog, quality=85, progressive=True)
        self.assertTrue(bare(prog))
        data = raw(prog)
        second = data.index(b"\xff\xda", data.index(b"\xff\xda") + 2)  # the second scan
        for name, marker in (("prog-com.jpg", b"\xff\xfe"), ("prog-app1.jpg", b"\xff\xe1")):
            path = self.path("bare", name)
            with open(path, "wb") as fh:
                fh.write(data[:second] + marker + struct.pack(">H", len(SECRET_B) + 2) + SECRET_B + data[second:])
            with Image.open(path) as im:
                im.load()  # still a valid JPEG
            self.assertFalse(bare(path), name)

    def test_text_where_the_image_data_ends_is_not_bare(self):
        # Text put where a decoder stops reading the image data (before a JPEG marker, at the end
        # of a WebP image chunk whose size is grown) leaves a file that still decodes and has no
        # metadata segment or chunk: it counted as bare, so the overwrite mode left the text in
        # place under a report without errors. A real prompt has spaces and commas up to its end.
        bare = self.mr._bare_jpeg_or_webp
        spaced = b"masterpiece, best quality, a red fox in the snow"
        self.assertIn(b" ", spaced[-16:])
        img = noise("RGB", (32, 32))
        folder = os.path.dirname(self.path("hidden", "x"))

        def end_of_first_scan(data):
            i = data.index(b"\xff\xda")
            i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
            while data[i] != 0xFF or data[i + 1] == 0 or 0xD0 <= data[i + 1] <= 0xD7:
                i += 1
            return i

        def grown(data, pos, parents=(), text=SECRET_B):
            """data with text added at the end of the RIFF chunk at pos (inside the chunks at
            parents), every size fixed."""
            size = struct.unpack("<I", data[pos + 4:pos + 8])[0]
            body = data[pos + 8:pos + 8 + size] + text
            chunk = data[pos:pos + 4] + struct.pack("<I", len(body)) + body + b"\0" * (len(body) & 1)
            delta = len(chunk) - 8 - size - (size & 1)
            data = bytearray(data[:pos] + chunk + data[pos + 8 + size + (size & 1):])
            for at in (0,) + tuple(parents):
                data[at + 4:at + 8] = struct.pack("<I", struct.unpack("<I", data[at + 4:at + 8])[0] + delta)
            return bytes(data)

        files = {}
        for name, kwargs in (("base.jpg", {"quality": 85}), ("prog.jpg", {"quality": 85, "progressive": True})):
            img.save(os.path.join(folder, "src-" + name), **kwargs)
            data = raw(os.path.join(folder, "src-" + name))
            files["end-" + name] = data[:-2] + SECRET_B + data[-2:]  # before the end of the image
            files["spaced-end-" + name] = data[:-2] + spaced + data[-2:]
            if "prog" in name:  # between two scans
                i = end_of_first_scan(data)
                files["scan-" + name] = data[:i] + SECRET_B + data[i:]
                files["spaced-scan-" + name] = data[:i] + spaced + data[i:]
        rgba = noise("RGBA", (32, 32), seed=2)
        rgba.putalpha(Image.new("L", (32, 32), 128))
        for name, image, kwargs in (("vp8.webp", img, {"quality": 80}), ("vp8l.webp", img, {"lossless": True}),
                                    ("alpha.webp", rgba, {"quality": 80}),
                                    ("anim.webp", rgba, {"quality": 80, "save_all": True,
                                                         "append_images": [noise("RGBA", (32, 32), seed=3)]})):
            image.save(os.path.join(folder, "src-" + name), **kwargs)
            data = raw(os.path.join(folder, "src-" + name))
            for kind in (b"VP8 ", b"VP8L", b"ALPH"):
                pos = data.find(kind, 12)
                if pos != -1:
                    frame = data.rfind(b"ANMF", 12, pos)
                    files[f"{kind.decode().strip().lower()}-{name}"] = grown(data, pos, [frame] if frame != -1 else [])
                    if name in ("vp8.webp", "vp8l.webp"):
                        files[f"spaced-{kind.decode().strip().lower()}-{name}"] = grown(data, pos, text=spaced)
        self.assertEqual(len(files), 14, sorted(files))
        for name in os.listdir(folder):
            os.remove(os.path.join(folder, name))
        for name, data in files.items():
            path = os.path.join(folder, name)
            with open(path, "wb") as fh:
                fh.write(data)
            with Image.open(path) as im:
                for frame in range(getattr(im, "n_frames", 1)):
                    im.seek(frame)
                    im.load()  # still decodes
            self.assertFalse(bare(path), name)
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        summary = self.mr.clean_directory(folder, False)
        self.assertIn("errors: 0", summary)
        for name in files:
            self.assertNoSecret(os.path.join(folder, name))
            self.assertFalse(spaced in raw(os.path.join(folder, name)), f"prompt bytes still inside {name}")

    def test_ordinary_jpeg_and_webp_files_count_as_bare(self):
        # What the web UI and strip_file write stays bare: printable bytes can run on for 64 bytes
        # and more inside the scan data of a smooth progressive JPEG, but not up to a marker.
        bare = self.mr._bare_jpeg_or_webp
        g = Image.linear_gradient("L").resize((128, 128))
        smooth = Image.merge("RGB", (g, g.rotate(90), g.transpose(Image.FLIP_LEFT_RIGHT)))
        path = self.path("ordinary", "smooth.jpg")
        smooth.save(path, quality=85, progressive=True)
        self.assertTrue(re.search(rb"[\x20-\x7e]{64}", raw(path)[raw(path).index(b"\xff\xda"):]))
        self.assertTrue(bare(path))
        images = [smooth, noise("RGB", (96, 64)), gradient("RGB", (160, 96)), Image.new("RGB", (64, 64), "white")]
        cases = [(".jpg", {"quality": q, "progressive": prog}) for q in (75, 95) for prog in (False, True)]
        cases += [(".jpg", {"quality": 85, "subsampling": 0}), (".jpg", {"quality": 85, "optimize": True}),
                  (".webp", {"quality": 80}), (".webp", {"lossless": True})]
        for n, image in enumerate(images):
            for m, (ext, kwargs) in enumerate(cases):
                path = self.path("ordinary", f"{n}-{m}{ext}")
                image.save(path, **kwargs)
                self.assertTrue(bare(path), (n, ext, kwargs))
        frames = [noise("RGBA", (32, 32), seed=s) for s in (1, 2)] + [gradient("RGBA", (32, 32))]
        for kwargs in ({"quality": 80}, {"lossless": True}):
            path = self.path("ordinary", "anim.webp")
            frames[0].save(path, save_all=True, append_images=frames[1:], **kwargs)
            self.assertTrue(bare(path), kwargs)

    def test_text_check_decodes_a_file_only_a_few_times(self):
        # Each place where 16 printable bytes end the image data was checked by decoding the whole
        # file twice, with no limit: a 3072 x 3072 progressive JPEG with fine stripes and restart
        # markers has 384 such places (about 50 s for one file in overwrite mode). Ordinary files
        # have at most 4 (12451 measured); past the limit the file is encoded again, undecoded.
        limit = self.mr._MAX_TEXT_CHECKS
        self.assertGreaterEqual(limit, 4)
        folder = os.path.dirname(self.path("many", "x"))
        base = os.path.join(folder, "base.jpg")
        noise("RGB", (32, 32)).save(base, quality=85)
        data = raw(base)
        text = b"P" * 16
        files = {"few.jpg": data[:-2] + (text + b"\xff\xd0") * limit + data[-2:],
                 "many.jpg": data[:-2] + (text + b"\xff\xd0") * (limit + 20) + data[-2:]}
        frames = [noise("RGB", (16, 16), seed=s) for s in range(limit + 3)]
        frames[0].save(os.path.join(folder, "anim.webp"), quality=80, save_all=True, append_images=frames[1:])
        data = bytearray(raw(os.path.join(folder, "anim.webp")))
        pos = data.find(b"ANMF", 12)
        while pos != -1:  # text at the end of each frame's image chunk, every size fixed
            vp8 = data.find(b"VP8 ", pos)
            size = struct.unpack("<I", data[vp8 + 4:vp8 + 8])[0]
            data[vp8 + 8 + size:vp8 + 8 + size] = text  # 16 more bytes: any padding byte stays as it is
            for head in (0, pos, vp8):
                data[head + 4:head + 8] = struct.pack("<I", struct.unpack("<I", data[head + 4:head + 8])[0] + 16)
            pos = data.find(b"ANMF", vp8 + 8 + size + 16)
        files["many.webp"] = bytes(data)
        calls = []

        def image_data(*args, **kwargs):  # every place counts as image data: a real decode each time
            calls.append(args[1])
            return False

        for name, payload in files.items():
            path = os.path.join(folder, name)
            with open(path, "wb") as fh:
                fh.write(payload)
            del calls[:]
            with mock.patch.object(self.mr, "_not_image_data", image_data):
                result = self.mr._bare_jpeg_or_webp(path)
            self.assertLessEqual(len(calls), limit, name)
            if name == "few.jpg":  # up to the limit every place is checked
                self.assertEqual((len(calls), result), (limit, True), name)
            else:
                self.assertFalse(result, name)  # past it: not bare, encoded again
            self.assertTrue(self.mr._bare_jpeg_or_webp(path, text=False), name)  # nothing else in it

    # ---- formats the extension cannot rewrite (AVIF, JXL, ...)
    def plugin_or_skip(self, ext, module):
        try:
            importlib.import_module(module)  # registers the format, as the host does at startup
        except ImportError:
            pass
        if Image.registered_extensions().get(ext) not in Image.SAVE:
            self.skipTest(f"no Pillow plugin for {ext} here")

    def check_plugin_format(self, ext, module):
        self.plugin_or_skip(ext, module)
        self.opts.save_txt = True
        p, script = self.make_p(True)
        path = self.out("txt2img-images", "00007-123" + ext)
        ForgeSave(self.mr)(gradient(), path, p)
        self.done(p, script)
        self.assertNoPromptBytes(path)
        with Image.open(path) as im:
            self.assertEqual(len(im.getexif()), 0)
        self.assertFalse(os.path.exists(self.out("txt2img-images", "00007-123.txt")))
        self.assertEqual(p._mr_failed, [])

    def test_avif_output_is_saved_without_prompt(self):
        self.check_plugin_format(".avif", "pillow_avif")

    def test_jxl_output_is_saved_without_prompt(self):
        self.check_plugin_format(".jxl", "pillow_jxl")

    def test_unsupported_format_that_may_hold_metadata_is_reported(self):
        # A save whose infotext reached a file the extension cannot rewrite.
        p, script = self.make_p(True)
        path = self.out("txt2img-images", "00008-123.jxl")
        self.write_text(path, "not rewritable here")
        self.mr._on_image_saved(forge_stubs.ImageSaveParams(gradient(), p, path, {"parameters": SECRET}))
        self.assertEqual(p._mr_failed, [path])
        self.done(p, script)
        self.assertEqual(len(forge_stubs.WARNINGS), 1)

    def test_unsupported_format_saved_without_infotext_is_not_reported(self):
        # e.g. .heif: the host writes the file, with the infotext dropped before the save.
        p, script = self.make_p(True)
        path = self.out("txt2img-images", "00009-123.heif")
        params = forge_stubs.ImageSaveParams(gradient(), p, path, {"parameters": SECRET})
        for fn in forge_stubs.REGISTERED.get("on_before_image_saved", []):
            fn(params)
        self.write_text(path, "written by the host")
        for fn in forge_stubs.REGISTERED.get("on_image_saved", []):
            fn(params)
        self.assertEqual(p._mr_failed, [])
        self.done(p, script)
        self.assertEqual(forge_stubs.WARNINGS, [])

    def gallery_image_with_exif(self, name):
        """The image the gallery's Save hands the web UI: opened from the gallery's file, whose
        EXIF holds the prompt (e.g. an image of the hires-fix Upscale button clicked with the
        checkbox off, after a generation with it on). Returns (opened image, gallery p)."""
        self.start_job()
        self.make_p(True)
        self.end_job()
        src = self.out("txt2img-images", name)
        gradient().save(src, format="JPEG", exif=exif_bytes(), quality=90)
        im = Image.open(src)
        self.addCleanup(im.close)
        self.assertIn("exif", im.info)
        return im, types.SimpleNamespace(job_timestamp=self.TS)

    def test_save_copy_in_a_format_not_rewritten_here_drops_the_exif_of_the_gallery_file(self):
        # Forge Neo, Image Format jxl: the web UI saves with exif=None once the infotext is dropped,
        # and pillow-jxl-plugin then writes im.getexif(), the EXIF of the gallery's file: the Save
        # copy kept the prompt, and the console said it was saved without metadata.
        im, gallery = self.gallery_image_with_exif("00000-1-x.jpg")
        path = self.out("log", "images", "00000-1-x.jxl")
        params = forge_stubs.ImageSaveParams(im, gallery, path, {"parameters": SECRET})
        for fn in forge_stubs.REGISTERED.get("on_before_image_saved", []):
            fn(params)
        self.assertNotIn("exif", im.info)
        exif = im.getexif()  # what that writer copies when it is given no EXIF
        im.convert("RGB").save(path, format="JPEG", exif=exif.tobytes() if exif else b"")
        with contextlib.redirect_stdout(io.StringIO()) as console:
            for fn in forge_stubs.REGISTERED.get("on_image_saved", []):
                fn(params)
        self.assertNoPromptBytes(path)
        self.assertIn("was saved without metadata", console.getvalue())
        self.assertEqual(forge_stubs.WARNINGS, [])
        # With the checkbox off for that generation the image keeps its EXIF.
        other, _gallery = self.gallery_image_with_exif("00001-1-x.jpg")
        params = forge_stubs.ImageSaveParams(other, types.SimpleNamespace(job_timestamp="20260919130000"),
                                             self.out("log", "images", "00001-1-x.jxl"), {"parameters": SECRET})
        for fn in forge_stubs.REGISTERED.get("on_before_image_saved", []):
            fn(params)
        self.assertIn("exif", other.info)

    def test_file_not_rewritten_here_that_still_holds_exif_is_reported(self):
        # The JXL writer rebuilds a JPEG opened from a file with all its bytes (EXIF included):
        # a file the extension cannot rewrite is said to be clean only if it holds no EXIF or XMP.
        p, script = self.make_p(True)
        path = self.out("txt2img-images", "00010-123.jxl")
        params = forge_stubs.ImageSaveParams(gradient(), p, path, {"parameters": SECRET})
        for fn in forge_stubs.REGISTERED.get("on_before_image_saved", []):
            fn(params)
        gradient().save(path, format="JPEG", exif=exif_bytes())  # read by its content
        with contextlib.redirect_stdout(io.StringIO()) as console:
            for fn in forge_stubs.REGISTERED.get("on_image_saved", []):
                fn(params)
        self.assertNotIn("was saved without metadata", console.getvalue())
        self.assertEqual(p._mr_failed, [path])
        self.done(p, script)
        self.assertEqual(len(forge_stubs.WARNINGS), 1)

    def test_file_not_rewritten_here_that_still_holds_xmp_or_a_comment_is_reported(self):
        # The same with only an XMP or only a comment left in the file. The orientation tag alone
        # is not a prompt. The files are read by their content, whatever their name. Pillow gives
        # the XMP of a WebP under "xmp" only, as it does for a real AVIF or HEIF.
        orientation = Image.Exif()
        orientation[0x0112] = 6
        xmp = PngImagePlugin.PngInfo()  # not a JPEG: Pillow 9.5 does not read its XMP
        xmp.add_itxt("XML:com.adobe.xmp", f"<x:xmpmeta>{SECRET}</x:xmpmeta>")
        for name, reported, saved in (
                ("00020-1.heif", True, {"format": "PNG", "pnginfo": xmp}),
                ("00021-1.avif", True, {"format": "GIF", "comment": SECRET_B}),
                ("00023-1.avif", True, {"format": "WEBP", "xmp": f"<x:xmpmeta>{SECRET}</x:xmpmeta>".encode()}),
                ("00022-1.jxl", False, {"format": "JPEG", "exif": orientation.tobytes()})):
            with self.subTest(name=name):
                forge_stubs.WARNINGS.clear()
                p, script = self.make_p(True)
                path = self.out("txt2img-images", name)
                params = forge_stubs.ImageSaveParams(gradient(), p, path, {"parameters": SECRET})
                for fn in forge_stubs.REGISTERED.get("on_before_image_saved", []):
                    fn(params)
                gradient().save(path, **saved)
                with contextlib.redirect_stdout(io.StringIO()) as console:
                    for fn in forge_stubs.REGISTERED.get("on_image_saved", []):
                        fn(params)
                self.assertEqual("was saved without metadata" in console.getvalue(), not reported)
                self.assertEqual(p._mr_failed, [path] if reported else [])
                self.done(p, script)
                self.assertEqual(len(forge_stubs.WARNINGS), int(reported))

    def test_real_jxl_save_copy_of_a_gallery_file_holds_no_prompt(self):
        self.plugin_or_skip(".jxl", "pillow_jxl")  # Forge Neo
        self.start_job()
        self.make_p(True)
        self.end_job()
        src = self.out("txt2img-images", "00002-1.jxl")
        gradient().save(src, exif=exif_bytes())
        with Image.open(src) as im:
            self.assertIn(SECRET_B, im.info.get("exif", b""))
            path = self.out("log", "images", "00002-1.jxl")
            with contextlib.redirect_stdout(io.StringIO()):
                ForgeSave(self.mr)(im, path, types.SimpleNamespace(job_timestamp=self.TS))
        self.assertNoPromptBytes(path)
        with Image.open(path) as out:
            self.assertEqual(len(out.getexif()), 0)
        self.assertEqual(forge_stubs.WARNINGS, [])

    def test_real_jxl_save_copy_of_a_jpeg_gallery_file_holds_no_prompt(self):
        # pillow-jxl-plugin rebuilds a JPEG opened from a file (im.format "JPEG", im.filename) from
        # that file's bytes, EXIF included: the Save copy in JXL of a JPEG gallery file kept the
        # prompt (the console said it could not be cleaned). Its compressed Exif box hides the text
        # from a byte search: it is read back with getexif().
        self.plugin_or_skip(".jxl", "pillow_jxl")  # Forge Neo
        im, gallery = self.gallery_image_with_exif("00003-1-x.jpg")
        path = self.out("log", "images", "00003-1-x.jxl")
        with contextlib.redirect_stdout(io.StringIO()) as console, warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ForgeSave(self.mr)(im, path, gallery)
        with Image.open(path) as out:
            self.assertEqual(dict(out.getexif().get_ifd(0x8769)), {})
            self.assertEqual(len(out.getexif()), 0)
        self.assertIn("was saved without metadata", console.getvalue())
        self.assertEqual(forge_stubs.WARNINGS, [])
        # The same Save copy in JPEG is still cleaned as before (the copy is an ordinary image).
        src = self.out("txt2img-images", "00004-1-x.jpg")
        gradient().save(src, format="JPEG", exif=exif_bytes(), quality=90)
        path = self.out("log", "images", "00004-1-x.jpg")
        with Image.open(src) as im2, contextlib.redirect_stdout(io.StringIO()):
            ForgeSave(self.mr)(im2, path, gallery)
        self.assertNoSecret(path)
        self.assertEqual(forge_stubs.WARNINGS, [])

    # ---- "number suffix" replace action: params.filename is not the file written
    def check_number_suffix(self, host, action):
        self.opts.save_images_replace_action = action
        self.opts.save_txt = True
        folder = os.path.join(self.root, "txt2img-images")
        old = self.out("txt2img-images", "1234.png")
        gradient().save(old, pnginfo=png_info(parameters="OLDPROMPT"))
        old_bytes = raw(old)
        caption = self.out("txt2img-images", "1234.txt")
        self.write_text(caption, "old caption")
        p, script = self.make_p(True)
        saver = ForgeSave(self.mr, host)
        for _ in range(3):  # a batch with one fixed name, or re-runs with the same seed
            saver(gradient(), old, p)
        self.done(p, script)
        self.assertTrue(raw(old) == old_bytes, "the older image was rewritten")
        self.assertEqual(self.read_text(caption), "old caption")
        for n in (1, 2, 3):
            self.assertNoSecret(os.path.join(folder, f"1234-{n}.png"))
        for name in os.listdir(folder):
            self.assertNoPromptBytes(os.path.join(folder, name))
        self.assertEqual(p._mr_failed, [])

    def test_number_suffix_forge(self):
        self.check_number_suffix("forge", "Number Suffix")

    def test_number_suffix_automatic1111(self):
        self.check_number_suffix("a1111", "Add number suffix")

    def test_number_suffix_with_the_other_hosts_setting_value(self):
        # A config.json carried over from the other web UI: "Override" means a suffix on AUTOMATIC1111.
        self.check_number_suffix("a1111", "Override")

    def test_existing_file_the_save_did_not_replace_is_left_untouched(self):
        # The host reports the name it was asked for, but wrote the new image elsewhere.
        old = self.out("txt2img-images", "1234.png")
        gradient().save(old, pnginfo=png_info(parameters="OLDPROMPT"))
        old_bytes = raw(old)
        p, script = self.make_p(True)
        params = forge_stubs.ImageSaveParams(gradient(), p, old, {"parameters": SECRET})
        for fn in forge_stubs.REGISTERED.get("on_before_image_saved", []):
            fn(params)
        params.image.already_saved_as = old
        for fn in forge_stubs.REGISTERED.get("on_image_saved", []):
            fn(params)
        self.assertTrue(raw(old) == old_bytes, "the older image was rewritten")
        self.assertEqual(p._mr_failed, [old])

    def test_existing_name_replaced_by_the_save_is_cleaned(self):
        # Default replace action: the new image overwrites the older one, which is then cleaned.
        path = self.out("txt2img-images", "1234.png")
        gradient().save(path, pnginfo=png_info(parameters="OLDPROMPT"))
        for host in ("forge", "a1111"):
            p, script = self.make_p(True)
            ForgeSave(self.mr, host)(gradient(), path, p)
            self.done(p, script)
            self.assertNoSecret(path)
            self.assertEqual(sorted(os.listdir(os.path.dirname(path))), ["1234.png"])

    # ---- the save_txt sidecar
    def test_unrelated_caption_txt_survives(self):
        # LoRA dataset: image1.txt is a hand-written caption, not the host's sidecar.
        for save_txt in (False, True):
            self.opts.save_txt = save_txt
            caption = self.out(f"dataset-{save_txt}", "image1.txt")
            self.write_text(caption, "a hand-written caption")
            p, script = self.make_p(True)
            path = self.out(f"dataset-{save_txt}", "image1.png")
            ForgeSave(self.mr)(gradient(), path, p)
            self.done(p, script)
            self.assertNoSecret(path)
            self.assertTrue(os.path.isfile(caption), "the caption was deleted")
            self.assertEqual(self.read_text(caption), "a hand-written caption")

    def test_caption_txt_survives_when_another_hook_adds_metadata(self):
        # Another extension's hook (after ours) adds a key that is not the infotext: the host
        # writes no .txt, but pnginfo is not empty. image1.txt is a caption and must be kept,
        # also one that begins with the value that hook left (only a whole-file comparison
        # tells it from the .txt the host would write), with one character more at least.
        self.opts.save_txt = True
        forge_stubs.REGISTERED.setdefault("on_before_image_saved", []).append(
            lambda params: params.pnginfo.__setitem__("extras", "upscaler: 4x"))
        captions = ("a hand-written caption", "upscaler: 4x\na hand-written caption", "upscaler: 4x\nx")
        for host in ("forge", "a1111"):
            for n, text in enumerate(captions):
                caption = self.out(f"dataset-{host}-{n}", "image1.txt")
                self.write_text(caption, text)
                p, script = self.make_p(True)
                path = self.out(f"dataset-{host}-{n}", "image1.png")
                ForgeSave(self.mr, host)(gradient(), path, p)
                self.done(p, script)
                self.assertNoSecret(path)
                self.assertTrue(os.path.isfile(caption), f"the caption was deleted ({host}: {text!r})")
                self.assertEqual(self.read_text(caption), text, host)

    def test_caption_txt_is_replaced_as_the_web_ui_does_when_the_setting_is_off(self):
        # Setting off: the .txt is written as the web UI's save_txt writes it, so a caption with
        # that name is replaced, as without the extension. The docs say so
        # (test_sidecar_docs_say_a_caption_can_be_replaced).
        self.opts.save_txt, self.opts.mr_remove_sidecar_txt = True, False
        caption = self.out("dataset", "image1.txt")
        self.write_text(caption, "a hand-written caption")
        p, script = self.make_p(True)
        path = self.out("dataset", "image1.png")
        ForgeSave(self.mr)(gradient(), path, p)
        self.done(p, script)
        self.assertNoSecret(path)
        self.assertEqual(self.read_text(caption), SECRET + "\n")

    def test_sidecar_txt_not_left_by_default(self):
        self.opts.save_txt = True
        p, script = self.make_p(True)
        path = self.out("txt2img-images", "00010-123.png")
        ForgeSave(self.mr)(gradient(), path, p)
        self.done(p, script)
        self.assertNoSecret(path)
        self.assertFalse(os.path.exists(self.out("txt2img-images", "00010-123.txt")))

    def test_sidecar_txt_written_by_the_host_is_removed(self):
        # Another extension puts the infotext back before the host writes: the host writes the .txt.
        self.opts.save_txt = True
        forge_stubs.REGISTERED.setdefault("on_before_image_saved", []).append(
            lambda params: params.pnginfo.__setitem__("parameters", SECRET))
        p, script = self.make_p(True)
        path = self.out("txt2img-images", "00011-123.png")
        ForgeSave(self.mr)(gradient(), path, p)
        self.done(p, script)
        self.assertNoSecret(path)
        self.assertFalse(os.path.exists(self.out("txt2img-images", "00011-123.txt")))

    def test_sidecar_txt_of_an_earlier_generation_with_the_same_name(self):
        # "Append an ascending number to the filename" off: made again with the checkbox on, the
        # image replaces the one of an earlier generation, but its .txt with the prompt stayed next
        # to the clean image, and nothing said so (the 1.0.0 deleted it).
        self.opts.save_txt = True
        # The accent: the web UI writes the .txt in UTF-8, not in the encoding of the system.
        info, other = (f"{SECRET} caffè {n}\nNegative prompt: x\nSteps: 20, Sampler: Euler, Seed: 123" for n in "ab")
        # later: save_txt when it is made again; turned off since, the .txt stayed unseen.
        for host, later in (("forge", True), ("a1111", True), ("forge", False), ("a1111", False)):
            folder = f"txt2img-{host}-{later}"
            path, txt = self.out(folder, "123.png"), self.out(folder, "123.txt")
            for first, gone in ((info, True), (other, False)):
                with self.subTest(host, later=later, gone=gone):
                    self.opts.save_txt = True
                    p, script = self.make_p(False)
                    ForgeSave(self.mr, host)(gradient(), path, p, info=first)
                    self.done(p, script)
                    self.assertEqual(self.read_text(txt), first + "\n")
                    self.opts.save_txt = later
                    p, script = self.make_p(True)
                    processed = types.SimpleNamespace(images=[], comments="")
                    console = io.StringIO()
                    with contextlib.redirect_stdout(console):
                        for _ in range(2):  # two images of the job under the same name: said once
                            ForgeSave(self.mr, host)(gradient(), path, p, info=info)
                        script.postprocess(p, processed, True)
                    self.assertNoSecret(path)
                    if gone:  # the very text of this image: the web UI wrote it
                        self.assertFalse(os.path.exists(txt))
                        self.assertEqual((p._mr_failed, processed.comments), ([], ""))
                    else:  # another text is never deleted, only reported
                        self.assertEqual(self.read_text(txt), other + "\n")
                        self.assertEqual(p._mr_failed, [txt])
                        self.assertIn("1 file(s) could NOT be cleaned", processed.comments)
                        self.assertIn(txt, console.getvalue())
            # A file that is not UTF-8 is reported as well; one that cannot be deleted too.
            for text, remove in (((other + " \xe0").encode("latin-1"), os.remove), (info.encode() + b"\n", None)):
                with self.subTest(host, later=later, text=text):
                    with open(txt, "wb") as fh:
                        fh.write(text)
                    p, script = self.make_p(True)
                    with mock.patch.object(self.mr.os, "remove", remove or mock.Mock(side_effect=PermissionError)):
                        ForgeSave(self.mr, host)(gradient(), path, p, info=info)
                    self.assertEqual(p._mr_failed, [txt])
                    self.assertTrue(raw(txt) == text)
            # A training caption is neither deleted nor reported.
            self.write_text(txt, "a hand-written caption")
            p, script = self.make_p(True)
            ForgeSave(self.mr, host)(gradient(), path, p, info=info)
            self.assertEqual((self.read_text(txt), p._mr_failed), ("a hand-written caption", []))

    def test_no_sidecar_txt_with_save_txt_off_and_the_setting_off(self):
        # Nothing to delete and nothing to write: the web UI would write no .txt either.
        self.opts.save_txt, self.opts.mr_remove_sidecar_txt = False, False
        info = SECRET + "\nSteps: 20, Sampler: Euler, Seed: 123"
        for host in ("forge", "a1111"):
            for name, before in (("new", None), ("old", info + "\n")):
                with self.subTest(host, name=name):
                    path, txt = self.out(f"{name}-{host}", "123.png"), self.out(f"{name}-{host}", "123.txt")
                    if before:
                        self.write_text(txt, before)
                    p, script = self.make_p(True)
                    ForgeSave(self.mr, host)(gradient(), path, p, info=info)
                    self.assertNoSecret(path)
                    self.assertEqual(self.read_text(txt) if os.path.exists(txt) else None, before)
                    self.assertEqual(p._mr_failed, [])

    def test_sidecar_txt_deleted_later_in_the_job_is_not_reported(self):
        # Two images of a job under one name (e.g. Prompt matrix): the .txt an earlier run left has
        # the text of the second. Reported with the first, deleted with the second, it was still
        # listed in the warning, which named a file that no longer existed.
        self.opts.save_txt = True
        info, other = (f"{SECRET} {n}\nSteps: 20, Sampler: Euler, Seed: 123" for n in "ab")
        for host in ("forge", "a1111"):
            for locked in (False, True):
                with self.subTest(host, locked=locked):
                    path, txt = self.out(f"txt2img-{host}", "123.png"), self.out(f"txt2img-{host}", "123.txt")
                    self.write_text(txt, info + "\n")
                    p, script = self.make_p(True)
                    processed = types.SimpleNamespace(images=[], comments="")
                    remove = mock.Mock(side_effect=PermissionError) if locked else os.remove
                    with mock.patch.object(self.mr.os, "remove", remove), contextlib.redirect_stdout(io.StringIO()):
                        for text in (other, info):
                            ForgeSave(self.mr, host)(gradient(), path, p, info=text)
                        script.postprocess(p, processed, True)
                    self.assertNoSecret(path)
                    self.assertEqual(os.path.exists(txt), locked)
                    self.assertEqual(p._mr_failed, [txt] if locked else [])  # still there: still listed
                    self.assertEqual("could NOT be cleaned" in processed.comments, locked)

    def test_sidecar_txt_of_an_older_image_in_another_format_stays(self):
        # "Append an ascending number to the filename" off and the image format changed: 123.png
        # stays as it was, with its prompt, and 123.txt is still its own. Made again as 123.jpg with
        # the checkbox on, the same text got it deleted without a word, another one got it reported.
        info, other = (f"{SECRET} {n}\nSteps: 20, Sampler: Euler, Seed: 123" for n in "ab")
        for host in ("forge", "a1111"):
            for ext in (".jpg", ".webp"):
                for later in (True, False):  # save_txt when it is made again
                    for text in (info, other):
                        with self.subTest(host, ext=ext, later=later, same=text == info):
                            folder = f"{host}{ext}{later}{text == info}"
                            old, new, txt = (self.out(folder, "123" + e) for e in (".png", ext, ".txt"))
                            self.opts.save_txt = True
                            p, script = self.make_p(False)
                            ForgeSave(self.mr, host)(gradient(), old, p, info=info)
                            self.done(p, script)
                            before = raw(old), raw(txt)
                            for path in (old, txt):  # an earlier day
                                os.utime(path, (1_700_000_000, 1_700_000_000))
                            self.opts.save_txt = later
                            for _ in range(2):  # generated twice, two images under one name each time
                                p, script = self.make_p(True)
                                processed = types.SimpleNamespace(images=[], comments="")
                                for _ in range(2):
                                    ForgeSave(self.mr, host)(gradient(), new, p, info=text)
                                script.postprocess(p, processed, True)
                                self.assertNoSecret(new)
                                self.assertTrue(os.path.exists(txt), "the .txt of 123.png was deleted")
                                self.assertTrue((raw(old), raw(txt)) == before)
                                self.assertEqual((p._mr_failed, processed.comments), ([], ""))

    def test_sidecar_txt_of_an_older_image_in_a_format_not_rewritten_stays(self):
        # The same with an older image in a format this extension does not rewrite (Forge Neo saves
        # AVIF, JXL and HEIF): its .txt is a user file too. Any file with that name will do here:
        # Pillow 9.5 cannot write those formats. Without the text in its EXIF (e.g. already clean)
        # the .txt stays all the same, but it is reported: it is the only place with the prompt.
        # The same with the other image formats Pillow knows: next to them it was deleted silently.
        self.opts.save_txt = True
        info, other = (f"{SECRET} {n}\nSteps: 20, Sampler: Euler, Seed: 123" for n in "ab")
        for host in ("forge", "a1111"):
            for ext, held in ((".avif", True), (".jxl", True), (".heif", True), (".avif", False),
                              (".tga", False), (".jp2", True), (".ppm", False), (".ico", False), (".psd", False)):
                for text in (info, other):
                    with self.subTest(host, ext=ext, held=held, same=text == info):
                        folder = f"{host}{ext}{held}{text == info}"
                        old, new, txt = (self.out(folder, "123" + e) for e in (ext, ".png", ".txt"))
                        with open(old, "wb") as fh:
                            fh.write(b"older image" + (exif_bytes(info) if held else b""))
                        self.write_text(txt, info + "\n")
                        before = raw(old), raw(txt)
                        for path in (old, txt):  # an earlier day
                            os.utime(path, (1_700_000_000, 1_700_000_000))
                        p, script = self.make_p(True)
                        processed = types.SimpleNamespace(images=[], comments="")
                        ForgeSave(self.mr, host)(gradient(), new, p, info=text)
                        script.postprocess(p, processed, True)
                        self.assertNoSecret(new)
                        self.assertTrue(os.path.exists(txt), f"the .txt of 123{ext} was deleted")
                        self.assertTrue((raw(old), raw(txt)) == before)
                        self.assertEqual(p._mr_failed, [] if held else [txt])
                        self.assertEqual("could NOT be cleaned" in processed.comments, not held)

    def test_sidecar_txt_next_to_another_format_is_deleted_when_no_older_image_owns_it(self):
        self.opts.save_txt = True
        info, other = (f"{SECRET} {n}\nSteps: 20, Sampler: Euler, Seed: 123" for n in "ab")
        for host in ("forge", "a1111"):
            for case in ("image removed by hand", "JPG copy of a large image", "not images"):
                for text in (info, other):
                    with self.subTest(host, case=case, same=text == info):
                        folder = f"{host}-{case}-{text == info}"
                        png, jpg, txt = (self.out(folder, "123" + e) for e in (".png", ".jpg", ".txt"))
                        saver = ForgeSave(self.mr, host)
                        self.opts.export_for_4chan, self.opts.target_side_length = case.startswith("JPG"), 16
                        p, script = self.make_p(False)
                        saver(gradient(), png, p, info=info)
                        os.utime(png, (1_600_000_000, 1_600_000_000))
                        for path, when in ((png, 1_700_000_000), (txt, 1_700_000_001)):
                            os.utime(path, (when, when))
                        if case.startswith("JPG"):
                            os.utime(jpg, (1_700_000_000, 1_700_000_000))
                        else:
                            os.remove(png)
                        if case == "not images":  # Pillow knows these extensions too
                            for ext in (".pdf", ".ps", ".h5", ".hdf", ".grib", ".bufr", ".iim"):
                                self.write_text(self.out(folder, "123" + ext), "other data")
                        self.assertEqual(self.read_text(txt), info + "\n")
                        p, script = self.make_p(True)
                        saver(gradient(), png, p, info=text)
                        self.assertNoSecret(png)
                        self.assertEqual(os.path.exists(txt), text != info)
                        self.assertEqual(p._mr_failed, [] if text == info else [txt])

    def test_sidecar_txt_under_the_number_suffix_name_is_deleted_next_to_the_jpg_copy(self):
        # Forge Neo's "Number Suffix": the new image is 123-1.png, its JPG copy 123-1.jpg, and
        # 123-1.txt was left by an image removed since. That copy is no older image: the .txt with
        # the same text is deleted without a warning, the one of 123.png stays.
        info = f"{SECRET}\nSteps: 20, Sampler: Euler, Seed: 123"
        options = {"save_txt": True, "export_for_4chan": True, "target_side_length": 16,
                   "save_images_replace_action": "Number Suffix"}
        with mock.patch.multiple(self.opts, create=True, **options):
            path = self.out("txt2img", "123.png")
            for _ in range(2):
                p, script = self.make_p(False)
                ForgeSave(self.mr)(gradient(), path, p, info=info)
                self.done(p, script)
            for ext in (".png", ".jpg"):
                os.remove(self.out("txt2img", "123-1" + ext))
            self.assertEqual(self.read_text(self.out("txt2img", "123-1.txt")), info + "\n")
            p, script = self.make_p(True)
            processed = types.SimpleNamespace(images=[], comments="")
            console = io.StringIO()
            with contextlib.redirect_stdout(console):
                ForgeSave(self.mr)(gradient(), path, p, info=info)
                script.postprocess(p, processed, True)
        self.assertEqual(sorted(os.listdir(self.out("txt2img"))),
                         ["123-1.jpg", "123-1.png", "123.jpg", "123.png", "123.txt"])
        for ext in (".png", ".jpg"):
            self.assertNoSecret(self.out("txt2img", "123-1" + ext))
        self.assertEqual((p._mr_failed, processed.comments), ([], ""))
        self.assertNotIn(".txt", console.getvalue())

    def test_sidecar_txt_another_extension_writes_during_the_save(self):
        # No .txt before the save: the about 80 names of the other formats are not looked for. One
        # written meanwhile by another extension is deleted next to the JPG copy of the same save,
        # and stays next to an older image.
        info = f"{SECRET}\nSteps: 20, Sampler: Euler, Seed: 123"
        self.opts.target_side_length = 16
        for older in (None, ".tga", ".jpg"):
            with self.subTest(older=older):
                path = self.out(f"during-{older}", "123.png")
                txt = path[:-4] + ".txt"
                if older:
                    gradient().convert("RGB").save(path[:-4] + older)
                self.opts.export_for_4chan = older != ".jpg"
                p, script = self.make_p(True)
                other = lambda params: self.write_text(txt, info + "\n")
                callbacks = [other] + forge_stubs.REGISTERED["on_image_saved"]
                sigs = []
                real = self.mr._on_before_image_saved

                def before(params):
                    with mock.patch.object(self.mr, "_file_sig", wraps=self.mr._file_sig) as sig:
                        real(params)
                    sigs.append(sig.call_count)

                with mock.patch.dict(forge_stubs.REGISTERED, on_image_saved=callbacks,
                                     on_before_image_saved=[before]):
                    with contextlib.redirect_stdout(io.StringIO()):
                        ForgeSave(self.mr)(gradient(), path, p, info=info)
                self.assertEqual(os.path.exists(txt), older is not None)
                self.assertEqual(p._mr_failed, [txt] if older else [])
                self.assertLess(sigs[0], 5)

    def test_sidecar_txt_is_never_deleted_while_another_image_has_its_name(self):
        # Told by what is on disk, not by dates or by the order of the saves: jpg, png, jpg again;
        # the JPG copy of a large PNG; Forge Neo's "Number Suffix" (123-1.jpg next to 123-1.png).
        # Same for an older video of Forge Neo, in the same folder with "Output Directory" set.
        # Text still inside the older file: only the console says it. Not there (a BMP or "Save
        # text information about generation parameters" off: the .txt is its only record; or an
        # image already clean): reported, never silent.
        # Each format holds the text in its own way: a PNG in UTF-8, or in Latin-1 when that is
        # enough (accents only), a JPG or a WEBP in UTF-16, a GIF in pieces of 255 bytes.
        cases = {  # images of the first job (their formats), options, held by the older image, new image
            "jpg, png, jpg": ((".jpg", ".png"), {}, True, ".jpg"),
            "JPG copy": ((".png",), {"export_for_4chan": True, "target_side_length": 16}, True, ".jpg"),
            "suffix": ((".png", ".png"), {"save_images_replace_action": "Number Suffix"}, True, ".jpg"),
            "accents only": ((".png",), {}, True, ".jpg"),
            "jpg": ((".jpg",), {}, True, ".png"),
            "webp": ((".webp",), {}, True, ".png"),
            "gif": ((".gif",), {}, True, ".png"),
            "bmp": ((".bmp",), {}, False, ".jpg"),
            "tga": ((".tga",), {}, False, ".jpg"),
            "clean png": ((".png",), {}, False, ".jpg"),
            "video": ((".png",), {}, True, ".jpg"),
            "clean video": ((".png",), {}, False, ".jpg")}
        hosts_exif = mock.patch.object(ForgeSave, "exif", staticmethod(user_comment_exif))
        hosts_exif.start()
        self.addCleanup(hosts_exif.stop)
        for host in ("forge", "a1111"):
            for case, (first, options, held, new) in cases.items():
                words = "\u00e8 " * 150 + ("" if case == "accents only" else "\u57ce ")
                info, other = (f"{SECRET} {words}{n}\nSteps: 20, Sampler: Euler, Seed: 123" for n in "ab")
                if case == "suffix" and host == "a1111":
                    options = {"save_images_replace_action": "Add number suffix"}
                for text in (info, other):
                    with self.subTest(host, case=case, same=text == info):
                        folder = f"{host}-{case}-{text == info}"
                        self.opts.save_txt = True
                        with mock.patch.multiple(self.opts, create=True, **{"export_for_4chan": False, **options}):
                            saver = ForgeSave(self.mr, host)
                            p, script = self.make_p(False)
                            for ext in first:
                                saver(gradient(), self.out(folder, "123" + ext), p, info=info)
                            self.done(p, script)
                            if case == "clean png":
                                gradient().save(self.out(folder, "123.png"))
                            if case == "bmp":
                                gradient().convert("RGB").save(self.out(folder, "123.bmp"))
                            if "video" in case:
                                os.remove(self.out(folder, "123.png"))
                                with open(self.out(folder, "123.mp4"), "wb") as fh:
                                    fh.write(b"\0\0\0\x18ftypisom" + (info.encode("utf8") if held else b""))
                            before = {f: raw(self.out(folder, f)) for f in os.listdir(self.out(folder))
                                      if f != "123" + new}
                            self.opts.export_for_4chan = False
                            p, script = self.make_p(True)
                            processed = types.SimpleNamespace(images=[], comments="")
                            console = io.StringIO()
                            with contextlib.redirect_stdout(console):
                                for _ in first:
                                    saver(gradient(), self.out(folder, "123" + new), p, info=text)
                                script.postprocess(p, processed, True)
                        for name, data in before.items():
                            self.assertTrue(os.path.exists(self.out(folder, name)), f"{name} was deleted")
                            self.assertTrue(raw(self.out(folder, name)) == data, name)
                        self.assertIn("123.txt", before)
                        self.assertEqual(p._mr_failed, [] if held else [self.out(folder, "123.txt")])
                        self.assertEqual("could NOT be cleaned" in processed.comments, not held)
                        self.assertIn("123.txt", console.getvalue())

    def test_sidecar_txt_the_host_wrote_and_that_cannot_be_deleted_is_reported(self):
        # Another extension puts the infotext back, the web UI writes the .txt again, and the .txt
        # is locked: it stays, also when an older image has its name, and it is reported once.
        self.opts.save_txt = True
        info = f"{SECRET}\nSteps: 20, Sampler: Euler, Seed: 123"
        remove = os.remove

        def locked(path, *args, **kwargs):
            if str(path).endswith(".txt"):
                raise PermissionError(13, "in use", path)
            return remove(path, *args, **kwargs)

        for older in (False, True):
            with self.subTest(older_image=older):
                path = self.out(f"locked-{older}", "123.jpg")
                txt = path[:-4] + ".txt"
                if older:
                    gradient().save(path[:-4] + ".png")
                p, script = self.make_p(True)
                params = types.SimpleNamespace(image=gradient(), p=p, filename=path, pnginfo={"parameters": info})
                self.mr._on_before_image_saved(params)
                params.pnginfo["parameters"] = info
                gradient().convert("RGB").save(path)
                with open(txt, "w", encoding="utf8") as fh:
                    fh.write(f"{info}\n")
                processed = types.SimpleNamespace(images=[], comments="")
                with mock.patch.object(self.mr.os, "remove", locked):
                    self.mr._on_image_saved(params)
                    self.mr._on_image_saved(params)
                script.postprocess(p, processed, True)
                self.assertTrue(os.path.exists(txt))
                self.assertEqual(p._mr_failed, [txt])
                self.assertIn("could NOT be cleaned", processed.comments)

    def test_sidecar_txt_of_an_older_image_kept_under_its_name_stays(self):
        # "Number suffix" replace action: the older image stays as it is under its name, and its
        # .txt with it, also when its text is the one of the new image ("123-1.png").
        self.opts.save_txt = True
        info = SECRET + "\nSteps: 20, Sampler: Euler, Seed: 123"
        for host, action in (("forge", "Number Suffix"), ("a1111", "Add number suffix")):
            with self.subTest(host):
                self.opts.save_images_replace_action = action
                path, txt = self.out(f"txt2img-{host}", "123.png"), self.out(f"txt2img-{host}", "123.txt")
                p, script = self.make_p(False)
                ForgeSave(self.mr, host)(gradient(), path, p, info=info)
                self.done(p, script)
                p, script = self.make_p(True)
                ForgeSave(self.mr, host)(gradient(), path, p, info=info)
                self.assertNoSecret(self.out(f"txt2img-{host}", "123-1.png"))
                self.assertEqual((self.read_text(txt), p._mr_failed), (info + "\n", []))

    def test_sidecar_txt_kept_when_the_setting_is_off(self):
        self.opts.save_txt, self.opts.mr_remove_sidecar_txt = True, False
        p, script = self.make_p(True)
        path = self.out("txt2img-images", "00012-123.png")
        info = SECRET + " caffè 猫"  # in UTF-8, as both web UIs write it
        ForgeSave(self.mr)(gradient(), path, p, info=info)
        self.done(p, script)
        self.assertNoSecret(path)
        self.assertEqual(self.read_text(self.out("txt2img-images", "00012-123.txt")), info + "\n")

    def test_sidecar_txt_kept_for_another_infotext_section_when_the_setting_is_off(self):
        # Forge Neo's SD Upscale with "Save to Extras folder instead": no p, section "extras".
        self.opts.save_txt, self.opts.mr_remove_sidecar_txt = True, False
        self.start_job()
        p, script = self.make_p(True)
        self.done(p, script)
        info = SECRET + "\nSteps: 20, Sampler: Euler, Seed: 123"
        path = self.out("extras-images", "00000.png")
        ForgeSave(self.mr)(gradient(), path, None, info=info, section="extras")
        self.assertNoSecret(path)
        self.assertEqual(self.read_text(self.out("extras-images", "00000.txt")), info + "\n")

    def test_no_sidecar_txt_for_a_saved_copy_of_the_input_image(self):
        # save_init_img: no p, no infotext, the input image's own info as existing_info. The
        # host writes a .txt only from its "parameters"; nothing else becomes one.
        self.opts.save_txt, self.opts.mr_remove_sidecar_txt = True, False
        self.start_job()
        self.make_p(True)
        extras = {"extras": SECRET + "\nSteps: 20, Seed: 1"}  # e.g. an earlier SD Upscale result
        for n, (keys, own) in enumerate((({}, True), (extras, True), ({}, False))):
            image = gradient()
            image.info.update({"dpi": (72, 72)}, **keys)
            path = self.out("init-images", f"hash{n}.png")
            ForgeSave(self.mr)(image, path, None, info=None,
                               existing=image.info if own else dict(image.info))
            self.assertNoSecret(path)
            self.assertFalse(os.path.exists(self.out("init-images", f"hash{n}.txt")), n)

    def test_jpg_copy_of_a_large_input_image_drops_its_comment(self):
        # save_init_img with export_for_4chan: Pillow's JPEG writer copies the input image's own
        # comment (a JPEG COM marker, a GIF comment) into the JPG copy, which image_saved never sees.
        self.opts.export_for_4chan, self.opts.target_side_length = True, 16
        for n, enabled in enumerate((True, False)):
            self.start_job(ts=self.TS[:-1] + str(n))
            self.make_p(enabled)
            image = gradient()
            image.info["comment"] = (SECRET + "\nSteps: 20").encode()
            path = self.out("init-images", f"big{n}.png")
            ForgeSave(self.mr)(image, path, None, info=None, existing=image.info)
            copy = self.out("init-images", f"big{n}.jpg")
            if enabled:
                self.assertNoSecret(path)
                self.assertNoSecret(copy)
            else:
                self.assertIn(SECRET_B, raw(copy))
            self.end_job()

    def test_copy_of_an_input_image_in_heif_or_avif_drops_its_xmp(self):
        # save_init_img with Image Format heif (Forge Neo, pillow_heif) or avif (AUTOMATIC1111,
        # pillow_avif): those writers copy the XMP of the image they are given (im.info "xmp" or
        # "XML:com.adobe.xmp", e.g. of a PNG or JPEG input image) into the file, which the
        # extension cannot rewrite: the copy kept it and was reported "could NOT clean".
        def heif_like_save(image, path):
            meta = PngImagePlugin.PngInfo()  # a file Pillow reads back, holding what the writer copied
            xmp = image.info.get("xmp") or image.info.get("XML:com.adobe.xmp")
            if xmp:
                meta.add_itxt("XML:com.adobe.xmp", xmp.decode() if isinstance(xmp, bytes) else xmp)
            image.save(path, format="PNG", pnginfo=meta)

        xmp = f'<x:xmpmeta><rdf:Description dc:description="{SECRET}"/></x:xmpmeta>'
        for n, (key, enabled) in enumerate((("xmp", True), ("XML:com.adobe.xmp", True), ("xmp", False))):
            with self.subTest(key=key, enabled=enabled):
                forge_stubs.WARNINGS.clear()
                self.start_job(ts=self.TS[:-1] + str(n))
                self.make_p(enabled)
                image = gradient()
                image.info[key] = xmp.encode() if key == "xmp" else xmp
                path = self.out("init-images", f"hash{n}.heif")
                params = forge_stubs.ImageSaveParams(image, None, path, image.info)  # existing_info=img.info
                for fn in forge_stubs.REGISTERED.get("on_before_image_saved", []):
                    fn(params)
                heif_like_save(params.image, path)
                with contextlib.redirect_stdout(io.StringIO()) as console:
                    for fn in forge_stubs.REGISTERED.get("on_image_saved", []):
                        fn(params)
                if enabled:
                    self.assertNotIn(SECRET_B, raw(path))
                    self.assertNotIn("could NOT clean", console.getvalue())
                    self.assertIn("was saved without metadata", console.getvalue())
                else:
                    self.assertIn(SECRET_B, raw(path))
                self.end_job()
                self.assertEqual(forge_stubs.WARNINGS, [])

    def test_avif_or_heif_output_drops_the_colour_profile_of_the_input_image(self):
        # img2img that hands its input image back (ADetailer's "Skip img2img" with nothing detected)
        # with samples saved as AVIF or HEIF: those writers copy im.info["icc_profile"] into the file,
        # which the extension cannot rewrite, and it was reported "saved without metadata".
        profile = b"profile of the input image " * 20
        writers = {}
        Image.init()
        if "AVIF" in Image.SAVE:  # Forge Neo: also the real writer
            writers[".avif"] = lambda image, path: image.save(path)
        for n, (ext, enabled, real) in enumerate((ext, enabled, real) for ext in (".avif", ".heif")
                                                 for enabled in (True, False) for real in (False, True)):
            if real and ext not in writers:
                continue
            with self.subTest(ext=ext, enabled=enabled, real=real):
                self.start_job(ts=self.TS[:-1] + str(n))
                self.make_p(enabled)
                image = gradient()
                image.info["icc_profile"] = profile
                path = self.out("img2img-images", f"0000{n}-1{ext}")
                params = forge_stubs.ImageSaveParams(image, None, path, {"parameters": SECRET})
                for fn in forge_stubs.REGISTERED.get("on_before_image_saved", []):
                    fn(params)
                if real:
                    writers[ext](params.image, path)
                else:  # a file Pillow reads back, holding what the writer copied
                    params.image.save(path, format="PNG", icc_profile=params.image.info.get("icc_profile"))
                with contextlib.redirect_stdout(io.StringIO()) as console:
                    for fn in forge_stubs.REGISTERED.get("on_image_saved", []):
                        fn(params)
                with Image.open(path) as im:
                    self.assertEqual(im.info.get("icc_profile"), None if enabled else profile)
                self.assertEqual("was saved without metadata" in console.getvalue(), enabled)
                self.end_job()

    def test_heif_output_drops_the_other_metadata_blocks_of_the_input_image(self):
        # An img2img input image in HEIF handed back as it is, with samples saved as HEIF: besides
        # Exif and XMP, pillow_heif keeps every other metadata block of the file in
        # im.info["metadata"] and its writer copies them, while the console said "was saved without
        # metadata". Put back by something else after our hook, it is reported.
        block = {"type": "uri ", "content_type": "", "data": SECRET_B}
        try:
            import pillow_heif  # Forge Neo: also the real writer
            pillow_heif.register_heif_opener()
        except ImportError:
            pillow_heif = None
        for n, (enabled, put_back) in enumerate(((True, False), (False, False), (True, True))):
            with self.subTest(enabled=enabled, put_back=put_back):
                self.start_job(ts=self.TS[:-1] + str(n))
                self.make_p(enabled)
                image = gradient()
                image.info["metadata"] = [dict(block)]
                path = self.out("img2img-images", f"0000{n}-1.heif")
                params = forge_stubs.ImageSaveParams(image, None, path, {"parameters": SECRET})
                for fn in forge_stubs.REGISTERED.get("on_before_image_saved", []):
                    fn(params)
                self.assertEqual("metadata" in params.image.info, not enabled)
                if put_back:
                    params.image.info["metadata"] = [dict(block)]
                if pillow_heif is not None:
                    params.image.save(path, format="HEIF")
                    self.assertEqual(SECRET_B in raw(path), put_back or not enabled)
                    with contextlib.redirect_stdout(io.StringIO()) as console:
                        for fn in forge_stubs.REGISTERED.get("on_image_saved", []):
                            fn(params)
                    self.assertEqual("was saved without metadata" in console.getvalue(), enabled and not put_back)
                    self.assertEqual("could NOT clean" in console.getvalue(), put_back)
                self.end_job()

    # ---- images handed back in memory (gallery previews of unsaved images, API base64)
    def returned_images(self):
        images = [gradient(), gradient(), gradient()]
        for im in images:
            im.info["parameters"] = SECRET
        # An img2img input image handed back as it is keeps its own texts too (here a ComfyUI PNG).
        images[1].info.update(prompt=SECRET, workflow=SECRET)
        images[2].info["Comment"] = SECRET
        processed = types.SimpleNamespace(images=images[:2], extra_images=[images[2], object()], comments="")
        return images, processed

    def test_images_returned_in_memory_carry_no_infotext(self):
        for remove_txt in (True, False):
            self.opts.mr_remove_sidecar_txt = remove_txt
            p, script = self.make_p(True)
            images, processed = self.returned_images()
            script.postprocess(p, processed, True)
            for im in images:
                self.assertNotIn("parameters", im.info)
                # what the gallery (ui_tempdir) and the API write for an image with no file
                meta = PngImagePlugin.PngInfo()
                for key, value in im.info.items():
                    if isinstance(key, str) and isinstance(value, str):
                        meta.add_text(key, value)
                buf = io.BytesIO()
                im.save(buf, format="PNG", pnginfo=meta)
                self.assertNotIn(SECRET_B, buf.getvalue())

    def test_images_returned_in_memory_carry_no_comment_of_the_input_image(self):
        # img2img can hand back the input image itself (ADetailer's "Skip img2img" with nothing
        # detected). The comment of a JPEG or GIF is held as bytes, and Pillow's JPEG writer copies
        # it by itself: an API answer in JPEG still held it (the web UI writes a GIF's prompt there).
        for enabled in (True, False):
            for fmt in ("JPEG", "GIF"):
                with self.subTest(fmt, enabled=enabled):
                    buf = io.BytesIO()
                    gradient().save(buf, format=fmt, comment=SECRET_B)
                    image, extra = Image.open(io.BytesIO(buf.getvalue())), Image.open(io.BytesIO(buf.getvalue()))
                    self.assertEqual(image.info["comment"], SECRET_B)
                    p, script = self.make_p(enabled)
                    script.postprocess(p, types.SimpleNamespace(images=[image], extra_images=[extra],
                                                                infotexts=[SECRET], info=SECRET), enabled)
                    for im in (image, extra):
                        out = io.BytesIO()  # as encode_pil_to_base64 of both web UIs writes it
                        im.convert("RGB").save(out, format="JPEG", exif=exif_bytes("x"), quality=85)
                        self.assertEqual(SECRET_B in out.getvalue(), not enabled)

    def test_images_returned_in_memory_keep_infotext_when_disabled(self):
        p, script = self.make_p(False)
        images, processed = self.returned_images()
        script.postprocess(p, processed, False)
        for im in images:
            self.assertEqual(im.info.get("parameters"), SECRET)

    # ---- videos (Forge Neo, Wan models): the infotext is the container's "description" tag
    def fake_ffmpeg(self, calls, fail=None, code=0):
        """Stands in for the ffmpeg the web UI runs: writes the input minus the prompt, but only
        when the output options really drop the container metadata (all the streams, no global
        metadata, no chapters); otherwise the prompt is copied as the real ffmpeg would do."""
        def option(cmd, name):
            at = [i for i, arg in enumerate(cmd) if arg == name and cmd.index("-i") < i < len(cmd) - 2]
            return cmd[at[0] + 1] if at else None

        def run(cmd, **kw):
            calls.append((cmd, kw))
            if fail is not None:
                raise fail
            if code == 0:
                data = raw(cmd[cmd.index("-i") + 1])
                if (option(cmd, "-map"), option(cmd, "-map_metadata"), option(cmd, "-map_chapters")) == ("0", "-1", "-1"):
                    data = data.replace(SECRET_B, b"")
                with open(cmd[-1], "wb") as fh:
                    fh.write(data)
            else:  # stopped halfway (e.g. disk full): a piece of the video is already written
                with open(cmd[-1], "wb") as fh:
                    fh.write(b"video-")
            return subprocess.CompletedProcess(cmd, code, b"", b"Invalid data found")
        return mock.patch.object(subprocess, "run", run)

    def write_video(self, name, data=b"video-" + SECRET_B + b"-frames"):
        path = os.path.join(self.root, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def test_videos_of_the_job_are_saved_without_metadata(self):
        # Both folders set, as on Forge Neo with one output folder for all images: outdir_videos has a
        # default there, and outdir_samples wins.
        self.opts.outdir_videos = os.path.join(self.tmp, "videos")
        older = self.write_video("00000-1.mp4")
        p, script = self.make_p(True)
        videos = [self.write_video("00001-1.mp4"), self.write_video("00002-1.mkv")]  # Batch count 2
        with open(older, "ab") as fh:  # an older video changed meanwhile (e.g. still being copied)
            fh.write(b"-more")
        calls = []
        processed = types.SimpleNamespace(images=[], comments="", video_path=videos[-1])
        with self.fake_ffmpeg(calls):
            script.postprocess(p, processed, True)
        for video in videos:
            self.assertEqual(raw(video), b"video--frames")
        self.assertIn(SECRET_B, raw(older))  # not written by this job
        self.assertEqual(sorted(os.listdir(self.root)), ["00000-1.mp4", "00001-1.mp4", "00002-1.mkv"])
        self.assertEqual(len(calls), 2)
        for cmd, kw in calls:
            self.assertEqual(cmd[0], "ffmpeg")
            # Output options (after the input): every stream, without the global metadata (the
            # prompt is the "description" tag) and without chapters.
            out = cmd[cmd.index("-i") + 2:-1]
            self.assertEqual(out[out.index("-map") + 1], "0")
            self.assertEqual(out[out.index("-map_metadata") + 1], "-1")
            self.assertEqual(out[out.index("-map_chapters") + 1], "-1")
            self.assertEqual(cmd[cmd.index("-c") + 1], "copy")  # a stream copy: no re-encoding
            self.assertEqual(os.path.dirname(cmd[-1]), self.root)
            self.assertIs(kw.get("stdin"), subprocess.DEVNULL)
            # The temporary file a killed web UI leaves behind ends in .tmp: named .mp4/.mkv, the
            # Image Browser listed it as a video. ffmpeg then gets the container explicitly.
            name = os.path.basename(cmd[-1])
            self.assertTrue(name.startswith(self.mr._TMP_PREFIX) and name.endswith(".tmp"), name)
            muxer = {".mp4": "mp4", ".mkv": "matroska"}[os.path.splitext(cmd[cmd.index("-i") + 1])[1]]
            self.assertEqual(cmd[-3:-1], ["-f", muxer])
        self.assertEqual(p._mr_failed, [])
        # A container the web UI does not write: ffmpeg still picks it from the temporary name.
        calls.clear()
        with self.fake_ffmpeg(calls):
            self.mr._strip_video(self.write_video("clip.webm"))
        self.assertNotIn("-f", calls[0][0])
        self.assertTrue(calls[0][0][-1].endswith(".webm"), calls[0][0][-1])

    def test_videos_of_the_job_are_found_with_the_web_uis_default_output_folders(self):
        # Forge Neo leaves outdir_samples empty by default: its videos are then saved in
        # «Output directory for videos» (outdir_videos), where the videos of a job must be looked
        # for. Only the last one of a Batch count of 2 is handed back (video_path).
        out_root = os.path.join(self.tmp, "output")
        videos_dir = os.path.join(out_root, "videos")
        self.opts.outdir_samples = ""
        self.opts.outdir_txt2img_samples = os.path.join(out_root, "txt2img-images")
        self.opts.outdir_videos = videos_dir
        self.assertEqual(self.mr._video_folder(), videos_dir)
        p, script = self.make_p(True)
        os.makedirs(videos_dir)  # the web UI creates it with the first video, after process()
        videos = []
        for name in ("00001-1.mp4", "00002-1.mp4"):
            videos.append(os.path.join(videos_dir, name))
            with open(videos[-1], "wb") as fh:
                fh.write(b"video-" + SECRET_B + b"-frames")
        calls = []
        with self.fake_ffmpeg(calls):
            script.postprocess(p, types.SimpleNamespace(images=[], comments="", video_path=videos[-1]), True)
        for video in videos:
            self.assertEqual(raw(video), b"video--frames", video)
        self.assertEqual(len(calls), 2)
        self.assertEqual(p._mr_failed, [])
        self.assertEqual(sorted(os.listdir(videos_dir)), ["00001-1.mp4", "00002-1.mp4"])

    def test_videos_written_over_older_ones_of_the_same_name_are_cleaned(self):
        # With "Append an ascending number to the filename" off, the web UI names a video after
        # the file name pattern alone (the seed by default) and ffmpeg writes over a video with
        # that name: generated again with the same seed and Batch count 2 or more, every video
        # but the last one kept the prompt, and nothing was reported.
        self.opts.outdir_videos = ""
        frames = 81  # a Wan video: its frames are the batch, one video per Batch count
        # The last two passes have the web UI set to write .mkv videos (video_container); .mp4 is the
        # default. With "Save Images to Subdirectory" off (last pass) the prompt is in the name too.
        for number, ext, dirs in ((False, "mp4", True), (True, "mp4", True),
                                  (False, "mkv", True), (False, "mkv", False)):
            tail = "" if dirs else f"-{SECRET}"
            names = tuple(f"{name}{tail}.{ext}" for name in (1234, 1315, 1396, 7))
            self.opts.save_images_add_number = number
            self.opts.save_to_dirs = dirs
            if ext != "mp4":
                self.opts.video_container = ext
            videos = {name: self.write_video(name) for name in names}  # left by an earlier run
            p = HostP()
            p.batch_size, p.n_iter = frames, 3
            p.all_seeds, p.all_prompts = [1234 + i for i in range(3 * frames)], [SECRET] * (3 * frames)
            script = self.mr.MetadataRemovalScript()
            script.process(p, True)
            # The job writes its first two videos (the third one is not written: the job was
            # stopped), and an unrelated older video changes meanwhile (e.g. being copied).
            for name in names[:2]:
                self.write_video(name, b"new-video-" + SECRET_B + b"-frames")
            with open(videos[names[3]], "ab") as fh:
                fh.write(b"-more")
            calls = []
            processed = types.SimpleNamespace(images=[], comments="", video_path=None if number else videos[names[1]])
            with self.fake_ffmpeg(calls):
                script.postprocess(p, processed, True)
            if number:  # the web UI never writes over a video: these are not the job's videos
                self.assertIn(SECRET_B, raw(videos[names[0]]))
                self.assertEqual(calls, [])
            else:
                for name in names[:2]:
                    self.assertEqual(raw(videos[name]), b"new-video--frames", name)
                self.assertEqual(len(calls), 2)
            for name in names[2:]:
                self.assertIn(SECRET_B, raw(videos[name]), name)  # not written by this job
            self.assertEqual(p._mr_failed, [])
            self.assertEqual(sorted(os.listdir(self.root)), sorted(names))
            for video in videos.values():
                os.remove(video)

    def test_videos_named_after_the_generation_number_are_cleaned_over_older_ones(self):
        # [generation_number] in the file name pattern (the web UI puts it there itself in the
        # img2img Batch tab, with the original name of the image) is counted from p.iteration, which
        # the web UI moves on before before_process_batch: the names looked for were those of the
        # next batch, and every video but the last one kept the prompt, with nothing reported.
        self.opts.outdir_videos = ""
        self.opts.save_images_add_number = False
        # The frames a Wan model makes: 4n + 1, not always the batch size asked for.
        for size, frames in ((81, 81), (80, 77)):
            for pattern in ("[seed]-[generation_number]", "photo-[generation_number]"):
                with self.subTest(pattern, size=size):
                    self.opts.samples_filename_pattern = pattern
                    names = [pattern.replace("[seed]", str(1000 + n * size)).replace(
                        "[generation_number]", str(n * size + frames)) + ".mp4" for n in range(3)]
                    videos = [self.write_video(name) for name in names + ["photo-7.mp4"]]  # earlier runs
                    p = HostP()
                    p.batch_size, p.n_iter = size, 3
                    p.all_seeds, p.all_prompts = [1000 + i for i in range(3 * size)], [SECRET] * (3 * size)
                    script = self.mr.MetadataRemovalScript()
                    script.process(p, True)
                    calls = []
                    with self.fake_ffmpeg(calls):
                        for n in range(3):  # in the order of the web UI's process_images_inner
                            p.iteration = n
                            script.before_process_batch(p, True, batch_number=n)
                            if n:  # already clean, should the job stop with an error now
                                self.assertEqual(raw(videos[n - 1]), b"new-video--frames")
                            p.batch_index = frames - 1
                            self.write_video(names[n], b"new-video-" + SECRET_B + b"-frames")
                        with open(videos[3], "ab") as fh:  # not the job's: changed by something else
                            fh.write(b"-more")
                        processed = types.SimpleNamespace(images=[], comments="", video_path=videos[2])
                        script.postprocess(p, processed, True)
                    for video in videos[:3]:
                        self.assertEqual(raw(video), b"new-video--frames", video)
                    self.assertEqual(len(calls), 3)  # each one once
                    self.assertIn(SECRET_B, raw(videos[3]))
                    self.assertEqual((p.iteration, p.batch_index), (2, frames - 1))  # the web UI's own
                    self.assertEqual(p._mr_failed, [])
                    for video in videos:
                        os.remove(video)

    def test_videos_folder_unreadable_at_the_start_touches_only_the_reported_video(self):
        self.opts.outdir_videos = ""
        older = self.write_video("00000-1.mp4")
        with mock.patch.object(self.mr, "_video_files", return_value=None):
            p, script = self.make_p(True)
        video = self.write_video("00001-1.mp4")
        calls = []
        with self.fake_ffmpeg(calls):
            script.postprocess(p, types.SimpleNamespace(images=[], comments="", video_path=video), True)
        self.assertEqual(raw(video), b"video--frames")
        self.assertIn(SECRET_B, raw(older))
        self.assertEqual(len(calls), 1)

    def test_video_that_could_not_be_cleaned_is_reported(self):
        self.opts.outdir_videos = ""
        for fail, code in ((FileNotFoundError("ffmpeg"), 0), (None, 1)):
            forge_stubs.WARNINGS.clear()
            p, script = self.make_p(True)
            video = self.write_video("00003-1.mp4")
            processed = types.SimpleNamespace(images=[], comments="", video_path=video)
            with self.fake_ffmpeg([], fail, code), contextlib.redirect_stdout(io.StringIO()) as console:
                script.postprocess(p, processed, True)
            self.assertIn(SECRET_B, raw(video))
            self.assertEqual(os.listdir(self.root), ["00003-1.mp4"])  # no temporary file left
            self.assertEqual(p._mr_failed, [video])
            self.assertIn("1 file(s) could NOT be cleaned", processed.comments)
            # The job made no image: the notice under the video, the pop-up and the console
            # must not send whoever reads them looking for one.
            for shown in [processed.comments, console.getvalue()] + forge_stubs.WARNINGS:
                self.assertIn("could NOT be cleaned", shown)
                self.assertNotIn("image", shown)
            os.remove(video)

    def test_video_rewritten_empty_is_not_kept(self):
        # ffmpeg reporting success without writing anything must not replace the video.
        self.opts.outdir_videos = ""
        p, script = self.make_p(True)
        video = self.write_video("00004-1.mp4")
        processed = types.SimpleNamespace(images=[], comments="", video_path=video)
        with mock.patch.object(subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, b"", b"")):
            script.postprocess(p, processed, True)
        self.assertIn(SECRET_B, raw(video))
        self.assertEqual(os.listdir(self.root), ["00004-1.mp4"])  # no temporary file left
        self.assertEqual(p._mr_failed, [video])

    def test_videos_untouched_when_disabled_or_without_video_support(self):
        calls = []
        with self.fake_ffmpeg(calls):
            for enabled, videos_option in ((False, True), (True, False)):
                if videos_option:
                    self.opts.outdir_videos = ""
                elif hasattr(self.opts, "outdir_videos"):
                    del self.opts.outdir_videos  # AUTOMATIC1111: no videos
                p, script = self.make_p(enabled)
                video = self.write_video(f"0000{int(enabled)}-1.mp4")
                script.postprocess(p, types.SimpleNamespace(images=[], comments=""), enabled)
                self.assertIn(SECRET_B, raw(video))
        self.assertEqual(calls, [])

    def test_videos_are_cleaned_before_the_next_batch(self):
        # The web UI writes a video at the end of every batch (Batch count) and calls postprocess
        # only after the last one: a job that stopped with an error in a later batch (e.g. out of
        # video memory) left the earlier videos with the prompt, and nothing said so.
        self.opts.outdir_videos = ""
        p, script = self.make_p(True)
        calls = []
        with self.fake_ffmpeg(calls), contextlib.redirect_stdout(io.StringIO()) as console:
            script.before_process_batch(p, True, batch_number=0)  # no video yet
            self.assertEqual(calls, [])
            first = self.write_video("00001-1.mp4")
            script.before_process_batch(p, True, batch_number=1)
            self.assertEqual(raw(first), b"video--frames")
            self.assertEqual(len(calls), 1)
            self.assertIn("00001-1.mp4", console.getvalue())
            # The job goes on: each video is cleaned once, also when postprocess comes.
            second = self.write_video("00002-1.mp4")
            script.before_process_batch(p, True, batch_number=2)
            third = self.write_video("00003-1.mp4")
            script.postprocess(p, types.SimpleNamespace(images=[], comments="", video_path=third), True)
        for video in (first, second, third):
            self.assertEqual(raw(video), b"video--frames", video)
        self.assertEqual([cmd[cmd.index("-i") + 1] for cmd, _ in calls], [first, second, third])
        self.assertEqual(p._mr_failed, [])

    def test_video_written_again_after_its_batch_clean_is_cleaned_again(self):
        # "Append an ascending number to the filename" off and a pattern without the seed: every
        # batch writes the video with the same name, over the one cleaned before that batch.
        self.opts.outdir_videos = ""
        p, script = self.make_p(True)
        calls = []
        with self.fake_ffmpeg(calls):
            video = self.write_video("clip.mp4")
            script.before_process_batch(p, True, batch_number=1)
            self.write_video("clip.mp4", b"second-video-" + SECRET_B + b"-frames")
            script.postprocess(p, types.SimpleNamespace(images=[], comments="", video_path=video), True)
        self.assertEqual(raw(video), b"second-video--frames")
        self.assertEqual(len(calls), 2)

    def test_video_that_could_not_be_cleaned_before_a_batch_is_reported_once(self):
        self.opts.outdir_videos = ""
        p, script = self.make_p(True)
        video = self.write_video("00001-1.mp4")
        processed = types.SimpleNamespace(images=[], comments="", video_path=video)
        calls = []
        with self.fake_ffmpeg(calls, code=1), contextlib.redirect_stdout(io.StringIO()) as console:
            script.before_process_batch(p, True, batch_number=1)
            self.assertIn("could NOT clean", console.getvalue())  # also when the job stops here
            script.postprocess(p, processed, True)
        self.assertIn(SECRET_B, raw(video))
        self.assertEqual(len(calls), 1)
        self.assertEqual(p._mr_failed, [video])
        self.assertIn("1 file(s) could NOT be cleaned", processed.comments)

    def test_videos_untouched_before_a_batch_of_a_copy_or_when_disabled(self):
        # ADetailer runs the scripts again on a copy of the job's p, which shares its lists: only
        # the job's p cleans (as in postprocess).
        self.opts.outdir_videos = ""
        calls = []
        with self.fake_ffmpeg(calls):
            p, script = self.make_p(True)
            twin = copy.copy(p)
            video = self.write_video("00001-1.mp4")
            script.before_process_batch(twin, True, batch_number=1)
            off, script_off = self.make_p(False)
            script_off.before_process_batch(off, False, batch_number=1)
            script.before_process_batch(types.SimpleNamespace(), True, batch_number=1)  # never processed
        self.assertIn(SECRET_B, raw(video))
        self.assertEqual(calls, [])

    # ---- files that could not be cleaned
    def fail_cleaning(self):
        def strip_file(src, dst):
            raise OSError("file locked")
        self.mr.strip_file = strip_file

    def test_failure_notice_is_shown_under_the_gallery(self):
        # Forge Neo runs the generation outside the Gradio request, where gr.Warning shows
        # nothing: the text under the gallery (Processed.comments) is what the user sees.
        p, script = self.make_p(True)
        ForgeSave(self.mr)(gradient(), self.out("txt2img-images", "00015-123.png"), p)
        processed = types.SimpleNamespace(images=[], comments="host note\n")
        script.postprocess(p, processed, True)
        self.assertEqual(processed.comments, "host note\n")  # nothing to report
        self.fail_cleaning()
        p, script = self.make_p(True)
        path = self.out("txt2img-images", "00016-123.png")
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), path, p)
        self.assertEqual(p._mr_failed, [path])
        script.postprocess(p, processed, True)
        self.assertTrue(processed.comments.startswith("host note\n"))
        self.assertIn("1 file(s) could NOT be cleaned", processed.comments)
        self.assertEqual(len(forge_stubs.WARNINGS), 1)
        script.postprocess(p, types.SimpleNamespace(images=[]), True)  # a result without comments

    def test_sidecar_txt_not_left_by_saves_outside_the_normal_end(self):
        # SD Upscale saves its final image with p after the last postprocess; a job that
        # raises never reaches postprocess.
        self.opts.save_txt = True
        p, script = self.make_p(True)
        self.done(p, script)
        late = self.out("img2img-images", "00017-123.png")
        ForgeSave(self.mr)(gradient(), late, p)
        p, script = self.make_p(True)
        aborted = self.out("img2img-images", "00018-123.png")
        ForgeSave(self.mr)(gradient(), aborted, p)
        for path in (late, aborted):
            self.assertNoSecret(path)
            self.assertFalse(os.path.exists(os.path.splitext(path)[0] + ".txt"))

    def test_failure_of_a_save_after_postprocess_is_reported(self):
        self.fail_cleaning()
        # SD Upscale: the final image is saved with p after the last postprocess; the result
        # the UI shows is built afterwards from p.comments (Processed(p, ...)).
        p = HostP()
        script = self.mr.MetadataRemovalScript()
        script.process(p, True)
        self.done(p, script)
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), self.out("img2img-images", "00019-123.png"), p)
        self.assertIn("could NOT be cleaned", "".join(f"{c}\n" for c in p.comments))
        self.assertEqual(len(forge_stubs.WARNINGS), 1)
        # X/Y/Z plot: the grid is saved with p = the result the UI shows.
        self.start_job()
        self.make_p(True)
        result = types.SimpleNamespace(job_timestamp=self.TS, comments="")
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), self.out("txt2img-grids", "xyz_grid-0000-123.png"), result)
        self.assertIn("could NOT be cleaned", result.comments)
        self.assertEqual(len(forge_stubs.WARNINGS), 2)
        # Prompt matrix: the grid is saved with p after postprocess, into the result already built.
        p = HostP()
        script.process(p, True)
        result = types.SimpleNamespace(images=[], comments="")
        script.postprocess(p, result, True)
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), self.out("txt2img-grids", "prompt_matrix-0000.png"), p)
        self.assertEqual(result.comments.count("could NOT be cleaned"), 1, result.comments)
        self.assertEqual(len(forge_stubs.WARNINGS), 3)

    def generation(self, p, script, fail):
        """One process_images call as the hosts run it: process, a save, the result built
        from p.comments, then postprocess. Returns that result."""
        script.process(p, True)
        self.mr.strip_file = self.failing if fail else self.real_strip
        self.saves = getattr(self, "saves", 0) + 1
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), self.out("img2img-images", f"{self.saves:05}-123.png"), p)
        result = Result(images=[], comments="".join(f"{c}\n" for c in p.comments))
        script.postprocess(p, result, True)
        return result

    def test_failure_notice_reaches_results_that_scripts_build_themselves(self):
        self.real_strip = self.mr.strip_file
        self.fail_cleaning()
        self.failing = self.mr.strip_file
        script = self.mr.MetadataRemovalScript()
        # Loopback: the same p for every loop, then a new result Processed(p, ...) from p.comments.
        p = HostP()
        for fail in (True, False, True):
            self.generation(p, script, fail)
        shown = "".join(f"{c}\n" for c in p.comments)
        self.assertEqual(shown.count("could NOT be cleaned"), 1, shown)
        self.assertNotIn("1 file(s)", shown)  # two images failed: no count that would be wrong
        # Prompts from file: a copy.copy(p) for every line (sharing p.comments), then Processed(p, ...).
        p = HostP()
        for fail in (False, True):
            self.generation(copy.copy(p), script, fail)
        self.assertIn("could NOT be cleaned", "".join(f"{c}\n" for c in p.comments))
        # img2img Batch tab: the same p for every input image; the UI shows the first result.
        p = HostP()
        results = [self.generation(p, script, fail) for fail in (False, True, True)]
        self.assertEqual(results[0].comments.count("could NOT be cleaned"), 2, results[0].comments)
        for result in results[1:]:
            self.assertEqual(result.comments.count("1 file(s) could NOT be cleaned"), 1, result.comments)
        self.assertEqual(len(forge_stubs.WARNINGS), 5)  # one per failing generation, no more
        # A plain generation shows its notice once.
        p = HostP()
        result = self.generation(p, script, True)
        self.assertEqual(result.comments.count("could NOT be cleaned"), 1, result.comments)

    def test_failure_notice_of_xyz_plot_cells_after_the_first_is_shown(self):
        # X/Y/Z plot runs a generation for each cell on a copy.copy(p), shows a copy of the first
        # cell's result (made before the other cells ran) and saves its grid with that result as
        # p. A later cell's failure reached only its own result, thrown away, and p.comment(),
        # which X/Y/Z never reads again: nothing appeared below the gallery on Forge Neo.
        self.real_strip = self.mr.strip_file
        self.fail_cleaning()
        self.failing = self.mr.strip_file
        script = self.mr.MetadataRemovalScript()
        real = script.postprocess

        def with_adetailer(q, result, on):  # ADetailer also runs postprocess on a copy of p
            real(copy.copy(q), types.SimpleNamespace(images=[], comments=""), on)
            real(q, result, on)

        def xyz(fails, start, grids=2, adetailer=False):
            """The notice lines below the gallery after an X/Y/Z plot whose cells fail as in fails."""
            self.start_job(start=start)
            script.postprocess = with_adetailer if adetailer else real
            p = HostP()
            results = [self.generation(copy.copy(p), script, fail) for fail in fails]
            shown = copy.copy(results[0])  # draw_xyz_grid: processed_result = copy(processed)
            shown.job_timestamp = self.TS
            self.mr.strip_file = self.real_strip
            for n in range(grids):  # the main grid, then a sub-grid, both saved with p=shown
                ForgeSave(self.mr)(gradient(), self.out("txt2img-grids", f"xyz_grid-000{n}-123.png"), shown)
            self.end_job()
            return [line for line in shown.comments.splitlines() if "could NOT be cleaned" in line]

        self.assertEqual(len(xyz((False, True, False), 1000.0)), 1)
        self.assertIn("1 file(s)", xyz((False, False, True), 1001.0)[0])
        # The first cell's own notice is already in the copy: only the later ones are added.
        lines = xyz((True, False, True), 1002.0)
        self.assertEqual(len(lines), 2, lines)
        self.assertTrue(all("1 file(s)" in line for line in lines), lines)
        self.assertEqual(len(xyz((True, False, False), 1003.0)), 1)
        self.assertEqual(xyz((False, False, False), 1004.0), [])
        # ADetailer's extra postprocess on a copy of each cell's p counts nothing twice.
        lines = xyz((False, True, True), 1005.0, adetailer=True)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("2 file(s)", lines[0])
        # With grid saving off no save gets the result: the console lists the files, as before.
        self.assertEqual(xyz((False, True), 1006.0, grids=0), [])
        # Another job started within the same second (the same timestamp) has none of them.
        self.assertEqual(xyz((False, False), 1006.5), [])
        # The count is forgotten with its job, as the other records of the last _MR_JOBS_MAX jobs.
        xyz((True,), 1007.0, grids=0)
        self.assertIn(self.TS, self.mr._MR_FAILS)
        for n in range(self.mr._MR_JOBS_MAX):
            self.start_job(ts=f"2026091913{n:04d}", start=2000.0 + n)
            script.process(HostP(), True)
        self.assertNotIn(self.TS, self.mr._MR_FAILS)

    def test_failure_notice_of_xyz_plots_in_the_img2img_batch_tab_reaches_the_result_shown(self):
        # With X/Y/Z plot selected the img2img Batch tab runs one X/Y/Z plot per input image in a
        # single job and shows the first input's result; the later results only add their images
        # to it (process_batch: batch_results.images.extend(proc.images)), their comments are
        # thrown away. The failures of a later input's cells (its first cell too) and of its grid
        # reached only that result: nothing appeared below the gallery on Forge Neo.
        self.real_strip = self.mr.strip_file
        self.fail_cleaning()
        self.failing = self.mr.strip_file
        script = self.mr.MetadataRemovalScript()
        notice = self.mr._failed_notice

        def batch(start, *inputs, grids=1, bad_grids=()):
            """inputs: for each input image, whether each X/Y/Z cell fails; bad_grids: the inputs
            whose grids fail. Returns the result shown and the last input's result."""
            self.start_job(start=start)
            outer, shown = HostP(), None  # the Batch tab's p, the same for every input image
            for n, fails in enumerate(inputs):
                results = [self.generation(copy.copy(outer), script, fail) for fail in fails]
                result = copy.copy(results[0])  # draw_xyz_grid: processed_result = copy(processed)
                result.job_timestamp = self.TS
                self.mr.strip_file = self.failing if n in bad_grids else self.real_strip
                with contextlib.redirect_stderr(io.StringIO()):
                    for g in range(grids):  # the main grid, then the sub-grids, all with p=result
                        ForgeSave(self.mr)(gradient(), self.out("img2img-grids", f"xyz_grid-{n:04}-{g}.png"), result)
                shown = result if shown is None else shown  # process_batch: batch_results = proc
            self.end_job()
            return shown, result

        def lines(result):
            return [line for line in result.comments.splitlines() if "could NOT be cleaned" in line]

        shown, later = batch(1000.0, (False, False), (True, True))
        self.assertEqual(lines(shown), [notice(2)])
        self.assertEqual(lines(later), [notice(1), notice(1)])  # its own, as when it is shown
        # Each input adds only what the result shown does not name yet, also with sub-grids.
        shown, _ = batch(1001.0, (True, False), (False, True), (False, False), (True, True), grids=2)
        self.assertEqual(lines(shown), [notice(1), notice(1), notice(2)])
        # A later input's grid that could not be cleaned; the first input's grid is named once.
        self.assertEqual(lines(batch(1002.0, (False,), (False,), bad_grids=(1,))[0]), [notice()])
        self.assertEqual(lines(batch(1003.0, (False,), (False,), bad_grids=(0,))[0]), [notice()])
        # With grid saving off no save gets a result: the console lists the files, as before.
        self.assertEqual(lines(batch(1004.0, (False,), (True,), grids=0)[0]), [])
        # Another job started within the same second (the same timestamp) shows its own first result.
        earlier, _ = batch(1005.0, (False,))
        shown, _ = batch(1005.5, (False,), (True,))
        self.assertEqual(lines(shown), [notice(1)])
        self.assertEqual(lines(earlier), [])
        # The first result is forgotten with its job, as the other records of the last _MR_JOBS_MAX jobs,
        # and never kept alive in the meantime (it holds the grid and every image shown).
        remembered = self.mr._MR_SHOWN[self.TS]
        self.assertIs(remembered(), shown)
        del shown
        gc.collect()  # on AUTOMATIC1111 the frames of the saves can wait for the next collection
        self.assertIsNone(remembered())
        for n in range(self.mr._MR_JOBS_MAX):
            self.start_job(ts=f"2026091913{n:04d}", start=2000.0 + n)
            script.process(HostP(), True)
        self.assertNotIn(self.TS, self.mr._MR_SHOWN)
        # A result that cannot be referenced weakly still gets its own notice, and only once.
        self.start_job(start=3000.0)
        results = [self.generation(copy.copy(HostP()), script, fail) for fail in (False, True)]
        plain = types.SimpleNamespace(**vars(results[0]), job_timestamp=self.TS)
        self.mr.strip_file = self.failing
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), self.out("img2img-grids", "xyz_grid-0099-0.png"), plain)
        self.assertEqual(lines(plain), [notice(1), notice()])

    def test_failure_of_a_save_without_the_jobs_p_is_reported_with_the_job(self):
        self.fail_cleaning()
        script = self.mr.MetadataRemovalScript()
        # SD Upscale "Save to Extras folder": the final image is saved with no p after the last
        # postprocess; the result the UI shows is then built from p.comments (Processed(p, ...)).
        self.start_job()
        p = HostP()
        script.process(p, True)
        self.done(p, script)
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), self.out("extras-images", "00000.png"), None, section="extras")
        self.assertIn("could NOT be cleaned", "".join(f"{c}\n" for c in p.comments))
        self.assertEqual(len(forge_stubs.WARNINGS), 1)
        self.end_job()
        # PiD: its results are saved during the job with a processing object of its own, whose
        # text nobody shows: they are listed with the job's own failures.
        self.start_job(ts="20260919120500", start=2000.0)
        p, pid = HostP(), HostP()
        script.process(p, True)
        path = self.out("txt2img-images", "00001-123-pid.png")
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), path, pid)
        self.assertEqual((p._mr_failed, pid.comments), ([path], {}))
        processed = types.SimpleNamespace(images=[], comments="")
        script.postprocess(p, processed, True)
        self.assertIn("1 file(s) could NOT be cleaned", processed.comments)
        self.assertEqual(len(forge_stubs.WARNINGS), 2)

    def test_failure_notice_is_shown_with_adetailer_running_every_script(self):
        # ADetailer with "Apply only selected scripts" off runs every script, this one too, on a
        # new img2img object for each face (not a copy of p): it took p's place as the job's p,
        # and the failure of a save made without p (SD Upscale's "Save to Extras folder", PiD)
        # was reported on it, where nothing shows it.
        self.fail_cleaning()
        script = self.mr.MetadataRemovalScript()
        self.start_job()
        p = HostP()
        p._ad_disabled = True  # ADetailer sets it on the job's own p too (e.g. skipped for inpainting)
        script.process(p, True)
        inner = HostP()
        inner._ad_inner = inner._ad_disabled = True
        script.process(inner, True)
        self.done(inner, script)
        self.done(p, script)
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), self.out("extras-images", "00000.png"), None, section="extras")
        self.assertIn("could NOT be cleaned", "".join(f"{c}\n" for c in p.comments))
        self.assertEqual(inner.comments, {})
        self.end_job()
        # The next job's p still takes the place of the one before.
        self.start_job(ts="20260919121000", start=3000.0)
        later = HostP()
        script.process(later, True)
        self.done(later, script)
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), self.out("extras-images", "00001.png"), None, section="extras")
        self.assertIn("could NOT be cleaned", "".join(f"{c}\n" for c in later.comments))
        self.end_job()

    def test_failure_notice_is_shown_once_with_adetailer(self):
        # ADetailer calls the scripts' postprocess on a copy of p before it works on the first
        # image of every batch, and process on another copy after the last one: the copies share
        # p's lists. The failure of SD Upscale's "Save to Extras folder" image (saved without p)
        # was reported with the dead copy, so nothing appeared below the gallery; a failure in
        # the first batch of two was reported twice.
        self.fail_cleaning()
        script = self.mr.MetadataRemovalScript()

        def adetailer_batch(p):  # what ADetailer does around the images of one batch
            script.postprocess(copy.copy(p), types.SimpleNamespace(images=[], comments=""), True)
            copy_p = copy.copy(p)
            script.process(copy_p, True)

        self.start_job()
        p = HostP()
        script.process(p, True)
        adetailer_batch(p)
        self.done(p, script)
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), self.out("extras-images", "00000.png"), None, section="extras")
        self.assertIn("could NOT be cleaned", "".join(f"{c}\n" for c in p.comments))
        self.assertEqual(len(forge_stubs.WARNINGS), 1)
        self.end_job()
        # Batch count 2, an image of the first batch fails.
        forge_stubs.WARNINGS.clear()
        self.start_job(ts="20260919121000", start=3000.0)
        p = HostP()
        script.process(p, True)
        adetailer_batch(p)
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), self.out("txt2img-images", "00001-123.png"), p)
        adetailer_batch(p)
        result = types.SimpleNamespace(images=[], comments="".join(f"{c}\n" for c in p.comments))
        script.postprocess(p, result, True)
        self.assertEqual(result.comments.count("could NOT be cleaned"), 1, result.comments)
        self.assertEqual(len(forge_stubs.WARNINGS), 1)
        # A copy of the job's p that goes through a whole generation of its own (process, a save,
        # postprocess) is not skipped: its result names its failure and carries no infotext.
        own_copy = copy.copy(p)
        script.process(own_copy, True)
        with contextlib.redirect_stderr(io.StringIO()):
            ForgeSave(self.mr)(gradient(), self.out("txt2img-images", "00002-123.png"), own_copy)
        image = gradient()
        image.info["parameters"] = SECRET
        result = types.SimpleNamespace(images=[image], comments="")
        script.postprocess(own_copy, result, True)
        self.assertIn("1 file(s) could NOT be cleaned", result.comments)
        self.assertNotIn("parameters", image.info)
        self.assertEqual(len(forge_stubs.WARNINGS), 2)
        # Wan videos (Forge Neo): the copy leaves the videos of the batches before to p, which
        # cleans each video of the job once.
        self.opts.outdir_videos = ""
        calls = []
        with self.fake_ffmpeg(calls):
            p = HostP()
            script.process(p, True)
            self.write_video("00001-1.mp4")
            adetailer_batch(p)
            last = self.write_video("00002-1.mp4")
            script.postprocess(p, types.SimpleNamespace(images=[], comments="", video_path=last), True)
        self.assertEqual(len(calls), 2)
        self.assertEqual(p._mr_failed, [])

    # ---- console log
    def test_auto_clean_works_on_a_console_that_is_not_utf8(self):
        p, script = self.make_p(True)
        path = self.out("txt2img-images", "00013-123-猫.png")
        dirty = self.out("txt2img-images", "00014-123-猫.png")
        with cp1252_console():
            ForgeSave(self.mr)(gradient(), path, p)
            p._mr_failed.append(dirty)  # a file that could not be cleaned, listed by postprocess
            self.done(p, script)
        self.assertNoSecret(path)
        self.assertEqual(p._mr_stripped, [path])
        self.assertEqual(p._mr_failed, [dirty])
        self.assertEqual(len(forge_stubs.WARNINGS), 1)


# --------------------------------------------------------------------------- disk flows
class BatchFromDirectory(Base):
    def make_folder(self):
        folder = self.path("album", "x")
        folder = os.path.dirname(folder)
        gradient().save(os.path.join(folder, "a.png"), pnginfo=png_info(parameters=SECRET))
        gradient().save(os.path.join(folder, "b.jpg"), exif=exif_bytes())
        os.makedirs(os.path.join(folder, "sub"))
        gradient().save(os.path.join(folder, "sub", "c.png"), pnginfo=png_info(parameters=SECRET))
        return folder

    def test_dedicated_folder_mode_keeps_originals_and_structure(self):
        folder = self.make_folder()
        before = raw(os.path.join(folder, "a.png"))
        report = self.mr.clean_directory(folder, True)
        self.assertIn("cleaned: 3", report)
        out = os.path.join(self.root, "Metadata Removal")
        self.assertNoSecret(os.path.join(out, "a.png"))
        self.assertNoSecret(os.path.join(out, "b.jpg"))
        self.assertNoSecret(os.path.join(out, "sub", "c.png"))
        self.assertEqual(raw(os.path.join(folder, "a.png")), before)

    def test_folder_whose_name_starts_like_the_dedicated_folder_is_cleaned(self):
        # Only the dedicated folder itself is left out, not e.g. an old copy of it kept beside it.
        for name in ("Metadata Removal", "Metadata Removal old"):
            gradient().save(self.path("outputs", name, "a.png"), pnginfo=png_info(parameters=SECRET))
        report = self.mr.clean_directory(self.root, True)
        self.assertIn("Images found: 1 — cleaned: 1 — errors: 0", report)
        self.assertNoSecret(os.path.join(self.root, "Metadata Removal", "Metadata Removal old", "a.png"))

    def test_report_naming_a_file_with_a_lone_surrogate_can_be_sent_to_the_page(self):
        # A name with half an emoji (Windows) or bytes that are not UTF-8 (Linux) holds a lone
        # surrogate: Gradio 4 (Forge Neo) encodes every message as UTF-8 (orjson) and sent an
        # error instead of the whole summary, so nobody saw what was and was not cleaned.
        folder = os.path.dirname(self.path("surrogate", "x"))
        gradient().save(os.path.join(folder, "ok.png"), pnginfo=png_info(parameters=SECRET))
        names = ["half-\ud83d.png"] if os.name == "nt" else [os.fsdecode(b"half-\xff.png")]
        try:
            with open(os.path.join(folder, names[0]), "wb") as fh:
                fh.write(b"\x89PNG\r\n\x1a\n broken")
        except (OSError, UnicodeError):
            self.skipTest("this file system refuses such a name")
        with contextlib.redirect_stdout(io.StringIO()):
            report = self.mr.clean_directory(folder, False)
        report.encode("utf-8")  # raised UnicodeEncodeError
        self.assertIn(names[0].encode("utf-8", "backslashreplace").decode("ascii"), report)
        self.assertIn("cleaned: 1", report)
        self.assertNoSecret(os.path.join(self.mr._extension_dir(), "ok.png"))
        self.assertEqual(self.mr._msg("a\ud83db").encode("utf-8").count(b"a\\ud83db"), 1)
        forge_stubs.WARNINGS.clear()
        self.mr._toast("{} is still being cleaned", "half-\ud83d.png")
        self.assertEqual(forge_stubs.WARNINGS, ["half-\\ud83d.png is still being cleaned"])

    def test_folder_with_images_only_in_subfolders_points_to_include_subfolders(self):
        # Both web UIs save into dated subfolders by default (txt2img-images\2026-11-30\...): the
        # folder the field's example names, cleaned with «Include subfolders» off (its default),
        # gave only "No supported images found" and the prompts stayed.
        folder = os.path.join(self.root, "txt2img-images")
        for day in ("2026-11-29", "2026-11-30"):
            os.makedirs(os.path.join(folder, day))
            gradient().save(os.path.join(folder, day, "00001-1.png"), pnginfo=png_info(parameters=SECRET))
        report = self.mr.clean_directory(folder, False)
        self.assertIn("No supported images found", report)
        self.assertIn("«Include subfolders»", report)
        self.assertIn("cleaned: 2", self.mr.clean_directory(folder, True))
        # The root of a drive is refused with subfolders on: the option must not be advised there.
        # (The test folder made to look like a root: no real drive is read.)
        real_canon, root = self.mr._canon, os.path.normcase(os.path.abspath(os.sep))
        with mock.patch.object(self.mr, "_canon", lambda p: root if p == folder else real_canon(p)):
            report = self.mr.clean_directory(folder, False)
            self.assertIn("No supported images found", report)
            self.assertIn("Its subfolders were not scanned: choose one of them", report)
            self.assertNotIn("Include subfolders", report)
            self.assertIn("Refusing to scan a whole drive root", self.mr.clean_directory(folder, True))
        # A folder without subfolders, or whose only one is the dedicated folder: no such hint.
        empty = os.path.dirname(self.path("empty", "x"))
        self.assertNotIn("Include subfolders", self.mr.clean_directory(empty, False))
        os.makedirs(os.path.join(self.root, "Metadata Removal"), exist_ok=True)
        for name in os.listdir(self.root):
            if name != "Metadata Removal":
                shutil.rmtree(os.path.join(self.root, name))
        report = self.mr.clean_directory(self.root, False)
        self.assertIn("No supported images found", report)
        self.assertNotIn("Include subfolders", report)

    def test_dedicated_folder_with_the_web_uis_default_output_folders(self):
        # Both web UIs leave «Output directory for images» (outdir_samples) empty by default: the
        # images root is then the folder that holds txt2img-images, img2img-images and
        # extras-images, and the dedicated folder goes next to them, not inside one of them.
        out_root = os.path.join(self.tmp, "output")
        subs = {"outdir_txt2img_samples": "txt2img-images", "outdir_img2img_samples": "img2img-images",
                "outdir_extras_samples": "extras-images"}
        for sub in subs.values():
            os.makedirs(os.path.join(out_root, sub))
        expected = os.path.join(os.path.realpath(out_root), "Metadata Removal")
        self.opts.outdir_samples = ""
        for key in subs:  # any one of them alone, then all three as the web UI has them
            with self.subTest(only=key):
                for other in subs:
                    setattr(self.opts, other, os.path.join(out_root, subs[other]) if other == key else "")
                self.assertEqual(self.mr._extension_dir(), expected)
        for key, sub in subs.items():
            setattr(self.opts, key, os.path.join(out_root, sub))
        self.assertEqual(self.mr._extension_dir(), expected)
        folder = self.make_folder()
        report = self.mr.clean_directory(folder, True)
        self.assertIn("cleaned: 3", report)
        self.assertIn(f"Saved in <code>{html.escape(expected)}</code>", report)
        self.assertNoSecret(os.path.join(expected, "a.png"))
        self.assertNoSecret(os.path.join(expected, "sub", "c.png"))
        image = os.path.join(out_root, "txt2img-images", "00001-123.png")  # the Image Browser button
        gradient().save(image, pnginfo=png_info(parameters=SECRET))
        _, status = self.mr.ib_delete_metadata(image)
        self.assertIn(f"Cleaned copy saved in <code>{html.escape(expected)}</code>", status)
        self.assertNoSecret(os.path.join(expected, "00001-123.png"))
        self.assertEqual(sorted(os.listdir(out_root)), ["Metadata Removal", "extras-images", "img2img-images",
                                                        "txt2img-images"])
        self.assertEqual(os.listdir(self.root), [])

    def test_nothing_cleaned_does_not_say_saved(self):
        # A folder whose only image cannot be cleaned: the summary said "Saved in <dedicated
        # folder> (subfolder structure preserved)." (or "Saved as clean copies" / "Saved
        # overwriting the originals") with "cleaned: 0" and nothing saved.
        said = {self.mr.MODE_FOLDER: "Saved in <code>", self.mr.MODE_COPY: "Saved as clean copies",
                self.mr.MODE_OVERWRITE: "Saved overwriting the originals"}
        for mode, saved in said.items():
            with self.subTest(mode=mode):
                self.opts.mr_output_mode = mode
                folder = os.path.dirname(self.path(f"broken-{len(saved)}", "x"))
                with open(os.path.join(folder, "broken.png"), "wb") as fh:
                    fh.write(b"not an image " + SECRET_B)
                with contextlib.redirect_stdout(io.StringIO()):
                    report = self.mr.clean_directory(folder, False)
                self.assertIn("cleaned: 0 — errors: 1", report)
                self.assertIn("Nothing was saved.", report)
                self.assertNotIn("Saved", report)
                self.assertEqual(sorted(os.listdir(folder)), ["broken.png"])
                # one image cleaned next to it: still said
                gradient().save(os.path.join(folder, "a.png"), pnginfo=png_info(parameters=SECRET))
                with contextlib.redirect_stdout(io.StringIO()):
                    report = self.mr.clean_directory(folder, False)
                self.assertIn("cleaned: 1 — errors: 1", report)
                self.assertIn(saved, report)
                self.assertNotIn("Nothing was saved.", report)
        # Copy mode, the bad image next to a clean copy of an earlier run: the copy is still named.
        folder = os.path.dirname(self.path("copies", "x"))
        gradient().save(os.path.join(folder, "c_clean.png"))
        with open(os.path.join(folder, "broken.png"), "wb") as fh:
            fh.write(b"not an image")
        self.opts.mr_output_mode = self.mr.MODE_COPY
        with contextlib.redirect_stdout(io.StringIO()):
            report = self.mr.clean_directory(folder, False)
        self.assertIn("Nothing was saved.", report)
        self.assertIn("Skipped as clean copies", report)

    def test_copy_mode_creates_suffixed_copies_once(self):
        folder = self.make_folder()
        self.opts.mr_output_mode = self.mr.MODE_COPY
        self.mr.clean_directory(folder, False)
        self.mr.clean_directory(folder, False)
        names = sorted(os.listdir(folder))
        self.assertEqual(names, ["a.png", "a_clean.png", "b.jpg", "b_clean.jpg", "sub"])
        self.assertNoSecret(os.path.join(folder, "a_clean.png"))

    def test_copy_mode_names_the_images_it_skips_as_copies(self):
        # Every name ending with the suffix was skipped without a word: an image named like a
        # copy that still held its prompt was never mentioned, and a folder of such images
        # said "No supported images found".
        folder = os.path.dirname(self.path("mixed", "beach.png"))
        noise(seed=1).save(os.path.join(folder, "beach.png"), pnginfo=png_info(parameters=SECRET))
        noise(seed=2).save(os.path.join(folder, "beach_clean.png"))  # replaced (reserved suffix)
        noise(seed=3).save(os.path.join(folder, "portrait_clean.png"), pnginfo=png_info(parameters=SECRET))
        self.opts.mr_output_mode = self.mr.MODE_COPY
        for _ in range(2):
            report = self.mr.clean_directory(folder, False)
            self.assertEqual(sorted(os.listdir(folder)), ["beach.png", "beach_clean.png", "portrait_clean.png"])
            self.assertIn("cleaned: 1 — errors: 0", report)
            self.assertIn("portrait_clean.png", report)  # still holds metadata: named
            self.assertNotIn("<code>beach_clean.png</code>", report)
            self.assertIn("Skipped as clean copies", report)
            self.assertIn("#d97706", report)
        self.assertNoSecret(os.path.join(folder, "beach_clean.png"))
        only = os.path.dirname(self.path("only", "sunset_clean.png"))
        noise().save(os.path.join(only, "sunset_clean.png"), pnginfo=png_info(parameters=SECRET))
        report = self.mr.clean_directory(only, False)
        self.assertNotIn("No supported images found", report)
        self.assertIn("sunset_clean.png", report)
        # Copies whose original was deleted afterwards: skipped, not copied again, not named.
        kept = os.path.dirname(self.path("kept", "a.png"))
        noise().save(os.path.join(kept, "a.png"), pnginfo=png_info(parameters=SECRET))
        self.mr.clean_directory(kept, False)
        os.remove(os.path.join(kept, "a.png"))
        report = self.mr.clean_directory(kept, False)
        self.assertEqual(os.listdir(kept), ["a_clean.png"])
        self.assertNotIn("No supported images found", report)
        self.assertNotIn("<code>a_clean.png</code>", report)

    def test_copy_mode_never_replaces_an_image_it_did_not_make(self):
        # Copy mode: the clean copy of dsc.jpg replaced the user's own, different dsc_clean.jpg (e.g.
        # a retouched version, which holds metadata of its own), and on Windows the copy of
        # photo.png replaced photo_CLEAN.png, which the same run had cleaned as an original: the
        # user's picture was gone, under a report without any error.
        folder = os.path.dirname(self.path("shots", "photo.png"))
        noise(seed=1).save(os.path.join(folder, "photo.png"), pnginfo=png_info(parameters=SECRET))
        noise(seed=1).save(os.path.join(folder, "dsc.jpg"), quality=90, exif=exif_bytes())
        edited = Image.Exif()
        edited[0x0131] = "an image editor"  # Software
        noise(seed=2).save(os.path.join(folder, "dsc_clean.jpg"), quality=90, exif=edited.tobytes())
        # The same for a WebP, whose EXIF Pillow lists only among the image's info (for a JPEG
        # also among its segments).
        noise(seed=1).save(os.path.join(folder, "shot.webp"), exif=exif_bytes())
        noise(seed=2).save(os.path.join(folder, "shot_clean.webp"), exif=edited.tobytes())
        mine = {"dsc_clean.jpg", "shot_clean.webp"}
        if os.path.exists(os.path.join(folder, "PHOTO.PNG")):  # a volume that ignores the letter case
            noise(seed=3).save(os.path.join(folder, "photo_CLEAN.png"))
            mine.add("photo_CLEAN.png")
        before = {name: raw(os.path.join(folder, name)) for name in mine}
        self.opts.mr_output_mode = self.mr.MODE_COPY
        listing = None
        for _ in range(2):  # a second run changes nothing either
            report = self.mr.clean_directory(folder, False)
            self.assertIn(f"errors: {len(mine)}", report)
            self.assertIn("#dc2626", report)
            for name in mine:
                self.assertIn(html.escape(name), report.split("Errors")[1])
            self.assertTrue({name: raw(os.path.join(folder, name)) for name in mine} == before)
            self.assertLessEqual(mine, set(os.listdir(folder)))  # also the letter case of their names
            listing = listing or sorted(os.listdir(folder))
            self.assertEqual(sorted(os.listdir(folder)), listing)
        for name in ("photo.png", "dsc.jpg", "shot.webp"):
            box, status = self.mr.ib_delete_metadata(os.path.join(folder, name))
            if name != "photo.png" or "photo_CLEAN.png" in mine:
                self.assertIn("#dc2626", status)
                self.assertIn(name.replace(".", "_clean.", 1) if name != "photo.png" else "photo_CLEAN.png", status)
        self.assertTrue({name: raw(os.path.join(folder, name)) for name in mine} == before)
        self.assertEqual(sorted(os.listdir(folder)), listing)
        # A copy made here (no metadata of its own, the exact name) is still replaced by the new one.
        noise(seed=4).save(os.path.join(folder, "dsc.jpg"), quality=90, exif=exif_bytes())
        os.remove(os.path.join(folder, "dsc_clean.jpg"))
        self.mr.clean_directory(folder, False)
        noise(seed=5).save(os.path.join(folder, "dsc.jpg"), quality=90, exif=exif_bytes())
        self.assertIn("Clean copy saved as <code>dsc_clean.jpg</code>",
                      self.mr.ib_delete_metadata(os.path.join(folder, "dsc.jpg"))[1])
        with Image.open(os.path.join(folder, "dsc.jpg")) as a, Image.open(os.path.join(folder, "dsc_clean.jpg")) as b:
            self.assertLess(mean_diff(b, a), 20)  # the new picture, not the old copy
        self.assertNoSecret(os.path.join(folder, "dsc_clean.jpg"))

    def test_copy_mode_names_a_copy_that_cannot_be_read_as_such(self):
        # Copy mode, an empty a_clean.png next to a.png (an interrupted copy, a sync program): it is
        # left as it is (right), but the reason said it holds metadata of its own or its name
        # differs only in letter case, both false: the user looked for a prompt that is not there.
        folder = os.path.dirname(self.path("damaged", "a.png"))
        noise(seed=1).save(os.path.join(folder, "a.png"), pnginfo=png_info(parameters=SECRET))
        open(os.path.join(folder, "a_clean.png"), "wb").close()
        # Next to it, a copy with metadata of its own keeps the reason that names them.
        noise(seed=2).save(os.path.join(folder, "b.png"), pnginfo=png_info(parameters=SECRET))
        noise(seed=3).save(os.path.join(folder, "b_clean.png"), pnginfo=png_info(Software="an image editor"))
        before = {n: raw(os.path.join(folder, n)) for n in os.listdir(folder)}
        self.opts.mr_output_mode = self.mr.MODE_COPY
        with contextlib.redirect_stdout(io.StringIO()):
            report = self.mr.clean_directory(folder, False)
            status_a = self.mr.ib_delete_metadata(os.path.join(folder, "a.png"))[1]
            status_b = self.mr.ib_delete_metadata(os.path.join(folder, "b.png"))[1]
        self.assertIn("errors: 2", report)
        rows = report.split("Errors")[1].split("</li>")
        row_a = next(r for r in rows if "a.png" in r)
        row_b = next(r for r in rows if "b.png" in r)
        for text in (row_a, status_a):
            self.assertIn("a file that cannot be read", text)
            self.assertNotIn("holds metadata", text)
        for text in (row_b, status_b):
            self.assertIn("holds metadata of its own", text)
            self.assertNotIn("cannot be read", text)
        self.assertTrue({n: raw(os.path.join(folder, n)) for n in os.listdir(folder)} == before)

    def test_dedicated_folder_that_is_a_link_to_a_missing_location_is_named_once(self):
        # The README suggests a link in the images root under the dedicated folder's name to keep
        # the copies on another disk. With that disk disconnected, Batch from Directory listed the
        # same "[WinError 183] ... file already exists" for every image, the Image Browser said only
        # "Error while cleaning (see console)", and Single Image saved into a temporary folder
        # without a word on why.
        temp = self.system_temp()
        folder = self.make_folder()
        target = os.path.dirname(self.path("other-disk", "x"))
        ext_dir = os.path.join(self.root, "Metadata Removal")
        for kind in ("junction", "symlink") if os.name == "nt" else ("symlink",):
            with self.subTest(kind=kind):
                os.makedirs(target, exist_ok=True)
                dir_link(self, target, ext_dir, kind=kind)
                os.rmdir(target)  # the drive is disconnected
                before = {n: raw(os.path.join(folder, n)) for n in ("a.png", "b.jpg")}
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    report = self.mr.clean_directory(folder, True)
                    status = self.mr.ib_delete_metadata(os.path.join(folder, "a.png"))[1]
                    single = self.mr.clean_single(os.path.join(folder, "a.png"))[0]
                    batch = self.mr.clean_batch([os.path.join(folder, "b.jpg")])[0]
                for text in (report, status):
                    self.assertEqual(text.count("is not available"), 1, text)
                    self.assertIn("a link to a location that does not exist", text)
                    self.assertIn(html.escape(ext_dir), text)
                    self.assertNotIn("WinError", text)
                    self.assertNotIn("see console", text)
                    self.assertIn("#dc2626", text)
                self.assertIn("Nothing was cleaned", report)
                self.assertIn("a.png</code> was NOT cleaned", status)
                for text in (single, batch):  # the temporary folder, and why
                    self.assertIn("Done.", text)
                    self.assertIn("is not available: it is a link to a location that does not exist", text)
                    self.assertIn("A temporary folder was used instead.", text)
                # ... a temporary folder of this test, not one left behind in the system temp
                self.assertEqual(os.path.dirname(self.mr._FALLBACK_DIR[0]), temp)
                self.assertEqual({n: raw(os.path.join(folder, n)) for n in ("a.png", "b.jpg")}, before)
                self.assertFalse(os.path.isdir(ext_dir))
                remove_link(ext_dir)
        # With the dedicated folder there again, no such line.
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            single = self.mr.clean_single(os.path.join(folder, "a.png"))[0]
        self.assertNotIn("temporary folder", single)
        self.assertIn(html.escape(ext_dir), single)

    def test_file_with_the_name_of_the_dedicated_folder_is_named_as_a_file(self):
        # A plain FILE (no extension, not a link) named "Metadata Removal" in the images root was
        # described as "a link to a location that does not exist (e.g. a disconnected drive).
        # Connect it": Batch from Directory, the Image Browser and Single Image said so.
        self.system_temp()
        folder = self.make_folder()
        ext_dir = os.path.join(self.root, "Metadata Removal")
        with open(ext_dir, "wb") as fh:
            fh.write(b"notes")
        before = {n: raw(os.path.join(folder, n)) for n in ("a.png", "b.jpg")}
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            report = self.mr.clean_directory(folder, True)
            status = self.mr.ib_delete_metadata(os.path.join(folder, "a.png"))[1]
            single = self.mr.clean_single(os.path.join(folder, "a.png"))[0]
            batch = self.mr.clean_batch([os.path.join(folder, "b.jpg")])[0]
        for text in (report, status, single, batch):
            self.assertIn("a file with that name is in the images root", text)
            self.assertIn(html.escape(ext_dir), text)
            self.assertNotIn("disconnected drive", text)
            self.assertNotIn("a link to", text)
        for text in (report, status):
            self.assertEqual(text.count("cannot be created"), 1, text)
            self.assertIn("#dc2626", text)
        self.assertIn("Nothing was cleaned", report)
        self.assertIn("a.png</code> was NOT cleaned", status)
        for text in (single, batch):
            self.assertIn("A temporary folder was used instead.", text)
        self.assertEqual({n: raw(os.path.join(folder, n)) for n in ("a.png", "b.jpg")}, before)
        self.assertTrue(raw(ext_dir) == b"notes")
        self.assertEqual(sorted(os.listdir(self.root)), ["Metadata Removal"])

    def test_copy_and_overwrite_modes_clean_without_the_dedicated_folder(self):
        # They do not use that folder: with a link that leads nowhere, or a file, in its place
        # they clean as usual. The README said, with no limit to the dedicated-folder mode, that
        # Batch from Directory and the Image Browser button then "clean nothing".
        self.system_temp()
        ext_dir = os.path.join(self.root, "Metadata Removal")
        target = os.path.dirname(self.path("other-disk", "x"))
        for kind in ("file", "link"):
            if kind == "file":
                with open(ext_dir, "wb") as fh:
                    fh.write(b"notes")
            else:
                os.remove(ext_dir)
                dir_link(self, target, ext_dir)
                os.rmdir(target)  # the drive is disconnected
            for mode in (self.mr.MODE_COPY, self.mr.MODE_OVERWRITE):
                with self.subTest(kind=kind, mode=mode):
                    self.opts.mr_output_mode = mode
                    name = "copy" if mode == self.mr.MODE_COPY else "overwrite"
                    a, b = (self.path(f"{kind}-{name}-{tool}", "a.png") for tool in ("batch", "button"))
                    for path in (a, b):
                        gradient().save(path, pnginfo=png_info(parameters=SECRET))
                    before = raw(a)
                    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                        status = self.mr.ib_delete_metadata(b)[1]
                        report = self.mr.clean_directory(os.path.dirname(a), False)
                        single = self.mr.clean_single(a)[0]
                    self.assertIn("cleaned: 1", report)
                    for text in (report, status):
                        self.assertNotIn("cannot be created", text)
                        self.assertNotIn("is not available", text)
                        self.assertNotIn("NOT cleaned", text)
                    for path in (a, b):
                        if mode == self.mr.MODE_COPY:
                            self.assertTrue(raw(path) == before)
                            self.assertNoSecret(path.replace("a.png", "a_clean.png"))
                        else:
                            self.assertNoSecret(path)
                    # The uploads are saved into the dedicated folder in every mode.
                    self.assertIn("A temporary folder was used instead.", single)
        block = next(" ".join(b.split()) for b in text_blocks(repo_text("README.md"))
                     if "**Dedicated folder name** created in the images root" in b)
        self.assertIn("clean nothing in dedicated-folder mode", block)
        self.assertIn("the copy and overwrite modes do not use this folder", block)
        self.assertNotIn("stops the on-disk operations", block)

    def test_copy_mode_checks_the_copies_without_their_original_without_decoding_them(self):
        # Every run decoded each such copy twice before its progress bar started (about 30 ms for
        # a 1024 x 1024 PNG: minutes of waiting for a folder of thousands, on every run).
        folder = os.path.dirname(self.path("kept", "new.png"))
        noise(seed=1).save(os.path.join(folder, "new.png"), pnginfo=png_info(parameters=SECRET))
        for n in (1, 2):
            noise(seed=n + 1).save(os.path.join(folder, f"x{n}_clean.png"))
        noise(seed=4).save(os.path.join(folder, "d_clean.png"), pnginfo=png_info(parameters=SECRET))
        # Their text or EXIF stored after the pixels (Pillow lists neither when it opens the file).
        for name, chunk in (("t_clean.png", png_chunk(b"tEXt", b"parameters\x00" + SECRET_B)),
                            ("e_clean.png", png_chunk(b"eXIf", exif_bytes()[6:]))):  # no "Exif\0\0"
            late = os.path.join(folder, name)
            noise(seed=5).save(late)
            data = raw(late)
            with open(late, "wb") as fh:
                fh.write(data[:-12] + chunk + data[-12:])
        # The other formats, each with the metadata of its own kind, and clean ones.
        noise(seed=6).save(os.path.join(folder, "w_clean.webp"), exif=exif_bytes())
        noise(seed=7).save(os.path.join(folder, "g_clean.gif"), comment=SECRET_B)
        noise(seed=8).save(os.path.join(folder, "k_clean.tif"), tiffinfo={270: SECRET})
        for ext in ("webp", "gif", "tif"):
            noise(seed=9).save(os.path.join(folder, f"c_clean.{ext}"))
        orphans = {"x1_clean.png", "x2_clean.png", "d_clean.png", "t_clean.png", "e_clean.png",
                   "w_clean.webp", "g_clean.gif", "k_clean.tif", "c_clean.webp", "c_clean.gif", "c_clean.tif"}
        decoded, real_load = [], ImageFile.ImageFile.load

        def load(im, *args, **kwargs):
            decoded.append(os.path.basename(getattr(im, "filename", "") or ""))
            return real_load(im, *args, **kwargs)

        self.opts.mr_output_mode = self.mr.MODE_COPY
        with mock.patch.object(ImageFile.ImageFile, "load", load), \
                mock.patch.object(self.mr, "_stealth_in_file", wraps=self.mr._stealth_in_file) as pixels:
            report = self.mr.clean_directory(folder, False)
        self.assertEqual(orphans & set(decoded), set())
        self.assertEqual(orphans & {os.path.basename(c.args[0]) for c in pixels.call_args_list}, set())
        self.assertIn("cleaned: 1 — errors: 0", report)
        for name in ("d_clean.png", "t_clean.png", "e_clean.png", "w_clean.webp", "g_clean.gif", "k_clean.tif"):
            with self.subTest(name):  # still holding metadata: named
                self.assertIn(f"<code>{name}</code>", report)
        for name in ("x1_clean.png", "x2_clean.png", "c_clean.webp", "c_clean.gif", "c_clean.tif"):
            self.assertNotIn(f"<code>{name}</code>", report)
        self.assertNoSecret(os.path.join(folder, "new_clean.png"))

    def test_dedicated_folder_as_input_is_explained(self):
        # Scanning the dedicated folder (or a folder inside it) said "No supported images
        # found in this directory" for folders full of images.
        out = self.mr._extension_dir()
        for name in ("x.png", os.path.join("sub", "y.png")):
            gradient().save(self.path("outputs", "Metadata Removal", name), pnginfo=png_info(parameters=SECRET))
        for folder, recursive in ((out, True), (out, False), (os.path.join(out, "sub"), False)):
            report = self.mr.clean_directory(folder, recursive)
            self.assertNotIn("No supported images found", report)
            self.assertIn("dedicated folder", report)
            self.assertIn("Overwrite", report)
        # The images root holding nothing else: the skipped dedicated folder is mentioned.
        report = self.mr.clean_directory(self.root, True)
        self.assertIn("dedicated folder", report)
        self.assertEqual(files_in(self.root), ["Metadata Removal/sub/y.png", "Metadata Removal/x.png"])

    def test_overwrite_mode_cleans_in_place(self):
        folder = self.make_folder()
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        self.mr.clean_directory(folder, True)
        self.assertNoSecret(os.path.join(folder, "a.png"))
        self.assertNoSecret(os.path.join(folder, "sub", "c.png"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "Metadata Removal")))

    def test_overwrite_mode_warns_about_txt_files_with_the_prompt(self):
        # With the web UI's save_txt option every image has a <name>.txt holding its infotext:
        # the images were overwritten clean and reported so, while the prompt stayed next to
        # them (the Image Browser even shows that file again as the image's Generation Info).
        folder = os.path.dirname(self.path("share", "a.png"))
        info = f"{SECRET}\nNegative prompt: blurry\nSteps: 20, Sampler: Euler a, Seed: 1"
        gradient().save(os.path.join(folder, "a.png"), pnginfo=png_info(parameters=info))
        gradient().save(os.path.join(folder, "b.png"), pnginfo=png_info(parameters=SECRET))
        with open(os.path.join(folder, "a.txt"), "w", encoding="utf8") as fh:
            fh.write(f"{info}\n")  # as the web UI writes it
        with open(os.path.join(folder, "b.txt"), "w", encoding="utf8") as fh:
            fh.write("a photo of sks dog, smiling\n")  # a training caption
        texts = {name: raw(os.path.join(folder, name)) for name in ("a.txt", "b.txt")}
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        report = self.mr.clean_directory(folder, False)
        self.assertIn("cleaned: 2 — errors: 0", report)
        self.assertIn("a.txt", report)
        self.assertNotIn("b.txt", report)
        self.assertIn("#d97706", report)  # the warning colour, not the all-good one
        _, status = self.mr.ib_delete_metadata(os.path.join(folder, "a.png"))
        self.assertIn("a.txt", status)
        self.assertIn("#d97706", status)
        _, status = self.mr.ib_delete_metadata(os.path.join(folder, "b.png"))
        self.assertNotIn(".txt", status)
        self.assertIn("#3b82f6", status)
        self.assertEqual({name: raw(os.path.join(folder, name)) for name in texts}, texts)  # never deleted
        self.assertNoSecret(os.path.join(folder, "a.png"))
        # The other modes keep the original next to its .txt anyway: nothing to add there.
        self.opts.mr_output_mode = self.mr.MODE_COPY
        self.assertNotIn(".txt", self.mr.clean_directory(folder, False))

    def test_overwrite_mode_names_a_txt_file_shared_by_two_images_once(self):
        # The web UI's JPG copy of a large image ("export_for_4chan") has the image's name, so both
        # lead to the same save_txt file: the summary named it twice and counted two files.
        folder = os.path.dirname(self.path("big", "00001-111.png"))
        info = f"{SECRET}\nSteps: 20, Sampler: Euler a, Seed: 1"
        pairs = [("00001-111.png", "00001-111.jpg", "00001-111.txt")]
        if os.path.exists(folder.upper()) and os.path.exists(folder.lower()):  # a volume that ignores the letter case
            pairs.append(("Big.png", "big.jpg", "Big.txt"))
        for png, jpg, txt in pairs:
            gradient().save(os.path.join(folder, png), pnginfo=png_info(parameters=info))
            gradient().save(os.path.join(folder, jpg), exif=exif_bytes(info))
            with open(os.path.join(folder, txt), "w", encoding="utf8") as fh:
                fh.write(f"{info}\n")  # as the web UI writes it
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        with contextlib.redirect_stdout(io.StringIO()) as console:
            report = self.mr.clean_directory(folder, False)
        self.assertIn(f"cleaned: {2 * len(pairs)} — errors: 0", report)
        self.assertIn(f"left untouched ({len(pairs)})", report)
        for _png, _jpg, txt in pairs:
            self.assertEqual(report.lower().count(txt.lower()), 1, txt)
            self.assertEqual(console.getvalue().lower().count(os.path.join(folder, txt).lower()), 1, txt)

    def test_overwrite_mode_keeps_the_file_dates(self):
        # The rewrite is a new file that replaces the original: every image got the cleaning
        # time as its date (date-sorted galleries such as the Image Browser put them all on top).
        folder = self.make_folder()
        old = 1_600_000_000  # September 2020
        names = ("a.png", "b.jpg", os.path.join("sub", "c.png"))
        for name in names:
            os.utime(os.path.join(folder, name), (old, old))
        lib = self.path("lib", "00016-1.png")
        gradient().save(lib, pnginfo=png_info(parameters=SECRET))
        os.utime(lib, (old, old))
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        self.assertIn("cleaned: 3 — errors: 0", self.mr.clean_directory(folder, True))
        self.assertIn("Done.", self.mr.ib_delete_metadata(lib)[1])
        for path in [os.path.join(folder, name) for name in names] + [lib]:
            self.assertNoSecret(path)
            self.assertAlmostEqual(os.path.getmtime(path), old, delta=2, msg=path)
        # A new file (a clean copy) gets the time it is written, as any new file.
        self.opts.mr_output_mode = self.mr.MODE_COPY
        self.mr.clean_directory(folder, False)
        self.assertGreater(os.path.getmtime(os.path.join(folder, "a_clean.png")), old + 1000)

    @unittest.skipUnless(os.name == "nt", "the Hidden attribute exists on Windows only")
    def test_overwrite_mode_keeps_a_hidden_file_hidden(self):
        import ctypes
        src = self.path("lib", "hidden.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        self.assertTrue(ctypes.windll.kernel32.SetFileAttributesW(src, 0x2 | 0x20))  # Hidden + Archive
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        self.assertIn("Done.", self.mr.ib_delete_metadata(src)[1])
        self.assertNoSecret(src)
        self.assertTrue(os.stat(src).st_file_attributes & 0x2, "the image is no longer hidden")

    def file_link(self, target, link):
        """A file symlink to target (skips the test where this system cannot make one, e.g.
        Windows without Developer Mode or admin rights)."""
        try:
            os.symlink(os.path.realpath(target), link)
        except (AttributeError, NotImplementedError, OSError) as e:
            self.skipTest(f"cannot make a file symlink here: {e}")
        return link

    def test_overwrite_mode_cleans_the_file_a_symlink_points_to(self):
        # os.replace swaps the directory entry: the link became an independent clean copy and
        # the real image kept its prompt, under a report saying the originals were overwritten.
        target = self.path("pics", "library", "b.png")
        gradient().save(target, pnginfo=png_info(parameters=SECRET))
        link = self.file_link(target, self.path("pics", "favorites", "s.png"))
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        self.assertIn("cleaned: 1 — errors: 0", self.mr.clean_directory(os.path.dirname(link), False))
        self.assertTrue(os.path.islink(link))
        self.assertNoSecret(target)
        gradient().save(target, pnginfo=png_info(parameters=SECRET))
        self.assertIn("Done.", self.mr.ib_delete_metadata(link)[1])
        self.assertTrue(os.path.islink(link))
        self.assertNoSecret(target)
        # The link and the file it points to in the same run: one file, rewritten once.
        gradient().save(target, pnginfo=png_info(parameters=SECRET))
        with mock.patch.object(self.mr, "strip_file", wraps=self.mr.strip_file) as spy:
            report = self.mr.clean_directory(os.path.join(self.tmp, "pics"), True)
        self.assertIn("cleaned: 2 — errors: 0", report)
        self.assertEqual(spy.call_count, 1)
        self.assertTrue(os.path.islink(link))
        self.assertNoSecret(target)

    def test_overwrite_through_a_link_reports_the_txt_next_to_the_real_image(self):
        # Only the .txt next to the link was looked for: the prompt stayed in the one next to the
        # image just rewritten, under a report without a warning.
        target = self.path("pics", "library", "b&b.png")
        link = self.file_link(target, self.path("pics", "favorites", "s.png"))
        real = os.path.realpath(target)
        txt = os.path.splitext(real)[0] + ".txt"
        with open(txt, "w", encoding="utf8") as fh:
            fh.write(SECRET + "\nSteps: 20")
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE

        def runs():
            for clean in (lambda: self.mr.clean_directory(os.path.dirname(link), False),
                          lambda: self.mr.ib_delete_metadata(link)[1]):
                gradient().save(target, pnginfo=png_info(parameters=SECRET))
                report = clean()
                self.assertIn("Done.", report)
                self.assertNoSecret(target)
                self.assertIn(SECRET_B, raw(txt))  # never deleted
                yield report

        for report in runs():
            self.assertIn("still contain the prompt", report)
            self.assertIn(f"<code>{html.escape(txt)}</code>", report)  # with its folder: not the link's one
        # One next to the link too: both are named, that one by its name alone.
        own = os.path.splitext(link)[0] + ".txt"
        with open(own, "w", encoding="utf8") as fh:
            fh.write(SECRET + "\nSteps: 20")
        for report in runs():
            self.assertIn("(2):", report)
            self.assertIn("<code>s.txt</code>", report)
            self.assertIn(f"<code>{html.escape(txt)}</code>", report)
        # The folder of both, link and image: each .txt is named once.
        gradient().save(target, pnginfo=png_info(parameters=SECRET))
        report = self.mr.clean_directory(os.path.join(self.tmp, "pics"), True)
        self.assertIn("cleaned: 2", report)
        self.assertIn("(2):", report)
        self.assertEqual(report.count("b&amp;b.txt"), 1)
        # ... also when the .txt next to the link is itself a link to the other one.
        os.remove(own)
        self.file_link(txt, own)
        for report in runs():
            self.assertIn("(1):", report)
        # The other modes do not rewrite the image: nothing to say about its .txt.
        for mode in (self.mr.MODE_FOLDER, self.mr.MODE_COPY):
            self.opts.mr_output_mode = mode
            self.assertNotIn("still contain the prompt", self.mr.clean_directory(os.path.dirname(link), False))
            self.assertNotIn("still contain the prompt", self.mr.ib_delete_metadata(link)[1])

    def test_overwrite_through_a_link_never_changes_the_format_of_the_file_it_points_to(self):
        # A .png link to an AVIF (or HEIC, JXL, TGA) file: that file was rewritten as a PNG under
        # its own name, under an all-good report, while such a file is otherwise left as it is.
        try:
            importlib.import_module("pillow_avif")  # AUTOMATIC1111 registers it at startup
        except ImportError:
            pass
        Image.init()
        targets = [("real.tga", {})] + ([("real.avif", {"exif": exif_bytes()})] if "AVIF" in Image.SAVE else [])
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        for n, (name, kwargs) in enumerate(targets):
            with self.subTest(target=name):
                target = self.path("pics", "library", name)
                gradient("RGBA").save(target, **kwargs)
                before = raw(target)
                link = self.file_link(target, self.path("pics", f"favorites{n}", "s.png"))
                report = self.mr.clean_directory(os.path.dirname(link), False)
                self.assertIn("cleaned: 0 — errors: 1", report)
                self.assertIn(name, report)
                self.assertRegex(self.mr.ib_delete_metadata(link)[1],
                                 "<code>s.png</code> was NOT cleaned: .* is in a format that cannot be cleaned here")
                self.assertTrue(raw(target) == before, f"{name} was rewritten")
                self.assertTrue(os.path.islink(link))

    def test_overwrite_mode_warns_about_other_hard_links(self):
        # A hard link is a second name of the same file: the rewrite gives this name a new file
        # and the other name keeps the old one, prompt included, under an all-good report. It
        # cannot be rewritten in place safely, so the report says so.
        original = self.path("library", "h.png")
        gradient().save(original, pnginfo=png_info(parameters=SECRET))
        link = self.path("favorites", "h.png")
        try:
            os.link(original, link)
        except (AttributeError, NotImplementedError, OSError) as e:
            self.skipTest(f"cannot make a hard link here: {e}")
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        report = self.mr.clean_directory(os.path.dirname(link), False)
        self.assertIn("cleaned: 1 — errors: 0", report)
        self.assertIn("hard link", report)
        self.assertIn("#d97706", report)  # the warning colour, not the all-good one
        self.assertNoSecret(link)
        os.remove(link)
        os.link(original, link)
        _, status = self.mr.ib_delete_metadata(link)
        self.assertIn("hard link", status)
        self.assertIn("#d97706", status)
        plain = self.path("plain", "p.png")  # an ordinary file: nothing to say
        gradient().save(plain, pnginfo=png_info(parameters=SECRET))
        self.assertNotIn("hard link", self.mr.clean_directory(os.path.dirname(plain), False))
        self.assertNotIn("hard link", self.mr.ib_delete_metadata(plain)[1])

    def test_hard_links_all_cleaned_in_the_same_run_are_not_reported(self):
        # Both names of a hard link in the scanned folder (e.g. a "best" folder of hard links):
        # both were cleaned, yet the first one was reported, and logged, as having other names
        # that still lead to the old file with its metadata.
        lib = os.path.join(self.tmp, "lib")
        names = [self.path("lib", "2026-09-25", "00001-111.png"), self.path("lib", "best", "00001-111.png")]
        outside = self.path("elsewhere", "00001-111.png")
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        for extra in ([], [outside]):  # then a third name outside the scan: still reported
            for path in names + [outside]:
                if os.path.exists(path):
                    os.remove(path)
            gradient().save(names[0], pnginfo=png_info(parameters=SECRET))
            try:
                for path in names[1:] + extra:
                    os.link(names[0], path)
            except (AttributeError, NotImplementedError, OSError) as e:
                self.skipTest(f"cannot make a hard link here: {e}")
            with contextlib.redirect_stdout(io.StringIO()) as console:
                report = self.mr.clean_directory(lib, True)
            self.assertIn("cleaned: 2 — errors: 0", report)
            for path in names:
                self.assertNoSecret(path)
            if extra:
                self.assertIn(SECRET_B, raw(outside))
                self.assertIn("hard link", report)
                self.assertIn("#d97706", report)
                self.assertIn("still lead to the old file", console.getvalue())
            else:
                self.assertNotIn("hard link", report)
                self.assertNotIn("#d97706", report)
                self.assertNotIn("still lead to the old file", console.getvalue())

    def test_overwrite_again_leaves_a_clean_jpeg_or_webp_as_it_is(self):
        # A JPEG or lossy WEBP was encoded again at every cleaning: each new overwrite run (or
        # Image Browser click) on a file already clean lost a little more detail, with nothing
        # left to remove.
        folder = os.path.dirname(self.path("lossy", "a.jpg"))
        cases = {"a.jpg": ("RGB", {"quality": 85}), "g.jpg": ("L", {"quality": 85}),
                 "c.jpg": ("CMYK", {"quality": 85}), "b.webp": ("RGB", {"quality": 80}),
                 "t.webp": ("RGBA", {"quality": 80})}
        for name, (mode, kwargs) in cases.items():
            noise(mode, (64, 48)).save(os.path.join(folder, name), exif=exif_bytes(), **kwargs)
        frames = [noise(size=(64, 48), seed=s) for s in (1, 2)]
        frames[0].save(os.path.join(folder, "m.webp"), save_all=True, append_images=frames[1:], quality=80,
                       exif=exif_bytes(), duration=100)
        names = sorted(cases) + ["m.webp"]
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        self.assertIn(f"cleaned: {len(names)} — errors: 0", self.mr.clean_directory(folder, False))
        first = {}
        for name in names:
            self.assertNoSecret(os.path.join(folder, name))
            first[name] = raw(os.path.join(folder, name))
        self.assertIn(f"cleaned: {len(names)} — errors: 0", self.mr.clean_directory(folder, False))
        for name in names:
            self.assertIn("Done.", self.mr.ib_delete_metadata(os.path.join(folder, name))[1])
            self.assertTrue(raw(os.path.join(folder, name)) == first[name], f"{name} was encoded again")
        # Nothing rewritten: another name (hard link) of such a file leads to the same clean file.
        other = os.path.join(folder, "other-name.jpg")
        try:
            os.link(os.path.join(folder, "a.jpg"), other)
        except (AttributeError, NotImplementedError, OSError):
            return  # no hard links on this volume
        self.assertNotIn("hard link", self.mr.ib_delete_metadata(other)[1])
        self.assertNotIn("hard link", self.mr.clean_directory(folder, False))

    def bare_copies_are_written(self, stat, file_ids=True):
        """A JPEG and a WEBP holding nothing but the image, cleaned into the dedicated folder (Batch
        from Directory, the Image Browser button), twice in copy mode (the source changed in
        between) and in overwrite mode, inside the stat context: every result is a real image,
        the one of the current source. Cleaned in place, such a file is left as it is only where
        the file ids tell it is the same file."""
        folder = os.path.dirname(self.path("drive", "a.jpg"))
        a, b, c = os.path.join(folder, "a.jpg"), os.path.join(folder, "b.webp"), self.path("browser", "c.jpg")
        noise(size=(64, 48)).save(a, quality=85)
        noise(size=(64, 48), seed=2).save(b, quality=80)
        noise(size=(40, 30), seed=3).save(c, quality=85)
        for path in (a, b, c):
            self.assertTrue(self.mr._bare_jpeg_or_webp(path), path)
        with stat:
            self.assertIn("cleaned: 2 — errors: 0", self.mr.clean_directory(folder, False))
            self.assertIn("Cleaned copy saved", self.mr.ib_delete_metadata(c)[1])
            self.opts.mr_output_mode = self.mr.MODE_COPY
            self.assertIn("cleaned: 2 — errors: 0", self.mr.clean_directory(folder, False))
            noise(size=(32, 24), seed=4).save(a, quality=85)  # another picture, still bare
            self.assertIn("cleaned: 2 — errors: 0", self.mr.clean_directory(folder, False))
            self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
            self.assertIn("cleaned: 4 — errors: 0", self.mr.clean_directory(folder, False))
            self.assertIs(self.mr.strip_file(b, b), not file_ids)  # False: left as it is
        out = self.mr._extension_dir()
        for path, size in ((os.path.join(out, "a.jpg"), (64, 48)), (os.path.join(out, "b.webp"), (64, 48)),
                           (os.path.join(out, "c.jpg"), (40, 30)), (os.path.join(folder, "a_clean.jpg"), (32, 24)),
                           (os.path.join(folder, "b_clean.webp"), (64, 48)), (a, (32, 24)), (b, (64, 48))):
            with self.subTest(path):
                self.assertTrue(os.path.isfile(path) and os.path.getsize(path) > 0, "empty or missing")
                with Image.open(path) as im:
                    im.load()
                    self.assertEqual(im.size, size)

    def test_clean_copies_of_a_bare_jpeg_or_webp_are_written(self):
        self.bare_copies_are_written(contextlib.nullcontext())

    def test_clean_copies_of_a_bare_jpeg_or_webp_are_written_on_a_drive_without_file_ids(self):
        # A drive that reports no file ids (st_ino 0) made any two of its files look like one: a
        # JPEG or WEBP holding nothing but the image was "left as it is" instead of written, so its
        # copy in the dedicated folder was an empty file under a summary without errors, and in
        # copy mode an older copy was never brought up to date.
        self.bare_copies_are_written(no_file_ids(), file_ids=False)

    def test_on_a_drive_without_file_ids_only_an_image_rewritten_in_place_keeps_its_date(self):
        # There any two files compared as one: a new clean copy got the date (and on Windows the
        # Hidden flag) of its original, as if it had replaced it.
        folder = os.path.dirname(self.path("drive", "a.png"))
        src = os.path.join(folder, "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        old = 978307200  # 2001-01-01
        os.utime(src, (old, old))
        with no_file_ids():
            self.assertIn("cleaned: 1 — errors: 0", self.mr.clean_directory(folder, False))
            copy_time = os.path.getmtime(os.path.join(self.mr._extension_dir(), "a.png"))
            self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
            self.assertIn("cleaned: 1 — errors: 0", self.mr.clean_directory(folder, False))
        self.assertGreater(copy_time, old + 86400)
        self.assertNoSecret(src)
        self.assertEqual(int(os.path.getmtime(src)), old)

    def test_on_a_drive_without_file_ids_an_image_rewritten_through_a_file_symlink_keeps_its_date(self):
        # There the link and the file it points to were compared by their unresolved paths: the
        # image got the time of the cleaning as its date (and on Windows lost its Hidden flag).
        target = self.path("drive", "library", "a.png")
        gradient().save(target, pnginfo=png_info(parameters=SECRET))
        link = self.file_link(target, self.path("drive", "favorites", "a.png"))
        old = 978307200  # 2001-01-01
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        with no_file_ids():
            os.utime(target, (old, old))
            self.assertIn("cleaned: 1 — errors: 0", self.mr.clean_directory(os.path.dirname(link), False))
            self.assertNoSecret(target)
            self.assertEqual(int(os.path.getmtime(target)), old)
            gradient().save(target, pnginfo=png_info(parameters=SECRET))
            os.utime(target, (old, old))
            self.assertIn("Done.", self.mr.ib_delete_metadata(link)[1])
        self.assertTrue(os.path.islink(link))
        self.assertNoSecret(target)
        self.assertEqual(int(os.path.getmtime(target)), old)

    def test_a_clean_copy_that_was_not_written_is_an_error(self):
        # Safety net: a cleaning that writes nothing must never leave its empty temporary file as
        # the clean copy, nor count a copy that is not there as cleaned.
        folder = os.path.dirname(self.path("never", "a.png"))
        src = os.path.join(folder, "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        with mock.patch.object(self.mr, "strip_file", lambda *args, **kwargs: False):
            self.assertIn("cleaned: 0 — errors: 1", self.mr.clean_directory(folder, False))
            self.assertIn("Error", self.mr.ib_delete_metadata(src)[1])
            self.assertIn("Error", self.mr.clean_single(src)[0])
            with contextlib.redirect_stdout(io.StringIO()) as console:  # its summary names only "a.png"
                self.assertIn("cleaned: 0 — errors: 1", self.mr.clean_batch([src])[0])
            self.assertIn("[Metadata Removal] Batch Process: ERROR on a.png", console.getvalue())
            self.opts.mr_output_mode = self.mr.MODE_COPY
            self.assertIn("cleaned: 0 — errors: 1", self.mr.clean_directory(folder, False))
            self.assertIn("Error", self.mr.ib_delete_metadata(src)[1])
        out = self.mr._extension_dir()
        self.assertEqual(files_in(out) if os.path.isdir(out) else [], [])
        self.assertEqual(os.listdir(folder), ["a.png"])

    def test_every_failed_file_is_named_with_its_folder(self):
        # A file that fails keeps its prompt (overwrite mode): the console said only "22
        # error(s)", the report listed 20 bare names (the same grid-0000.png of every date
        # folder) and the other files not at all, so they could not be found.
        buf = io.BytesIO()
        noise(size=(64, 64)).save(buf, format="PNG", pnginfo=png_info(parameters=SECRET))
        broken = buf.getvalue()[:buf.getvalue().index(b"IDAT") + 200]  # an interrupted save
        failed = []
        for day in ("2026-09-01", "2026-09-02"):
            for n in range(11):
                failed.append(self.path("grids", day, f"grid-{n:04d}.png"))
                with open(failed[-1], "wb") as fh:
                    fh.write(broken)
        gradient().save(self.path("grids", "good.png"), pnginfo=png_info(parameters=SECRET))
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        console = io.StringIO()
        with contextlib.redirect_stdout(console):
            report = self.mr.clean_directory(os.path.join(self.tmp, "grids"), True)
        self.assertIn("Images found: 23 — cleaned: 1 — errors: 22", report)
        for path in failed:
            self.assertIn(path, console.getvalue())
            self.assertIn(SECRET_B, raw(path))
        # The report names 20 of them, in the order the disk lists them (not by name on Linux).
        named = [path for path in failed
                 if f"<code>{html.escape(os.path.relpath(path, os.path.join(self.tmp, 'grids')))}</code>" in report]
        self.assertEqual(len(named), 20)
        self.assertIn("… and 2 more", report)
        # A name the console cannot show does not stop the run.
        odd = self.path("grids-猫", "a.png")
        with open(odd, "wb") as fh:
            fh.write(broken)
        with cp1252_console():
            self.assertIn("errors: 1", self.mr.clean_directory(os.path.dirname(odd), False))

    def test_every_image_with_other_hard_links_is_named_with_its_folder(self):
        # The other names (hard links) of an image overwritten clean still hold its prompt: the
        # report listed 20 bare names (the same grid-0000.png of every date folder) and the
        # console none, so the images whose other names keep the prompt could not be found.
        days = [f"2026-09-{d:02d}" for d in range(1, 23)]
        for n, day in enumerate(days):
            src = self.path("grids", day, "grid-0000.png")
            gradient().save(src, pnginfo=png_info(parameters=SECRET))
            try:
                os.link(src, self.path("favorites", f"{n}.png"))
            except (AttributeError, NotImplementedError, OSError) as e:
                self.skipTest(f"cannot make a hard link here: {e}")
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        console = io.StringIO()
        with contextlib.redirect_stdout(console):
            report = self.mr.clean_directory(os.path.join(self.tmp, "grids"), True)
        self.assertIn(f"cleaned: {len(days)} — errors: 0", report)
        for day in days:  # also the ones past the 20 the summary shows
            self.assertIn(os.path.join(self.tmp, "grids", day, "grid-0000.png"), console.getvalue())
        self.assertIn(f"<code>{html.escape(os.path.join(days[0], 'grid-0000.png'))}</code>", report)
        self.assertIn("(all listed in the console)", report)
        # The Image Browser button cleans one image: its name alone, never the whole path.
        one = self.path("lib", "one.png")
        gradient().save(one, pnginfo=png_info(parameters=SECRET))
        os.link(one, self.path("favorites", "one.png"))
        _, status = self.mr.ib_delete_metadata(one)
        self.assertIn("<code>one.png</code></li>", status)
        self.assertNotIn(os.path.dirname(one), status)

    def test_every_file_left_with_the_prompt_is_named_with_its_folder(self):
        # The images that still hold metadata, the .txt files with the prompt, the images in a
        # format it cannot clean and the copies holding metadata were named by file name alone
        # (the same grid-0000.png of every date folder), 20 at most, and the console named none:
        # the files that keep the prompt could not be found.
        days = [f"2026-09-{d:02d}" for d in range(1, 23)]
        info = f"{SECRET}\nSteps: 20, Sampler: Euler a, Seed: 1"
        for day in days:
            stealth(gradient("RGBA", (64, 64)), SECRET).save(self.path("grids", day, "grid-0000.png"))
            gradient().save(self.path("grids", day, "00000-1.png"), pnginfo=png_info(parameters=info))
            with open(self.path("grids", day, "00000-1.txt"), "w", encoding="utf8") as fh:
                fh.write(f"{info}\n")  # as the web UI's save_txt writes it
            with open(self.path("grids", day, "grid-0001.avif"), "wb") as fh:
                fh.write(b"never decoded " + SECRET_B)
        top = os.path.join(self.tmp, "grids")
        names = ("grid-0000.png", "00000-1.txt", "grid-0001.avif")
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        console = io.StringIO()
        with contextlib.redirect_stdout(console):
            report = self.mr.clean_directory(top, True)
        self.assertIn(f"cleaned: {2 * len(days)} — errors: 0", report)
        for day in days:  # also the ones past the 20 the summary shows
            for name in names:
                self.assertIn(os.path.join(top, day, name), console.getvalue())
        for name in names:
            self.assertIn(f"<code>{html.escape(os.path.join(days[0], name))}</code>", report)
            self.assertEqual(report.count(f"{name}</code>"), 20, name)
        self.assertEqual(report.count("(all listed in the console)"), 3)
        # Dedicated-folder mode: the copy that still holds metadata lies outside the scanned
        # folder, so it is named with its full path.
        self.opts.mr_output_mode = self.mr.MODE_FOLDER
        report = self.mr.clean_directory(os.path.join(top, days[0]), False)
        self.assertIn(html.escape(os.path.join(self.mr._extension_dir(), "grid-0000.png")), report)
        # Copy mode: copies without their original that hold metadata, in any subfolder.
        self.opts.mr_output_mode = self.mr.MODE_COPY
        for day in days[:2]:
            gradient().save(self.path("copies", day, "x_clean.png"), pnginfo=png_info(parameters=SECRET))
            with open(self.path("copies", day, "y.avif"), "wb") as fh:
                fh.write(b"never decoded")
        console = io.StringIO()
        with contextlib.redirect_stdout(console):
            report = self.mr.clean_directory(os.path.join(self.tmp, "copies"), True)  # nothing to clean
        for day in days[:2]:
            for name in ("x_clean.png", "y.avif"):
                self.assertIn(f"<code>{html.escape(os.path.join(day, name))}</code>", report)
                self.assertIn(os.path.join(self.tmp, "copies", day, name), console.getvalue())
        # With images to clean next to them, the full summary names them with their folder too.
        for day in days[:2]:
            gradient().save(self.path("copies", day, "z.png"), pnginfo=png_info(parameters=SECRET))
        with contextlib.redirect_stdout(io.StringIO()):
            report = self.mr.clean_directory(os.path.join(self.tmp, "copies"), True)
        self.assertIn("cleaned: 2 — errors: 0", report)
        for day in days[:2]:
            for name in ("x_clean.png", "y.avif"):
                self.assertIn(f"<code>{html.escape(os.path.join(day, name))}</code>", report)
        # The buttons that clean one image still name it alone.
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        _, status = self.mr.ib_delete_metadata(os.path.join(top, days[0], "grid-0000.png"))
        self.assertIn("<code>grid-0000.png</code></li>", status)
        self.assertNotIn(days[0], status)

    def test_missing_and_empty_input(self):
        self.assertIn("Please enter", self.mr.clean_directory("", False))
        self.assertIn("not found", self.mr.clean_directory(os.path.join(self.tmp, "nope"), False))

    def test_drive_root_with_subfolders_is_refused(self):
        root = os.path.abspath(os.sep)  # the real root of the drive the tests run from
        # Were the refusal broken, this fails at once instead of walking the whole drive (and
        # copying every image found into the images root).
        scan = mock.patch.object(self.mr, "_collect_folder_files", side_effect=AssertionError("drive scanned"))
        with scan:
            for mode in (self.mr.MODE_FOLDER, self.mr.MODE_COPY, self.mr.MODE_OVERWRITE):
                self.opts.mr_output_mode = mode
                with self.subTest(mode=mode):
                    self.assertIn("Refusing", self.mr.clean_directory(root, True))

    @unittest.skipUnless(os.name == "nt", "drive letters exist on Windows only")
    def test_bare_drive_letter_with_subfolders_is_refused(self):
        # "F:" names the process's current folder on drive F:, not its root: typed with the web
        # UI's own drive letter it scanned (and in overwrite mode rewrote) the whole install
        # folder, its linked output folders included, instead of being refused like "F:\".
        card = self.path("install", "html", "card.png")
        gradient().save(card, pnginfo=png_info(parameters=SECRET))
        before = raw(card)
        old_cwd = os.getcwd()
        os.chdir(os.path.join(self.tmp, "install"))  # the web UI runs from its install folder
        self.addCleanup(os.chdir, old_cwd)  # before the temp folder is removed
        inside, real_collect = self.mr._canon(self.tmp), self.mr._collect_folder_files

        def collect(folder, *args, **kwargs):  # a test never scans a real drive
            if not self.mr._is_within(self.mr._canon(folder), inside):
                raise AssertionError(f"scanned outside the test folder: {folder}")
            return real_collect(folder, *args, **kwargs)

        drive = os.path.splitdrive(os.getcwd())[0]
        with mock.patch.object(self.mr, "_collect_folder_files", collect):
            for mode in (self.mr.MODE_OVERWRITE, self.mr.MODE_FOLDER, self.mr.MODE_COPY):
                self.opts.mr_output_mode = mode
                for typed in (drive, drive.lower(), drive + "."):
                    with self.subTest(mode=mode, typed=typed):
                        self.assertIn("Refusing", self.mr.clean_directory(typed, True))
        self.assertEqual(raw(card), before)
        self.assertFalse(os.path.exists(os.path.join(self.root, "Metadata Removal")))

    @unittest.skipUnless(os.name == "nt", "drive letters exist on Windows only")
    def test_drive_letter_with_a_folder_name_is_read_from_the_drive_root(self):
        # "F:photos" names "photos" inside the process's current folder on drive F: (for the web
        # UI's own drive, its install folder), so it is read from the drive root: the folder
        # "photos" right below the root of F:.
        target = self.path("album", "a.png")
        old_cwd = os.getcwd()
        install = os.path.dirname(self.path("install", "x"))
        os.chdir(install)  # the web UI runs from its install folder, on the same drive
        self.addCleanup(os.chdir, old_cwd)  # before the temp folder is removed
        drive, rest = os.path.splitdrive(os.path.dirname(target))
        rest = rest.lstrip("\\/")  # "F:<folder>" without a backslash after the drive letter
        # The same name read from the current folder: a different folder, with its own prompt.
        decoy = os.path.join(install, rest, "a.png")
        os.makedirs(os.path.dirname(decoy))
        gradient().save(decoy, pnginfo=png_info(parameters=SECRET))
        before = raw(decoy)
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        for typed in (drive + rest, drive.lower() + rest, drive + rest.replace("\\", "/")):
            for recursive in (False, True):
                with self.subTest(typed=typed, recursive=recursive):
                    gradient().save(target, pnginfo=png_info(parameters=SECRET))
                    with contextlib.redirect_stdout(io.StringIO()):
                        report = self.mr.clean_directory(typed, recursive)
                    self.assertIn("cleaned: 1", report)
                    self.assertNoSecret(target)
                    self.assertEqual(raw(decoy), before)

    @unittest.skipUnless(os.name == "nt", "UNC paths exist on Windows only")
    def test_network_share_root_with_the_long_path_prefix_is_refused(self):
        # Python 3.10 (AUTOMATIC1111) keeps "\\?\UNC" as the drive of "\\?\UNC\server\share\", so
        # neither its abspath nor its realpath looked like a root, and the whole share was scanned.
        share = "\\\\?\\UNC\\localhost\\" + os.path.splitdrive(os.path.abspath(self.tmp))[0][:1] + "$"
        if not os.path.isdir(share + "\\"):
            self.skipTest("the drive's administrative share is not reachable here")
        scan = mock.patch.object(self.mr, "_collect_folder_files", side_effect=AssertionError("share scanned"))
        with scan:
            for mode in (self.mr.MODE_OVERWRITE, self.mr.MODE_FOLDER, self.mr.MODE_COPY):
                self.opts.mr_output_mode = mode
                for typed in (share + "\\", share):
                    with self.subTest(mode=mode, typed=typed):
                        self.assertIn("Refusing", self.mr.clean_directory(typed, True))
        self.assertFalse(os.path.exists(os.path.join(self.root, "Metadata Removal")))

    def test_folder_whose_real_path_cannot_be_resolved_gives_a_message(self):
        # e.g. "\\?\GLOBALROOT\Device\HarddiskVolume3\" on Python 3.13: os.path.realpath raises
        # OSError(9), which reached Gradio as a generic error instead of a message.
        folder = self.path("photos", "a.png")
        gradient().save(folder, pnginfo=png_info(parameters=SECRET))
        with mock.patch.object(self.mr.os.path, "realpath", side_effect=OSError(9, "The handle is invalid")):
            report = self.mr.clean_directory(os.path.dirname(folder), True)
        self.assertIn("Cannot read the directory", report)
        self.assertIn(SECRET_B, raw(folder))

    def test_folder_name_cannot_escape_images_root(self):
        self.opts.mr_folder_name = os.path.join("..", "..", "escaped")
        out = self.mr._extension_dir()
        root = os.path.realpath(self.root)
        self.assertEqual(os.path.commonpath([os.path.realpath(out), root]), root)

    def test_dedicated_folder_moved_to_another_disk_through_a_link_is_used(self):
        # The user moved the dedicated folder elsewhere and left a junction (or a symlink) with its
        # name in the images root: with a name of his own in Settings it was ignored without a
        # word, the copies went to a new "Metadata Removal" folder and a scan of the images root
        # cleaned the old copies again into it. The default name followed the link.
        src = self.path("outputs", "txt2img-images", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        for n, name in enumerate(("Clean", "Metadata Removal")):
            with self.subTest(name=name):
                self.opts.mr_folder_name = name
                moved = os.path.dirname(self.path(f"other-disk-{n}", "x"))
                gradient().save(os.path.join(moved, "old.png"))  # a copy made before the move
                dir_link(self, moved, os.path.join(self.root, name))
                self.assertEqual(os.path.realpath(self.mr._extension_dir()), os.path.realpath(moved))
                self.mr.ib_delete_metadata(src)
                self.assertNoSecret(os.path.join(moved, "a.png"))
                report = self.mr.clean_directory(self.root, True)
                self.assertIn("Images found: 1 —", report)  # the copies behind the link are skipped
                self.assertEqual(files_in(moved), ["a.png", "old.png", "txt2img-images/a.png"])
                self.assertEqual(sorted(os.listdir(self.root)), sorted([name, "txt2img-images"]))
                remove_link(os.path.join(self.root, name))

    def system_temp(self):
        """Point the temp folder of tempfile at a folder of this test (the fallback of uploads)."""
        folder = os.path.join(self.tmp, "system-temp")
        os.makedirs(folder)
        patcher = mock.patch.object(tempfile, "tempdir", folder)
        patcher.start()
        self.addCleanup(patcher.stop)
        return folder

    def test_folder_name_with_a_space_before_a_separator(self):
        # "Metadata Removal /" kept a trailing space ("Metadata Removal "): every write failed.
        self.system_temp()
        self.opts.mr_folder_name = "Metadata Removal /"
        self.assertEqual(os.path.basename(self.mr._extension_dir()), "Metadata Removal")

    @unittest.skipUnless(os.name == "nt", "these names are valid folder names on Linux/macOS")
    def test_folder_name_windows_cannot_create_falls_back_to_the_default(self):
        # Such a name made every Batch from Directory file and Image Browser click fail, and
        # sent every upload to a new temporary folder outside the images root.
        temp = self.system_temp()
        for name in ("AI:clean", "clean?", "a|b", 'x"y', "x<y", "st*r", "x\x01y", "NUL", "nul.txt",
                     "CON", "com1", "LPT9.png", "Metadata Removal.", "...", " . "):
            self.opts.mr_folder_name = name
            self.assertEqual(os.path.basename(self.mr._extension_dir()), "Metadata Removal", repr(name))
        self.opts.mr_folder_name = "AI:clean"
        out = self.mr._extension_dir()
        upload = self.path("upload", "photo.png")
        gradient().save(upload, pnginfo=png_info(parameters=SECRET))
        _, _, download = self.mr.clean_single(upload)
        self.assertEqual(download.get("value"), os.path.join(out, "photo.png"))
        folder = self.make_folder()
        self.assertIn("cleaned: 3 — errors: 0", self.mr.clean_directory(folder, True))
        _, status = self.mr.ib_delete_metadata(os.path.join(folder, "a.png"))
        self.assertIn("Done.", status)
        self.assertNoSecret(os.path.join(out, "a.png"))
        self.assertEqual(os.listdir(temp), [])
        for name in ("My Clean Images", "v1.5 clean", "Pulite è ok", "COM10", "CONSOLE"):
            self.opts.mr_folder_name = name
            self.assertEqual(os.path.basename(self.mr._extension_dir()), name)
        # Trailing dots and spaces are dropped (Windows would drop them from the folder it
        # creates), the rest of the name is kept, as the README says: not the default name.
        for name, kept in (("Clean.", "Clean"), ("Clean. .", "Clean"), ("v1.5 clean..", "v1.5 clean")):
            self.opts.mr_folder_name = name
            self.assertEqual(os.path.basename(self.mr._extension_dir()), kept, repr(name))

    def test_folder_name_too_long_or_taken_by_a_file_falls_back_to_the_default(self):
        # A name longer than a folder name can be (e.g. a prompt pasted into the box by mistake),
        # or the name of a file already in the images root (e.g. a "notes.txt" the user put there),
        # made every Batch from Directory file and Image Browser click fail, and sent every upload
        # to a temporary folder.
        temp = self.system_temp()
        with open(os.path.join(self.root, "notes.txt"), "w", encoding="utf8") as fh:
            fh.write("Steps: 20")
        for name in ("x" * 256, "a prompt, " * 30, "😀" * 128, "notes.txt"):
            with self.subTest(name=name[:12]):
                self.opts.mr_folder_name = name
                self.assertEqual(os.path.basename(self.mr._extension_dir()), "Metadata Removal")
        for name in ("x" * 255, "😀" * 63, "notes"):  # a name that fits stays as it is
            self.opts.mr_folder_name = name
            self.assertEqual(os.path.basename(self.mr._extension_dir()), name)
        out = os.path.join(self.root, "Metadata Removal")
        for name in ("x" * 300, "notes.txt"):
            with self.subTest(name=name[:12]):
                self.opts.mr_folder_name = name
                upload = self.path("upload", "photo.png")
                gradient().save(upload, pnginfo=png_info(parameters=SECRET))
                _, _, download = self.mr.clean_single(upload)
                self.assertEqual(download.get("value"), os.path.join(out, "photo.png"))
                folder = self.make_folder()
                self.assertIn("cleaned: 3 — errors: 0", self.mr.clean_directory(folder, True))
                _, status = self.mr.ib_delete_metadata(os.path.join(folder, "a.png"))
                self.assertIn("Done.", status)
                self.assertNoSecret(os.path.join(out, "a.png"))
                self.assertEqual(os.listdir(temp), [])
                shutil.rmtree(out)
                shutil.rmtree(os.path.dirname(upload))
                shutil.rmtree(folder)
        self.assertEqual(sorted(os.listdir(self.root)), ["notes.txt"])

    def test_folder_name_length_off_windows_is_counted_without_an_error(self):
        # Linux and macOS count the name in UTF-8 bytes. A lone surrogate in it (half an emoji
        # pasted, a value sent through the API) raised UnicodeEncodeError there, out of every tool
        # that saves into the dedicated folder, instead of a folder or the temporary fallback.
        temp = self.system_temp()

        def kept(name):
            self.opts.mr_folder_name = name
            with mock.patch.object(os, "name", "posix"):
                return os.path.basename(self.mr._extension_dir())

        for name in ("x" * 256, "中" * 86):  # 256 and 258 bytes
            self.assertEqual(kept(name), "Metadata Removal")
        for name in ("x" * 255, "中" * 85, "abc\ud83d", "abc\udc80"):
            self.assertEqual(kept(name), name)
        self.opts.mr_folder_name = "abc\ud83d"
        with mock.patch.object(os, "name", "posix"):
            out = self.mr._ensure_output_dir()
        self.assertTrue(os.path.isdir(out))
        self.assertIn(os.path.dirname(out), (self.root, temp))

    # The dedicated folder lies inside the images root: scanning the root must skip it.
    def rerun_through(self, typed):
        """Two recursive runs on the images root typed as `typed`: the second report."""
        gradient().save(self.path("outputs", "txt2img-images", "a.png"), pnginfo=png_info(parameters=SECRET))
        self.mr.clean_directory(typed, True)
        return self.mr.clean_directory(typed, True)

    @unittest.skipUnless(os.name == "nt", "drive letters exist on Windows only")
    def test_dedicated_folder_skipped_when_the_root_is_typed_in_another_case(self):
        # The skip compared the typed path with the resolved one letter by letter: with a
        # lowercase drive letter every run cleaned the earlier copies again (1, 2, 4, ... images).
        real = os.path.realpath(self.root)
        second = self.rerun_through(real[0].swapcase() + real[1:])
        self.assertIn("Images found: 1 —", second)
        self.assertFalse(os.path.exists(os.path.join(self.root, "Metadata Removal", "Metadata Removal")))

    @contextlib.contextmanager
    def macos_paths(self):
        """os.path as on macOS, whose usual volume ignores letter case like this one: normcase
        keeps the case, and realpath keeps the case each folder is typed in (there are no links
        in the tests that use it)."""
        abspath = os.path.abspath
        with mock.patch.object(os.path, "normcase", os.fspath), \
                mock.patch.object(os.path, "realpath", lambda path, *a, **k: abspath(path)):
            yield

    def test_dedicated_folder_skipped_in_another_letter_case_on_macos(self):
        # There the resolved path keeps the letter case as typed: the images root, the scanned
        # folder or the folder name in Settings typed in another case than on disk missed the
        # skip, and every run copied the earlier copies once more, one folder level deeper.
        real = os.path.realpath(self.root)
        typed = os.path.join(os.path.dirname(real), os.path.basename(real).swapcase())
        if not os.path.isdir(typed):
            self.skipTest("this volume tells letter cases apart")
        self.opts.outdir_samples = real  # only the letter case differs from the paths typed below
        out = os.path.join(self.root, "Metadata Removal")
        with self.macos_paths():
            second = self.rerun_through(typed)
        self.assertIn("Images found: 1 —", second)
        self.assertEqual(files_in(out), ["txt2img-images/a.png"])
        self.opts.mr_folder_name = "metadata removal"  # on disk: "Metadata Removal"
        with self.macos_paths():
            reports = [self.mr.clean_directory(real, True) for _ in range(2)]
            inside = self.mr.clean_directory(os.path.join(real, "METADATA REMOVAL"), True)
        for report in reports:
            self.assertIn("Images found: 1 —", report)
        self.assertIn("inside the dedicated folder", inside)  # it was cleaned onto itself
        self.assertEqual(files_in(out), ["txt2img-images/a.png"])
        # Only the dedicated folder left under the scanned root: the summary says why.
        os.remove(self.path("outputs", "txt2img-images", "a.png"))
        with self.macos_paths():
            self.assertIn("inside it is skipped", self.mr.clean_directory(typed, True))

    def test_dedicated_folder_skipped_when_the_root_is_reached_through_a_link(self):
        link = dir_link(self, self.root, os.path.join(self.tmp, "root-link"))
        second = self.rerun_through(link)
        self.assertIn("Images found: 1 —", second)
        self.assertFalse(os.path.exists(os.path.join(self.root, "Metadata Removal", "Metadata Removal")))

    @unittest.skipUnless(os.name == "nt", "the long-path prefix exists on Windows only")
    def test_dedicated_folder_skipped_when_the_root_is_typed_with_the_long_path_prefix(self):
        # \\?\D:\...\outputs: its resolved path kept the prefix, the dedicated folder's had none,
        # and every run cleaned the earlier copies again, one "Metadata Removal" level deeper
        # (1, 2, 3, ... images found).
        real = os.path.realpath(self.root)
        for prefix in ("\\\\?\\", "\\\\.\\"):
            with self.subTest(prefix=prefix):
                shutil.rmtree(os.path.join(self.root, "Metadata Removal"), True)
                typed = prefix + real
                reports = [self.rerun_through(typed), self.mr.clean_directory(typed, True)]
                for report in reports:
                    self.assertIn("Images found: 1 —", report)
                self.assertEqual(files_in(os.path.join(self.root, "Metadata Removal")), ["txt2img-images/a.png"])
                # A folder inside the dedicated one, typed so, is still refused.
                inside = self.mr.clean_directory(prefix + os.path.join(real, "Metadata Removal"), True)
                self.assertIn("inside the dedicated folder", inside)
        # A network share typed so (no share is reached here: the path is not resolved).
        with mock.patch.object(os.path, "realpath", lambda path, *a, **k: path):
            self.assertEqual(self.mr._canon("\\\\?\\UNC\\server\\share\\Images"), "\\\\server\\share\\images")

    def check_root_typed_as_another_path(self, typed):
        """`typed` leads to the images root by a path that does not resolve to the local one."""
        out = os.path.join(self.root, "Metadata Removal")
        reports = [self.rerun_through(typed), self.mr.clean_directory(typed, True)]
        for report in reports:
            self.assertIn("Images found: 1 —", report)
        self.assertEqual(files_in(out), ["txt2img-images/a.png"])
        self.assertIn("inside the dedicated folder", self.mr.clean_directory(os.path.join(typed, "Metadata Removal"), True))
        _, status = self.mr.ib_delete_metadata(os.path.join(typed, "Metadata Removal", "txt2img-images", "a.png"))
        self.assertIn("already in the dedicated folder", status)
        self.assertEqual(files_in(out), ["txt2img-images/a.png"])
        os.remove(self.path("outputs", "txt2img-images", "a.png"))
        self.assertIn("inside it is skipped", self.mr.clean_directory(typed, True))

    def test_dedicated_folder_skipped_when_the_root_is_typed_as_a_path_resolved_elsewhere(self):
        # A network path to this PC (\\localhost\C$\..., \\PC-NAME\share\...) is not resolved to
        # the local path: the dedicated folder was not skipped and every run copied the earlier
        # copies once more, one "Metadata Removal" level deeper (1, 2, 3, ... images found), and
        # it was not seen as the dedicated folder either. Here the alias is a path _canon gives
        # another value for, as it does for such a network path; the folder on disk is the same.
        real_canon, mark = self.mr._canon, os.sep + "." + os.sep
        typed = os.path.join(os.path.dirname(self.root), ".", os.path.basename(self.root))

        def network_canon(path):
            return (os.sep * 2 + "host" + os.sep + "share" + real_canon(path)) if mark in path else real_canon(path)

        with mock.patch.object(self.mr, "_canon", network_canon):
            self.assertNotEqual(network_canon(typed), real_canon(self.root))
            self.check_root_typed_as_another_path(typed)

    @unittest.skipUnless(os.name == "nt", "UNC paths exist on Windows only")
    def test_dedicated_folder_skipped_when_the_root_is_typed_as_a_network_path_to_this_pc(self):
        real = os.path.realpath(self.root)
        drive, rest = os.path.splitdrive(real)
        typed = "\\\\localhost\\" + drive[:1] + "$" + rest
        if not os.path.isdir(typed):
            self.skipTest("the drive's administrative share is not reachable here")
        self.assertNotEqual(self.mr._canon(typed), self.mr._canon(real))
        self.check_root_typed_as_another_path(typed)

    def test_summary_names_the_folder_and_structure_the_run_used(self):
        # The summary read the Settings again when the run ended: the dedicated folder renamed (or
        # the subfolder structure turned off) during a long run named a folder that did not exist,
        # while every copy was saved in the folder read at the start, with its subfolders.
        album = os.path.dirname(self.path("album", "d1", "x"))
        for i in range(3):
            gradient().save(os.path.join(album, f"{i}.png"), pnginfo=png_info(parameters=SECRET))
        real_strip, calls = self.mr.strip_file, []

        def strip_then_change_settings(*args, **kwargs):
            calls.append(args[0])
            if len(calls) == 1:  # Settings applied while the run goes on
                self.opts.mr_folder_name = "Other Name"
                self.opts.mr_preserve_structure = False
            return real_strip(*args, **kwargs)

        out = os.path.join(self.root, "Metadata Removal")
        with mock.patch.object(self.mr, "strip_file", strip_then_change_settings):
            report = self.mr.clean_directory(os.path.dirname(album), True)
        self.assertEqual(files_in(out), ["d1/0.png", "d1/1.png", "d1/2.png"])
        self.assertIn(f"Saved in <code>{html.escape(out)}</code> (subfolder structure preserved).", report)
        self.assertNotIn("Other Name", report)
        # The Image Browser button names the folder it saved in, too.
        self.opts.mr_folder_name, self.opts.mr_preserve_structure = "Metadata Removal", True
        calls.clear()
        with mock.patch.object(self.mr, "strip_file", strip_then_change_settings):
            _, status = self.mr.ib_delete_metadata(os.path.join(album, "0.png"))
        self.assertIn(f"Cleaned copy saved in <code>{html.escape(out)}</code> as <code>0.png</code>", status)
        self.assertNoSecret(os.path.join(out, "0.png"))

    def test_folder_renamed_during_the_scan_gets_no_copies_of_its_copies(self):
        # The dedicated folder skipped by the scan was read before it, the one written into after
        # it: renamed in Settings while a large folder was scanned, to an older dedicated folder
        # inside the chosen one, the run copied that folder's clean copies into itself
        # ("Old copies/Old copies/...", "a_1.png"). The structure setting is read at the start too.
        gradient().save(os.path.join(os.path.dirname(self.path("outputs", "txt2img-images", "x")), "a.png"),
                        pnginfo=png_info(parameters=SECRET))
        old = os.path.dirname(self.path("outputs", "Old copies", "txt2img-images", "x"))
        gradient().save(os.path.join(old, "a.png"))
        before = files_in(os.path.join(self.root, "Old copies"))
        real_collect = self.mr._collect_folder_files

        def collect_then_change_settings(*args, **kwargs):
            found = real_collect(*args, **kwargs)
            self.opts.mr_folder_name = "Old copies"  # Settings applied while the folder is scanned
            self.opts.mr_preserve_structure = False
            return found

        out = os.path.join(self.root, "Metadata Removal")
        with mock.patch.object(self.mr, "_collect_folder_files", collect_then_change_settings):
            report = self.mr.clean_directory(self.root, True)
        self.assertEqual(files_in(os.path.join(self.root, "Old copies")), before)
        self.assertEqual(files_in(out), ["Old copies/txt2img-images/a.png", "txt2img-images/a.png"])
        self.assertNoSecret(os.path.join(out, "txt2img-images", "a.png"))
        self.assertIn(f"Saved in <code>{html.escape(out)}</code> (subfolder structure preserved).", report)

    def test_copy_made_by_the_image_browser_during_a_run_is_not_called_an_image_of_the_user(self):
        # Copy mode: an Image Browser click on an image of the folder while Batch from Directory
        # cleans it made a correct clean copy, then the run reported for that image "its clean
        # copy would replace b_clean.png, an image this extension did not make": the copy was
        # born after the folder was scanned, so its name was not known. A file born so that
        # holds metadata of its own is still left as it is.
        self.opts.mr_output_mode = self.mr.MODE_COPY
        folder = os.path.dirname(self.path("album", "x"))
        for case in ("ib", "user"):
            with self.subTest(case=case):
                for name in os.listdir(folder):
                    os.remove(os.path.join(folder, name))
                for name in ("a.png", "b.png"):
                    gradient().save(os.path.join(folder, name), pnginfo=png_info(parameters=SECRET))
                real_strip, calls = self.mr.strip_file, []

                def strip_then_click(src, *args, **kwargs):
                    calls.append(src)
                    if len(calls) == 1:  # meanwhile, on the image the run has not reached yet
                        other = os.path.join(folder, "b.png" if os.path.basename(src) == "a.png" else "a.png")
                        if case == "ib":
                            self.assertIn("Clean copy saved", self.mr.ib_delete_metadata(other)[1])
                        else:  # the user's own image put there under that name
                            stem, ext = os.path.splitext(other)
                            shutil.copyfile(other, f"{stem}_clean{ext}")
                    return real_strip(src, *args, **kwargs)

                with mock.patch.object(self.mr, "strip_file", strip_then_click):
                    report = self.mr.clean_directory(folder, False)
                if case == "ib":
                    self.assertIn("cleaned: 2 — errors: 0", report)
                    self.assertNotIn("did not make", report)
                    for name in ("a_clean.png", "b_clean.png"):
                        self.assertNoSecret(os.path.join(folder, name))
                else:
                    self.assertIn("cleaned: 1 — errors: 1", report)
                    self.assertIn("did not make", report)
                    late = [n for n in os.listdir(folder) if n.endswith("_clean.png") and SECRET_B in raw(os.path.join(folder, n))]
                    self.assertEqual(len(late), 1)  # left as it is

    # Re-running Batch from Directory must not pile up identical copies.
    def test_dedicated_folder_rerun_keeps_one_copy_of_each_image(self):
        folder = self.make_folder()
        out = os.path.join(self.root, "Metadata Removal")
        self.mr.clean_directory(folder, True)
        second = self.mr.clean_directory(folder, True)
        self.assertEqual(files_in(out), ["a.png", "b.jpg", "sub/c.png"])  # no a_1.png, b_1.jpg, ...
        self.assertIn("cleaned: 3", second)
        self.assertIn("identical", second)
        self.opts.mr_preserve_structure = False
        self.mr.clean_directory(folder, True)
        self.mr.clean_directory(folder, True)
        self.assertEqual(files_in(out), ["a.png", "b.jpg", "c.png", "sub/c.png"])

    def test_a_copy_compressed_another_way_gets_one_numbered_copy_as_the_docs_say(self):
        # Forge Neo and AUTOMATIC1111 share the images folder in Stability Matrix, and their image
        # libraries compress the same pixels into different bytes: the second one adds a numbered
        # copy, once. The docs said without conditions that no duplicate is added.
        folder = self.path("album", "a.png")
        noise().save(folder, pnginfo=png_info(parameters=SECRET))
        folder, out = os.path.dirname(folder), os.path.join(self.root, "Metadata Removal")
        os.makedirs(out)
        noise().save(os.path.join(out, "a.png"), compress_level=0)  # the other web UI's clean copy
        other = raw(os.path.join(out, "a.png"))
        for _ in range(2):
            self.mr.clean_directory(folder, True)
            self.assertEqual(files_in(out), ["a.png", "a_1.png"])
        self.assertEqual(raw(os.path.join(out, "a.png")), other)
        self.assertNoSecret(os.path.join(out, "a_1.png"))
        found = 0
        for name, text in (("README.md", repo_text("README.md")),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                           ("module docstring", self.mr.__doc__)):
            for block in text_blocks(text):
                block = " ".join(block.replace("\n>", "\n").replace("*", "").split())
                if re.search(r"leaning the same image again (does not add|into the same place)", block):
                    found += 1
                    self.assertRegex(block, r"same bytes.*compress.*Forge Neo and AUTOMATIC1111.*numbered copy", name)
        self.assertEqual(found, 3)

    def test_different_file_with_the_same_name_is_never_replaced(self):
        out = os.path.join(self.root, "Metadata Removal")
        os.makedirs(out)
        noise(seed=9).save(os.path.join(out, "a.png"))
        keep = raw(os.path.join(out, "a.png"))
        noise(seed=1).save(self.path("album", "x", "a.png"), pnginfo=png_info(parameters=SECRET))
        noise(seed=2).save(self.path("album", "y", "a.png"), pnginfo=png_info(parameters=SECRET))
        self.opts.mr_preserve_structure = False
        for _ in range(2):
            self.assertIn("cleaned: 2", self.mr.clean_directory(os.path.join(self.tmp, "album"), True))
        self.assertEqual(files_in(out), ["a.png", "a_1.png", "a_2.png"])  # no temp file left either
        self.assertEqual(raw(os.path.join(out, "a.png")), keep)
        self.assertNoSecret(os.path.join(out, "a_1.png"))
        self.assertNoSecret(os.path.join(out, "a_2.png"))

    # Junctions and directory symlinks inside the scanned folder.
    def test_a_folder_reached_twice_through_a_link_is_cleaned_once(self):
        # E.g. a package's output folder that is a junction into the images folder, both scanned
        # from a common parent: every image was cleaned (a JPEG re-encoded) twice.
        data = os.path.join(self.tmp, "Data")
        gradient().save(self.path("Data", "Images", "Text2Img", "a.jpg"), exif=exif_bytes())
        os.makedirs(os.path.join(data, "Packages", "Forge", "output"))
        dir_link(self, os.path.join(data, "Images", "Text2Img"),
                 os.path.join(data, "Packages", "Forge", "output", "txt2img-images"))
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        with mock.patch.object(self.mr, "strip_file", wraps=self.mr.strip_file) as spy:
            report = self.mr.clean_directory(data, True)
        self.assertIn("Images found: 1 —", report)
        self.assertEqual(spy.call_count, 1)
        self.assertNoSecret(os.path.join(data, "Images", "Text2Img", "a.jpg"))

    def test_a_link_to_a_parent_folder_does_not_loop(self):
        folder = os.path.dirname(self.path("imgs", "x.png"))
        gradient().save(os.path.join(folder, "x.png"), pnginfo=png_info(parameters=SECRET))
        dir_link(self, folder, os.path.join(folder, "loop"))
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        report = self.mr.clean_directory(folder, True)
        self.assertIn("Images found: 1 —", report)  # a junction loop gave 64

    def test_a_link_to_a_folder_above_the_scanned_one_is_not_followed(self):
        # A junction inside the chosen day folder that leads to the folder holding every day: the
        # scan went up through it and cleaned (in overwrite mode rewrote) the images of the other
        # days, outside the chosen folder, under a report without warnings.
        days = os.path.dirname(self.path("txt2img-images", "x"))
        for day, name in (("2026-09-25", "a.png"), ("2026-09-26", "b.png")):
            gradient().save(self.path("txt2img-images", day, name), pnginfo=png_info(parameters=SECRET))
        chosen = os.path.join(days, "2026-09-26")
        other = os.path.join(days, "2026-09-25", "a.png")
        before = raw(other)
        dir_link(self, days, os.path.join(chosen, "up"))
        for mode in (self.mr.MODE_FOLDER, self.mr.MODE_OVERWRITE):
            with self.subTest(mode=mode):
                self.opts.mr_output_mode = mode
                report = self.mr.clean_directory(chosen, True)
                self.assertIn("Images found: 1 —", report)
                self.assertIn("<code>up</code> — a link to a folder that contains the scanned one", report)
                self.assertTrue(raw(other) == before)
        self.assertNoSecret(os.path.join(chosen, "b.png"))
        self.assertEqual(files_in(os.path.join(self.root, "Metadata Removal")), ["b.png"])

    def test_subfolder_behind_a_directory_symlink_is_cleaned(self):
        # os.walk does not enter directory symlinks (usual for output folders on Linux/macOS):
        # their images kept the prompt while the summary looked complete.
        lib = os.path.dirname(self.path("lib", "own.png"))
        gradient().save(os.path.join(lib, "own.png"), pnginfo=png_info(parameters=SECRET))
        real = os.path.dirname(self.path("real", "b.png"))
        gradient().save(os.path.join(real, "b.png"), pnginfo=png_info(parameters=SECRET))
        dir_link(self, real, os.path.join(lib, "linked"), kind="symlink")
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        report = self.mr.clean_directory(lib, True)
        self.assertIn("Images found: 2 —", report)
        self.assertNoSecret(os.path.join(real, "b.png"))
        self.assertNoSecret(os.path.join(lib, "own.png"))

    def test_drive_root_reached_through_a_link_is_refused(self):
        link = dir_link(self, whole_drive(), os.path.join(self.tmp, "whole-drive"))
        scan = mock.patch.object(self.mr, "_collect_folder_files", side_effect=AssertionError("drive scanned"))
        with scan:  # the drive is never walked, whatever happens
            report = self.mr.clean_directory(link, True)
        self.assertIn("Refusing", report)

    def test_link_to_a_whole_drive_inside_the_folder_is_not_scanned(self):
        folder = self.make_folder()
        dir_link(self, whole_drive(), os.path.join(folder, "whole-drive"))
        listed, real_scandir = [], os.scandir

        def guarded_scandir(path="."):
            resolved = os.path.realpath(os.fspath(path))
            if os.path.dirname(resolved) == resolved:  # never list a drive in a test
                listed.append(path)
                raise PermissionError(13, "blocked by the test", path)
            return real_scandir(path)

        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        with mock.patch.object(os, "scandir", guarded_scandir):
            report = self.mr.clean_directory(folder, True)
        self.assertEqual(listed, [])
        self.assertIn("cleaned: 3", report)
        self.assertIn("<code>whole-drive</code> — a link to a whole drive", report)

    def test_link_to_another_whole_drive_is_not_followed(self):
        # The drive of the test above also holds the scanned folder, and a link to a folder that
        # contains it is left out anyway. Here a temp folder passes for the root of another drive.
        folder = self.make_folder()
        far = self.path("other-drive", "pics", "far.png")
        gradient().save(far, pnginfo=png_info(parameters=SECRET))
        before = raw(far)
        drive = os.path.join(self.tmp, "other-drive")
        dir_link(self, drive, os.path.join(folder, "other"))
        real_canon, drive_c = self.mr._canon, self.mr._canon(drive)
        fake_root = "q:\\" if os.name == "nt" else "//"

        def canon(path):
            path = real_canon(path)
            if not self.mr._is_within(path, drive_c):
                return path
            return fake_root + path[len(drive_c):].lstrip(os.sep)

        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        with mock.patch.object(self.mr, "_canon", canon):
            report = self.mr.clean_directory(folder, True)
        self.assertTrue(raw(far) == before, "an image of the other drive was written over")
        self.assertIn("cleaned: 3", report)
        self.assertIn("<code>other</code> — a link to a whole drive", report)

    # Folders that cannot be listed, and images in formats that cannot be cleaned.
    def blocked(self, *folders):
        """os.scandir/os.listdir that fail for these folders like a folder without permission."""
        blocked = {os.path.normcase(os.path.abspath(p)) for p in folders}
        real_scandir, real_listdir = os.scandir, os.listdir

        def check(path):
            if os.path.normcase(os.path.abspath(os.fspath(path))) in blocked:
                raise PermissionError(13, "Access is denied", os.fspath(path))

        def scandir(path="."):
            check(path)
            return real_scandir(path)

        def listdir(path="."):
            check(path)
            return real_listdir(path)

        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.object(os, "scandir", scandir))
        stack.enter_context(mock.patch.object(os, "listdir", listdir))
        return stack

    def test_subfolder_that_cannot_be_read_is_reported(self):
        # os.walk skips such a folder without a word: its images kept the prompt under a
        # blue "errors: 0" summary.
        folder = self.make_folder()
        for mode in (self.mr.MODE_FOLDER, self.mr.MODE_OVERWRITE):
            with self.subTest(mode=mode):
                self.opts.mr_output_mode = mode
                with self.blocked(os.path.join(folder, "sub")):
                    report = self.mr.clean_directory(folder, True)
                self.assertIn("cleaned: 2", report)
                self.assertIn("could not be scanned", report)
                self.assertIn("sub", report)
                self.assertNotIn("#3b82f6", report)  # not the all-good colour
                self.assertIn(SECRET_B, raw(os.path.join(folder, "sub", "c.png")))

    def test_subfolder_that_cannot_be_read_is_reported_when_no_image_is_found(self):
        # Every image behind the folder that cannot be read and none above it: "No supported
        # images found" alone would hide that those images still carry the prompt.
        sub = os.path.dirname(self.path("only-sub", "sub", "c.png"))
        gradient().save(os.path.join(sub, "c.png"), pnginfo=png_info(parameters=SECRET))
        folder = os.path.dirname(sub)
        for mode in (self.mr.MODE_FOLDER, self.mr.MODE_OVERWRITE, self.mr.MODE_COPY):
            with self.subTest(mode=mode):
                self.opts.mr_output_mode = mode
                with self.blocked(sub):
                    report = self.mr.clean_directory(folder, True)
                self.assertIn("No supported images found", report)
                self.assertIn("could not be scanned", report)
                self.assertIn("sub", report.split("could not be scanned", 1)[1])
                self.assertIn(SECRET_B, raw(os.path.join(sub, "c.png")))
        self.assertEqual(os.listdir(sub), ["c.png"])  # no copy made next to it

    def test_a_link_that_cannot_be_listed_does_not_hide_its_real_folder(self):
        # A Windows user profile holds links that refuse to be listed while the folders they
        # point to can be ("Application Data" -> AppData\Roaming; on Italian Windows "Documenti"
        # -> Documents). Such a link counted its folder as scanned before it failed: the real
        # folder was then skipped and its images kept the prompt.
        prof = os.path.join(self.tmp, "prof")
        images = (self.path("prof", "AppData", "Roaming", "a.png"), self.path("prof", "Documents", "b.png"))
        for p in images:
            gradient().save(p, pnginfo=png_info(parameters=SECRET))
        links = (dir_link(self, os.path.join(prof, "AppData", "Roaming"), os.path.join(prof, "Application Data")),
                 dir_link(self, os.path.join(prof, "Documents"), os.path.join(prof, "Documenti")))
        out = os.path.join(self.root, "Metadata Removal")
        for mode, cleaned in ((self.mr.MODE_FOLDER, [os.path.join(out, os.path.relpath(p, prof)) for p in images]),
                              (self.mr.MODE_OVERWRITE, images)):
            with self.subTest(mode=mode):
                self.opts.mr_output_mode = mode
                with self.blocked(*links):
                    report = self.mr.clean_directory(prof, True)
                self.assertIn("cleaned: 2", report)
                self.assertNotIn("could not be scanned", report)  # the folders behind them were scanned
                for p in cleaned:
                    self.assertNoSecret(p)
        report = self.mr.clean_directory(prof, True)  # links that can be listed: each folder once
        self.assertIn("Images found: 2 —", report)

    def test_a_link_that_leads_nowhere_is_reported(self):
        # os.walk puts a directory symlink whose target is missing (a removed folder, a drive
        # that is not connected) among the files: it was dropped without a word under a blue
        # "errors: 0", although the summary lists the folders it cannot read.
        folder = self.make_folder()
        gone = os.path.dirname(self.path("gone", "x"))
        dir_link(self, gone, os.path.join(folder, "gone-link"), kind="symlink")
        os.rmdir(gone)
        offline = os.path.join(folder, "offline-link")
        try:
            os.symlink(os.path.join(self.tmp, "not-connected", "photos"), offline, target_is_directory=True)
        except OSError as e:
            self.skipTest(f"cannot make a symlink here: {e}")
        self.addCleanup(remove_link, offline)
        if os.name == "nt":  # a link to a missing FILE is no folder: Windows tells them apart
            os.symlink(os.path.join(self.tmp, "lost.png"), os.path.join(folder, "lost.png"))
        for mode in (self.mr.MODE_FOLDER, self.mr.MODE_OVERWRITE):
            with self.subTest(mode=mode):
                self.opts.mr_output_mode = mode
                report = self.mr.clean_directory(folder, True)
                self.assertIn("cleaned: 3", report)
                self.assertIn("could not be scanned", report)
                self.assertIn("gone-link", report)
                self.assertIn("offline-link", report)
                self.assertNotIn("lost.png", report)
                self.assertNotIn("#3b82f6", report)  # not the all-good colour
        self.assertNotIn("offline-link", self.mr.clean_directory(folder, False))  # no subfolders: not entered

    @contextlib.contextmanager
    def unreachable(self, *paths):
        """Make every access to these files fail, as Windows does with a path of 260 characters
        or more when its long paths are off (the default): only their folder still lists them."""
        lost = {os.path.normcase(p) for p in paths}
        gone = FileNotFoundError(2, "No such file or directory")

        def hit(path):
            return isinstance(path, str) and os.path.normcase(path) in lost

        def raising(real):
            def call(path, *args, **kwargs):
                if hit(path):
                    raise gone
                return real(path, *args, **kwargs)
            return call

        def false(real):
            return lambda path: False if hit(path) else real(path)

        with contextlib.ExitStack() as stack:
            for name in ("stat", "lstat"):
                stack.enter_context(mock.patch.object(os, name, raising(getattr(os, name))))
            for name in ("isfile", "exists", "lexists", "islink", "isdir"):
                stack.enter_context(mock.patch.object(os.path, name, false(getattr(os.path, name))))
            stack.enter_context(mock.patch("builtins.open", raising(open)))
            yield

    def test_an_image_whose_path_cannot_be_opened_is_an_error_not_skipped(self):
        # An image listed by its folder that Windows cannot open (a path of 260 characters or more
        # with long paths off, e.g. after a parent folder was renamed) was dropped without a word:
        # "Images found: 1 — cleaned: 1 — errors: 0" in blue while it kept its prompt.
        for mode in (self.mr.MODE_FOLDER, self.mr.MODE_COPY, self.mr.MODE_OVERWRITE):
            for recursive in (False, True):
                with self.subTest(mode=mode, recursive=recursive):
                    self.opts.mr_output_mode = mode
                    folder = tempfile.mkdtemp(dir=self.tmp)
                    ok, long, avif = (os.path.join(folder, n) for n in ("ok.png", "long.png", "long.avif"))
                    for p in (ok, long):
                        gradient().save(p, pnginfo=png_info(parameters=SECRET))
                    with open(avif, "wb") as fh:
                        fh.write(b"never decoded")
                    before, console = raw(long), io.StringIO()
                    with self.unreachable(long, avif), contextlib.redirect_stdout(console):
                        report = self.mr.clean_directory(folder, recursive)
                    self.assertIn("Images found: 2 — cleaned: 1 — errors: 1", report)
                    self.assertIn("<code>long.png</code> — cannot be opened", report)
                    self.assertIn("long.avif", report)
                    self.assertNotIn("#3b82f6", report)  # not the all-good colour
                    self.assertIn(f"ERROR on {long}: cannot be opened", console.getvalue())
                    self.assertIn(avif, console.getvalue())
                    self.assertEqual(raw(long), before)
                    want = {self.mr.MODE_COPY: ["long.avif", "long.png", "ok.png", "ok_clean.png"]}
                    self.assertEqual(files_in(folder), want.get(mode, ["long.avif", "long.png", "ok.png"]))
        # Alone in the folder: not "No supported images found".
        os.remove(ok)
        with self.unreachable(long, avif), contextlib.redirect_stdout(io.StringIO()):
            report = self.mr.clean_directory(folder, False)
        self.assertNotIn("No supported images found", report)
        self.assertIn("errors: 1", report)
        # A subfolder and a file of another type are no images, reachable or not.
        with open(os.path.join(folder, "notes.txt"), "w") as fh:
            fh.write("x")
        os.mkdir(os.path.join(folder, "sub"))
        with self.unreachable(os.path.join(folder, "notes.txt"), os.path.join(folder, "sub")):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertIn("Images found: 1 — cleaned: 1 — errors: 0", self.mr.clean_directory(folder, False))

    @unittest.skipUnless(os.name == "nt", "the 259-character limit is Windows' own")
    def test_image_browser_button_names_a_path_too_long_for_windows(self):
        # With long paths off such a file cannot be opened: it was said to be moved or deleted only.
        long = os.path.join(self.tmp, "a" * 120, "b" * 120, "x.png")
        self.assertGreater(len(long), 259)
        self.assertIn("too long for Windows", self.mr.ib_delete_metadata(long)[1])
        self.assertNotIn("too long", self.mr.ib_delete_metadata(self.path("lib", "gone.png"))[1])
        # Windows counts an emoji as two: such a path can show fewer than 260 characters.
        for length, named in ((259, False), (260, True)):
            path = os.path.join(self.tmp, "\U0001F600" * 20, "")
            path += "a" * (length - 20 - len(path) - 4) + ".png"
            self.assertEqual(len(path), length - 20)
            message = self.mr.ib_delete_metadata(path)[1]
            self.assertEqual("260 characters or more, an emoji counts as two" in message, named, message)

    @unittest.skipUnless(os.name == "nt", "the 248-character limit of a folder is Windows' own")
    def test_only_a_folder_windows_would_refuse_is_made_with_the_long_form(self):
        def asked(folder):
            with mock.patch.object(os, "makedirs") as makedirs:
                self.mr._make_folder(folder)
            makedirs.assert_called_once_with(mock.ANY, exist_ok=True)
            return makedirs.call_args[0][0]

        drive = os.path.join(os.path.splitdrive(self.tmp)[0] + "\\", "pictures", "")
        share = "\\\\server\\share\\"
        for start, long_start in ((drive, "\\\\?\\" + drive), (share, "\\\\?\\UNC\\server\\share\\")):
            fits, refused = "d" * (247 - len(start)), "d" * (248 - len(start))
            self.assertEqual(asked(start + fits), start + fits)
            self.assertEqual(asked(start + refused), long_start + refused)
            self.assertEqual(asked(long_start + refused), long_start + refused)  # already so: left as it is
            emoji = "\U0001F600" + "d" * (246 - len(start))  # 248 for Windows, 247 characters
            self.assertEqual(asked(start + emoji), long_start + emoji)
        self.assertEqual(asked(drive.replace("\\", "/") + "d" * 240), "\\\\?\\" + drive + "d" * 240)

    @unittest.skipUnless(os.name == "nt", "the 259-character limit is Windows' own")
    def test_clean_file_whose_path_is_too_long_for_windows_says_so(self):
        # With long paths off (the default) an image that opens can still have a clean file whose path
        # does not fit (its suffix, or its folder inside the dedicated one): the error was Windows' own
        # "cannot find the path", about a .tmp file. The limit is simulated: this PC may have it off.
        real_replace, real_makedirs = os.replace, os.makedirs

        def replace(tmp, dst):
            if len(os.path.abspath(dst)) > 259:
                raise FileNotFoundError(2, "cannot find the path", tmp, 3, dst)
            real_replace(tmp, dst)

        def makedirs(path, *args, **kwargs):
            if len(os.path.abspath(path)) >= 248 and not os.path.isdir(path):
                raise FileNotFoundError(2, "name too long", path, 206)
            real_makedirs(path, *args, **kwargs)

        def limited():
            stack = contextlib.ExitStack()
            stack.enter_context(mock.patch.object(os, "replace", replace))
            stack.enter_context(mock.patch.object(os, "makedirs", makedirs))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            return stack

        def image(folder_length, length):
            shutil.rmtree(self.root)
            folder = os.path.join(self.root, "d" * 20)
            folder = os.path.join(folder, "e" * (folder_length - len(folder) - 1))
            os.makedirs(folder, exist_ok=True)
            src = os.path.join(folder, "a" * (length - folder_length - 5) + ".png")
            gradient().save(src, pnginfo=png_info(parameters=SECRET))
            self.assertEqual(len(src), length)
            return src

        too_long = "the path of its clean file is too long for Windows"
        folder_mode, copy_mode, overwrite = self.mr.MODE_FOLDER, self.mr.MODE_COPY, self.mr.MODE_OVERWRITE
        for mode, folder_length, length, error in (
                (copy_mode, 240, 259, True), (copy_mode, 240, 254, True), (copy_mode, 240, 253, False),
                (folder_mode, 225, 250, True), (folder_mode, 240, 246, True), (folder_mode, 200, 238, False),
                (overwrite, 240, 259, False)):
            with self.subTest(mode=mode, folder=folder_length, path=length):
                self.opts.mr_output_mode = mode
                src = image(folder_length, length)
                before = raw(src)
                with limited():
                    report = self.mr.clean_directory(self.root, True)
                self.assertIn(f"cleaned: {0 if error else 1} — errors: {1 if error else 0}", report)
                self.assertEqual(too_long in report, error, report)
                self.assertNotIn(".tmp", report)
                if error or mode != overwrite:
                    self.assertEqual(raw(src), before)
                if mode == copy_mode and error:  # the Image Browser button says it too
                    with limited():
                        status = self.mr.ib_delete_metadata(src)[1]
                    self.assertIn(f"<code>{os.path.basename(src)}</code> was NOT cleaned: {too_long}", status)
                left = [f for _d, _s, files in os.walk(self.root) for f in files]
                self.assertEqual(len(left), 1 if error or mode == overwrite else 2, left)
        # Another error keeps its own text, also with a short path or for a long one that is taken.
        src = image(200, 210)
        self.opts.mr_output_mode = copy_mode
        for err in (FileNotFoundError(2, "drive gone", src, 3, src[:-4] + "_clean.png"),
                    FileExistsError(f"{'x' * 300} is taken"), PermissionError(13, "denied", "y" * 300, 5)):
            with mock.patch.object(self.mr, "strip_file", mock.Mock(side_effect=err)):
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    report = self.mr.clean_directory(self.root, True)
                    status = self.mr.ib_delete_metadata(src)[1]
            self.assertIn("errors: 1", report)
            self.assertNotIn("too long for Windows", report)
            self.assertIn("Error while cleaning", status)
        # The promise of the changelog has that condition.
        entry = " ".join(repo_text("CHANGELOG.md").split("- The **temporary file** left behind")[1]
                         .split("\n- ")[0].split())
        self.assertRegex(entry, r"can be cleaned too, as long as the path of its clean file also stays under "
                                r"260 characters, an emoji counting as two")
        self.assertIn("an emoji counting as two", self.mr._UNREACHABLE)  # an image that cannot be opened
        self.assertIn("260 characters or more, an emoji counting as two)", " ".join(repo_text("README.md").split()))

    @unittest.skipUnless(os.name == "nt", "the 259-character limit is Windows' own")
    def test_every_image_whose_clean_file_fits_in_windows_limit_is_cleaned(self):
        # With long paths off Windows makes no folder of 248 characters or more, and the temporary
        # file could pass 259 where the clean file did not (a deep folder made by another program,
        # an emoji, which counts as two): such images kept their prompt. One rule: an image is
        # cleaned when the path of its clean file has 259 characters or less, else the summary says
        # it is too long. The limits are simulated: this PC may have long paths on.
        prefix = "\\\\?\\"

        def size(path):
            return len(os.path.abspath(path).encode("utf-16-le")) // 2

        def limited(real, limit, winerror, paths=1, long_form=False):
            def call(*args, **kwargs):
                for path in args[:paths]:
                    if path.startswith(prefix):  # only a folder is ever made so, never a file
                        self.assertTrue(long_form, path)
                    elif size(path) > limit and not os.path.isdir(path):
                        if paths == 2:
                            raise FileNotFoundError(2, "cannot find the path", args[0], winerror, args[1])
                        raise FileNotFoundError(2, "cannot find the path", path, winerror)
                return real(*args, **kwargs)
            return call

        too_long = "the path of its clean file is too long for Windows"
        folder_mode, copy_mode, overwrite = self.mr.MODE_FOLDER, self.mr.MODE_COPY, self.mr.MODE_OVERWRITE
        emoji = "\U0001F600" * 8
        for mode, start, folder_length, length, cleaned in (
                (folder_mode, "", 231, 241, True), (folder_mode, "", 236, 242, True),
                (folder_mode, "", 236, 243, False), (folder_mode, "", 240, 246, False),
                (overwrite, "", 250, 256, True), (overwrite, "", 253, 259, True),
                (copy_mode, "", 247, 253, True), (copy_mode, "", 247, 254, False),
                (overwrite, emoji, 228, 240, True), (copy_mode, emoji, 230, 254, False)):
            with self.subTest(mode=mode, folder=folder_length, path=length):
                self.opts.mr_output_mode = mode
                shutil.rmtree(prefix + self.root)
                folder = os.path.join(self.root, "day", start)
                folder += "e" * (folder_length - len(folder.encode("utf-16-le")) // 2)
                self.assertEqual(size(folder), folder_length)
                os.makedirs(prefix + folder)
                src = os.path.join(folder, "a" * (length - folder_length - 5) + ".png")
                gradient().save(prefix + src, pnginfo=png_info(parameters=SECRET))
                with mock.patch.object(os, "mkdir", limited(os.mkdir, 247, 206, long_form=True)), \
                        mock.patch.object(os, "open", limited(os.open, 259, None)), \
                        mock.patch.object(os, "replace", limited(os.replace, 259, 3, 2)), \
                        contextlib.redirect_stdout(io.StringIO()):
                    report = self.mr.clean_directory(self.root, True)
                self.assertIn(f"cleaned: {int(cleaned)} — errors: {int(not cleaned)}", report)
                self.assertEqual(too_long in report, not cleaned, report)
                if not cleaned:  # its path can have fewer than 260 characters for who counts them
                    self.assertIn("an emoji counts as two", report)
                files = [os.path.join(d, f) for d, _s, names in os.walk(prefix + self.root) for f in names]
                self.assertEqual(len(files), 2 if cleaned and mode != overwrite else 1, files)
                self.assertFalse([f for f in files if f.endswith(".tmp")])
                self.assertEqual(sum(SECRET_B in raw(f) for f in files), 0 if cleaned and mode == overwrite else 1)
                if not cleaned:  # no folder that other programs could not open is left behind
                    self.assertFalse([d for d, _s, _f in os.walk(prefix + self.root) if size(d[4:]) > 247])

    def test_input_folder_that_cannot_be_read_gives_the_same_error_with_subfolders(self):
        folder = self.make_folder()
        with self.blocked(folder):
            deep = self.mr.clean_directory(folder, True)
            flat = self.mr.clean_directory(folder, False)
        self.assertIn("Cannot read the directory", flat)
        self.assertIn("Cannot read the directory", deep)  # it said "No supported images found"

    def test_images_in_formats_it_cannot_clean_are_listed(self):
        # AVIF/JXL/HEIF files (Forge Neo can save them, with the prompt in their EXIF) were
        # skipped without a word: the summary looked complete while they kept the prompt.
        folder = self.make_folder()
        with open(os.path.join(folder, "d.avif"), "wb") as fh:
            fh.write(b"never decoded " + SECRET_B)
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        report = self.mr.clean_directory(folder, False)
        self.assertIn("cleaned: 2", report)
        self.assertIn("d.avif", report)
        self.assertIn("#d97706", report)  # the warning colour, not the all-good one
        self.assertNotIn("#3b82f6", report)
        for name in ("e.jxl", "f.heif", "g.heic", "IMG_1.HEIC"):  # each one alone in its folder
            path = self.path(f"only-{name}", name)
            with open(path, "wb") as fh:
                fh.write(b"never decoded " + SECRET_B)
            self.assertIn(f"<code>{name}</code>", self.mr.clean_directory(os.path.dirname(path), False))
        # Files inside the dedicated folder are skipped before any check.
        self.opts.mr_output_mode = self.mr.MODE_FOLDER
        with open(self.path("outputs", "Metadata Removal", "z.avif"), "wb") as fh:
            fh.write(b"x")
        self.assertNotIn("z.avif", self.mr.clean_directory(self.root, True))

    def test_jpeg_and_apng_files_with_other_extensions_are_cleaned(self):
        # A JPEG saved by a web browser as .jfif (or named .jpe) and an animated PNG named .apng
        # were skipped without a word: "No supported images found", and the prompt stayed.
        folder = os.path.dirname(self.path("downloads", "x"))
        names = {"photo.jfif": "JPEG", "pic.JPE": "JPEG", "anim.apng": "PNG"}
        for mode in (self.mr.MODE_OVERWRITE, self.mr.MODE_FOLDER, self.mr.MODE_COPY):
            with self.subTest(mode=mode):
                for name, fmt in names.items():
                    if fmt == "JPEG":
                        noise().save(os.path.join(folder, name), format="JPEG", quality=85, exif=exif_bytes())
                    else:
                        frames = [gradient("RGBA"), gradient("RGBA").transpose(Image.FLIP_LEFT_RIGHT)]
                        frames[0].save(os.path.join(folder, name), format="PNG", save_all=True,
                                       append_images=frames[1:], pnginfo=png_info(parameters=SECRET))
                self.opts.mr_output_mode = mode
                report = self.mr.clean_directory(folder, False)
                self.assertIn("Images found: 3 — cleaned: 3 — errors: 0", report)
                for name, fmt in names.items():
                    stem, ext = os.path.splitext(name)
                    out = {self.mr.MODE_OVERWRITE: os.path.join(folder, name),
                           self.mr.MODE_FOLDER: os.path.join(self.root, "Metadata Removal", name),
                           self.mr.MODE_COPY: os.path.join(folder, stem + "_clean" + ext)}[mode]
                    self.assertNoSecret(out)
                    with Image.open(out) as im:
                        self.assertEqual((im.format, getattr(im, "n_frames", 1)), (fmt, 2 if fmt == "PNG" else 1))
        # Uploads keep these names too (they became "photo.jfif.jpg").
        self.assertEqual(self.mr._upload_name(os.path.join(folder, "photo.jfif")), "photo.jfif")
        self.assertIn(".jfif", self.mr._IMG_TYPES)

    def test_videos_in_the_folder_are_listed(self):
        # Forge Neo writes the videos of Wan models (.mp4 / .mkv, the prompt in the container's
        # "description") into its output folder. Batch from Directory does not clean them and
        # skipped them without a word: the summary looked complete while they kept the prompt.
        folder = self.make_folder()
        videos = [os.path.join(folder, "sub", "00000-1.mp4"), os.path.join(folder, "00001-1.MKV")]
        for path in videos:
            with open(path, "wb") as fh:
                fh.write(b"never opened description=" + SECRET_B)
        before = [raw(path) for path in videos]
        for mode in (self.mr.MODE_FOLDER, self.mr.MODE_OVERWRITE):
            with self.subTest(mode=mode):
                self.opts.mr_output_mode = mode
                report = self.mr.clean_directory(folder, True)
                self.assertIn("cleaned: 3 — errors: 0", report)
                for path in videos:  # named with its subfolder
                    self.assertIn(f"<code>{html.escape(os.path.relpath(path, folder))}</code>", report)
                self.assertIn("#d97706", report)  # the warning colour, not the all-good one
                self.assertNotIn("#3b82f6", report)
                self.assertEqual([raw(path) for path in videos], before)  # never touched
        only = os.path.dirname(self.path("videos", "00002-1.mp4"))
        with open(os.path.join(only, "00002-1.mp4"), "wb") as fh:
            fh.write(b"never opened")
        self.assertIn("<code>00002-1.mp4</code>", self.mr.clean_directory(only, False))
        # The other video formats (made by other programs or extensions; the Image Browser shows
        # them) and .hif, the HEIF photos of some cameras, were still skipped without a word.
        names = [f"clip{i}{ext}" for i, ext in enumerate((".webm", ".MOV", ".avi", ".m4v", ".wmv", ".flv", ".mpeg",
                                                          ".mpg", ".3gp", ".ogv", ".hif"))]
        for with_image in (True, False):
            others = os.path.dirname(self.path(f"others{with_image}", "x"))
            if with_image:
                gradient().save(os.path.join(others, "a.png"), pnginfo=png_info(parameters=SECRET))
            for name in names + ["notes.txt"]:
                with open(os.path.join(others, name), "wb") as fh:
                    fh.write(b"never opened description=" + SECRET_B)
            report = self.mr.clean_directory(others, False)
            for name in names:
                with self.subTest(name, with_image=with_image):
                    self.assertIn(f"<code>{name}</code>", report)
                    self.assertEqual(raw(os.path.join(others, name)), b"never opened description=" + SECRET_B)
            self.assertNotIn("notes.txt", report)
            self.assertIn("#d97706", report)
        # Automatic cleaning still looks only at the videos the web UI writes.
        self.assertEqual(self.mr._video_files(others), {})

    def test_video_note_names_automatic_cleaning_only_on_a_host_with_videos(self):
        # AUTOMATIC1111 has no videos setting and its automatic cleaning cleans no video (e.g. an
        # AnimateDiff .mp4), yet the summary said a video is cleaned only by automatic cleaning.
        folder = os.path.dirname(self.path("anim", "00001-123.mp4"))
        with open(os.path.join(folder, "00001-123.mp4"), "wb") as fh:
            fh.write(b"never opened description=" + SECRET_B)
        self.mr = forge_stubs.load_extension(self.root, gradio_version="3.41.2")
        self.assertIsNone(getattr(self.opts, "outdir_videos", None))
        report = self.mr.clean_directory(folder, False)
        self.assertIn("<code>00001-123.mp4</code>", report)
        self.assertNotIn("automatic cleaning", report)
        self.assertIn("videos are not cleaned on this web UI", report)
        # Forge Neo (a videos setting): automatic cleaning cleans its Wan videos.
        self.mr = forge_stubs.load_extension(self.root)
        self.opts.outdir_videos = ""
        report = self.mr.clean_directory(folder, False)
        self.assertIn("<code>00001-123.mp4</code>", report)
        self.assertIn("a Wan video is cleaned only by automatic cleaning", report)

    # --hide-ui-dir-config: the web UI refuses to work on server folders from the UI.
    def test_refused_when_the_web_ui_hides_folder_settings(self):
        # The web UI's own batch-from-directory features refuse under this flag; this one copied
        # or rewrote the images of any folder the server can reach.
        server = os.path.join(self.tmp, "server")
        src = self.path("server", "sub", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        before = raw(src)
        forge_stubs.CMD_OPTS.hide_ui_dir_config = True
        for mode in (self.mr.MODE_OVERWRITE, self.mr.MODE_FOLDER, self.mr.MODE_COPY):
            self.opts.mr_output_mode = mode
            self.assertIn("--hide-ui-dir-config", self.mr.clean_directory(server, True))
        # No hint either whether a folder exists on the server.
        self.assertIn("--hide-ui-dir-config", self.mr.clean_directory(os.path.join(self.tmp, "nope"), False))
        self.assertEqual(raw(src), before)
        self.assertEqual(files_in(server), ["sub/a.png"])
        self.assertEqual(os.listdir(self.root), [])
        forge_stubs.CMD_OPTS.hide_ui_dir_config = False
        self.assertIn("cleaned: 1", self.mr.clean_directory(server, True))

    def test_works_on_a_host_without_command_line_flags(self):
        del forge_stubs.shared.cmd_opts
        self.addCleanup(setattr, forge_stubs.shared, "cmd_opts", forge_stubs.CMD_OPTS)
        self.assertIn("cleaned: 3", self.mr.clean_directory(self.make_folder(), True))

    # Settings values the web UI stores without checking them (config.json, the API).
    def test_unknown_output_mode_falls_back_to_dedicated_folder(self):
        # Any other value acted as copy mode without its suffix skip: every run copied the
        # copies again (a_clean.png, a_clean_clean.png, a_clean_clean_clean.png, ...).
        out = self.mr._extension_dir()
        for n, bad in enumerate(("overwrite", None, "Save to the <<Metadata Removal>> folder")):
            with self.subTest(mode=bad):
                folder = os.path.dirname(self.path(f"day{n}", "a.png"))
                src = os.path.join(folder, f"a{n}.png")
                gradient().save(src, pnginfo=png_info(parameters=SECRET))
                before = raw(src)
                self.opts.mr_output_mode = bad
                self.mr.clean_directory(folder, False)
                report = self.mr.clean_directory(folder, False)
                self.assertEqual(os.listdir(folder), [f"a{n}.png"])
                self.assertEqual(raw(src), before)  # never overwritten either
                self.assertNoSecret(os.path.join(out, f"a{n}.png"))
                self.assertIn(html.escape(out), report)
                _, status = self.mr.ib_delete_metadata(src)
                self.assertEqual(os.listdir(folder), [f"a{n}.png"])
                self.assertIn(html.escape(out), status)

    def test_folder_name_that_is_not_text_falls_back_to_the_default(self):
        # A number, true or a list stored as the folder name (config.json edited by hand, the
        # API): every upload, the PNG Info button and every Batch from Directory run, in any
        # mode, failed ("'int' object has no attribute 'strip'").
        out = self.mr._extension_dir()
        for n, bad in enumerate((2026, True, 1.5, ["clean"])):
            with self.subTest(name=bad):
                src = self.path(f"day{n}", "a.png")
                gradient().save(src, pnginfo=png_info(parameters=SECRET))
                self.opts.mr_folder_name = bad
                self.opts.mr_output_mode = self.mr.MODE_FOLDER
                self.assertEqual(self.mr._extension_dir(), out)
                self.assertIn("cleaned: 1 — errors: 0", self.mr.clean_directory(os.path.dirname(src), False))
                self.assertNoSecret(os.path.join(out, "a.png"))
                _, _, download = self.mr.clean_single(src)
                self.assertEqual(download.get("value"), os.path.join(out, "a.png"))
                _, files = self.mr.clean_batch([src])
                self.assertEqual(files.get("value"), [os.path.join(out, "a.png")])
                download, _ = self.mr.pnginfo_clean(gradient(), "shot.png")
                self.assertEqual(os.path.dirname(download.get("value")), out)
                _, status = self.mr.ib_delete_metadata(src)
                self.assertIn(html.escape(out), status)
                self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
                self.assertIn("cleaned: 1 — errors: 0", self.mr.clean_directory(os.path.dirname(src), False))
                self.assertNoSecret(src)

    def test_copy_suffix_cannot_leave_the_source_folder(self):
        # The suffix is glued to the file name: with a path separator in it the copies went to
        # another folder (up to outside the images root), all onto the same file.
        folder = self.make_folder()
        parent = os.path.dirname(folder)
        self.opts.mr_output_mode = self.mr.MODE_COPY
        bad = ("/../escaped", os.sep + os.path.join("..", "escaped"), "/x", os.sep + "x", ":x", "a*b", "\x01")
        for suffix in bad:
            with self.subTest(suffix=suffix):
                self.opts.mr_copy_suffix = suffix
                report = self.mr.clean_directory(folder, False)
                self.assertEqual(sorted(os.listdir(folder)), ["a.png", "a_clean.png", "b.jpg", "b_clean.jpg", "sub"])
                self.assertEqual(sorted(os.listdir(parent)), ["album", "outputs"])
                self.assertEqual(os.listdir(self.root), [])
                self.assertIn("cleaned: 2 — errors: 0", report)
                self.assertEqual(self.mr._output_settings()[1], "_clean")
                _, status = self.mr.ib_delete_metadata(os.path.join(folder, "a.png"))
                self.assertIn("a_clean.png", status)
        self.assertNoSecret(os.path.join(folder, "a_clean.png"))
        self.opts.mr_copy_suffix = "-no meta"  # a plain name part is kept as it is
        self.assertEqual(self.mr._output_settings()[1], "-no meta")
        self.mr.clean_directory(folder, False)
        self.assertNoSecret(os.path.join(folder, "a-no meta.png"))

    def test_copy_suffix_too_long_for_a_file_name_falls_back_to_the_default(self):
        # A prompt pasted into the suffix box by mistake: every copy failed with the system's own
        # "[WinError 123] ..." (the Image Browser: "Error while cleaning ... (see console)"),
        # while a dedicated folder name that long falls back to the default.
        folder = self.make_folder()
        self.opts.mr_output_mode = self.mr.MODE_COPY
        pasted = "_masterpiece, best quality, " + "a red fox in the snow, " * 12
        # The limit counts what the system counts: characters on Windows, bytes elsewhere ("é" is two).
        for suffix, kept in ((pasted, False), ("x" * 101, False), ("x" * 100, True), ("é" * 101, False),
                             ("é" * 100, os.name == "nt"), ("é" * 50, True)):
            with self.subTest(length=len(suffix)):
                self.opts.mr_copy_suffix = suffix
                with contextlib.redirect_stdout(io.StringIO()) as console:
                    self.assertEqual(self.mr._output_settings()[1], suffix if kept else "_clean")
                self.assertEqual("too long" in console.getvalue(), not kept)
                if not kept:  # the unit the limit is counted in, or "éé…" looks shorter than the limit
                    self.assertIn("over 100 " + ("characters" if os.name == "nt" else "bytes"), console.getvalue())
        self.opts.mr_copy_suffix = pasted
        report = self.mr.clean_directory(folder, False)
        self.assertIn("cleaned: 2 — errors: 0", report)
        self.assertEqual(sorted(os.listdir(folder)), ["a.png", "a_clean.png", "b.jpg", "b_clean.jpg", "sub"])
        self.assertNoSecret(os.path.join(folder, "a_clean.png"))
        # A copy name that is still too long (a long image name): a clear reason, not the system's.
        long_copy = os.path.join(folder, "n" * 250 + "_clean.png")
        taken = self.mr._copy_taken(long_copy, "_clean")
        self.assertIn("longer than a file name can be (255 " + ("characters)" if os.name == "nt" else "bytes)"), taken)
        self.assertIn("shorten the copy suffix", taken)
        self.assertIsNone(self.mr._copy_taken(os.path.join(folder, "n" * 245 + "_clean.png"), "_clean"))


class UploadTabPlayer:
    """Single Image or Batch Process played in one browser tab on its components' values, as the
    installed frontends of both web UIs run the steps of these buttons. None of the steps has a
    `js`: on Gradio 4.40 a step with a `js` skips the trigger_mode check below, so the first rule
    holds for these steps, not for every step.
    - A step whose previous run is still going is dropped, with the steps chained after it
      (Gradio 3.41 Blocks-*.js: a dependency "pending" or "generating" returns at once, also
      without the queue; Gradio 4.40: trigger_mode "once", the default of click and .then, and
      its pending_request).
    - The step after a .then also runs when the step before it failed.
    - The uploads a step takes are sent by the page when the step is triggered; a gr.State is
      read on the server when the step starts (blocks.py of Gradio 3.41 and 4.40).
    - Gradio 3 hands each read of an upload over as a new file object (its .name is the path).

    Events: A / B / N = the upload becomes a.png / b.png / nothing (its change event runs);
    C = a click, whose clean (when not dropped) starts at once; W = a click whose clean waits in
    the server's queue and starts only as it ends; E = the running clean ends; F = it fails in the
    web UI (no output written); R = it raises an exception; D = it ends, and a click lands before
    the steps after it run.
    `between` is the message shown when the last clean ended, before the steps after it ran."""

    CHANGED = "upload changed"
    PREPARING = "Preparing the result"

    def __init__(self, mr, upload, button, files, version):
        self.mr, self.upload, self.files, self.version = mr, upload, files, version
        self.chain = button.events[0].calls
        self.clean = next(i for i, call in enumerate(self.chain) if upload in call.get("inputs", []))
        self.change = next(ev for ev in upload.events if ev.kind == "change").calls[0]
        self.status, *self.others = self.chain[-1]["outputs"]
        self.download = self.others[-1]

    @staticmethod
    def is_state(comp):
        return type(comp).__name__ == "State"

    def read(self, comp, values):
        if comp is self.upload:
            files = self.files[values[id(comp)]]
            if self.version.startswith("3.") and files is not None:
                if isinstance(files, list):
                    return [types.SimpleNamespace(name=p) for p in files]
                return types.SimpleNamespace(name=files)
            return files
        return values.get(id(comp), comp.kw.get("value", comp.args[0] if comp.args else None))

    def sent(self, call, values):
        """What the page sends for a step when it is triggered (its uploads)."""
        return {id(c): self.read(c, values) for c in call.get("inputs", []) if not self.is_state(c)}

    def run(self, call, values, sent=None):
        sent = self.sent(call, values) if sent is None else sent
        args = [sent[id(c)] if id(c) in sent else self.read(c, values) for c in call.get("inputs", [])]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return call["fn"](*args)

    def apply(self, call, got, w):
        outputs = call["outputs"]
        got = got if len(outputs) > 1 else [got]
        if len(got) != len(outputs):
            raise AssertionError(f"{len(got)} values for {len(outputs)} outputs")
        for comp, val in zip(outputs, got):
            if isinstance(val, dict) and val.get("__type__") == "update":
                if "visible" in val:
                    w["shown"][id(comp)] = val["visible"]
                if "value" not in val:
                    continue
                val = val["value"]
            w["values"][id(comp)] = val

    def play(self, call, w, sent=None):
        self.apply(call, self.run(call, w["values"], sent), w)

    def text(self, w):
        return str(w["values"].get(id(self.status)) or "")

    def owner(self, w):
        """Whose result is shown: "A", "B", "Done" (a "Done." without a download), or None."""
        if w["shown"].get(id(self.download)):
            v = w["values"].get(id(self.download))
            v = v[0] if isinstance(v, list) and v else v
            if v:
                return os.path.splitext(os.path.basename(v))[0].upper()
        return "Done" if "Done." in self.text(w) else None

    def start(self):
        w = dict(values={id(self.upload): "A"}, shown={}, current="A", running=None, cleaned=None,
                 last_click=None, started_for=None, failed=False, errored=False, bad=set())
        self.play(self.change, w)
        return w

    @staticmethod
    def copy(w):
        return dict(w, values=dict(w["values"]), shown=dict(w["shown"]), bad=set(w["bad"]))

    def moment(self, w):
        o = self.owner(w)
        if o is not None and o != w["current"]:
            w["bad"].add("flash")
        if self.CHANGED in self.text(w) and w["current"] in ("N", w["cleaned"]):
            w["bad"].add("false_warning")

    def event(self, w, ev):
        if ev in "ABN":
            w["values"][id(self.upload)] = ev
            w["current"] = ev
            self.play(self.change, w)
            w["last_click"] = w["started_for"] = None
        elif ev in "CW":
            self.click(w, queued=ev == "W")
        elif ev == "F":
            w["running"], w["failed"] = None, True
            for call in self.chain[self.clean + 1:]:
                self.play(call, w)
        else:
            self.end(w, raising=ev == "R", click_between=ev == "D")
        self.moment(w)

    def click(self, w, queued=False):
        w["failed"] = w["errored"] = False
        for call in self.chain[:self.clean]:
            self.play(call, w)
        if w["running"] is not None:  # dropped, with the steps after it
            w["last_click"] = "dropped"
            return
        step = self.chain[self.clean]
        states = {id(c): self.read(c, w["values"]) for c in step["inputs"] if self.is_state(c)}
        w["running"] = dict(upload=w["current"], sent=self.sent(step, w["values"]),
                            states=None if queued else states)
        w["last_click"], w["started_for"] = "started", w["current"]

    def end(self, w, raising=False, click_between=False):
        run, w["running"] = w["running"], None
        step = self.chain[self.clean]
        sent = dict(run["sent"])
        sent.update(run["states"] if run["states"] is not None else
                    {id(c): self.read(c, w["values"]) for c in step["inputs"] if self.is_state(c)})
        try:
            if raising:
                with mock.patch.object(self.mr, "_upload_name", side_effect=MemoryError("simulated failure")):
                    got = self.run(step, w["values"], sent)
            else:
                got = self.run(step, w["values"], sent)
            failed = False
        except Exception:  # noqa: BLE001 - the web UI writes nothing; the next steps still run
            failed = True
        if failed:
            w["failed"] = True
        else:
            self.apply(step, got, w)
            w["cleaned"], w["errored"] = run["upload"], raising
            self.moment(w)  # the clean ended, the steps after it not run yet
            # The progress bar is gone, and the last step can take seconds (the web UI hashes and
            # copies every file): the message box may not be left empty meanwhile.
            w["between"] = self.text(w)
            if self.PREPARING not in w["between"]:
                w["bad"].add("blank_wait")
        after = self.chain[self.clean + 1:]
        if click_between:
            sent_after = [self.sent(call, w["values"]) for call in after]  # triggered now...
            for call in self.chain[:self.clean]:  # ...but the click's first step runs before them
                self.play(call, w)
            for call, s in zip(after, sent_after):
                self.play(call, w, s)
            self.moment(w)
            w["running"] = None
            self.click_clean(w)
            return
        for call in after:
            self.play(call, w)
        self.moment(w)
        if not failed and w["current"] not in ("N", run["upload"]) and self.CHANGED not in self.text(w):
            w["bad"].add("missing_warning")
        if (not failed and raising and w["current"] == run["upload"] != "N"
                and "Error: simulated failure" not in self.text(w)):
            w["bad"].add("error_hidden")

    def click_clean(self, w):
        """The clean of a click whose first step already ran starts (nothing else running)."""
        step = self.chain[self.clean]
        w["failed"] = w["errored"] = False
        w["running"] = dict(upload=w["current"], sent=self.sent(step, w["values"]),
                            states={id(c): self.read(c, w["values"]) for c in step["inputs"] if self.is_state(c)})
        w["last_click"], w["started_for"] = "started", w["current"]

    def verdict(self, w):
        bad = set(w["bad"])
        if w["failed"] and w["running"] is None and "Done." in self.text(w):
            bad.add("done_after_error")
        f = self.copy(w)
        if f["running"] is not None:
            self.end(f)
            bad |= f["bad"]
        o = self.owner(f)
        if o is not None and o != f["current"]:
            bad.add("stale")
        if (f["last_click"] == "started" and not f["failed"] and not f["errored"]
                and f["started_for"] == f["current"] != "N" and o != f["current"]):
            bad.add("lost")
        if f["last_click"] == "dropped" and not f["failed"] and f["current"] != "N" and not self.text(f):
            bad.add("silent")
        if self.PREPARING in self.text(f):  # nothing replaced it once every step had run
            bad.add("stuck")
        return bad

    def explore(self, alphabet, longest):
        """Every sequence of events (up to `longest`) after a.png was uploaded: how many of them
        show each defect, and a shortest sequence that does."""
        counts = dict.fromkeys(("sequences", "stale", "flash", "lost", "silent", "done_after_error",
                                "false_warning", "missing_warning", "error_hidden", "blank_wait",
                                "stuck"), 0)
        examples = {}

        def walk(w, seq):
            counts["sequences"] += 1
            for name in self.verdict(w):
                counts[name] += 1
                if len(seq) < len(examples.get(name, seq + "_")):  # the shortest one
                    examples[name] = seq
            if len(seq) < longest:
                for ev in alphabet:
                    if ev in "EFRD" and w["running"] is None:
                        continue
                    nxt = self.copy(w)
                    self.event(nxt, ev)
                    walk(nxt, seq + ev)

        walk(self.start(), "")
        return counts, examples


class UploadsAndButtons(Base):
    def test_single_image_saved_in_dedicated_folder(self):
        src = self.path("upload", "photo.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        status, preview, download = self.mr.clean_single(src)
        dst = os.path.join(self.root, "Metadata Removal", "photo.png")
        self.assertNoSecret(dst)
        self.assertEqual(download.get("value"), dst)
        self.assertNotIn("still detected", status)  # no false alarm on a clean file
        self.assertIn("#3b82f6", status)  # the all-good colour

    def test_fallback_folder_for_uploads_is_reused(self):
        # When the dedicated folder cannot be created, every upload made a NEW temporary
        # folder that nothing ever removes.
        temp = os.path.join(self.tmp, "system-temp")
        os.makedirs(temp)
        patcher = mock.patch.object(tempfile, "tempdir", temp)
        patcher.start()
        self.addCleanup(patcher.stop)
        blocker = self.path("not-a-folder")
        with open(blocker, "wb") as fh:
            fh.write(b"a file where the images root should be")
        self.opts.outdir_samples = blocker
        upload = self.path("upload", "photo.png")
        gradient().save(upload, pnginfo=png_info(parameters=SECRET))
        first = self.mr._ensure_output_dir()
        self.assertEqual(os.path.dirname(first), temp)
        _, _, download = self.mr.clean_single(upload)
        _, files = self.mr.clean_batch([upload])
        pnginfo_download, _ = self.mr.pnginfo_clean(gradient(), "shot.png")
        self.assertEqual(os.listdir(temp), [os.path.basename(first)])
        self.assertEqual(os.path.dirname(download.get("value")), first)
        self.assertEqual(files.get("value"), [download.get("value")])  # the identical copy is reused
        self.assertEqual(os.path.dirname(pnginfo_download.get("value")), first)
        self.assertNoSecret(download.get("value"))

    @unittest.skipUnless(os.name == "nt", "the 259-character limit is Windows' own")
    def test_upload_whose_clean_file_path_is_too_long_for_windows_says_so(self):
        # The upload can be opened, but its clean file, in a deeper dedicated folder, would not fit
        # with long paths off (the default): Single Image, Batch Process and PNG Info showed Windows'
        # own "cannot find the path", about a .tmp file. The limit is simulated: this PC may have it off.
        real_replace = os.replace

        def replace(tmp, dst):
            if len(os.path.abspath(dst)) > 259:
                raise FileNotFoundError(2, "cannot find the path", tmp, 3, dst)
            real_replace(tmp, dst)

        self.opts.outdir_samples = os.path.join(self.root, "d" * (150 - len(self.root)))
        out = self.mr._extension_dir()
        os.makedirs(out)
        too_long = "the path of its clean file is too long for Windows"

        def run(src):
            """{tool: (its message, what the console says)}"""
            seen = {}
            for tool, call in (("single", lambda: self.mr.clean_single(src)[0]),
                               ("batch", lambda: self.mr.clean_batch([src])[0]),
                               ("pnginfo", lambda: self.mr.pnginfo_clean(gradient(), os.path.basename(src))[1])):
                with contextlib.redirect_stdout(io.StringIO()) as console, \
                        contextlib.redirect_stderr(io.StringIO()):
                    seen[tool] = (call(), console.getvalue())
            return seen

        for length in (259, 260):
            src = self.path("up", "a" * (length - len(out) - 5) + ".png")
            gradient().save(src, pnginfo=png_info(parameters=SECRET))
            self.assertLess(len(src), 240)
            with mock.patch.object(os, "replace", replace):
                seen = run(src)
            for tool, (status, console) in seen.items():
                with self.subTest(tool=tool, length=length):
                    self.assertEqual(too_long in status, length > 259, status)
                    self.assertNotIn(".tmp", status + console)
                    if tool != "pnginfo":  # which writes no line about an error
                        self.assertEqual(too_long in console, length > 259, console)
            left = os.listdir(out)
            self.assertEqual(left, [os.path.basename(src)] if length == 259 else [])
            for name in left:
                os.remove(os.path.join(out, name))
        # Another error keeps its own text.
        with mock.patch.object(self.mr, "_place_clean", mock.Mock(side_effect=PermissionError(13, "denied", "x" * 300))):
            for tool, (status, _console) in run(src).items():
                with self.subTest(tool=tool):
                    self.assertIn("denied", status)
                    self.assertNotIn("too long for Windows", status)

    def test_batch_process_cleans_every_upload(self):
        srcs = []
        for name in ("one.png", "two.jpg"):
            src = self.path("upload", name)
            if name.endswith(".png"):
                gradient().save(src, pnginfo=png_info(parameters=SECRET))
            else:
                gradient().save(src, exif=exif_bytes())
            srcs.append(src)
        status, files = self.mr.clean_batch(srcs)
        self.assertEqual(len(files.get("value")), 2)
        for dst in files.get("value"):
            self.assertNoSecret(dst)
        self.assertNotIn("still detected", status)  # no false alarm on a clean file
        self.assertIn("#3b82f6", status)  # the all-good colour

    def test_batch_process_names_the_uploads_it_cannot_clean(self):
        # An upload it cannot clean (a phone's HEIC photo: Gradio 3 lets any file through, and
        # so does a file dialog set to "All files") was left out without a word: "Images
        # received: 1" for three files, in the all-good colour, and nothing in the console.
        one = self.path("upload", "one.png")
        gradient().save(one, pnginfo=png_info(parameters=SECRET))
        heic, notes = self.path("upload", "phone.heic"), self.path("upload", "notes")
        for path in (heic, notes):
            with open(path, "wb") as fh:
                fh.write(b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00" + SECRET_B)
        clean = os.path.join(self.root, "Metadata Removal", "one.png")
        for shape in (str, lambda p: types.SimpleNamespace(name=p)):  # Gradio 4, Gradio 3
            with contextlib.redirect_stdout(io.StringIO()) as console:
                status, files = self.mr.clean_batch([shape(p) for p in (one, heic, notes)])
            self.assertIn("Images received: 3 — cleaned: 1 — errors: 0 — not supported: 2.", status)
            for name in ("phone.heic", "notes"):
                self.assertIn(f"<li><code>{name}</code></li>", status)
                self.assertIn(name, console.getvalue())
            # The reason given for an upload, not the one of Batch from Directory (formats the web
            # UI saves, videos), which does not fit a text file.
            self.assertIn("not an image in a supported format (PNG, JPEG, WEBP, BMP, TIFF, GIF)", status)
            self.assertNotIn("AVIF, JXL, HEIF", status)
            self.assertIn("#d97706", status)  # the warning colour, not the all-good one
            self.assertNotIn("#3b82f6", status)
            self.assertEqual(files.get("value"), [clean])
            self.assertNoSecret(clean)
        status, files = self.mr.clean_batch([heic])
        self.assertIn("No images in a supported format.", status)
        self.assertIn("<li><code>phone.heic</code></li>", status)
        self.assertIn("not an image in a supported format (PNG, JPEG, WEBP, BMP, TIFF, GIF)", status)
        self.assertNotIn("AVIF, JXL, HEIF", status)
        self.assertFalse(files.get("visible"))
        weird = self.path("upload", "a&b.heic")  # a name is shown as text, not as HTML
        shutil.copyfile(heic, weird)
        status, _ = self.mr.clean_batch([one, weird])
        self.assertIn("<code>a&amp;b.heic</code>", status)
        # An image the image library reads but that is not cleaned here (a TGA) is named too; it
        # is not saved as sticker.tga.png, and Single Image refuses it.
        tga = self.path("upload", "sticker.tga")
        gradient().save(tga, format="TGA", id_section=SECRET_B)
        status, files = self.mr.clean_batch([one, tga])
        self.assertIn("Images received: 2 — cleaned: 1 — errors: 0 — not supported: 1.", status)
        self.assertIn("<li><code>sticker.tga</code></li>", status)
        self.assertEqual(files.get("value"), [clean])
        status, _, download = self.mr.clean_single(tga)
        self.assertIn("Unsupported image format.", status)
        self.assertFalse(download.get("visible"))
        self.assertEqual(os.listdir(os.path.dirname(clean)), ["one.png"])

    def test_an_upload_whose_name_lost_its_extension_is_cleaned(self):
        # Gradio cuts an uploaded file's name to 200 bytes from the end: a name holding a long
        # prompt in Chinese or Russian arrives without its ".png", and was refused as an
        # "Unsupported image format." (Batch Process left it out without a word).
        cut = "00001-1234-" + "猫" * 63  # exactly 200 bytes, as Gradio hands it over
        self.assertEqual(len(cut.encode("utf-8")), 200)
        long_png = self.path("upload", "a", cut)
        gradient().save(long_png, format="PNG", pnginfo=png_info(parameters=SECRET))
        part = "00002-1234-" + "猫" * 62  # the cut left ".pn" of a JPEG's name
        long_jpg = self.path("upload", "b", part + ".pn")
        noise().save(long_jpg, format="JPEG", exif=exif_bytes())
        out = os.path.join(self.root, "Metadata Removal")
        status, preview, download = self.mr.clean_single(long_png)
        self.assertNotIn("Unsupported", status)
        self.assertEqual(download.get("value"), os.path.join(out, cut + ".png"))
        self.assertNoSecret(download.get("value"))
        with Image.open(download.get("value")) as im:
            self.assertEqual(im.format, "PNG")
        one = self.path("upload", "one.png")
        gradient().save(one, pnginfo=png_info(parameters=SECRET))
        for shape in (str, lambda p: types.SimpleNamespace(name=p)):  # Gradio 4, Gradio 3
            status, files = self.mr.clean_batch([shape(p) for p in (one, long_png, long_jpg)])
            self.assertIn("Images received: 3 — cleaned: 3 — errors: 0.", status)  # nothing "not supported"
            self.assertEqual(files.get("value"), [os.path.join(out, "one.png"), os.path.join(out, cut + ".png"),
                                                  os.path.join(out, part + ".jpg")])
            for dst in files.get("value"):
                self.assertNoSecret(dst)
        # A PNG whose compressed workflow is over 1 MiB once inflated: the image library refuses
        # to open it (the cleaning removes that text), and it was refused as a format not supported.
        info = png_info(parameters=SECRET)
        info.add_text("workflow", (SECRET + " ") * (PngImagePlugin.MAX_TEXT_CHUNK // len(SECRET) + 1), zip=True)
        huge = self.path("upload", "d", "00003-1234-" + "猫" * 63)
        noise().save(huge, format="PNG", pnginfo=info)
        status, _, download = self.mr.clean_single(huge)
        self.assertNotIn("Unsupported", status)
        self.assertEqual(download.get("value"), os.path.join(out, os.path.basename(huge) + ".png"))
        self.assertNoSecret(download.get("value"))
        # A file without an extension that is not an image is still refused.
        junk = self.path("upload", "c", cut)
        with open(junk, "wb") as fh:
            fh.write(b"not an image " + SECRET_B)
        status, _, download = self.mr.clean_single(junk)
        self.assertIn("Unsupported image format.", status)
        self.assertFalse(download.get("visible"))
        status, files = self.mr.clean_batch([junk])
        self.assertIn("No images in a supported format.", status)
        self.assertFalse(files.get("visible"))

    def test_an_upload_whose_name_is_only_an_extension_is_saved_as_cleaned(self):
        # The web UI keeps only letters, digits, ".", "_", "-" and spaces in an upload's name: an
        # emoji-only name ("<fox>.png") arrives as ".png", and its clean copy was ".png.png" (a
        # hidden file on Linux and macOS), also from the PNG Info button.
        out = os.path.join(self.root, "Metadata Removal")
        png, jpg = self.path("upload", "a", ".png"), self.path("upload", "b", ".jpg")
        gradient().save(png, format="PNG", pnginfo=png_info(parameters=SECRET))
        noise().save(jpg, format="JPEG", exif=exif_bytes())
        _, _, download = self.mr.clean_single(png)
        self.assertEqual(download.get("value"), os.path.join(out, "cleaned.png"))
        self.assertNoSecret(download.get("value"))
        for shape in (str, lambda p: types.SimpleNamespace(name=p)):  # Gradio 4, Gradio 3
            status, files = self.mr.clean_batch([shape(p) for p in (png, jpg)])
            self.assertIn("Images received: 2 — cleaned: 2 — errors: 0", status)
            self.assertEqual(files.get("value"), [os.path.join(out, "cleaned.png"), os.path.join(out, "cleaned.jpg")])
            for dst in files.get("value"):
                self.assertNoSecret(dst)
        shutil.rmtree(out)
        with Image.open(png) as im:
            download, _ = self.mr.pnginfo_clean(im, ".png")  # the name its script reads from the image's address
        self.assertEqual(download.get("value"), os.path.join(out, "cleaned.png"))
        self.assertEqual(sorted(os.listdir(out)), ["cleaned.png"])

    def test_an_upload_is_not_decoded_to_learn_its_format(self):
        # Forge Neo loads an image plugin (JPEG XL) that decodes the whole image while it opens
        # it: an upload without a supported extension (a .jxl picked with "All files") was
        # decoded before any size check (hundreds of MB for a file of a few KB), only to be
        # refused. Only the formats cleaned here may be opened to read the format.
        opened = []

        class DecodesWhenOpened(ImageFile.ImageFile):
            format = "MRPROBE"

            def _open(self):
                opened.append(self.fp.tell())
                raise SyntaxError("not a format cleaned here")

        def unregister():
            Image.OPEN.pop("MRPROBE", None)
            if "MRPROBE" in Image.ID:
                Image.ID.remove("MRPROBE")

        Image.init()
        Image.register_open("MRPROBE", DecodesWhenOpened, lambda prefix: prefix[:8] == b"MRPROBE!")
        self.addCleanup(unregister)
        probe = self.path("upload", "x.fake")
        with open(probe, "wb") as fh:
            fh.write(b"MRPROBE!" + bytes(64))
        with self.assertRaises(Exception):  # the plugin is registered and reached by a plain open
            Image.open(probe)
        opened.clear()
        status, _, download = self.mr.clean_single(probe)
        self.assertIn("Unsupported image format.", status)
        status, files = self.mr.clean_batch([probe])
        self.assertIn("No images in a supported format.", status)
        self.assertEqual(opened, [])
        # A phone JPEG with a second image (MPO) under a cut name is still read as a JPEG.
        mpo = self.path("upload", "photo.jp")
        noise().save(mpo, format="MPO", save_all=True, append_images=[gradient()])
        with Image.open(mpo) as im:
            self.assertEqual(im.format, "MPO")
        self.assertEqual(self.mr._upload_name(mpo), "photo.jpg")

    def test_single_image_shows_no_broken_preview_of_a_tiff(self):
        # Browsers other than Safari cannot show a TIFF: the "Cleaned image" preview of a
        # cleaned scan.tif was a broken-image icon next to "Done".
        out = os.path.join(self.root, "Metadata Removal")
        tif = self.path("upload", "scan.tif")
        gradient().save(tif, compression="tiff_lzw", description=SECRET)
        disguised = self.path("upload", "scan.png")  # TIFF data under a .png name stays a TIFF
        shutil.copyfile(tif, disguised)
        for src in (tif, disguised):
            status, preview, download = self.mr.clean_single(src)
            dst = os.path.join(out, os.path.basename(src))
            self.assertEqual((download.get("value"), download.get("visible")), (dst, True))
            self.assertNoSecret(dst)
            self.assertEqual((preview.get("value"), preview.get("visible")), (None, False), src)
            self.assertIn("TIFF", status)
        png = self.path("upload", "photo.png")
        gradient().save(png, pnginfo=png_info(parameters=SECRET))
        status, preview, download = self.mr.clean_single(png)
        self.assertEqual((preview.get("value"), preview.get("visible")), (download.get("value"), True))
        self.assertNotIn("TIFF", status)

    def test_pnginfo_button_uses_the_uploaded_name(self):
        img = gradient("RGBA")
        img.info["parameters"] = SECRET
        download, status = self.mr.pnginfo_clean(img, "00061-332599617.png")
        dst = download.get("value")
        self.assertEqual(os.path.basename(dst), "00061-332599617.png")
        self.assertNoSecret(dst)
        self.assertNotIn("still detected", status)  # no false alarm on a clean file
        self.assertIn("#3b82f6", status)  # the all-good colour

    def test_pnginfo_button_keeps_a_cut_name_after_its_last_dot(self):
        # Forge Neo cuts a long upload name to 200 bytes from its end, extension included: for a
        # prompt with a weight ("1.2 red flowers") everything after that dot was taken for an
        # extension and lost, so most of the name went and many uploads shared one short name.
        cut = "00012-3456789-一个女孩1.2 红色的花朵在阳光下" + "红色" * 40
        cut = cut.encode("utf-8")[:200].decode("utf-8", "ignore")
        named = {"a 1.2 b": "a 1.2 b.png", "a 1.2": "a 1.2.png", cut: cut + ".png",
                 "photo.jpg": "photo.png", "photo.JPEG": "photo.png", "photo.avif": "photo.png",
                 "photo.heic": "photo.png", "photo.jxl": "photo.png", "icon.ico": "icon.png",
                 "shot.pn": "shot.png", "anim.gi": "anim.png", ".png": "cleaned.png"}
        for typed, expected in named.items():
            with self.subTest(name=typed[:20]):
                download, _ = self.mr.pnginfo_clean(gradient(), typed)
                self.assertEqual(os.path.basename(download.get("value")), expected)
                os.remove(download.get("value"))

    def test_pnginfo_button_saves_a_still_png_as_documented(self):
        # The docs said it worked "like Single Image", keeping every frame of an animation: the
        # web UI hands it one decoded frame (a GIF still open), and it always saves a PNG of it.
        src = self.path("upload", "anim.gif")
        frames = [Image.new("RGB", (16, 16), colour) for colour in ("red", "lime", "blue")]
        frames[0].save(src, save_all=True, append_images=frames[1:], duration=100, loop=0, comment=SECRET_B)
        with Image.open(src) as im:
            download, _ = self.mr.pnginfo_clean(im, "anim.gif")
        dst = download.get("value")
        self.assertEqual(os.path.basename(dst), "anim.png")
        with Image.open(dst) as out:
            self.assertEqual((out.format, getattr(out, "n_frames", 1)), ("PNG", 1))
        self.assertNoSecret(dst)
        handed = gradient("RGBA")  # Forge Neo (Gradio 4) hands every upload over in RGBA, a JPEG too
        handed.putpixel((0, 0), (255, 0, 0, 255))
        self.assertEqual(handed.getchannel("A").getextrema(), (0, 255))
        download, _ = self.mr.pnginfo_clean(handed, "photo.jpg")
        self.assertEqual(os.path.basename(download.get("value")), "photo.png")
        # The README says the transparency is lost on AUTOMATIC1111 only.
        with Image.open(download.get("value")) as out:
            self.assertEqual(out.mode, "RGBA")
            self.assertTrue(out.tobytes() == handed.tobytes(), "the saved pixels changed")
        doc = " ".join(self.mr.__doc__.split())
        self.assertTrue("PNG of the first frame" in doc, "module docstring")

    def test_pnginfo_button_keeps_opaque_pixels_of_a_converted_palette_image(self):
        # AUTOMATIC1111 (Gradio 3) hands PNG Info the upload converted to RGB: the colour of a
        # palette's transparent entry is then only noted in .info. Opaque pixels of that same
        # colour (here a black outline) must not become transparent.
        for fmt in ("GIF", "PNG"):
            img = Image.new("P", (8, 8), 0)  # index 0: transparent black
            img.putpalette([0, 0, 0, 0, 0, 0, 255, 0, 0] + [0] * 759)
            img.paste(1, (2, 2, 8, 8))  # index 1: opaque black outline
            img.paste(2, (3, 3, 7, 7))  # index 2: red fill
            buf = io.BytesIO()
            img.save(buf, format=fmt, transparency=0)
            with Image.open(io.BytesIO(buf.getvalue())) as im:
                handed = ImageOps.exif_transpose(im).convert("RGB")  # Gradio 3.41's preprocess
            self.assertEqual(handed.info.get("transparency"), (0, 0, 0), fmt)
            download, _ = self.mr.pnginfo_clean(handed, "logo." + fmt.lower())
            with Image.open(download.get("value")) as out:
                alpha = out.convert("RGBA").getchannel("A")
            self.assertEqual(alpha.crop((2, 2, 8, 8)).getextrema(), (255, 255), fmt)

    def test_pnginfo_button_writes_through_a_temporary_file(self):
        # It saved straight to its final name with no size check: an empty save was reported
        # "Done." and offered for download, and a web UI closed during the save left a broken
        # <name>.png in the dedicated folder that looked like a clean copy.
        folder = os.path.join(self.root, "Metadata Removal")
        real_save, targets, empty = Image.Image.save, [], [True]

        def save(img, fp, *args, **kwargs):
            if isinstance(fp, str) and os.path.basename(os.path.dirname(fp)) == "Metadata Removal":
                targets.append(fp)
                if empty[0]:  # a full disk, a failing encoder
                    open(fp, "wb").close()
                    return None
            return real_save(img, fp, *args, **kwargs)

        with mock.patch.object(Image.Image, "save", save):
            download, status = self.mr.pnginfo_clean(gradient(), "shot.png")
            self.assertIn("0 bytes", status)
            self.assertNotIn("Done", status)
            self.assertFalse(download.get("visible"))
            self.assertEqual(os.listdir(folder), [])  # no empty copy, no temporary file left
            empty[0] = False
            targets.clear()
            download, status = self.mr.pnginfo_clean(gradient(), "shot.png")
        self.assertIn("Done", status)
        self.assertEqual(len(targets), 1)
        written = os.path.basename(targets[0])  # never the final name while being written
        self.assertTrue(written.startswith(self.mr._TMP_PREFIX) and written.endswith(".png.tmp"), written)
        self.assertEqual(os.listdir(folder), ["shot.png"])
        self.assertEqual(os.path.basename(download.get("value")), "shot.png")
        self.assertEqual(pages(download.get("value"), "RGB"), [("RGB", (48, 32), gradient().tobytes())])

    def test_pnginfo_button_adds_no_duplicate_of_the_same_image(self):
        # Every click on the same image (or the same image loaded again later) wrote another
        # byte-identical copy into the dedicated folder: shot.png, shot_1.png, shot_2.png, ...
        out = self.mr._extension_dir()
        for _ in range(3):
            download, status = self.mr.pnginfo_clean(gradient(), "shot.png")
            self.assertEqual(download.get("value"), os.path.join(out, "shot.png"))
            self.assertIn("<code>shot.png</code>", status)
        kept = raw(os.path.join(out, "shot.png"))
        for _ in range(2):  # another picture under the same name: the next free name, then reused
            download, status = self.mr.pnginfo_clean(noise(seed=1), "shot.png")
            self.assertEqual(download.get("value"), os.path.join(out, "shot_1.png"))
            self.assertIn("<code>shot_1.png</code>", status)
        self.assertTrue(raw(os.path.join(out, "shot.png")) == kept)
        # AUTOMATIC1111 passes no name: image A, image B, then A again.
        names = [os.path.basename(self.mr.pnginfo_clean(img, "")[0].get("value"))
                 for img in (gradient(), noise(seed=2), gradient())]
        self.assertEqual(names, ["cleaned.png", "cleaned_1.png", "cleaned.png"])
        self.assertEqual(files_in(out), ["cleaned.png", "cleaned_1.png", "shot.png", "shot_1.png"])  # no temp file
        for name in files_in(out):
            self.assertNoSecret(os.path.join(out, name))

    def test_image_browser_button_default_mode_keeps_original(self):
        src = self.path("lib", "00016-385795048.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        before = raw(src)
        result = self.mr.ib_delete_metadata(src)
        self.assertIsInstance(result, tuple)
        self.assertNoSecret(os.path.join(self.root, "Metadata Removal", "00016-385795048.png"))
        self.assertEqual(raw(src), before)

    def test_image_browser_button_says_an_unsupported_image_was_not_cleaned(self):
        # The Image Browser also lists formats this extension does not rewrite (.avif, .svg,
        # videos): a selected file in such a format got "Select a supported image first.", as
        # if nothing were selected, while it kept its prompt.
        for name in ("logo.svg", "00009-1.mp4", "PHOTO.SVG"):
            src = self.path("lib", name)
            with open(src, "wb") as fh:
                fh.write(b"never decoded " + SECRET_B)
            box, status = self.mr.ib_delete_metadata(src)
            self.assertEqual(box, {"__type__": "update"}, name)  # the box keeps what the Image Browser read
            self.assertNotIn("Select", status)
            self.assertIn("NOT cleaned", status)
            self.assertIn(f"<code>{os.path.splitext(name)[1]}</code>", status)
            self.assertIn(f"<code>{name}</code>", status)  # the image it is about
            self.assertEqual(raw(src), b"never decoded " + SECRET_B)
        self.assertFalse(os.path.exists(os.path.join(self.root, "Metadata Removal")))
        # The format and the name are shown escaped (they come from a file name).
        odd = self.path("lib", "x.a&b")
        with open(odd, "wb") as fh:
            fh.write(b"never decoded")
        status = self.mr.ib_delete_metadata(odd)[1]
        self.assertIn("<code>.a&amp;b</code>", status)
        self.assertIn("<code>x.a&amp;b</code>", status)
        # Nothing selected: asked to select an image.
        for selected in ("", None):
            box, status = self.mr.ib_delete_metadata(selected)
            self.assertEqual(box, {"__type__": "update"})
            self.assertIn("Select a supported image first.", status)
        # A file the Image Browser still shows that is gone (moved or deleted outside it, a
        # drive disconnected) is named: it was also told to select an image.
        for name, shown in (("gone.png", "gone.png"), ("a&b.png", "a&amp;b.png")):
            box, status = self.mr.ib_delete_metadata(self.path("lib", name))
            self.assertEqual(box, {"__type__": "update"})
            self.assertNotIn("Select", status)
            self.assertIn(f"<code>{shown}</code> was NOT cleaned", status)
            self.assertIn("not there any more", status)
        self.assertFalse(os.path.exists(os.path.join(self.root, "Metadata Removal")))

    def test_image_browser_button_keeps_to_the_output_folders_under_hide_ui_dir_config(self):
        # --hide-ui-dir-config forbids working on the server's folders from the UI (Batch from
        # Directory refuses), but the button took any path the browser sent as the selected file:
        # it copied (dedicated folder) or rewrote (overwrite) an image in any folder of the server.
        src = self.path("private", "holiday.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        before = raw(src)
        forge_stubs.CMD_OPTS.hide_ui_dir_config = True
        for mode in (self.mr.MODE_OVERWRITE, self.mr.MODE_FOLDER, self.mr.MODE_COPY):
            self.opts.mr_output_mode = mode
            for path in (src, self.path("private", "nope.png")):  # no hint whether a file exists
                with self.subTest(mode=mode, path=os.path.basename(path)):
                    (_, box), status = self.mr._ib_clean(path)  # the button's cleaning step
                    self.assertEqual(box, {"__type__": "update"})
                    self.assertIn(f"<code>{os.path.basename(path)}</code> was NOT cleaned", status)
                    self.assertIn("--hide-ui-dir-config", status)
                    self.assertNotIn("not there any more", status)
        self.assertEqual(raw(src), before)
        self.assertEqual(os.listdir(os.path.dirname(src)), ["holiday.png"])
        self.assertEqual(os.listdir(self.root), [])
        # Nor is a folder whose name only starts like the one of an output folder.
        near = self.path(os.path.basename(self.root) + "-private", "holiday.png")
        shutil.copyfile(src, near)
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        self.assertIn("was NOT cleaned", self.mr.ib_delete_metadata(near)[1])
        self.assertEqual(raw(near), before)
        # An image in the web UI's output folders is still cleaned: in the images root, and in the
        # folder of another output setting (here the Save button's, outside the images root).
        self.opts.mr_output_mode = self.mr.MODE_FOLDER
        inside = os.path.join(self.root, "txt2img-images", "a.png")
        os.makedirs(os.path.dirname(inside))
        saved = self.path("log", "images", "b.png")
        self.opts.outdir_save = os.path.join(self.tmp, "log", "images")
        for path in (inside, saved):
            gradient().save(path, pnginfo=png_info(parameters=SECRET))
            status = self.mr.ib_delete_metadata(path)[1]
            self.assertIn("<b>Done.</b>", status)
            self.assertNoSecret(os.path.join(self.root, "Metadata Removal", os.path.basename(path)))
        # Without the flag the button cleans the selected image wherever it is, as before.
        forge_stubs.CMD_OPTS.hide_ui_dir_config = False
        self.assertIn("<b>Done.</b>", self.mr.ib_delete_metadata(src)[1])
        self.assertNoSecret(os.path.join(self.root, "Metadata Removal", "holiday.png"))

    def test_image_browser_button_trusts_every_output_folder_under_the_flag(self):
        # --hide-ui-dir-config locks every output folder setting on both hosts, not only those
        # in restricted_opts: modules/options.py refuses to set an option whose component is
        # hidden, and all of them are (hide_dirs). An image in the img2img grids folder (both
        # hosts) or in Forge Neo's hires and videos folders, outside the images root, was
        # refused, and its prompt stayed in the file.
        src = self.path("private", "grid-0001.png")
        forge_stubs.CMD_OPTS.hide_ui_dir_config = True
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        for key in ("outdir_img2img_grids", "outdir_hires_samples", "outdir_videos"):
            with self.subTest(key=key):
                gradient().save(src, pnginfo=png_info(parameters=SECRET))
                setattr(self.opts, key, os.path.dirname(src))
                self.assertIn("<b>Done.</b>", self.mr.ib_delete_metadata(src)[1])
                self.assertNoSecret(src)
                setattr(self.opts, key, "")
        # A folder no output setting names is still refused.
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        before = raw(src)
        self.assertIn("was NOT cleaned", self.mr.ib_delete_metadata(src)[1])
        self.assertEqual(raw(src), before)

    def test_image_browser_button_does_not_take_a_whole_drive_for_an_output_folder(self):
        # With "Output directory" empty (the default) the images root is the folder above the txt2img
        # one: for an output folder at the top of a drive (/outputs on Linux) that is the whole
        # drive, and under --hide-ui-dir-config the button cleaned any image on it.
        src = self.path("private", "holiday.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        before = raw(src)
        forge_stubs.CMD_OPTS.hide_ui_dir_config = True
        drive = os.path.splitdrive(os.path.realpath(src))[0] + os.sep
        # A folder that does not exist: nothing is ever written there (so the dedicated-folder mode,
        # which would create its folder at the top of the drive, is not tried).
        renders = os.path.join(drive, "mr-test-renders-that-do-not-exist")
        self.opts.outdir_samples, self.opts.outdir_txt2img_samples = "", renders
        self.assertEqual(self.mr._images_root(), drive)
        for mode in (self.mr.MODE_OVERWRITE, self.mr.MODE_COPY):
            self.opts.mr_output_mode = mode
            for path in (src, self.path("private", "nope.png")):  # no hint whether a file exists
                with self.subTest(mode=mode, path=os.path.basename(path)):
                    status = self.mr.ib_delete_metadata(path)[1]
                    self.assertIn("was NOT cleaned", status)
                    self.assertIn("--hide-ui-dir-config", status)
        self.assertEqual(raw(src), before)
        self.assertEqual(os.listdir(os.path.dirname(src)), ["holiday.png"])
        # The output folder itself and the dedicated folder are still accepted.
        self.assertTrue(self.mr._in_output_folders(os.path.join(renders, "2026-01-01", "a.png")))
        self.assertTrue(self.mr._in_output_folders(os.path.join(drive, "Metadata Removal", "a.png")))
        # The flag does not lock the name of the dedicated folder: it opens no other folder.
        top = os.path.relpath(os.path.realpath(src), drive).split(os.sep)[0]
        self.opts.mr_folder_name = top
        self.assertEqual(self.mr._extension_dir(), os.path.join(drive, top))
        self.assertFalse(self.mr._in_output_folders(src))
        # A drive that cannot be looked at is not trusted, one set as "Output directory" is.
        with mock.patch.object(self.mr, "_is_drive_root", side_effect=OSError("not ready")):
            self.assertFalse(self.mr._in_output_folders(src))
            self.assertTrue(self.mr._in_output_folders(os.path.join(renders, "a.png")))
        self.opts.outdir_samples = drive
        self.assertTrue(self.mr._in_output_folders(src))

    def test_image_browser_error_message_names_the_image(self):
        # "Error while cleaning (see console)." named no image: arriving after another image was
        # selected, it read as that image's failure, while the one clicked kept its prompt.
        src = self.path("lib", "a&b.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        before = raw(src)
        for mode in (self.mr.MODE_OVERWRITE, self.mr.MODE_FOLDER, self.mr.MODE_COPY):
            self.opts.mr_output_mode = mode
            with mock.patch.object(self.mr, "strip_file", side_effect=PermissionError("in use")), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                box, status = self.mr.ib_delete_metadata(src)
            self.assertEqual(box, {"__type__": "update"}, mode)
            self.assertIn("Error while cleaning <code>a&amp;b.png</code>", status, mode)
            self.assertTrue(raw(src) == before, mode)

    def test_image_moved_or_deleted_while_it_is_cleaned_is_not_written_back(self):
        # Overwrite mode: the file is closed before the (slow) encoding, so the Image Browser's own
        # Delete and Move buttons work meanwhile. A deleted image came back, and a moved one kept its
        # prompt under "Done. Metadata removed", with a clean copy at its old path.
        src, moved = self.path("lib", "a.png"), self.path("favourites", "a.png")
        save = self.mr._save_static

        def clean(tool, act):
            def slow_save(*args, **kwargs):
                save(*args, **kwargs)
                act()
            with mock.patch.object(self.mr, "_save_static", slow_save), \
                    contextlib.redirect_stdout(io.StringIO()) as console, contextlib.redirect_stderr(io.StringIO()):
                return tool(), console.getvalue()

        def button():
            return self.mr.ib_delete_metadata(src)

        def batch():
            return self.mr.clean_directory(os.path.dirname(src), False)

        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        for act in (lambda: os.remove(src), lambda: os.replace(src, moved)):
            for tool in (button, batch):
                gradient().save(src, pnginfo=png_info(parameters=SECRET))
                before = raw(src)
                if os.path.exists(moved):
                    os.remove(moved)
                with self.subTest(tool=tool.__name__):
                    result, console = clean(tool, act)
                    self.assertEqual(os.listdir(os.path.dirname(src)), [])  # nor a temporary file
                    if os.path.exists(moved):
                        self.assertEqual(raw(moved), before)
                    status = result[1] if tool is button else result
                    self.assertIn("moved, renamed or deleted while it was being cleaned", status)
                    self.assertNotIn("Metadata removed", status)
                    if tool is button:
                        self.assertEqual(result[0], {"__type__": "update"})
                        self.assertIn("<code>a.png</code> was NOT cleaned", status)
                    else:
                        self.assertIn("cleaned: 0 — errors: 1", status)
        # Automatic cleaning writes in place too; a clean copy elsewhere is still made.
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        with self.assertRaisesRegex(OSError, "while it was being cleaned"):
            clean(lambda: self.mr.strip_file(src, src), lambda: os.remove(src))
        self.assertEqual(os.listdir(os.path.dirname(src)), [])
        self.opts.mr_output_mode = self.mr.MODE_FOLDER
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        self.assertIn("Done.", clean(button, lambda: os.replace(src, moved))[0][1])
        self.assertNoSecret(os.path.join(self.root, "Metadata Removal", "a.png"))

    def test_image_replaced_while_it_is_cleaned_keeps_its_new_version(self):
        # Overwrite mode: a new version saved under the same name during the (slow) encoding, e.g. by a
        # photo editor or by a generation that reuses the file name, was replaced by the clean copy of
        # the old one, for good, under "Done. Metadata removed".
        src, new = self.path("lib", "a.png"), self.path("new", "a.png")
        gradient(size=(64, 40)).save(new, pnginfo=png_info(parameters="NEW-" + SECRET))
        newer = raw(new)
        save = self.mr._save_static

        def replaced():  # as the web UI saves: a temporary file, then os.replace
            shutil.copyfile(new, src + ".new")
            os.replace(src + ".new", src)

        def rewritten():  # as an editor that writes into the same file
            with open(src, "wb") as fh:
                fh.write(newer)

        def same_size():  # only its date tells it from the old one
            st = os.stat(src)
            os.utime(src, ns=(st.st_atime_ns, st.st_mtime_ns + 2 * 10 ** 9))

        def clean(tool, act):
            def slow_save(*args, **kwargs):
                save(*args, **kwargs)
                act()
            gradient().save(src, pnginfo=png_info(parameters=SECRET))
            os.utime(src, (10 ** 9, 10 ** 9))
            with mock.patch.object(self.mr, "_save_static", slow_save), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return tool()

        def button():
            return self.mr.ib_delete_metadata(src)[1]

        def batch():
            return self.mr.clean_directory(os.path.dirname(src), False)

        def direct():  # automatic cleaning
            with self.assertRaises(OSError) as caught:
                self.mr.strip_file(src, src)
            return str(caught.exception)

        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        for act in (replaced, rewritten, same_size):
            for tool in (button, batch, direct):
                for ids in (contextlib.nullcontext, no_file_ids):
                    with self.subTest(act=act.__name__, tool=tool.__name__, ids=ids.__name__), ids():
                        status = clean(tool, act)
                        if act is same_size:
                            with Image.open(src) as im:
                                self.assertEqual(im.info.get("parameters"), SECRET)
                        else:
                            self.assertTrue(raw(src) == newer)
                        self.assertEqual(os.listdir(os.path.dirname(src)), ["a.png"])  # nor a temporary file
                        self.assertIn("changed or replaced while it was being cleaned", status)
                        self.assertNotIn("Metadata removed", status)
                        if tool is button:
                            self.assertIn("<code>a.png</code> was NOT cleaned", status)
                        elif tool is batch:
                            self.assertIn("cleaned: 0 — errors: 1", status)
        # An image only read meanwhile (its access time changes) is cleaned.
        self.assertIn("Metadata removed", clean(button, lambda: os.utime(src, (10 ** 9 + 500, 10 ** 9))))
        self.assertNoSecret(src)
        # So is one replaced while its clean copy is saved elsewhere: the copy is of the image as read.
        self.opts.mr_output_mode = self.mr.MODE_FOLDER
        self.assertIn("Done.", clean(button, replaced))
        self.assertTrue(raw(src) == newer)
        self.assertNoSecret(os.path.join(self.mr._extension_dir(), "a.png"))

    def test_image_browser_button_says_why_an_image_is_refused(self):
        # Batch from Directory named the reason, the button said only "Error while cleaning a.png (see
        # console)", as for an unexpected error.
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        src = self.path("lib", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        reasons = {name: text for name, text in vars(self.mr).items()
                   if re.fullmatch(r"_[A-Z0-9_]+_ERROR", name) and isinstance(text, str)}
        self.assertEqual(set(reasons.values()), set(self.mr._REFUSALS))  # a new reason goes there too
        self.assertGreater(len(reasons), 15)
        for name, text in reasons.items():
            with self.subTest(name), mock.patch.object(self.mr, "strip_file", side_effect=OSError(text)), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                status = self.mr.ib_delete_metadata(src)[1]
            self.assertIn(f"<code>a.png</code> was NOT cleaned: {html.escape(text.rstrip('.'))}.</", status)
        # Reasons with a text of their own for each image: a real file for each.
        frames = [gradient(size=(8, 8)), Image.new("RGB", (8, 8), "red"), Image.new("RGB", (8, 8), "blue")]
        frames[0].save(src, save_all=True, append_images=frames[1:])
        with mock.patch.object(self.mr, "_MAX_FRAMES", 2), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            status = self.mr.ib_delete_metadata(src)[1]
        self.assertIn("<code>a.png</code> was NOT cleaned: Image has too many frames or pages (3 &gt; 2).</", status)

    def test_error_without_a_text_of_its_own_says_what_went_wrong(self):
        # Python's MemoryError has no text: an image too big for the free memory was listed as
        # "big.png — " and Single Image showed only "Error: ".
        src = self.path("lib", "big.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        before = raw(src)
        tools = {
            "directory": lambda: self.mr.clean_directory(os.path.dirname(src), False),
            "batch": lambda: self.mr.clean_batch([src])[0],
            "single": lambda: self.mr.clean_single(src)[0],
            "pnginfo": lambda: self.mr.pnginfo_clean(gradient(), "big.png")[1],
            "browser": lambda: self.mr.ib_delete_metadata(src)[1],
            "upload step": lambda: self.mr._ticketed(mock.Mock(side_effect=error), 1, "Single Image")([src])[1][1][0],
        }
        memory = "not enough free memory"
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        for error, text in ((MemoryError(), memory), (MemoryError("no <8 GiB>"), "no &lt;8 GiB&gt;"),
                            (ValueError(), "ValueError"), (ValueError("bad <header>"), "bad &lt;header&gt;")):
            for tool, run in tools.items():
                with self.subTest(tool=tool, error=repr(error)), \
                        mock.patch.object(self.mr, "strip_file", mock.Mock(side_effect=error)), \
                        mock.patch.object(self.mr, "_build_clean_static", mock.Mock(side_effect=error)), \
                        contextlib.redirect_stdout(io.StringIO()) as console, \
                        contextlib.redirect_stderr(io.StringIO()):
                    message = run()
                    if tool == "browser" and not isinstance(error, MemoryError):
                        self.assertIn("(see console)", message)  # which has the traceback
                        continue
                    self.assertIn(text, message)
                    if tool == "browser":
                        self.assertIn("<code>big.png</code> was NOT cleaned: " + text, message)
                    elif tool != "pnginfo":  # which logs no error
                        self.assertIn(html.unescape(text), console.getvalue())
        self.assertEqual(raw(src), before)
        self.assertEqual(os.listdir(os.path.dirname(src)), ["big.png"])

    def test_messages_show_file_names_escaped(self):
        # The messages are HTML: a file or folder name is shown escaped (on Linux and macOS a name
        # can also hold < and >, here only &). Here the errors and the lists of Batch from
        # Directory; the folders and the Image Browser button in the next test.
        def check(message, where):
            self.assertIn("a&amp;b", message, where)
            self.assertNotIn("a&b", message, where)

        bad = self.path("broken", "a&b.png")
        with open(bad, "wb") as fh:
            fh.write(b"not an image")
        check(self.mr.clean_single(bad)[0], "Single Image error")
        check(self.mr.clean_directory(os.path.dirname(bad), False), "Batch from Directory errors")
        check(self.mr.clean_directory(self.path("gone", "a&b"), False), "Input directory not found")
        locked = os.path.dirname(self.path("locked", "a&b", "x.png"))
        denied = PermissionError(13, "Access is denied", locked)
        with mock.patch.object(os, "listdir", side_effect=denied):
            report = self.mr.clean_directory(locked, False)
        self.assertIn("Cannot read the directory", report)
        check(report, "Cannot read the directory")
        # Files in a format that is not cleaned: listed by Batch from Directory and Batch
        # Process, and named by the Image Browser button.
        other = self.path("formats", "x.a&b")
        for name in ("a&b.mp4", "x.a&b"):
            with open(self.path("formats", name), "wb") as fh:
                fh.write(b"not an image")
        check(self.mr.clean_directory(os.path.dirname(other), False), "Batch from Directory: not cleaned")
        check(self.mr.clean_batch([other])[0], "Batch Process: not cleaned")
        check(self.mr.ib_delete_metadata(other)[1], "Image Browser: not a supported image format")
        check(self.mr.pnginfo_clean(gradient(), "a&b.png")[1], "PNG Info")
        src = self.path("dirty", "a&b.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        with mock.patch.object(self.mr, "_residual_metadata", return_value=["tEXt:parameters"]):
            check(self.mr.clean_directory(os.path.dirname(src), False), "metadata still detected")
        # A clean copy in copy mode, selected in the Image Browser.
        self.opts.mr_output_mode = self.mr.MODE_COPY
        copy = self.path("copies", "a&b_clean.png")
        gradient().save(copy)
        check(self.mr.ib_delete_metadata(copy)[1], "already a clean copy")
        # Overwrite mode: a .txt with the prompt next to the image, and another name of the image.
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        with open(self.path("dirty", "a&b.txt"), "w", encoding="utf8") as fh:
            fh.write(f"{SECRET}\nSteps: 20, Sampler: Euler a, Seed: 1\n")
        check(self.mr.clean_directory(os.path.dirname(src), False), "txt with the prompt")
        original = self.path("library", "a&b.png")
        gradient().save(original, pnginfo=png_info(parameters=SECRET))
        link = self.path("favorites", "a&b.png")
        try:
            os.link(original, link)
        except (AttributeError, NotImplementedError, OSError):
            return  # no hard links on this system
        report = self.mr.clean_directory(os.path.dirname(link), False)
        self.assertIn("hard link", report)
        check(report, "hard links")

    def test_messages_show_folder_names_and_image_browser_names_escaped(self):
        # The dedicated folder (named «a&b» in Settings) in every message that names it, the
        # other lists of Batch from Directory, and every answer of the Image Browser button.
        def check(message, where):
            self.assertIn("a&amp;b", message, where)
            self.assertNotIn("a&b", message, where)

        self.opts.mr_folder_name = "a&b"
        ext_dir = self.mr._extension_dir()
        self.assertEqual(os.path.basename(ext_dir), "a&b")
        upload = self.path("uploads", "x.png")
        gradient().save(upload, pnginfo=png_info(parameters=SECRET))
        check(self.mr.clean_single(upload)[0], "Single Image: Saved to")
        check(self.mr.clean_batch([upload])[0], "Batch Process: Saved to")
        check(self.mr.pnginfo_clean(gradient(), "x.png")[1], "PNG Info: Saved to")
        denied = PermissionError(13, "Permission denied", os.path.join(ext_dir, "x.png"))
        with mock.patch.object(self.mr, "_place_clean", side_effect=denied):
            check(self.mr.pnginfo_clean(gradient(), "x.png")[1], "PNG Info error")
        lib = os.path.dirname(self.path("lib", "a&b.png"))
        gradient().save(os.path.join(lib, "a&b.png"), pnginfo=png_info(parameters=SECRET))
        check(self.mr.clean_directory(lib, False), "Batch from Directory: Saved in")
        check(self.mr.clean_directory(ext_dir, False), "folder inside the dedicated folder")
        os.remove(os.path.join(lib, "a&b.png"))
        report = self.mr.clean_directory(self.root, True)  # only the dedicated folder in it
        self.assertIn("inside it is skipped", report)
        check(report, "dedicated folder skipped")
        # A subfolder that cannot be listed.
        gradient().save(os.path.join(lib, "c.png"), pnginfo=png_info(parameters=SECRET))
        walk = os.walk

        def denied_walk(top, **kw):
            found = walk(top, **kw)
            yield next(found)
            kw["onerror"](PermissionError(13, "Access is denied", os.path.join(top, "a&b")))
            yield from found

        with mock.patch.object(os, "walk", denied_walk):
            report = self.mr.clean_directory(lib, True)
        self.assertIn("could not be scanned", report)
        check(report, "folder that could not be scanned")
        os.makedirs(os.path.join(lib, "a&b"))  # one whose link cannot be resolved: the error names it
        canon = self.mr._canon

        def failing_canon(path):
            if os.path.dirname(path) == lib:
                raise OSError(22, "Invalid argument", path)
            return canon(path)

        with mock.patch.object(self.mr, "_canon", failing_canon):
            report = self.mr.clean_directory(lib, True)
        self.assertIn("Invalid argument", report)
        check(report, "folder that could not be resolved")
        os.rmdir(os.path.join(lib, "a&b"))
        # The Image Browser button, dedicated-folder mode: a copy, then the copy itself.
        image = os.path.join(lib, "a&b.png")  # another picture than the a&b.png cleaned above
        noise(seed=3).save(image, pnginfo=png_info(parameters=SECRET))
        _, status = self.mr.ib_delete_metadata(image)
        self.assertIn("Cleaned copy saved in", status)
        check(status, "Image Browser: saved in ... as")
        _, status = self.mr.ib_delete_metadata(image)
        self.assertIn("Identical clean copy already in", status)
        check(status, "Image Browser: identical copy already in")
        _, status = self.mr.ib_delete_metadata(os.path.join(ext_dir, "a&b.png"))
        self.assertIn("is already in the dedicated folder", status)
        check(status, "Image Browser: already in the dedicated folder")
        # Copy mode: a copy; the user's own picture under the copy name; a copy-named file that
        # still holds metadata, with no original next to it (Batch from Directory lists it).
        self.opts.mr_output_mode = self.mr.MODE_COPY
        _, status = self.mr.ib_delete_metadata(image)
        self.assertIn("Clean copy saved as", status)
        check(status, "Image Browser: Clean copy saved as")
        other = os.path.dirname(self.path("other", "a&b.png"))
        gradient().save(os.path.join(other, "a&b.png"), pnginfo=png_info(parameters=SECRET))
        noise().save(os.path.join(other, "a&b_clean.png"), pnginfo=png_info(parameters="their own"))
        _, status = self.mr.ib_delete_metadata(os.path.join(other, "a&b.png"))
        self.assertIn("was not copied", status)
        check(status, "Image Browser: was not copied")
        os.remove(os.path.join(other, "a&b.png"))
        report = self.mr.clean_directory(other, False)
        self.assertIn("named like clean copies", report)
        check(report, "copy-named files with metadata")
        # A copy suffix with & in Settings: every line that names it.
        self.opts.mr_copy_suffix = "_a&b"
        pairs = os.path.dirname(self.path("pairs", "x.png"))
        gradient().save(os.path.join(pairs, "x.png"), pnginfo=png_info(parameters=SECRET))
        check(self.mr.clean_directory(pairs, False), "Batch from Directory: Saved as clean copies")
        report = self.mr.clean_directory(pairs, False)
        self.assertIn("Skipped as clean copies", report)
        check(report, "Batch from Directory: Skipped as clean copies")
        _, status = self.mr.ib_delete_metadata(os.path.join(pairs, "x_a&b.png"))
        self.assertIn("is already a clean copy", status)
        check(status, "Image Browser: already a clean copy")
        alone = os.path.dirname(self.path("alone", "y_a&b.png"))
        gradient().save(os.path.join(alone, "y_a&b.png"), pnginfo=png_info(parameters=SECRET))
        report = self.mr.clean_directory(alone, False)
        self.assertIn("No images to clean here", report)
        check(report, "Batch from Directory: only copy-named files")
        self.opts.mr_copy_suffix = "_clean"
        # Overwrite mode, and an error.
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        _, status = self.mr.ib_delete_metadata(image)
        self.assertIn("original overwritten", status)
        check(status, "Image Browser: Metadata removed from")
        gradient().save(image, pnginfo=png_info(parameters=SECRET))
        with mock.patch.object(self.mr, "strip_file", side_effect=OSError("file locked")), \
                contextlib.redirect_stderr(io.StringIO()):
            _, status = self.mr.ib_delete_metadata(image)
        self.assertIn("Error while cleaning", status)
        check(status, "Image Browser error")

    def test_image_browser_button_makes_no_copy_of_a_clean_copy(self):
        # Copy mode: the Image Browser lists the clean copy next to its original, and the button
        # on it wrote a copy of the copy, a_clean_clean.png (and a_clean_clean_clean.png from that
        # one when it was clicked in turn).
        self.opts.mr_output_mode = self.mr.MODE_COPY
        folder = os.path.dirname(self.path("lib", "a.png"))
        gradient().save(os.path.join(folder, "a.png"), pnginfo=png_info(parameters=SECRET))
        stealth(gradient("RGBA"), SECRET).save(os.path.join(folder, "s.png"), pnginfo=png_info(parameters=SECRET))
        for name in ("a.png", "s.png"):
            self.mr.ib_delete_metadata(os.path.join(folder, name))
        before = {name: raw(os.path.join(folder, name)) for name in ("a_clean.png", "s_clean.png")}
        for _ in range(2):
            for name in before:
                box, status = self.mr.ib_delete_metadata(os.path.join(folder, name))
                self.assertEqual(box, {"__type__": "update"})
                self.assertIn(f"<code>{name}</code> is already a clean copy", status)
                self.assertNotIn("_clean_clean", status)
        # The prompt hidden in the pixels of s_clean.png (no cleaning removes it) is still reported.
        self.assertIn("metadata still detected", status)
        self.assertEqual(sorted(os.listdir(folder)), ["a.png", "a_clean.png", "s.png", "s_clean.png"])
        self.assertTrue({name: raw(os.path.join(folder, name)) for name in before} == before)
        # Named like a copy but holding metadata a cleaning removes, its original not next to it
        # (e.g. a file the user named so): a clean copy is made, the file itself stays intact.
        dirty = os.path.join(folder, "portrait_clean.png")
        noise().save(dirty, pnginfo=png_info(parameters=SECRET))
        kept = raw(dirty)
        _, status = self.mr.ib_delete_metadata(dirty)
        self.assertIn("portrait_clean_clean.png", status)
        self.assertNoSecret(os.path.join(folder, "portrait_clean_clean.png"))
        self.assertTrue(raw(dirty) == kept)
        # Clicked again, it writes the same copy again: the copy's name is reserved, no new file.
        listed = sorted(os.listdir(folder))
        _, status = self.mr.ib_delete_metadata(dirty)
        self.assertIn("portrait_clean_clean.png", status)
        self.assertEqual(sorted(os.listdir(folder)), listed)
        # Only a file named like a copy is left as it is: an original without metadata still
        # gets its copy...
        gradient().save(os.path.join(folder, "b.png"))
        _, status = self.mr.ib_delete_metadata(os.path.join(folder, "b.png"))
        self.assertNotIn("already a clean copy", status)
        self.assertIn("Clean copy saved as <code>b_clean.png</code>", status)
        self.assertNoSecret(os.path.join(folder, "b_clean.png"))
        # ...and only in copy mode: the other modes clean a file named like a copy as any other
        # (the dedicated folder gets its copy, overwrite mode cleans it in place).
        self.opts.mr_output_mode = self.mr.MODE_FOLDER
        _, status = self.mr.ib_delete_metadata(os.path.join(folder, "a_clean.png"))
        self.assertNotIn("already a clean copy", status)
        self.assertIn("Cleaned copy saved in", status)
        self.assertNoSecret(os.path.join(self.root, "Metadata Removal", "a_clean.png"))
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        _, status = self.mr.ib_delete_metadata(os.path.join(folder, "a_clean.png"))
        self.assertNotIn("already a clean copy", status)
        self.assertIn("Metadata removed from <code>a_clean.png</code> (original overwritten).", status)

    def test_image_browser_button_makes_no_copy_of_a_copy_in_the_dedicated_folder(self):
        # Default mode, the Image Browser showing the dedicated folder (its Others tab, or a tab
        # whose folder holds it): the button on a clean copy there encoded it again as a_1.webp,
        # then a_1_1.webp, ..., one more file and one more lossy generation per click (Batch
        # from Directory refuses that folder).
        out = self.mr._extension_dir()
        lib = os.path.dirname(self.path("lib", "a.webp"))
        noise(size=(96, 64)).save(os.path.join(lib, "a.webp"), exif=exif_bytes(), quality=80)
        noise(size=(96, 64)).save(os.path.join(lib, "b.jpg"), exif=exif_bytes(), quality=85, progressive=True)
        stealth(gradient("RGBA"), SECRET).save(os.path.join(lib, "s.png"), pnginfo=png_info(parameters=SECRET))
        for name in ("a.webp", "b.jpg", "s.png"):
            self.mr.ib_delete_metadata(os.path.join(lib, name))
        self.mr.clean_directory(self.tmp, True)  # also the copies Batch from Directory keeps in subfolders
        copies = files_in(out)
        self.assertIn("lib/a.webp", copies)
        before = {name: raw(os.path.join(out, *name.split("/"))) for name in copies}
        typed = [out]
        if out.upper() != out and os.path.isfile(os.path.join(out.upper(), "a.webp")):
            typed.append(out.upper())  # a tab folder typed in another letter case (Windows)
        for folder in typed:
            for name in copies:
                box, status = self.mr.ib_delete_metadata(os.path.join(folder, *name.split("/")))
                self.assertEqual(box, {"__type__": "update"}, name)
                self.assertIn(f"<code>{os.path.basename(name)}</code> is already in the dedicated folder", status)
                self.assertNotIn("Cleaned copy saved", status)
                # The prompt hidden in the pixels of s.png (no cleaning removes it) is still reported.
                self.assertEqual("metadata still detected" in status, name.endswith("s.png"), name)
        self.assertEqual(files_in(out), copies)
        self.assertTrue({name: raw(os.path.join(out, *name.split("/"))) for name in copies} == before)
        # A file there that still holds metadata a cleaning removes (e.g. put there by hand) still
        # gets a clean copy; the file itself stays as it is.
        dirty = os.path.join(out, "c.png")
        noise().save(dirty, pnginfo=png_info(parameters=SECRET))
        kept = raw(dirty)
        _, status = self.mr.ib_delete_metadata(dirty)
        self.assertIn("<code>c_1.png</code>", status)
        self.assertNoSecret(os.path.join(out, "c_1.png"))
        self.assertTrue(raw(dirty) == kept)

    def test_a_file_in_a_format_not_written_here_is_never_taken_for_a_clean_copy(self):
        # Pillow does not say that a Photoshop file holds XMP, nor that an icon holds a PNG with
        # text: named like a clean copy, or put into the dedicated folder, it was called clean, and
        # with a.png next to it the user's own a_clean.png was replaced by the copy of a.png.
        png = io.BytesIO()
        gradient(size=(16, 16)).save(png, format="PNG", pnginfo=png_info(parameters=SECRET))
        png = png.getvalue()
        icon = struct.pack("<3H4B2H2I", 0, 1, 1, 16, 16, 0, 0, 1, 24, len(png), 22) + png
        for fmt, data in (("PSD", CoreCleaning.photoshop_file(self)), ("ICO", icon)):
            with self.subTest(fmt):
                self.assertIn(SECRET_B, data)
                self.opts.mr_output_mode = self.mr.MODE_COPY
                own = self.path(fmt, "a_clean.png")
                folder = os.path.dirname(own)
                with open(own, "wb") as fh:
                    fh.write(data)
                with Image.open(own) as im:
                    self.assertEqual(im.format, fmt)
                self.assertIn("<code>a_clean.png</code>", self.mr.clean_directory(folder, False))
                _, status = self.mr.ib_delete_metadata(own)
                self.assertNotIn("already a clean copy", status)
                copied = os.path.join(folder, "a_clean_clean.png")
                if fmt == "PSD":  # never rewritten: the button says why
                    self.assertIn("Photoshop file", status)
                    self.assertFalse(os.path.exists(copied))
                else:
                    self.assertNoSecret(copied)
                    self.assertEqual(self.mr._removable_metadata(copied), [])
                # Its original appears: the file is still the user's own.
                gradient().save(os.path.join(folder, "a.png"), pnginfo=png_info(parameters=SECRET))
                report = self.mr.clean_directory(folder, False)
                self.assertIn("errors: 1", report)
                self.assertIn("a format it does not write", report)
                self.assertEqual(raw(own), data)
                self.opts.mr_output_mode = self.mr.MODE_FOLDER
                kept = os.path.join(self.mr._extension_dir(), fmt + ".png")
                os.makedirs(os.path.dirname(kept), exist_ok=True)
                with open(kept, "wb") as fh:
                    fh.write(data)
                _, status = self.mr.ib_delete_metadata(kept)
                self.assertNotIn("is already in the dedicated folder", status)
                copied = os.path.join(os.path.dirname(kept), fmt + "_1.png")
                if fmt == "PSD":
                    self.assertIn("Photoshop file", status)
                    self.assertFalse(os.path.exists(copied))
                else:
                    self.assertNoSecret(copied)
                self.assertEqual(raw(kept), data)

    def test_image_browser_button_does_not_decode_an_image_over_the_size_limit(self):
        # A copy-named image without its original (copy mode) or one already in the dedicated
        # folder: the button looked for a prompt hidden in its pixels by decoding it whole, before
        # any size check, also an image over the extension's own limit against decompression bombs
        # (another extension can raise or turn off Pillow's limit: a crafted 300-megapixel PNG of
        # 36 KB took about 600 MB of memory). Every cleaning refuses such an image undecoded.
        out = self.mr._extension_dir()
        os.makedirs(out)
        folder = os.path.dirname(self.path("lib", "x"))
        cases = ((self.mr.MODE_COPY, os.path.join(folder, "huge_clean.png"), "is already a clean copy"),
                 (self.mr.MODE_FOLDER, os.path.join(out, "huge.png"), "is already in the dedicated folder"))
        for _mode, path, _says in cases:
            stealth(gradient("RGBA", size=(40, 30)), SECRET).save(path)  # 1200 pixels
        loads = []
        real_load = ImageFile.ImageFile.load

        def counting(im):
            loads.append(im.size)
            return real_load(im)

        with mock.patch.object(Image, "MAX_IMAGE_PIXELS", None), \
                mock.patch.object(ImageFile.ImageFile, "load", counting):
            for limit, decoded in ((1000, False), (self.mr._MAX_IMAGE_PIXELS, True)):
                with mock.patch.object(self.mr, "_MAX_IMAGE_PIXELS", limit):
                    for mode, path, says in cases:
                        self.opts.mr_output_mode = mode
                        del loads[:]
                        _, status = self.mr.ib_delete_metadata(path)
                        self.assertIn(says, status, (limit, mode))
                        # Below the limit the pixels are still read: the hidden prompt is reported.
                        self.assertEqual(bool(loads), decoded, (limit, mode))
                        self.assertEqual("metadata still detected" in status, decoded, (limit, mode))

    def test_copy_named_file_the_image_library_cannot_open_is_never_called_clean(self):
        # Copy mode: a copy-named PNG with the prompt that the image library refuses to open (a
        # compressed text chunk over 1 MiB once inflated, a text chunk with a bad checksum) or a
        # damaged file was called "already a clean copy": no copy made, the prompt still inside.
        self.opts.mr_output_mode = self.mr.MODE_COPY
        folder = os.path.dirname(self.path("lib", "w_clean.png"))
        info = png_info(parameters=SECRET)
        info.add_text("workflow", (SECRET + " ") * (PngImagePlugin.MAX_TEXT_CHUNK // len(SECRET) + 1), zip=True)
        gradient().save(os.path.join(folder, "w_clean.png"), pnginfo=info)
        buf = io.BytesIO()
        gradient().save(buf, format="PNG")
        data = buf.getvalue()
        bad = bytearray(png_chunk(b"tEXt", b"parameters\x00" + SECRET_B))
        bad[-1] ^= 0xFF  # a wrong checksum: the prompt is still readable in the file
        with open(os.path.join(folder, "crc_clean.png"), "wb") as fh:
            fh.write(data[:33] + bytes(bad) + data[33:])  # after the signature and IHDR
        with open(os.path.join(folder, "broken_clean.png"), "wb") as fh:
            fh.write(b"not an image " + SECRET_B)
        # A JPEG cut right after its EXIF (the prompt in it), e.g. by an interrupted transfer.
        buf = io.BytesIO()
        noise().save(buf, format="JPEG", quality=90, exif=exif_bytes())
        data = buf.getvalue()
        at = data.index(b"\xff\xe1")
        with open(os.path.join(folder, "cut_clean.jpg"), "wb") as fh:
            fh.write(data[:at + 2 + struct.unpack(">H", data[at + 2:at + 4])[0]])
        before = {name: raw(os.path.join(folder, name)) for name in os.listdir(folder)}
        for name in ("w_clean.png", "crc_clean.png", "broken_clean.png", "cut_clean.jpg"):
            with self.assertRaises(Exception):
                Image.open(os.path.join(folder, name))
        self.assertIn(SECRET_B, before["cut_clean.jpg"])
        # Batch from Directory names the two PNG files among the copies that still hold metadata,
        # and the two that cannot be read at all among them too (it counted them as clean copies).
        report = self.mr.clean_directory(folder, False)
        for name in ("w_clean.png", "crc_clean.png", "broken_clean.png", "cut_clean.jpg"):
            self.assertIn(f"<code>{name}</code>", report)
        for name in ("broken_clean.png", "cut_clean.jpg"):
            self.assertIn(f"<code>{name}</code> — cannot be read", report)
        self.assertNotIn("<code>w_clean.png</code> — cannot be read", report)
        with contextlib.redirect_stderr(io.StringIO()):
            _, status = self.mr.ib_delete_metadata(os.path.join(folder, "w_clean.png"))
            self.assertNotIn("already a clean copy", status)
            self.assertIn("w_clean_clean.png", status)
            self.assertNoSecret(os.path.join(folder, "w_clean_clean.png"))
            for name in ("crc_clean.png", "broken_clean.png", "cut_clean.jpg"):
                _, status = self.mr.ib_delete_metadata(os.path.join(folder, name))
                self.assertNotIn("already a clean copy", status)
                self.assertIn(f"Error while cleaning <code>{name}</code>", status)
        self.assertTrue({name: raw(os.path.join(folder, name)) for name in before} == before)
        self.assertEqual(sorted(os.listdir(folder)), sorted(before) + ["w_clean_clean.png"])

    def test_copy_named_jpeg_with_metadata_the_image_library_does_not_list_is_never_called_clean(self):
        # Copy mode: a copy-named JPEG whose only metadata the image library keeps out of its
        # info (an IPTC caption, a C2PA segment, and XMP on Pillow 9.5) was called "already a
        # clean copy" by the Image Browser button and left out of Batch from Directory's list.
        self.opts.mr_output_mode = self.mr.MODE_COPY
        folder = os.path.dirname(self.path("lib", "i_clean.jpg"))
        iptc = b"\x1c\x02\x78" + struct.pack(">H", len(SECRET_B)) + SECRET_B  # 2:120 caption
        segments = {"i_clean.jpg": (0xED, b"Photoshop 3.0\x00" + b"8BIM\x04\x04\x00\x00"
                                    + struct.pack(">I", len(iptc)) + iptc),
                    "c_clean.jpg": (0xEB, b"JP\x00\x00\x00\x00\x00\x01" + SECRET_B)}
        for name, (marker, payload) in segments.items():
            noise().save(os.path.join(folder, name), quality=90)
            data = raw(os.path.join(folder, name))
            at = 4 + struct.unpack(">H", data[4:6])[0]  # after the JFIF header
            with open(os.path.join(folder, name), "wb") as fh:
                fh.write(data[:at] + bytes((0xFF, marker)) + struct.pack(">H", len(payload) + 2) + payload
                         + data[at:])
        noise().save(os.path.join(folder, "x_clean.jpg"), quality=90)
        add_jpeg_xmp(os.path.join(folder, "x_clean.jpg"))
        noise().save(os.path.join(folder, "ok_clean.jpg"), quality=90)  # a clean copy: nothing but the image
        Image.new("CMYK", (16, 16), (0, 40, 80, 0)).save(os.path.join(folder, "k_clean.jpg"))  # Adobe header
        photo = self.path("photos", "p.jpg")
        noise().save(photo, quality=90, exif=exif_bytes(), icc_profile=b"\x00" * 128)
        self.mr.strip_file(photo, os.path.join(folder, "p_clean.jpg"))  # a copy this extension made
        dirty, clean = ("i_clean.jpg", "c_clean.jpg", "x_clean.jpg"), ("ok_clean.jpg", "k_clean.jpg", "p_clean.jpg")
        before = {name: raw(os.path.join(folder, name)) for name in dirty + clean}
        for name in dirty:
            self.assertIn(SECRET_B, before[name])
        report = self.mr.clean_directory(folder, False)
        for name in dirty:
            self.assertIn(f"<code>{name}</code>", report)
        for name in clean:
            self.assertNotIn(f"<code>{name}</code>", report)
        for name in dirty:
            _, status = self.mr.ib_delete_metadata(os.path.join(folder, name))
            self.assertNotIn("already a clean copy", status)
            self.assertNoSecret(os.path.join(folder, name.replace(".jpg", "_clean.jpg")))
        for name in clean:
            _, status = self.mr.ib_delete_metadata(os.path.join(folder, name))
            self.assertIn("already a clean copy", status)
        self.assertTrue({name: raw(os.path.join(folder, name)) for name in before} == before)
        self.assertEqual(len(os.listdir(folder)), len(before) + len(dirty))

    def test_every_text_or_metadata_tag_of_a_tiff_is_found(self):
        # The check behind "already a clean copy" and Batch from Directory's list of copies that
        # still hold metadata, one tag at a time (the EXIF, ICC and GPS blocks are in the next test).
        # The numbers are written here, not taken from the module: one dropped there must fail.
        for tag in (269, 270, 271, 272, 285, 305, 306, 315, 316, 700, 33432, 33723, 34377, 37510, 37724,
                    40091, 40092, 40093, 40094, 40095):
            with self.subTest(tag=tag):
                path = self.path("lib", f"{tag}.tif")
                tags = TiffImagePlugin.ImageFileDirectory_v2()
                tags.tagtype[tag] = 7  # plain bytes, whatever the tag's usual type
                tags[tag] = SECRET_B
                gradient().save(path, tiffinfo=tags)
                self.assertIn(SECRET_B, raw(path))
                self.assertIn(f"tiff:{tag}", self.mr._removable_metadata(path))

    def test_files_with_metadata_outside_the_text_fields_are_never_called_clean(self):
        # A copy-named file (copy mode) or a file put by hand into the dedicated folder whose
        # metadata sits where the quick check did not look (a PNG C2PA or ICC chunk, a TIFF
        # Photoshop, EXIF, GPS or ICC block, data after the end of a JPEG, a WebP ICC profile) was called
        # "already a clean copy" / "already in the dedicated folder": nothing was cleaned and
        # the prompt stayed. Every copy the extension writes still counts as clean.
        def png_with(kind, body):
            buf = io.BytesIO()
            noise().save(buf, format="PNG")
            data = buf.getvalue()
            return data[:33] + png_chunk(kind, body) + data[33:]  # after the signature and IHDR

        def save(image, **kwargs):
            buf = io.BytesIO()
            image.save(buf, **kwargs)
            return buf.getvalue()

        def second_page_with(tags):  # a two-page TIFF whose second page only has the tags
            path = self.path("pages", "one.tif")
            noise(seed=2).save(path, tiffinfo=tags)
            with Image.open(path) as page:  # Pillow writes its XMP block again on that page
                return save(noise(), format="TIFF", save_all=True, append_images=[page])

        def avif_with_icc():  # Pillow 9.5 cannot write an AVIF: the case is left out below
            try:
                return save(noise(), format="AVIF", icc_profile=b"\x00" * 64 + SECRET_B)
            except (KeyError, OSError, ValueError):
                return b""

        exif = Image.Exif()
        exif.get_ifd(0x8769)[0x9286] = SECRET  # UserComment in the EXIF block
        gps = Image.Exif()
        gps.get_ifd(0x8825)[0x1B] = b"ASCII\x00\x00\x00" + SECRET_B  # GPSProcessingMethod in the GPS block
        gif = save(noise(), format="GIF", save_all=True, append_images=[gradient()])
        self.assertEqual(gif[-1:], b";")  # the trailer
        dirty = {"cabx.png": png_with(b"caBX", b"jumb" + SECRET_B),
                 "icc.png": save(noise(), format="PNG", icc_profile=b"\x00" * 128),
                 "irb.tif": save(noise(), format="TIFF", tiffinfo={34377: b"8BIM" + SECRET_B}),
                 "exif.tif": save(noise(), format="TIFF", exif=exif.tobytes()),
                 "gps.tif": save(noise(), format="TIFF", exif=gps.tobytes()),
                 "icc.tif": save(noise(), format="TIFF", icc_profile=b"\x00" * 64 + SECRET_B),
                 # A profile only Pillow's info shows: an AVIF given a name this extension cleans.
                 "icc-avif.png": avif_with_icc(),
                 "tail.jpg": save(noise(), format="JPEG", quality=90) + SECRET_B,
                 "icc.webp": save(noise(), format="WEBP", quality=80, icc_profile=b"\x00" * 64 + SECRET_B),
                 # After the image's end, where Pillow stops reading (PNG Info does not show it either).
                 "late.png": save(noise(), format="PNG") + png_chunk(b"tEXt", b"parameters\x00" + SECRET_B),
                 "tail.png": save(noise(), format="PNG") + SECRET_B,
                 "tail.gif": save(noise(), format="GIF") + SECRET_B,
                 "tail.bmp": save(noise(), format="BMP") + SECRET_B,
                 # A comment after the first frame of an animated GIF (Pillow reads only the first ones).
                 "late.gif": gif[:-1] + b"\x21\xfe" + bytes((len(SECRET_B),)) + SECRET_B + b"\x00\x3b",
                 # TIFF tags with text that were not looked at, and a later page's tags.
                 "docname.tif": save(noise(), format="TIFF", tiffinfo={269: SECRET}),
                 "pagename.tif": save(noise(), format="TIFF", tiffinfo={285: SECRET}),
                 "source.tif": save(noise(), format="TIFF", tiffinfo={37724: SECRET_B}),
                 "xp.tif": save(noise(), format="TIFF", tiffinfo={40092: SECRET_B}),
                 "page2.tif": second_page_with({700: SECRET_B})}
        # Pillow 9.5 does not write every one of these blocks: a case without the prompt is left out.
        dirty = {name: data for name, data in dirty.items() if SECRET_B in data or name == "icc.png"}
        folder = os.path.dirname(self.path("lib", "x"))
        out = self.mr._extension_dir()
        os.makedirs(out)
        for name, data in dirty.items():
            for place in (folder, out):
                stem, ext = os.path.splitext(name)
                with open(os.path.join(place, stem + ("_clean" if place == folder else "") + ext), "wb") as fh:
                    fh.write(data)
        # Copies this extension writes, from sources with metadata: still called clean.
        sources = {"rgb.png": (gradient(), {"pnginfo": png_info(parameters=SECRET)}),
                   "key.png": (Image.new("L", (8, 8), 7), {"transparency": 7, "pnginfo": png_info(parameters=SECRET)}),
                   "pal.png": (gradient().convert("P"), {"pnginfo": png_info(parameters=SECRET)}),
                   "anim.png": (gradient("RGBA"), {"save_all": True, "append_images": [noise("RGBA")],
                                                   "pnginfo": png_info(parameters=SECRET)}),
                   "prog.jpg": (noise(), {"quality": 85, "progressive": True, "exif": exif_bytes()}),
                   "cmyk.jpg": (noise("CMYK"), {"quality": 85, "exif": exif_bytes()}),
                   "grey.jpg": (noise("L"), {"quality": 85, "exif": exif_bytes()}),
                   "lossy.webp": (noise("RGBA"), {"quality": 80, "exif": exif_bytes()}),
                   "lossless.webp": (noise(), {"lossless": True, "exif": exif_bytes()}),
                   "anim.webp": (noise("RGBA"), {"quality": 80, "save_all": True, "append_images": [gradient("RGBA")],
                                                 "exif": exif_bytes()}),
                   "page.tif": (noise(), {"description": SECRET}),
                   "pages.tif": (noise(), {"save_all": True, "append_images": [Image.new("I;16", (8, 8), 300)],
                                           "description": SECRET}),
                   "alpha.bmp": (noise("RGBA"), {}),
                   "anim.gif": (noise(), {"save_all": True, "append_images": [gradient()], "comment": SECRET_B}),
                   "cmyk.tif": (noise("CMYK"), {"description": SECRET}),
                   "pal.tif": (gradient().convert("P"), {"description": SECRET}),
                   "bits.bmp": (noise().convert("1"), {}),
                   "pal.bmp": (gradient().convert("P"), {}),
                   "still.gif": (gradient().convert("P"), {"comment": SECRET_B}),
                   "clear.gif": (gradient().convert("P"), {"transparency": 0, "comment": SECRET_B}),
                   "loop.gif": (noise(), {"save_all": True, "append_images": [gradient(), noise(seed=2)],
                                          "loop": 0, "duration": 120, "transparency": 0, "comment": SECRET_B})}
        made = []
        for name, (image, kwargs) in sources.items():
            src = self.path("src", name)
            image.save(src, **kwargs)
            stem, ext = os.path.splitext(name)
            made.append(os.path.join(folder, f"{stem}-made_clean{ext}"))
            self.mr.strip_file(src, made[-1])
            self.assertEqual(self.mr._removable_metadata(made[-1]), [], name)
        self.opts.mr_output_mode = self.mr.MODE_COPY
        report = self.mr.clean_directory(folder, False)
        for name in dirty:
            stem, ext = os.path.splitext(name)
            self.assertIn(f"<code>{stem}_clean{ext}</code>", report)  # among the copies with metadata
        for path in made:
            self.assertNotIn(f"<code>{os.path.basename(path)}</code>", report)
        for name in dirty:
            stem, ext = os.path.splitext(name)
            _, status = self.mr.ib_delete_metadata(os.path.join(folder, f"{stem}_clean{ext}"))
            self.assertNotIn("already a clean copy", status, name)
            self.assertNoSecret(os.path.join(folder, f"{stem}_clean_clean{ext}"))
        for path in made[:3]:
            self.assertIn("already a clean copy", self.mr.ib_delete_metadata(path)[1])
        self.opts.mr_output_mode = self.mr.MODE_FOLDER
        for name in dirty:
            stem, ext = os.path.splitext(name)
            _, status = self.mr.ib_delete_metadata(os.path.join(out, name))
            self.assertNotIn("already in the dedicated folder", status, name)
            self.assertNoSecret(os.path.join(out, f"{stem}_1{ext}"))
            self.assertIn("already in the dedicated folder", self.mr.ib_delete_metadata(os.path.join(out, f"{stem}_1{ext}"))[1])
        # The docs name what the check reads: they said "every PNG chunk ... wherever it is".
        self.assertNotIn("wherever", self.mr._removable_metadata.__doc__ + self.mr._png_text_keys.__doc__)
        for name, text in (("README.md", repo_text("README.md")),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")))):
            blocks = [" ".join(b.split()) for b in text_blocks(text) if "C2PA" in b]
            self.assertEqual(len(blocks), 1, name)
            for words in ("GIF", "BMP", "each TIFF page", "Other TIFF tags" if name == "README.md" else "other TIFF tags"):
                self.assertIn(words, blocks[0], name)

    def test_gif_with_an_application_block_is_never_called_clean(self):
        # Not among the files of test_files_with_metadata_outside_the_text_fields_are_never_called_clean:
        # the report there names 20 files at most.
        buf = io.BytesIO()
        noise().save(buf, format="GIF")
        gif = buf.getvalue()
        self.assertEqual(gif[-1:], b";")  # the trailer
        blocks = {"xmp": b"XMP DataXMP" + SECRET_B + b"\x01" + bytes(range(255, -1, -1)) + b"\x00",
                  "app": b"EXAMPLE 1.0" + bytes((len(SECRET_B),)) + SECRET_B + b"\x00"}
        out = self.mr._extension_dir()
        os.makedirs(out)
        for name, block in blocks.items():
            with self.subTest(name):
                path = os.path.join(out, name + ".gif")
                with open(path, "wb") as fh:
                    fh.write(gif[:-1] + b"\x21\xff\x0b" + block + b";")
                self.assertNotIn("already in the dedicated folder", self.mr.ib_delete_metadata(path)[1])
                self.assertNoSecret(os.path.join(out, name + "_1.gif"))

    def test_webp_with_a_prompt_after_its_end_or_in_a_c2pa_block_is_never_called_clean(self):
        # Not among the files of test_files_with_metadata_outside_the_text_fields_are_never_called_clean
        # (the report there names 20 files at most), whose only WebP holds an ICC profile: Pillow lists
        # that one, while it opens these two without a word about the prompt.
        def webp(**kwargs):
            buf = io.BytesIO()
            noise().save(buf, format="WEBP", **kwargs)
            return buf.getvalue()

        lossy, lossless = webp(quality=80), webp(lossless=True)
        body = b"jumb" + SECRET_B
        chunks = lossless[8:] + b"C2PA" + struct.pack("<I", len(body)) + body + b"\0" * (len(body) & 1)
        dirty = {"tail": lossy + SECRET_B, "c2pa": b"RIFF" + struct.pack("<I", len(chunks)) + chunks}
        folder = os.path.dirname(self.path("lib", "x"))
        out = self.mr._extension_dir()
        os.makedirs(out)
        for mode, place, end, copy_end, words in (
                (self.mr.MODE_FOLDER, out, "", "_1", "already in the dedicated folder"),
                (self.mr.MODE_COPY, folder, "_clean", "_clean_clean", "already a clean copy")):
            self.opts.mr_output_mode = mode
            for name, data in dirty.items():
                with self.subTest(name, mode=mode):
                    path = os.path.join(place, name + end + ".webp")
                    with open(path, "wb") as fh:
                        fh.write(data)
                    self.assertNotIn(words, self.mr.ib_delete_metadata(path)[1])
                    copy = os.path.join(place, name + copy_end + ".webp")
                    self.assertNoSecret(copy)
                    self.assertIn(words, self.mr.ib_delete_metadata(copy)[1])  # the copy itself is clean

    def test_png_with_text_after_its_header_colour_key_or_palette_is_never_called_clean(self):
        # The quick check skipped IHDR, PLTE and tRNS whatever their length: a PNG with a prompt
        # after the 13 bytes of its header, after the bytes its colour key needs, or in a palette
        # its colour type does not use (a cleaning removes all of them) put by hand into the
        # dedicated folder was "already in the dedicated folder ... no new copy was made", and a
        # copy-named one "already a clean copy": the prompt stayed. Ordinary PNGs stay clean.
        def png(ctype, depth, rows, chunks=b"", ihdr_tail=b""):
            ihdr = struct.pack(">IIBBBBB", 2, 2, depth, ctype, 0, 0, 0) + ihdr_tail
            return (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) + chunks
                    + png_chunk(b"IDAT", zlib.compress(rows)) + png_chunk(b"IEND", b""))

        def apng_with_tail(kind):  # an APNG Pillow writes, with a prompt after its acTL or first fcTL
            buf = io.BytesIO()
            gradient("RGBA", (4, 4)).save(buf, "PNG", save_all=True, append_images=[noise("RGBA", (4, 4))],
                                          duration=[100, 200])
            data, pos, out, done = buf.getvalue(), 8, b"\x89PNG\r\n\x1a\n", False
            while pos + 8 <= len(data):
                length, name = struct.unpack(">I4s", data[pos:pos + 8])
                body = data[pos + 8:pos + 8 + length]
                if kind is not None and name == kind and not done:
                    body, done = body + SECRET_B, True
                out += png_chunk(name, body)
                pos += 12 + length
            return out

        # A palette image's PLTE holds at most 2 ** bit depth entries (and 256), of 3 bytes each:
        # Pillow reads no more, the rest (e.g. a prompt) is dropped by a cleaning.
        grey, rgb, rgba = b"\0\0\1\0\1\0", (b"\0" + bytes(6)) * 2, (b"\0" + bytes(8)) * 2
        plte = png_chunk(b"PLTE", bytes((255, 0, 0, 0, 255, 0)))
        bits = b"\0\x40" * 2  # 2x2 pixels, 1 byte a row at 1 or 2 bits
        dirty = {"pal1-plte.png": png(3, 1, bits, png_chunk(b"PLTE", bytes(6) + SECRET_B + b"\0")),
                 "pal2-plte.png": png(3, 2, bits, png_chunk(b"PLTE", bytes(12) + SECRET_B + b"\0")),
                 "pal-plte-not3.png": png(3, 8, grey, png_chunk(b"PLTE", bytes(6) + SECRET_B)),
                 "actl.png": apng_with_tail(b"acTL"),
                 "fctl.png": apng_with_tail(b"fcTL"),
                 "ihdr.png": png(2, 8, rgb, ihdr_tail=SECRET_B),
                 "ihdr16.png": png(2, 16, (b"\0" + bytes(12)) * 2, ihdr_tail=SECRET_B),
                 "trns.png": png(2, 8, rgb, png_chunk(b"tRNS", struct.pack(">3H", 1, 2, 3) + SECRET_B)),
                 "grey-trns.png": png(0, 8, grey, png_chunk(b"tRNS", b"\0\1" + SECRET_B)),
                 "pal-trns.png": png(3, 8, grey, plte + png_chunk(b"tRNS", b"\x80\xff" + SECRET_B)),
                 "rgba-trns.png": png(6, 8, rgba, png_chunk(b"tRNS", SECRET_B)),
                 "rgb-plte.png": png(2, 8, rgb, png_chunk(b"PLTE", SECRET_B + b"\0")),
                 "grey-plte.png": png(0, 8, grey, png_chunk(b"PLTE", SECRET_B + b"\0"))}
        clean = {"key.png": png(2, 8, rgb, png_chunk(b"tRNS", struct.pack(">3H", 1, 2, 3))),
                 "grey-key.png": png(0, 8, grey, png_chunk(b"tRNS", b"\0\1")),
                 "grey16-key.png": png(0, 16, b"\0" + bytes(4) + b"\0" + bytes(4), png_chunk(b"tRNS", b"\1\2")),
                 "pal-short.png": png(3, 8, grey, plte + png_chunk(b"tRNS", b"\x80")),
                 "pal-full.png": png(3, 8, grey, plte + png_chunk(b"tRNS", b"\x80\0")),
                 "pal.png": png(3, 8, grey, plte),
                 "pal1.png": png(3, 1, bits, plte),
                 "pal2-short.png": png(3, 2, bits, png_chunk(b"PLTE", bytes(9))),
                 "pal2-full.png": png(3, 2, bits, png_chunk(b"PLTE", bytes(12))),
                 "pal8-256.png": png(3, 8, grey, png_chunk(b"PLTE", bytes(768))),
                 "apng.png": apng_with_tail(None)}
        for colours in (2, 4, 16, 256):  # palette PNGs as Pillow writes them (1, 2, 4 and 8 bits)
            buf = io.BytesIO()
            noise("L", (8, 8)).quantize(colours).save(buf, "PNG")
            clean[f"pillow-p{colours}.png"] = buf.getvalue()
        out = self.mr._extension_dir()
        os.makedirs(out)
        # More than 256 entries: Pillow cannot even open it ("invalid palette size"); never "clean".
        big = os.path.join(out, "pal-over256.png")
        with open(big, "wb") as fh:
            fh.write(png(3, 8, grey, png_chunk(b"PLTE", bytes(768) + SECRET_B + b"\0")))
        self.assertNotIn(self.mr._removable_metadata(big), ([], None))
        self.assertNotIn("already in the dedicated folder", self.mr.ib_delete_metadata(big)[1])
        os.remove(big)
        folder = os.path.dirname(self.path("lib", "x"))
        for name, data in {**dirty, **clean}.items():
            stem, ext = os.path.splitext(name)
            for path in (os.path.join(out, name), os.path.join(folder, f"{stem}_clean{ext}")):
                with open(path, "wb") as fh:
                    fh.write(data)
            with Image.open(os.path.join(out, name)) as im:
                im.load()  # an image the web UI lists and opens
        for name in clean:
            self.assertEqual(self.mr._removable_metadata(os.path.join(out, name)), [], name)
            self.assertIn("already in the dedicated folder", self.mr.ib_delete_metadata(os.path.join(out, name))[1])
        for name in dirty:
            stem, ext = os.path.splitext(name)
            self.assertNotEqual(self.mr._removable_metadata(os.path.join(out, name)), [], name)
            _, status = self.mr.ib_delete_metadata(os.path.join(out, name))
            self.assertNotIn("already in the dedicated folder", status, name)
            self.assertNoSecret(os.path.join(out, f"{stem}_1{ext}"))
            self.assertEqual(self.mr._removable_metadata(os.path.join(out, f"{stem}_1{ext}")), [], name)
        self.opts.mr_output_mode = self.mr.MODE_COPY
        for name in dirty:
            stem, ext = os.path.splitext(name)
            _, status = self.mr.ib_delete_metadata(os.path.join(folder, f"{stem}_clean{ext}"))
            self.assertNotIn("already a clean copy", status, name)
            self.assertNoSecret(os.path.join(folder, f"{stem}_clean_clean{ext}"))

    def image_browser_tab(self):
        """The components the Image Browser creates for one of its tabs, in its order, handed to
        the extension's after_component hook: (Delete metadata button, its status, Generation
        Info, File Name)."""
        gr = forge_stubs.gradio
        self.mr._on_after_component(gr.Button("Delete", elem_id="t_image_browser_del_img_btn"))
        info = gr.Textbox(label="Generation Info")
        self.mr._on_after_component(info)
        name = gr.Textbox(label="File Name")
        self.mr._on_after_component(name)
        entry = self.mr._IB["pending"]["t"]
        return entry["button"], entry["status"], info, name

    def test_image_browser_message_belongs_to_the_image_it_names(self):
        # Overwrite mode said only "Metadata removed (original overwritten)." and the message
        # stayed under every image selected afterwards, which had not been cleaned.
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        src = self.path("lib", "a&b.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        box, status = self.mr.ib_delete_metadata(src)
        self.assertEqual(box, "")
        self.assertIn("<code>a&amp;b.png</code>", status)
        button, status_html, info, name = self.image_browser_tab()
        cleared = [ev for ev in name.events if ev.kind == "change"]
        self.assertEqual(len(cleared), 1)
        self.assertEqual(cleared[0].calls[0]["outputs"], [status_html])
        self.assertEqual(cleared[0].calls[0]["fn"](), "")  # another image selected: no old message
        # A result arriving after another image was selected does not replace that image's info.
        chain = button.events[0].calls
        self.assertEqual(chain[0]["outputs"], [status_html])
        state = chain[1]["outputs"][0]
        self.assertIs(chain[1]["inputs"][0], name)
        self.assertEqual(chain[1]["outputs"], [state, status_html])
        self.assertEqual(chain[2]["inputs"], [name, state])
        self.assertEqual(chain[2]["outputs"], [info])
        other = self.path("lib", "other.png")
        gradient().save(other, pnginfo=png_info(parameters=SECRET))
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        result, status = chain[1]["fn"](src)
        self.assertIn("Done.", status)
        self.assertEqual(chain[2]["fn"](other, result), {"__type__": "update"})
        self.assertEqual(chain[2]["fn"](src, result), "")
        self.assertEqual(chain[2]["fn"](src, None), {"__type__": "update"})

    def test_image_browser_additional_info_box_follows_the_clean(self):
        # With the Image Browser's "Show Additional Generation Info" on, its HTML box below Delete
        # (filled from the file when an image is selected) kept the whole old prompt after "Done.
        # Metadata removed ... (original overwritten)", while «Generation Info» was emptied.
        gr = forge_stubs.gradio
        self.mr._on_after_component(gr.Button("Delete", elem_id="t_image_browser_del_img_btn"))
        for component in (gr.HTML("<h3>Additional Generation Info</h3>"), gr.HTML()):
            self.mr._on_after_component(component)
        add = component
        info, name = gr.Textbox(label="Generation Info"), gr.Textbox(label="File Name")
        for component in (info, name):
            self.mr._on_after_component(component)
        chain = self.mr._IB["pending"]["t"]["button"].events[0].calls
        self.assertEqual(chain[2]["inputs"][0], name)
        self.assertEqual(chain[2]["outputs"], [info, add])
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        src, other = self.path("lib", "a.png"), self.path("lib", "other.png")
        for path in (src, other):
            gradient().save(path, pnginfo=png_info(parameters=SECRET))
        result, status = chain[1]["fn"](src)
        self.assertIn("Done.", status)
        box, html_box = chain[2]["fn"](src, result)
        self.assertEqual(box, "")
        self.assertNotIn(SECRET, html_box)
        self.assertIn("Nothing found in the image.", html_box)
        # That text is the extension's: selected again, the Image Browser fills the box itself
        # (with "parameters" and "None" for a clean image). The description said "as the Image
        # Browser writes it".
        doc = " ".join(self.mr._ib_show_info_add.__doc__.split())
        self.assertNotIn("as the Image Browser writes it", doc)
        self.assertIn("selected again", doc)
        readme = " ".join(repo_text("README.md").split())
        self.assertIn('says "Nothing found in the image." instead of the old prompt, until the image is selected again', readme)
        update = {"__type__": "update"}
        self.assertEqual(chain[2]["fn"](other, result), (update, update))  # another image selected
        self.assertEqual(chain[2]["fn"](src, None), (update, update))
        # Copy mode: the selected original keeps its prompt, so its boxes stay as they are.
        self.opts.mr_output_mode = self.mr.MODE_COPY
        result, status = chain[1]["fn"](other)
        self.assertIn("Done.", status)
        self.assertEqual(chain[2]["fn"](other, result), (update, update))

    def test_image_browser_button_signals_an_overwrite(self):
        # The Image Browser's "Send to" buttons read a hidden image component that holds the copy
        # made when the image was selected: after an overwrite «Send to extras» still sent the old
        # image, and Extras wrote its prompt into the new file. The button's last step has it loaded
        # again (see the next test).
        gr = forge_stubs.gradio
        button, _status, info, name = self.image_browser_tab()
        chain = button.events[0].calls
        rewritten = chain[1]["inputs"][1]
        self.assertEqual(chain[1]["inputs"][0], name)
        self.assertEqual(rewritten.value, set())
        self.assertEqual(len(chain), 3)  # without that component: as before
        self.mr._on_after_component(gr.Image(elem_id="other_image_browser_hidden_image"))  # not this tab's
        self.mr._on_after_component(gr.Textbox(label="File Name"))  # an unrelated component
        self.assertEqual(len(chain), 3)
        self.mr._on_after_component(gr.Image(elem_id="t_image_browser_hidden_image"))
        self.assertEqual(len(chain), 4)
        self.assertEqual(chain[2]["outputs"], [info])
        self.assertEqual(chain[3]["inputs"], [rewritten])
        self.assertEqual(self.mr._IB["signals"], [(chain[3]["outputs"][0], rewritten)])
        update = {"__type__": "update"}
        src, broken = self.path("lib", "a.png"), self.path("lib", "broken.png")
        with open(broken, "wb") as fh:
            fh.write(b"not an image")

        def clean(mode, path=src):
            gradient().save(src, pnginfo=png_info(parameters=SECRET))
            self.opts.mr_output_mode = mode
            page = set()  # as Gradio: the value of the state in this page, the same object at every step
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                chain[1]["fn"](path, page)
            return page

        # Without tabs of the Image Browser wired nothing would empty the set: it does not grow.
        self.assertEqual(clean(self.mr.MODE_OVERWRITE), set())
        self.mr._IB["wired"] = True
        self.assertIsInstance(chain[3]["fn"](clean(self.mr.MODE_OVERWRITE)), str)
        self.assertNoSecret(src)
        with self.mr._IB_LOCK:  # a click while another clean is running
            self.assertEqual(chain[3]["fn"](clean(self.mr.MODE_OVERWRITE)), update)
        for mode in (self.mr.MODE_FOLDER, self.mr.MODE_COPY):  # the selected original keeps its prompt
            self.assertEqual(chain[3]["fn"](clean(mode)), update)
        self.assertEqual(chain[3]["fn"](clean(self.mr.MODE_OVERWRITE, broken)), update)

    def image_browser_page(self, in_page=lambda component: True, add=False):
        """The tab of the extension and two tabs of the Image Browser ("t", "all") on a page with
        the web UI's footer. Returns the two tabs' (File Name, hidden image, Generation Info), the
        button of "t" and that of Batch from Directory. in_page: whether a component is in the page. add:
        each tab has its «Additional Generation Info» box, given as a fourth component."""
        gr, tabs = forge_stubs.gradio, []
        self.mr.on_ui_tabs()
        parts = forge_stubs.COMPONENTS
        after = parts[next(i for i, c in enumerate(parts) if c.label == "Input directory"):]
        batch = next(c for c in after if c.args == ("Clean metadata",))
        for base in ("t", "all"):
            self.mr._on_after_component(gr.Button("Delete", elem_id=base + "_image_browser_del_img_btn"))
            boxes = [gr.HTML("<h3>Additional Generation Info</h3>"), gr.HTML()] if add else []
            for component in boxes:
                self.mr._on_after_component(component)
            info, name = gr.Textbox(label="Generation Info"), gr.Textbox(label="File Name")
            hidden = gr.Image(elem_id=base + "_image_browser_hidden_image")
            for component in (info, name, hidden):
                self.mr._on_after_component(component)
            tabs.append((name, hidden, info, *boxes[1:]))
        for i, component in enumerate(parts):
            component._id = i
        context = types.ModuleType("gradio.context")
        context.Context = types.SimpleNamespace(root_block=types.SimpleNamespace(
            blocks={c._id: c for c in parts if in_page(c)}))
        with mock.patch.dict(sys.modules, {"gradio.context": context}):
            self.mr._on_after_component(gr.HTML(elem_id="footer"))
        return tabs, self.mr._IB["pending"]["t"]["button"], batch

    def test_image_browser_loads_the_selected_images_again_in_every_tab(self):
        # The same image selected in two tabs of the Image Browser, or one cleaned by Batch from
        # Directory: «Send to extras» still sent the copy made when it was selected, prompt included.
        update = {"__type__": "update"}
        tabs, button, batch = self.image_browser_page()
        relays = [last["outputs"][0].events[0].calls[0]["outputs"][0]
                  for last in (button.events[0].calls[-1], batch.events[0].calls[-1])]
        self.assertIs(relays[0], relays[1])  # both cleanings reach every tab
        # One chain: the old copies go first, all together, then the tabs one after the other (Gradio 3
        # loses large messages sent together), then the correction.
        event, = relays[0].events
        forget, first, second, last = event.calls
        names, images, infos = (list(column) for column in zip(*tabs))
        # First the sets of the images overwritten: that of the batch, then one for each button.
        sets = forget["inputs"][:3]
        self.assertEqual((forget["inputs"][3:], forget["outputs"]), (names, images + infos))
        for chain, rewritten in ((batch.events[0].calls, sets[0]), (button.events[0].calls, sets[1])):
            self.assertIs(chain[1]["inputs"][-1], rewritten)
            self.assertEqual(chain[-1]["inputs"], [rewritten])
        for step, name, image in zip((first, second), names, images):
            self.assertEqual((step["inputs"], step["outputs"][1:]), ([name], [image]))
        sents = [first["outputs"][0], second["outputs"][0]]
        self.assertEqual((last["inputs"], last["outputs"]), (sents + names, sents + images))
        src, other = self.path("lib", "a.png"), self.path("lib", "other.png")
        for image in (src, other):
            gradient().save(image, pnginfo=png_info(parameters=SECRET))
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        before = first["fn"](src)[0]
        page = [set(), set(), set()]
        with contextlib.redirect_stdout(io.StringIO()):
            self.mr._ib_clean(src, page[1])
        self.assertNoSecret(src)
        # The copy of the cleaned image and its box leave the page at once: a large image can take
        # seconds to arrive on Gradio 3, or never do. The other image, not cleaned, keeps its own.
        self.assertEqual(forget["fn"](*page, src, other), [None, update, "", update])
        # Only once: a later cleaning of another image leaves this one as it is.
        self.assertEqual(page, [set()] * 3)
        self.assertEqual(forget["fn"](*page, src, other), [update] * 4)
        sent, image = first["fn"](src)
        self.assertEqual(image, src)
        sent_other, image = second["fn"](other)
        self.assertEqual(image, other)
        # The last step does nothing, unless another image was selected meanwhile, or the same one
        # was cleaned after the first step had read it.
        self.assertEqual(last["fn"](sent, sent_other, src, other), [sent, sent_other, update, update])
        self.assertEqual(last["fn"](sent, sent_other, other, other), [sent_other, sent_other, other, update])
        self.assertEqual(last["fn"](before, sent_other, src, other), [sent, sent_other, src, update])
        # Nothing selected, a file that is gone, a format not cleaned.
        def cleaned(*paths):
            page = [set(), set(), set()]
            for path in paths:
                self.mr._ib_rewrote(page[0], path)
            return page

        for name in ("", None, self.path("lib", "gone.png"), self.path("lib", "v.mp4")):
            self.assertEqual(forget["fn"](*cleaned(src, name or src), name, src), [update, None, update, ""])
            self.assertEqual(first["fn"](name), [None, update])
        # --hide-ui-dir-config: only images in the output folders, as the button.
        inside = os.path.join(self.root, "in.png")
        gradient().save(inside)
        forge_stubs.CMD_OPTS.hide_ui_dir_config = True
        self.assertEqual(forget["fn"](*cleaned(src, inside), src, inside), [update, None, update, ""])
        self.assertEqual(first["fn"](src), [None, update])
        self.assertEqual(first["fn"](inside)[1], inside)

    def test_additional_info_of_overwritten_images_goes_in_every_tab(self):
        # The Image Browser's «Additional Generation Info» box kept the old prompt in the other tabs
        # after Delete metadata, and in every tab after Batch from Directory.
        update = {"__type__": "update"}
        self.opts.image_browser_info_add = False  # as always created by the Image Browser, but hidden
        tabs, button, _batch = self.image_browser_page(add=True)
        relay = button.events[0].calls[-1]["outputs"][0].events[0].calls[0]["outputs"][0]
        self.assertEqual(relay.events[0].calls[0]["outputs"], [t[1] for t in tabs] + [t[2] for t in tabs])
        self.setUp()
        self.opts.image_browser_info_add = True
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        tabs, button, batch = self.image_browser_page(add=True)
        relay = button.events[0].calls[-1]["outputs"][0].events[0].calls[0]["outputs"][0]
        forget = relay.events[0].calls[0]
        self.assertEqual(forget["outputs"], [t[i] for i in (1, 2, 3) for t in tabs])
        src, other = self.path("lib", "a.png"), self.path("lib2", "other.png")
        broken = self.path("lib", "broken.png")
        with open(broken, "wb") as fh:
            fh.write(b"not an image")
        for path in (src, other):
            gradient().save(path, pnginfo=png_info(parameters=SECRET))
        nothing = "<div><p>Nothing found in the image.<p></div>"
        page = [set(), set(), set()]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            batch.events[0].calls[1]["fn"](os.path.dirname(src), False, page[0])
            self.assertEqual(forget["fn"](*page, src, src), [None, None, "", "", nothing, nothing])
            for selected in (other, broken, ""):  # not overwritten, or not clean
                gradient().save(src, pnginfo=png_info(parameters=SECRET))
                button.events[0].calls[1]["fn"](src, page[1])
                self.assertEqual(forget["fn"](*page, src, selected), [None, update, "", update, nothing, update])
        # A tab without the box: only the others get the text.
        page[0].add(self.mr._canon(src))
        self.assertEqual(self.mr._ib_forget_copies(page, src, src, adds=[False, True]), [None, None, "", "", nothing])

    def overwrite_page(self):
        """image_browser_page with "overwrite" on. Returns batch(folder, recursive=False, page=None), which
        runs the steps of Batch from Directory as Gradio does (page: the sets of the states of a page,
        kept from step to step) and gives (the summary, the value of its signal), forget(page, *names) and
        a new page."""
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        _tabs, button, batch = self.image_browser_page()
        steps = batch.events[0].calls
        relay = steps[-1]["outputs"][0].events[0].calls[0]["outputs"][0]
        forget = relay.events[0].calls[0]

        def run(folder, page, recursive=False):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                report = steps[1]["fn"](folder, recursive, page[0])
            return report, steps[-1]["fn"](page[0])

        return run, lambda page, *names: forget["fn"](*page, *names), lambda: [set(), set(), set()]

    def test_batch_elsewhere_leaves_the_image_selected_in_the_image_browser(self):
        # On AUTOMATIC1111 every Batch from Directory in overwrite mode, also on another folder or on
        # one that does not exist, emptied the «Generation Info» of a clean image selected in the Image
        # Browser (e.g. the text of the .txt next to it), which often stayed empty: «Send to img2img»
        # sent an empty prompt.
        update = {"__type__": "update"}
        batch, forget, new_page = self.overwrite_page()
        clean, photo = self.path("lib", "clean.png"), self.path("lib2", "photo.jpg")
        gradient().save(clean)
        gradient().save(photo, quality=95)
        elsewhere = self.path("other", "x.png")
        empty = os.path.dirname(self.path("empty", "x"))
        page = new_page()
        for folder, shown in ((os.path.join(self.tmp, "nope"), "not found"), ("", "Please enter"),
                              (empty, "No supported images found")):
            with self.subTest(folder=folder):
                report, signal = batch(folder, page)
                self.assertIn(shown, report)
                self.assertEqual(signal, update)  # nothing overwritten: nothing is loaded again
        # Another folder: its images are overwritten, the selected one keeps its copy and its box.
        gradient().save(elsewhere, pnginfo=png_info(parameters=SECRET))
        report, signal = batch(os.path.dirname(elsewhere), page)
        self.assertIn("cleaned: 1 ", report)
        self.assertIsInstance(signal, str)
        self.assertEqual(forget(page, clean, elsewhere), [update, None, update, ""])
        # Its own folder, but the file (a JPEG clean already) is left as it is.
        before = raw(photo)
        report, signal = batch(os.path.dirname(photo), page)
        self.assertIn("cleaned: 1 ", report)
        self.assertEqual(raw(photo), before)
        self.assertEqual(signal, update)
        self.assertEqual(forget(page, photo, clean), [update] * 4)
        # The other two modes leave the originals as they are.
        for mode in (self.mr.MODE_FOLDER, self.mr.MODE_COPY):
            self.opts.mr_output_mode = mode
            gradient().save(elsewhere, pnginfo=png_info(parameters=SECRET))
            self.assertEqual(batch(os.path.dirname(elsewhere), page)[1], update, mode)

    def test_overwritten_image_is_recognized_under_another_way_to_write_its_path(self):
        # The copy with the prompt must leave the page also when the folder typed in Batch from
        # Directory is written in another way than the path the Image Browser has.
        batch, forget, new_page = self.overwrite_page()
        src = self.path("lib", "sub", "Photo.png")
        folder = os.path.dirname(src)
        ways = [os.path.join(folder, "..", "sub"), folder + os.sep]
        if os.name == "nt":
            ways += [folder.upper(), folder.replace("\\", "/"), "\\\\?\\" + folder]
        link = os.path.join(self.tmp, "link")
        try:
            if os.name == "nt":
                import _winapi
                _winapi.CreateJunction(folder, link)
            else:
                os.symlink(folder, link, target_is_directory=True)
            ways.append(link)
        except (OSError, AttributeError):
            pass
        for way in ways:
            with self.subTest(way=way):
                gradient().save(src, pnginfo=png_info(parameters=SECRET))
                page = new_page()
                self.assertIn("cleaned: 1 ", batch(way, page)[0])
                self.assertEqual(forget(page, src, os.path.join(way, "Photo.png")), [None, None, "", ""])
        # Where the resolved path does not tell (e.g. macOS keeps the letter case as typed), the file does.
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        page = new_page()
        with mock.patch.object(self.mr, "_canon", lambda path: path):
            batch(folder, page)
            self.assertEqual(forget(page, os.path.join(folder, "..", "sub", "Photo.png"), ""),
                             [None, {"__type__": "update"}, "", {"__type__": "update"}])

    def test_cleanings_in_two_pages_do_not_answer_for_each_other(self):
        # Two pages of the web UI open: the images overwritten from one are forgotten there, also when
        # a cleaning started in the other one ends in between.
        update = {"__type__": "update"}
        batch, forget, new_page = self.overwrite_page()
        a, b = self.path("a", "a.png"), self.path("b", "b.png")
        for path in (a, b):
            gradient().save(path, pnginfo=png_info(parameters=SECRET))
        first, second = new_page(), new_page()
        self.assertIsInstance(batch(os.path.dirname(a), first)[1], str)
        self.assertIsInstance(batch(os.path.dirname(b), second)[1], str)
        self.assertEqual(forget(second, a, b), [update, None, update, ""])
        self.assertEqual(forget(first, a, b), [None, update, "", update])
        # Two cleanings close together in one page, of which the page sends one signal: both count.
        for path in (a, b):
            gradient().save(path, pnginfo=png_info(parameters=SECRET))
        with contextlib.redirect_stdout(io.StringIO()):
            self.mr._ib_clean(a, first[1])
        batch(os.path.dirname(b), first)
        self.assertEqual(forget(first, a, b), [None, None, "", ""])
        self.assertEqual(first, [set()] * 3)

    def test_batch_stopped_by_an_error_still_has_its_overwritten_images_loaded_again(self):
        batch, forget, new_page = self.overwrite_page()
        done, left = self.path("lib", "a.png"), self.path("lib", "b.png")
        for path in (done, left):
            gradient().save(path, pnginfo=png_info(parameters=SECRET))
        update, page, calls = {"__type__": "update"}, new_page(), []

        def progress(*_args, **_kw):  # the run stops at its second image
            calls.append(1)
            if len(calls) > 1:
                raise RuntimeError("boom")

        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(RuntimeError):
                self.mr.clean_directory(os.path.dirname(done), False, page[0], progress)
        self.assertNoSecret(done)
        self.assertIsInstance(self.mr._ib_signal(page[0]), str)
        self.assertEqual(forget(page, done, left), [None, update, "", update])

    def test_image_browser_tabs_that_are_not_in_the_page_are_left_out(self):
        # A tab hidden in the Settings is not in the page: an event that names its components breaks it.
        def signals(button, batch):
            return [len(b.events[0].calls[-1]["outputs"][0].events) for b in (button, batch)]
        for gone, wired in (((), [1, 1]), (("all",), [1, 1]), (("t", "all"), [0, 0])):
            with self.subTest(gone=gone):
                self.setUp()
                ids = [base + "_image_browser_hidden_image" for base in gone]
                tabs, button, batch = self.image_browser_page(lambda c: c.elem_id not in ids)
                self.assertEqual(signals(button, batch), wired)
                if wired[0]:
                    relay, = button.events[0].calls[-1]["outputs"][0].events[0].calls[0]["outputs"]
                    names = [c for c in relay.events[0].calls[0]["inputs"] if c.label == "File Name"]
                    self.assertEqual(names, [t[0] for t in tabs[:2 - len(gone)]])

    def test_docs_say_what_the_image_browser_shows_and_sends_after_an_overwrite(self):
        def flat(text):
            return " ".join(text.split())

        # After an overwrite the Image Browser reads the info again (see _ib_reload): without
        # parameters in the image, the text of a .txt with the same name goes into «Generation
        # Info». The docs said only that the box is emptied, as if the cleaning had failed.
        readme = repo_text("README.md")
        button = flat(readme.split('3. **"Delete metadata" button in the Image Browser**')[1].split("\n4. **")[0])
        self.assertIn("If a `.txt` file with the same name is next to the image", button)
        self.assertIn("can then show its text in *Generation Info*", button)
        for fn in (self.mr.ib_delete_metadata, self.mr._ib_show_info_add, self.mr._ib_reload):
            with self.subTest(fn=fn.__name__):
                self.assertIn("«Generation Info»", flat(fn.__doc__))
                self.assertIn("the text of a .txt with the same name", flat(fn.__doc__))
        # The "Send to" buttons get the clean image in every tab of the Image Browser (see _ib_reload),
        # but only in the browser tab where the cleaning was started.
        for name, text in (("README.md", flat(readme).replace("*", "")),
                           ("module docstring", flat(self.mr.__doc__).replace('"', ""))):
            with self.subTest(text=name):
                self.assertRegex(text, r"When Delete metadata or Batch from Directory ends, the images selected in "
                                       r"the tabs of the Image Browser are loaded again, so its Send to buttons "
                                       r"send the clean image")
                self.assertRegex(text, r"Additional Generation Info( box)? of (those that were overwritten|the "
                                       r"rewritten ones), if shown, says \"?Nothing found in the image")
                self.assertRegex(text, r"in another (one|browser tab) an image (that was )?already selected must "
                                       r"be selected again first")
        entry = flat(repo_text("CHANGELOG.md").split("- The Image Browser's **Send to** buttons")[1]
                     .split("\n- ")[0]).replace("*", "")
        self.assertIn("after Delete metadata and Batch from Directory in overwrite mode, in every tab", entry)
        self.assertRegex(entry, r"In another browser tab [^.]*selected again")
        for name, text in (("README.md", flat(readme).replace("*", "")), ("CHANGELOG.md", entry),
                           ("module docstring", flat(self.mr.__doc__).replace('"', ""))):
            with self.subTest(limits_on_automatic1111=name):
                # Only the images overwritten; and a click on the same image reads nothing again.
                self.assertNotIn("on another folder", text)
                self.assertRegex(text, r"another image(, | is selected and )then this one again")
                self.assertRegex(text, r"not (overwritten|rewritten) (stay as they are|keeps its Generation Info)")
                # Gradio 3 loses large messages, and the second reading of the image's information.
                self.assertRegex(text, r"large image (\([^)]*\) )?(on AUTOMATIC1111|may not reach)[^.]*no image")
                self.assertRegex(text, r"Generation Info.*?can (also )?stay empty.*?then this one again")

    def test_image_browser_click_while_another_image_is_being_cleaned(self):
        # Image A being cleaned (a large PNG: seconds), image B selected and the button clicked
        # again: both Gradio versions drop the cleaning step of that click without a word, its first
        # step showed "Cleaning metadata…", and A's "Done." then stood under B, which kept the prompt.
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        src_a, src_b = self.path("lib", "a&a.png"), self.path("lib", "b&b.png")
        for src in (src_a, src_b):
            gradient().save(src, pnginfo=png_info(parameters=SECRET))
        button, status_html, info, name = self.image_browser_tab()
        chain = button.events[0].calls
        self.assertEqual(chain[0]["inputs"], [name])
        self.assertIn("Cleaning metadata", chain[0]["fn"](src_a))  # nothing running yet
        self.assertEqual(forge_stubs.WARNINGS, [])
        running, go_on, got = threading.Event(), threading.Event(), {}
        real = self.mr.ib_delete_metadata

        def paused(path, *args):  # the clean of A stops until released
            if path == src_a:
                running.set()
                self.assertTrue(go_on.wait(20))
            return real(path, *args)

        with mock.patch.object(self.mr, "ib_delete_metadata", paused), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            run_a = threading.Thread(target=lambda: got.setdefault("a", chain[1]["fn"](src_a)))
            run_a.start()
            try:
                self.assertTrue(running.wait(20))
                first_b = chain[0]["fn"](src_b)  # click on B, first step
                result_b, status_b = chain[1]["fn"](src_b)  # its cleaning (another tab / Image Browser tab)
            finally:
                go_on.set()
                run_a.join(20)
            self.assertFalse(run_a.is_alive())
            for message in (first_b, status_b):
                self.assertNotIn("Cleaning metadata", message)
                self.assertNotIn("Done.", message)
                self.assertIn("<code>b&amp;b.png</code> was NOT cleaned", message)
                self.assertIn("<code>a&amp;a.png</code>", message)
                self.assertIn("click again", message)
            self.assertEqual(len(forge_stubs.WARNINGS), 1)  # a pop-up for the faded first step
            self.assertIn("b&amp;b.png was NOT cleaned", forge_stubs.WARNINGS[0])
            self.assertIn("a&amp;a.png", forge_stubs.WARNINGS[0])
            self.assertEqual(chain[2]["fn"](src_b, result_b), {"__type__": "update"})
            self.assertIn(SECRET_B, raw(src_b))  # B not cleaned, and not said to be
            self.assertIn("Done.", got["a"][1])
            self.assertNoSecret(src_a)
            # once A is done, a click cleans B
            self.assertIn("Cleaning metadata", chain[0]["fn"](src_b))
            self.assertIn("Done.", chain[1]["fn"](src_b)[1])
        self.assertNoSecret(src_b)
        # a clean that fails unexpectedly does not leave the button refusing every later click
        with mock.patch.object(self.mr, "ib_delete_metadata", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                chain[1]["fn"](src_b)
        self.assertIn("Cleaning metadata", chain[0]["fn"](src_b))

    def test_image_browser_click_again_on_the_image_being_cleaned(self):
        # A second click on the image being cleaned (a large PNG: the button seems to do nothing)
        # said "a.png was NOT cleaned: another image (a.png) is still being cleaned", while a.png
        # was being cleaned and got its "Done." soon after. An image with the same name in
        # another folder (00001-1234.png in every date folder) is another image.
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        src_a = self.path("lib", "2026-10-01", "a&a.png")
        twin = self.path("lib", "2026-10-02", "a&a.png")
        for src in (src_a, twin):
            gradient().save(src, pnginfo=png_info(parameters=SECRET))
        button, status_html, info, name = self.image_browser_tab()
        chain = button.events[0].calls
        running, go_on, got = threading.Event(), threading.Event(), {}
        real = self.mr.ib_delete_metadata

        def paused(path, *args):  # the clean of A stops until released
            if path == src_a:
                running.set()
                self.assertTrue(go_on.wait(20))
            return real(path, *args)

        with mock.patch.object(self.mr, "ib_delete_metadata", paused), \
                contextlib.redirect_stdout(io.StringIO()) as console, contextlib.redirect_stderr(io.StringIO()):
            run_a = threading.Thread(target=lambda: got.setdefault("a", chain[1]["fn"](src_a)))
            run_a.start()
            try:
                self.assertTrue(running.wait(20))
                same = (chain[0]["fn"](src_a), chain[1]["fn"](src_a)[1],
                        chain[0]["fn"](os.path.join(os.path.dirname(src_a), ".", "a&a.png")))
                toasts = list(forge_stubs.WARNINGS)
                del forge_stubs.WARNINGS[:]
                first_twin = chain[0]["fn"](twin)
            finally:
                go_on.set()
                run_a.join(20)
            self.assertFalse(run_a.is_alive())
        for message in same + tuple(toasts):
            self.assertNotIn("NOT cleaned", message)
            self.assertNotIn("another image", message)
            self.assertIn("a&amp;a.png", message)
            self.assertIn("still being cleaned", message)
        self.assertEqual(len(toasts), 2)  # a pop-up for each faded first step
        self.assertIn("Done.", got["a"][1])
        self.assertNoSecret(src_a)
        # the image with the same name in another folder was not cleaned, and is said not to be
        self.assertIn("<code>a&amp;a.png</code> was NOT cleaned: another image", first_twin)
        self.assertEqual(len(forge_stubs.WARNINGS), 1)
        self.assertIn("a&amp;a.png was NOT cleaned: another image", forge_stubs.WARNINGS[0])
        self.assertIn(SECRET_B, raw(twin))
        # True also for a click from another browser tab (or after a reload), where the message of
        # a&a.png never appears: they said to wait for it. Where it appears, and the console line
        # that marks the end of every cleaning, whatever its result.
        for message in same + tuple(toasts) + (first_twin, forge_stubs.WARNINGS[0]):
            self.assertIn("only in the browser tab where it was started", message)
            self.assertIn("Image Browser: done", message)
            self.assertNotIn("wait for its message", message.lower())
        self.assertIn("Image Browser: done — a&a.png", console.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as console:
            chain[1]["fn"](os.path.join(self.tmp, "missing.png"))  # nothing cleaned: the same line
        self.assertIn("Image Browser: done — missing.png", console.getvalue())

    def test_pnginfo_message_and_download_go_when_another_image_is_loaded(self):
        # Also when the clean is still running: the change event hid the message and the download
        # at once, but a clean of a large image (seconds) ended later and put "Done. Saved ... as
        # cleaned_3.png" and its download back under the image loaded meanwhile, not cleaned yet
        # (on AUTOMATIC1111 nothing in the name says which image it is). The events are played
        # here in that order on the components' values.
        def run(call, values):  # what the step's function returns, from the current values
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return call["fn"](*[values.get(id(c), c.kw.get("value")) for c in call.get("inputs", [])])

        def play(call, values, shown, got=None):  # the step run, its result shown
            got = run(call, values) if got is None else got
            for comp, val in zip(call["outputs"], got):
                if isinstance(val, dict) and val.get("__type__") == "update":
                    if "visible" in val:
                        shown[id(comp)] = val["visible"]
                    if "value" not in val:
                        continue
                    val = val["value"]
                values[id(comp)] = val

        for version, js_name in (("3.41.2", "_js"), ("4.40.0", "js")):
            self.mr = forge_stubs.load_extension(self.root, gradio_version=version)
            image = forge_stubs.gradio.Image(elem_id="pnginfo_image")
            self.mr._on_after_component(image)
            chain = next(c for c in forge_stubs.COMPONENTS if c.elem_id == "metadata_removal_pnginfo_btn").events[0].calls
            clean = next(i for i, call in enumerate(chain) if image in call.get("inputs", []))
            # The page's script that reads the upload's name hands every input of that step on;
            # it runs in a step of its own, before the clean (which has none: see
            # test_pnginfo_click_while_the_previous_clean_runs_cleans_nothing).
            js = chain[0][js_name]
            params = re.match(r"\s*\(([^)]*)\)\s*=>", js).group(1).split(",")
            self.assertEqual(clean, 1)
            self.assertNotIn(js_name, chain[clean])
            self.assertEqual(len(params), len(chain[0]["inputs"]))
            returns = re.findall(r"return \[([^\]]*)\]", js)
            self.assertEqual([len(r.split(",")) for r in returns], [len(chain[0]["inputs"])] * len(returns))
            download = next(c for c in chain[clean]["outputs"] if type(c).__name__ == "File")
            status = next(c for c in chain[clean]["outputs"] if type(c).__name__ == "HTML")
            changes = [ev for ev in image.events if ev.kind == "change"]
            self.assertEqual(len(changes), 1)
            change = changes[0].calls[0]
            self.assertEqual(change.get("show_progress"), "hidden")
            # meanwhile: another image loaded (its click on the button is dropped by Gradio while the
            # clean runs: it is never cleaned, and nothing said so), or the image removed.
            for meanwhile in (None, "loaded", "removed"):
                with self.subTest(gradio=version, meanwhile=meanwhile):
                    values, shown = {id(image): gradient()}, {}
                    play(change, values, shown)  # the image loaded before the click
                    self.assertEqual((values[id(status)], shown[id(download)]), ("", False))
                    result = run(chain[clean], values)  # the clean is running...
                    self.assertIn("Done.", result[[id(c) for c in chain[clean]["outputs"]].index(id(status))])
                    if meanwhile:  # ...when another image is loaded (or the image removed)
                        values[id(image)] = noise() if meanwhile == "loaded" else None
                        play(change, values, shown)
                    play(chain[clean], values, shown, result)  # then it ends
                    for call in chain[clean + 1:]:
                        play(call, values, shown)
                    if meanwhile == "loaded":
                        self.assertIn("Not cleaned: the image changed while the previous one was still being "
                                      "cleaned. Click «Remove metadata» again.", values[id(status)])
                        self.assertIn("#d97706", values[id(status)])
                        self.assertFalse(shown[id(download)])
                    elif meanwhile == "removed":
                        self.assertEqual((values[id(status)], shown[id(download)]), ("", False))
                    else:
                        self.assertIn("Done.", values[id(status)])
                        self.assertTrue(shown[id(download)])

    def test_pnginfo_click_while_the_previous_clean_runs_cleans_nothing(self):
        # Gradio 4.40 (Forge Neo) runs a step that has a page script (js) and a Python function
        # on every click, even while that step still runs for the click before; only a step
        # without a script is dropped then (Gradio 3.41 drops both). The clean was such a step:
        # on Forge Neo a click on image B while image A was being cleaned cleaned B, then A's end
        # said under B that it was not cleaned and hid the download. The events are played here
        # by that rule, B's clean (if it runs) ending before A's.
        def run(call, values):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                return call["fn"](*[values.get(id(c), c.kw.get("value")) for c in call.get("inputs", [])])

        def play(call, values, shown, got=None):
            got = run(call, values) if got is None else got
            for comp, val in zip(call["outputs"], got if isinstance(got, tuple) else (got,)):
                if isinstance(val, dict) and val.get("__type__") == "update":
                    if "visible" in val:
                        shown[id(comp)] = val["visible"]
                    if "value" not in val:
                        continue
                    val = val["value"]
                values[id(comp)] = val

        out = self.mr._extension_dir()
        for version, js_name in (("3.41.2", "_js"), ("4.40.0", "js")):
            with self.subTest(gradio=version):
                shutil.rmtree(out, True)
                self.mr = forge_stubs.load_extension(self.root, gradio_version=version)
                image = forge_stubs.gradio.Image(elem_id="pnginfo_image")
                self.mr._on_after_component(image)
                chain = next(c for c in forge_stubs.COMPONENTS
                             if c.elem_id == "metadata_removal_pnginfo_btn").events[0].calls
                change = next(ev for ev in image.events if ev.kind == "change").calls[0]
                clean = next(i for i, call in enumerate(chain) if image in call.get("inputs", []))
                name_box = next(c for c in chain[0]["inputs"] if type(c).__name__ == "Textbox")
                status = next(c for c in chain[clean]["outputs"] if type(c).__name__ == "HTML")
                download = next(c for c in chain[clean]["outputs"] if type(c).__name__ == "File")
                pending = set()

                def click(values, shown, name, hold=False):
                    values[id(name_box)] = name  # what the page script reads
                    for i, call in enumerate(chain):
                        if i in pending and not (version.startswith("4.") and call.get(js_name)):
                            return None  # dropped: the rest of that click never runs
                        if i == clean and hold:
                            pending.add(i)
                            return run(call, values)  # still running
                        play(call, values, shown)

                values, shown = {id(image): gradient()}, {}
                play(change, values, shown)
                held = click(values, shown, "A.png", hold=True)  # A's clean runs...
                values[id(image)] = noise()  # ...when B is loaded and the button clicked
                play(change, values, shown)
                click(values, shown, "B.png")
                pending.discard(clean)  # A's clean ends
                play(chain[clean], values, shown, held)
                for call in chain[clean + 1:]:
                    play(call, values, shown)
                self.assertIn("Not cleaned: the image changed", values[id(status)])
                self.assertFalse(shown[id(download)])
                self.assertEqual(os.listdir(out), ["A.png"])  # B was not cleaned, as it says
                click(values, shown, "B.png")  # clicked again: B is cleaned
                self.assertIn("Done.", values[id(status)])
                self.assertTrue(shown[id(download)])
                self.assertNoSecret(os.path.join(out, "B.png"))

    def upload_tabs(self, version, cached=False, clean=None):
        """Single Image and Batch Process on the given Gradio version: (upload, button) of each.
        cached: each clean of the same uploads gives the result of the first one (fast).
        clean: wired in place of clean_single and clean_batch."""
        self.mr = forge_stubs.load_extension(self.root, gradio_version=version)
        if clean is not None:
            self.mr.clean_single = self.mr.clean_batch = clean
        if cached:
            memo = {}
            for name in ("clean_single", "clean_batch"):
                def clean(files, progress=None, _orig=getattr(self.mr, name), _name=name):
                    items = files if isinstance(files, list) else [files]
                    # a patched _upload_name (an exception to raise) is never served from the memo
                    key = (_name, self.mr._upload_name, tuple(getattr(f, "name", f) for f in items))
                    if key not in memo:
                        memo[key] = _orig(files)
                    return memo[key]
                setattr(self.mr, name, clean)
        start = len(forge_stubs.COMPONENTS)
        self.mr.on_ui_tabs()
        tab = forge_stubs.COMPONENTS[start:]
        uploads = [c for c in tab if "file_types" in c.kw]
        buttons = [c for c in tab if c.args == ("Clean metadata",)]
        self.assertEqual([c.label for c in uploads], ["Image", "Images (drop here or click to choose)"])
        return list(zip(uploads, buttons))

    def test_tab_message_and_download_go_when_another_image_is_uploaded(self):
        # Single Image and Batch Process: after a clean, loading another image (or removing it)
        # left "Done.", the preview and the download of the previous one under the new upload,
        # as if the new image were already cleaned and saved.
        for version in ("3.41.2", "4.40.0"):
            for (upload, button), shown in zip(self.upload_tabs(version), (3, 2)):
                with self.subTest(gradio=version, upload=upload.label):
                    chain = button.events[0].calls
                    outputs = chain[-1]["outputs"]  # what the last step shows
                    self.assertEqual(len(outputs), shown)
                    self.assertEqual(chain[-1].get("show_progress"), "hidden")
                    cleared = [ev for ev in upload.events if ev.kind == "change"]
                    self.assertEqual(len(cleared), 1, upload.label)
                    self.assertEqual(cleared[0].calls[0]["outputs"], outputs)
                    self.assertEqual(cleared[0].calls[0].get("show_progress"), "hidden")
                    message, *hidden = cleared[0].calls[0]["fn"]()
                    self.assertEqual(message, "")
                    self.assertEqual([h.get("visible") for h in hidden], [False] * (shown - 1))
                    self.assertTrue(all("value" not in h for h in hidden))
                    # the click clears first, then cleans, then shows
                    self.assertEqual([ev.kind for ev in button.events], ["click"])
                    self.assertEqual(len(chain), 3)
                    ticket = chain[0]["outputs"][0]
                    self.assertEqual(type(ticket).__name__, "State")
                    self.assertEqual(chain[0]["outputs"][1:], outputs)
                    # The clean takes the upload alone: a gr.State is read on the server when the
                    # step starts, which can be after another upload while it waited in the queue.
                    self.assertEqual(chain[1]["inputs"], [upload])
                    # It writes the message box alone of what is shown (Gradio draws its progress
                    # bar there), and its result into the ticket the last step reads.
                    self.assertEqual(chain[1]["outputs"], [outputs[0], ticket])
                    self.assertEqual(chain[-1]["inputs"], [ticket, upload])

    def test_a_clean_still_running_when_another_image_is_uploaded_leaves_no_result(self):
        # Single Image and Batch Process: the upload's change event emptied the message and hid the
        # download at once, but a clean already running (a long Batch Process) ended later and put
        # "Done. ... Saved to ..." and the old download back below the new upload, not cleaned yet.
        # Now its result does not appear, and the message asks to click again (nothing when the
        # upload was removed). The events are played here in that order on the components' values.
        a = self.path("upload", "a.png")
        b = self.path("upload", "b.png")
        gradient().save(a, pnginfo=png_info(parameters=SECRET))
        noise().save(b, pnginfo=png_info(parameters=SECRET))
        for version in ("3.41.2", "4.40.0"):
            for upload, button in self.upload_tabs(version):
                single = upload.kw.get("file_count") == "single"
                files = {"A": a, "B": b, "N": None} if single else {"A": [a], "B": [b], "N": None}
                tab = UploadTabPlayer(self.mr, upload, button, files, version)
                for meanwhile in ("", "B", "N"):
                    with self.subTest(gradio=version, upload=upload.label, meanwhile=meanwhile):
                        world = tab.start()
                        for event in "C" + meanwhile + "E":
                            tab.event(world, event)
                        # when the progress bar ended, before the last step answered
                        self.assertIn("Preparing the result… please wait.", world["between"])
                        status = world["values"].get(id(tab.status)) or ""
                        if not meanwhile:
                            self.assertIn("Done.", status)
                            self.assertEqual(tab.owner(world), "A")
                            continue
                        self.assertNotIn("Done.", status)
                        self.assertEqual([world["shown"].get(id(c)) for c in tab.others],
                                         [False] * len(tab.others))
                        if meanwhile == "B":
                            self.assertIn("Not cleaned: the upload changed while the previous clean was "
                                          "still running. Click «Clean metadata» again.", status)
                        else:
                            self.assertEqual(status, "")
                        # a click then cleans what is uploaded now
                        for event in "CE":
                            tab.event(world, event)
                        self.assertEqual(tab.owner(world), None if meanwhile == "N" else "B")

    def test_no_order_of_uploads_and_clicks_shows_the_result_of_another_upload(self):
        # Single Image and Batch Process, one browser tab: a click while a clean was still running
        # started no clean (the web UI dropped its cleaning step), but its first step ran and
        # rewrote what the last step of the running clean compared, so "Done.", the preview and the
        # download of the previous image stayed under another upload (load A, click, load B, click).
        # Every order of the events below (up to 5, after A was uploaded) is played on the
        # components' values, with what the installed frontends of both web UIs do for these steps
        # (UploadTabPlayer). Nothing may show the result of another upload, at any moment; the
        # last click's result may not be lost; a dropped click may not end with an empty message;
        # the "upload changed" message appears when, and only when, the upload is not the cleaned one;
        # when a clean ends the message box says the result is being prepared (the last step can
        # take seconds, without a progress bar), and once every step has run that message is gone.
        a = self.path("upload", "a.png")
        b = self.path("upload", "b.png")
        gradient().save(a, pnginfo=png_info(parameters=SECRET))
        noise().save(b, pnginfo=png_info(parameters=SECRET))
        for version in ("3.41.2", "4.40.0"):
            for upload, button in self.upload_tabs(version, cached=True):
                single = upload.kw.get("file_count") == "single"
                files = {"A": a, "B": b, "N": None} if single else {"A": [a], "B": [b], "N": None}
                tab = UploadTabPlayer(self.mr, upload, button, files, version)
                with self.subTest(gradio=version, upload=upload.label):
                    counts, examples = tab.explore("ABNCWEFRD", 5)
                    self.assertGreater(counts.pop("sequences"), 10000)
                    self.assertEqual(counts, dict.fromkeys(counts, 0), examples)
                    # X1: a clean that raises with the upload unchanged says so, and nothing else
                    world = tab.start()
                    for event in "CR":
                        tab.event(world, event)
                    status = world["values"].get(id(tab.status)) or ""
                    self.assertIn("Error: simulated failure", status)
                    self.assertNotIn("upload changed", status)

    def test_tab_cleaning_steps_keep_their_api_names(self):
        # Gradio 4.40 (Forge Neo) names the API endpoint of a step without api_name after its
        # function: since the clean of Single Image and Batch Process runs inside a helper, their
        # endpoints /clean_single and /clean_batch had become /run and /run_1. Gradio 3.41
        # (AUTOMATIC1111) leaves such a step unnamed, as before.
        for version, names in (("3.41.2", [None, None]), ("4.40.0", ["clean_single", "clean_batch"])):
            with self.subTest(gradio=version):
                chains = [button.events[0].calls for _, button in self.upload_tabs(version)]
                self.assertEqual([forge_stubs.api_name(chain[1]) for chain in chains], names)
                self.assertTrue(all("api_name" not in call for chain in chains for call in chain))

    def test_batch_from_directory_endpoint_takes_the_two_values_of_1_0_0(self):
        # Forge Neo: the page's set of overwritten images was a third input of the event, and a
        # call to /clean_directory with the two values listed in /info ended in "event: error"
        # (Gradio 4 wants a value for every input of the event, a gr.State included).
        for version in ("3.41.2", "4.40.0"):
            with self.subTest(gradio=version):
                self.mr = forge_stubs.load_extension(self.root, gradio_version=version)
                self.mr.on_ui_tabs()
                named = [call for call in forge_stubs.LISTENERS
                         if forge_stubs.api_name(call) not in (None, False)
                         and forge_stubs.api_name(call).startswith("clean_directory")]
                batch = [c for c in forge_stubs.COMPONENTS if c.args == ("Clean metadata",)][2]
                step = batch.events[0].calls[1]
                self.assertEqual(len(step["inputs"]), 3)  # the button: with the set of its page
                if version.startswith("3"):  # no named endpoint there
                    self.assertEqual(named, [])
                    continue
                call, = named
                self.assertEqual(forge_stubs.api_name(call), "clean_directory")
                self.assertEqual([c.label for c in call["inputs"]], ["Input directory", "Include subfolders"])
                self.assertEqual((call["inputs"], call["outputs"]), (step["inputs"][:2], step["outputs"]))
                src = self.path("in", "a.png")
                gradient().save(src, pnginfo=png_info(parameters=SECRET))
                self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
                self.mr._IB["wired"] = True
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertIn("cleaned: 1 ", call["fn"](os.path.dirname(src), False))
                self.assertNoSecret(src)
        entry = " ".join(repo_text("CHANGELOG.md").split("### Changed")[1].split("### Added")[0].split())
        self.assertIn("`/ib_delete_metadata` no longer exists", entry)
        self.assertIn("`/clean_directory` (*Batch from Directory*) stays, with the same two values", entry)

    def test_tab_error_of_a_clean_is_escaped_and_logged(self):
        # Single Image and Batch Process: an unexpected error of the clean becomes the message of
        # the tab, with its text escaped (it is shown as HTML), and is written to the console.
        def boom(files, progress=None):
            raise ValueError("<b>bold</b> & co")

        for version in ("3.41.2", "4.40.0"):
            for (upload, button), where in zip(self.upload_tabs(version, clean=boom),
                                               ("Single Image", "Batch Process")):
                with self.subTest(gradio=version, tab=where):
                    chain = button.events[0].calls
                    files = "a.png" if upload.kw.get("file_count") == "single" else ["a.png"]
                    with contextlib.redirect_stdout(io.StringIO()) as console:
                        status, ticket = chain[1]["fn"](files)
                    self.assertIn("Preparing the result… please wait.", status)
                    self.assertIn(f"[Metadata Removal] {where}: ERROR: <b>bold</b> & co", console.getvalue())
                    shown = chain[-1]["fn"](ticket, files)
                    self.assertIn("Error: &lt;b&gt;bold&lt;/b&gt; &amp; co", shown[0])
                    self.assertNotIn("<b>bold", shown[0])
                    self.assertEqual([h.get("visible") for h in shown[1:]], [False] * (len(shown) - 1))

    def test_batch_from_directory_clicked_again_while_a_folder_is_being_cleaned(self):
        # Folder A being cleaned, folder B typed and the button clicked again. In the same browser
        # tab both Gradio versions drop the cleaning step of a click while the previous one is still
        # running, but its first step put "Cleaning metadata… please wait." back, and A's summary
        # ("Done. Images found: ...", no folder named) then read as B's, whose images all kept the
        # prompt. From another tab (or by another person) both folders were cleaned at once.
        dir_a = os.path.dirname(self.path("photos", "A & '1'", "x"))
        dir_b = os.path.dirname(self.path("photos", "B", "x"))
        for i in range(2):
            gradient().save(os.path.join(dir_a, f"a{i}.png"), pnginfo=png_info(parameters=SECRET))
            gradient().save(os.path.join(dir_b, f"b{i}.png"), pnginfo=png_info(parameters=SECRET))
        for mode in (self.mr.MODE_OVERWRITE, self.mr.MODE_FOLDER):
            with self.subTest(mode=mode):
                self.opts.mr_output_mode = mode
                start = len(forge_stubs.COMPONENTS)
                self.mr.on_ui_tabs()
                tab = forge_stubs.COMPONENTS[start:]
                chain = [c for c in tab if c.args == ("Clean metadata",)][2].events[0].calls
                self.assertIs(chain[1]["fn"], self.mr.clean_directory)
                self.assertIn("Cleaning metadata", chain[0]["fn"]())  # nothing running yet

                running, go_on = threading.Event(), threading.Event()

                def paused(*_args, **_kw):  # run A stops at its first image until released
                    running.set()
                    self.assertTrue(go_on.wait(20))

                got = {}
                with contextlib.redirect_stdout(io.StringIO()) as console, \
                        contextlib.redirect_stderr(io.StringIO()):
                    run_a = threading.Thread(target=lambda: got.setdefault(
                        "a", self.mr.clean_directory(dir_a, False, progress=paused)))
                    run_a.start()
                    try:
                        self.assertTrue(running.wait(20))
                        first_b = chain[0]["fn"]()           # click 2 (folder B), first step
                        run_b = self.mr.clean_directory(dir_b, False)  # its cleaning (from another tab)
                    finally:
                        go_on.set()
                        run_a.join(20)
                    self.assertFalse(run_a.is_alive())
                    for message in (first_b, run_b):
                        self.assertNotIn("Cleaning metadata", message)
                        self.assertNotIn("Done.", message)
                        self.assertIn("still being cleaned", message)
                        self.assertIn(html.escape(dir_a), message)
                        self.assertIn("did not start", message)
                        # true also in another tab, or after a reload, where A's summary never
                        # appears: where it appears, and the console line that marks its end
                        self.assertIn("only in the browser tab where it was started", message)
                        self.assertIn("Batch from Directory: done", message)
                        self.assertNotIn("wait for the summary", message)
                    self.assertIn("Batch from Directory: done", console.getvalue())
                    for name in ("b0.png", "b1.png"):  # B not cleaned, and not said to be
                        self.assertIn(SECRET_B, raw(os.path.join(dir_b, name)))
                    # A's summary names A (escaped), never B
                    self.assertIn("Done.", got["a"])
                    self.assertIn(f"Folder: <code>{html.escape(dir_a)}</code>", got["a"])
                    self.assertNotIn(dir_a, got["a"])
                    self.assertNotIn(dir_b, got["a"])
                    # once A is done, a click cleans B and its summary names B
                    self.assertIn("Cleaning metadata", chain[0]["fn"]())
                    report_b = self.mr.clean_directory(dir_b, False)
                self.assertIn("cleaned: 2 — errors: 0", report_b)
                self.assertIn(f"Folder: <code>{html.escape(dir_b)}</code>", report_b)
                if mode == self.mr.MODE_OVERWRITE:
                    for name in ("b0.png", "b1.png"):
                        self.assertNoSecret(os.path.join(dir_b, name))
                    for name in ("a0.png", "a1.png"):
                        self.assertNoSecret(os.path.join(dir_a, name))
                    for name in ("b0.png", "b1.png"):  # back with the prompt, for the next mode
                        gradient().save(os.path.join(dir_b, name), pnginfo=png_info(parameters=SECRET))
                        gradient().save(os.path.join(dir_a, name.replace("b", "a")),
                                        pnginfo=png_info(parameters=SECRET))
        # a run that fails unexpectedly does not leave the button refusing every later click
        with mock.patch.object(self.mr, "_collect_folder_files", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.mr.clean_directory(dir_b, False)
        self.assertIn("Cleaning metadata", chain[0]["fn"]())
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertIn("Done.", self.mr.clean_directory(dir_b, False))

    def test_every_batch_from_directory_run_logs_its_end(self):
        # A click made meanwhile says the console logs "Batch from Directory: done" when the run
        # ends: only a run that cleaned images did. One that checks thousands of copies named like
        # clean copies, or scans a large tree without a supported image, ended in silence.
        self.opts.mr_output_mode = self.mr.MODE_COPY
        copies = os.path.dirname(self.path("only-copies", "x"))
        gradient().save(os.path.join(copies, "x_clean.png"))  # no original next to it
        empty = os.path.dirname(self.path("no-images", "notes.txt"))
        with open(os.path.join(empty, "notes.txt"), "w", encoding="utf8") as fh:
            fh.write("not an image")
        normal = os.path.dirname(self.path("normal", "x"))
        gradient().save(os.path.join(normal, "a.png"), pnginfo=png_info(parameters=SECRET))
        runs = [(copies, False, "No images to clean here"), (empty, True, "No supported images found"),
                (os.path.join(self.tmp, "nope"), False, "not found"), ("", False, "Please enter"),
                (normal, False, "Done.")]
        for folder, recursive, shown in runs:
            with self.subTest(folder=folder), contextlib.redirect_stdout(io.StringIO()) as console:
                self.assertIn(shown, self.mr.clean_directory(folder, recursive))
                self.assertEqual(console.getvalue().count("Batch from Directory: done"), 1, console.getvalue())
                self.assertFalse(self.mr._DIR_LOCK.locked())
        # also a run stopped by an unexpected error
        with mock.patch.object(self.mr, "_collect_folder_files", side_effect=RuntimeError("boom")), \
                contextlib.redirect_stdout(io.StringIO()) as console:
            with self.assertRaises(RuntimeError):
                self.mr.clean_directory(normal, False)
        self.assertEqual(console.getvalue().count("Batch from Directory: done"), 1)
        # and one disabled by --hide-ui-dir-config
        forge_stubs.CMD_OPTS.hide_ui_dir_config = True
        try:
            with contextlib.redirect_stdout(io.StringIO()) as console:
                self.assertIn("--hide-ui-dir-config", self.mr.clean_directory(normal, False))
        finally:
            forge_stubs.CMD_OPTS.hide_ui_dir_config = False
        self.assertEqual(console.getvalue().count("Batch from Directory: done"), 1)

    def test_click_while_a_folder_is_being_cleaned_is_said_in_a_pop_up(self):
        # The box of that click is still "pending" for the run going on (faded, under its progress
        # bar) until that run's summary replaces it: the message there could not be read.
        folder = os.path.dirname(self.path("photos", "A & 'x'", "x"))
        for version in ("3.41.2", "4.40.0"):
            with self.subTest(gradio=version):
                self.mr = forge_stubs.load_extension(self.root, gradio_version=version)
                start = len(forge_stubs.COMPONENTS)
                self.mr.on_ui_tabs()
                tab = forge_stubs.COMPONENTS[start:]
                chain = [c for c in tab if c.args == ("Clean metadata",)][2].events[0].calls
                self.assertIn("Cleaning metadata", chain[0]["fn"]())
                self.assertEqual(forge_stubs.WARNINGS, [])  # nothing running: no pop-up
                self.assertTrue(self.mr._DIR_LOCK.acquire(blocking=False))
                try:
                    self.mr._DIR_RUNNING[0] = folder
                    shown = chain[0]["fn"]()
                finally:
                    self.mr._DIR_RUNNING[0] = ""
                    self.mr._DIR_LOCK.release()
                self.assertIn("still being cleaned", shown)  # also in the box (no pop-up without a queue)
                self.assertEqual(len(forge_stubs.WARNINGS), 1)
                toast = forge_stubs.WARNINGS[0]
                for part in ("still being cleaned", "did not start", "click again",
                             "only in the browser tab where it was started", "Batch from Directory: done"):
                    self.assertIn(part, toast)
                self.assertNotIn("wait for the summary", toast)
                # Gradio 4 shows a pop-up's text as HTML, Gradio 3 as plain text
                self.assertIn(html.escape(folder) if version.startswith("4") else folder, toast)
                self.assertNotIn("<", toast)

    def test_every_final_message_of_batch_from_directory_names_its_folder(self):
        # A long run with nothing to clean (thousands of copy-named files to check, a large scan
        # with no supported image) ends after a click on another folder too: "No supported images
        # found in this directory." with folder B in the box read as B's, whose images kept the prompt.
        def named(report, folder):
            self.assertIn(f"Folder: <code>{html.escape(os.path.abspath(folder))}</code>", report)

        text_only = os.path.dirname(self.path("notes & 'x'", "readme.txt"))
        with open(os.path.join(text_only, "readme.txt"), "w", encoding="utf8") as fh:
            fh.write("not an image")
        report = self.mr.clean_directory(text_only, True)
        self.assertIn("No supported images found", report)
        named(report, text_only)
        self.opts.mr_output_mode = self.mr.MODE_COPY
        copies = os.path.dirname(self.path("copies & co", "p_clean.png"))
        gradient().save(os.path.join(copies, "p_clean.png"))
        report = self.mr.clean_directory(copies, False)
        self.assertIn("No images to clean here", report)
        named(report, copies)
        self.opts.mr_output_mode = self.mr.MODE_FOLDER
        inside = os.path.join(self.mr._extension_dir(), "day & night")
        os.makedirs(inside)
        report = self.mr.clean_directory(inside, False)
        self.assertIn("inside the dedicated folder", report)
        named(report, inside)
        with mock.patch.object(self.mr, "_collect_folder_files", side_effect=PermissionError(13, "denied")):
            report = self.mr.clean_directory(copies, False)
        self.assertIn("Cannot read the directory", report)
        named(report, copies)
        with mock.patch.object(self.mr.os.path, "realpath", side_effect=OSError(9, "The handle is invalid")):
            report = self.mr.clean_directory(copies, True)
        self.assertIn("Cannot read the directory", report)
        named(report, copies)
        root = os.path.abspath(os.sep)
        with mock.patch.object(self.mr, "_collect_folder_files", side_effect=AssertionError("drive scanned")):
            report = self.mr.clean_directory(root, True)
        self.assertIn("Refusing", report)
        named(report, root)

    def test_batch_process_with_nothing_cleaned_does_not_say_saved(self):
        # Only uploads that cannot be cleaned (a damaged PNG, a text file named .png): the summary
        # said "Saved to <folder> — also downloadable below." with nothing saved and no download.
        good = self.path("upload", "good.png")
        gradient().save(good, pnginfo=png_info(parameters=SECRET))
        cut, fake = self.path("upload", "cut.png"), self.path("upload", "fake.png")
        with open(cut, "wb") as fh:
            fh.write(raw(good)[:16] + b"\xff" * 64)  # the PNG signature, then garbage
        with open(fake, "wb") as fh:
            fh.write(b"not an image " + SECRET_B)
        out = os.path.join(self.root, "Metadata Removal")
        for uploads in ([cut], [fake], [cut, fake]):
            with self.subTest(uploads=[os.path.basename(u) for u in uploads]):
                with contextlib.redirect_stdout(io.StringIO()):
                    status, files = self.mr.clean_batch(uploads)
                self.assertIn(f"cleaned: 0 — errors: {len(uploads)}", status)
                self.assertIn("Nothing was saved.", status)
                self.assertNotIn("Saved to", status)
                self.assertNotIn("downloadable", status)
                self.assertFalse(files.get("visible"))
                self.assertEqual(os.listdir(out), [])
        # one image cleaned: still said, next to the error
        with contextlib.redirect_stdout(io.StringIO()):
            status, files = self.mr.clean_batch([good, cut])
        self.assertIn("cleaned: 1 — errors: 1", status)
        self.assertIn(f"Saved to <code>{html.escape(out)}</code> — also downloadable below.", status)
        self.assertNotIn("Nothing was saved.", status)
        self.assertEqual(files.get("value"), [os.path.join(out, "good.png")])

    def fake_image_browser(self, indexed):
        """A loaded images-browser script as the extension finds it: its in-memory index of the
        parameters of every image it listed (exif_cache, aes_cache) and its database
        (wib_db.transaction(), table exif_data), filled with `indexed` {path: parameters}."""
        db_file = os.path.join(self.tmp, "wib.sqlite3")

        @contextlib.contextmanager
        def transaction():
            conn = sqlite3.connect(db_file)
            try:
                conn.isolation_level = None
                cursor = conn.cursor()
                cursor.execute("BEGIN")
                yield cursor
                cursor.execute("COMMIT")
            finally:
                conn.close()

        with transaction() as cursor:
            cursor.execute("CREATE TABLE exif_data (file TEXT, key TEXT, value TEXT, PRIMARY KEY (file, key))")
            for path, text in indexed.items():
                cursor.executemany("INSERT INTO exif_data VALUES (?, ?, ?)",
                                   [(path, "prompt", text), (path, "aesthetic_score", "6.5")])
        browser = types.SimpleNamespace(exif_cache=dict(indexed), aes_cache={p: "6.5" for p in indexed},
                                        wib_db=types.SimpleNamespace(transaction=transaction))
        forge_stubs.script_loading.loaded_scripts["extensions/images-browser/scripts/image_browser.py"] = browser

        def rows():
            with transaction() as cursor:
                return sorted(cursor.execute("SELECT file, key FROM exif_data").fetchall())
        return browser, rows

    def test_image_browser_forgets_the_old_parameters_of_an_overwritten_image(self):
        # The Image Browser reads the parameters of an image once and keeps them (its EXIF
        # keyword search and sorting, its database): after an overwrite clean the image was
        # still found by its old prompt, also after a restart.
        a = self.path("lib", "00001-1.png")
        b = self.path("lib", "00002-2.png")
        same_name = self.path("other", "00001-1.png")
        for p in (a, b, same_name):
            gradient().save(p, pnginfo=png_info(parameters=SECRET))
        only_a = "INDEXED-ONLY-FOR-A-a-blue-owl-at-night"  # a's prompt as the database holds it
        browser, rows = self.fake_image_browser({a: only_a, b: SECRET, same_name: SECRET})
        db_file = os.path.join(self.tmp, "wib.sqlite3")
        self.mr.ib_delete_metadata(a)  # default mode: a clean copy, the original keeps its prompt
        self.assertEqual(browser.exif_cache[a], only_a)
        self.assertIn(only_a.encode(), raw(db_file))
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        self.assertIn("Done.", self.mr.ib_delete_metadata(a)[1])
        self.assertEqual((browser.exif_cache[a], browser.aes_cache[a]), ("0", "0"))
        # removed rows also leave the file: SQLite keeps their text in its free pages otherwise
        self.assertFalse(only_a.encode() in raw(db_file), "the prompt is still in the database file")
        self.assertIn(SECRET_B, raw(db_file))  # the rows of the other images stay
        self.assertEqual(rows(), sorted((p, k) for p in (b, same_name) for k in ("prompt", "aesthetic_score")))
        self.assertEqual((browser.exif_cache[b], browser.exif_cache[same_name]), (SECRET, SECRET))
        # Batch from Directory, also when the Image Browser lists the folder under another spelling.
        listed = os.path.join(os.path.dirname(b).upper() if os.name == "nt" else os.path.dirname(b),
                              os.path.basename(b))
        browser.exif_cache[listed] = browser.exif_cache.pop(b)
        self.assertIn("cleaned: 2", self.mr.clean_directory(os.path.dirname(a), False))
        self.assertEqual(browser.exif_cache[listed], "0")
        self.assertEqual(browser.exif_cache[same_name], SECRET)  # not cleaned: its index stays
        # A prompt still hidden in the pixels: the file is not clean, its index is left as it is.
        hidden = self.path("lib", "00003-3.png")
        stealth(gradient("RGBA", (64, 64)), SECRET).save(hidden, pnginfo=png_info(parameters=SECRET))
        browser.exif_cache[hidden] = SECRET
        self.assertIn("still detected", self.mr.ib_delete_metadata(hidden)[1])
        self.assertIn("still detected", self.mr.clean_directory(os.path.dirname(a), False))
        self.assertEqual(browser.exif_cache[hidden], SECRET)
        os.remove(hidden)
        # Without the Image Browser, or with a database that cannot be written: cleaned all the same.
        gradient().save(a, pnginfo=png_info(parameters=SECRET))
        browser.wib_db.transaction = mock.Mock(side_effect=OSError("database is locked"))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIn("Done.", self.mr.ib_delete_metadata(a)[1])
        self.assertNoSecret(a)
        forge_stubs.script_loading.loaded_scripts.clear()
        gradient().save(a, pnginfo=png_info(parameters=SECRET))
        self.assertIn("Done.", self.mr.ib_delete_metadata(a)[1])
        self.assertNoSecret(a)

    def test_image_browser_database_keeps_no_older_copy_of_a_forgotten_prompt(self):
        # Removing the rows overwrote only them: SQLite had already left older copies of the
        # same text in the free space of the file (pages it reorganised while the Image Browser
        # wrote one folder listing after another, rows the Image Browser itself deleted and
        # wrote again on "Rebuild exif cache"), where a text editor still found some prompts.
        db_file = os.path.join(self.tmp, "ib", "wib.sqlite3")
        os.makedirs(os.path.dirname(db_file))
        after_commit = []

        @contextlib.contextmanager
        def transaction(db=db_file):  # as wib_db.transaction: a new connection each time
            conn = sqlite3.connect(db, timeout=60)
            try:
                conn.isolation_level = None
                cursor = conn.cursor()
                cursor.execute("BEGIN")
                yield cursor
                cursor.execute("COMMIT")
            finally:
                conn.close()
            for fn in after_commit:
                fn()

        with transaction() as cursor:
            cursor.execute("CREATE TABLE exif_data (file TEXT, key TEXT, value TEXT, PRIMARY KEY (file, key))")
        rnd = random.Random(7)
        words = "masterpiece best quality 1girl solo long hair smile red fox snow forest night".split()
        files, keys = [], ("negative_prompt", "Steps", "Sampler", "Seed", "Size", "aesthetic_score")
        for folder in range(3):  # one listing (one transaction) per date folder
            with transaction() as cursor:
                for i in range(folder * 100, folder * 100 + 100):
                    f = os.path.join(self.tmp, "out", f"2026-10-{folder + 1:02}", f"{i:05}-{1000 + i}.png")
                    files.append(f)
                    prompt = f"IBSECRET{i:06}X " + " ".join(rnd.choice(words) for _ in range(rnd.randint(15, 90)))
                    cursor.execute("INSERT INTO exif_data VALUES (?, ?, ?)", (f, "prompt", prompt))
                    cursor.executemany("INSERT INTO exif_data VALUES (?, ?, ?)", [(f, k, "20") for k in keys])
        with transaction() as cursor:  # "Rebuild exif cache": each file deleted and written again
            for f in files:
                old = cursor.execute("SELECT value FROM exif_data WHERE file = ? AND key = 'prompt'", (f,)).fetchone()[0]
                cursor.execute("DELETE FROM exif_data WHERE file = ?", (f,))
                cursor.execute("INSERT INTO exif_data VALUES (?, ?, ?)", (f, "prompt", old))
                cursor.executemany("INSERT INTO exif_data VALUES (?, ?, ?)", [(f, k, "1") for k in keys])
        backup = mock.Mock()  # --image-browser-tmp-db: it copies the file back into its folder
        browser = types.SimpleNamespace(
            exif_cache={f: "prompt: ..." for f in files}, aes_cache={f: "0" for f in files},
            wib_db=types.SimpleNamespace(transaction=transaction, db_file=db_file, backup_tmp_db=backup))
        loaded = forge_stubs.script_loading.loaded_scripts
        loaded["extensions/images-browser/scripts/image_browser.py"] = browser
        self.addCleanup(loaded.clear)

        def readable(numbers):
            found = {int(n) for n in re.findall(rb"IBSECRET([0-9]{6})X", raw(db_file))}
            return sorted(found.intersection(numbers))

        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.mr._image_browser_forget(files[:100])  # the oldest folder, overwritten clean
        self.assertEqual(readable(range(100)), [], "older copies of their prompts stay in the database file")
        self.assertEqual(readable(range(100, 300)), list(range(100, 300)))  # the other images keep theirs
        with transaction() as cursor:
            self.assertEqual(cursor.execute("SELECT count(DISTINCT file) FROM exif_data").fetchone()[0], 200)
        self.assertEqual(backup.call_count, 1)
        self.assertEqual(out.getvalue(), "")
        # Database busy (another connection reading it): the rows are removed all the same, the
        # console says why the file was not compacted, and nothing is raised.
        lock = []

        def read_lock():  # once: right after the rows are removed, before the VACUUM
            after_commit.clear()
            conn = sqlite3.connect(db_file)
            conn.isolation_level = None
            conn.execute("BEGIN")
            conn.execute("SELECT count(*) FROM exif_data").fetchone()
            lock.append(conn)

        after_commit.append(read_lock)
        with mock.patch.object(self.mr, "_IB_VACUUM_TIMEOUT", 0.1), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.mr._image_browser_forget(files[100:110])
        for conn in lock:
            conn.close()
        self.assertIn("could not compact its database", out.getvalue())
        self.assertEqual((browser.exif_cache[files[100]], backup.call_count), ("0", 1))
        with transaction() as cursor:
            self.assertEqual(cursor.execute("SELECT count(DISTINCT file) FROM exif_data").fetchone()[0], 190)
        self.assertEqual(len(lock), 1)
        # Without a database file (another version of the Image Browser): its rows are removed.
        del browser.wib_db.db_file
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.mr._image_browser_forget(files[110:120])
        self.assertEqual(out.getvalue(), "")
        with transaction() as cursor:
            self.assertEqual(cursor.execute("SELECT count(DISTINCT file) FROM exif_data").fetchone()[0], 180)

    def test_image_browser_info_box_is_emptied_only_when_the_original_is_clean(self):
        # The box shows what the Image Browser read from the selected file (the EXIF of a JPEG
        # or WEBP, a GIF comment, ...): emptying it after a copy was made, or after an error,
        # made an original that still holds its prompt look clean (and its Send to buttons
        # pasted the last generation's parameters instead).
        def unchanged(box):
            return isinstance(box, dict) and box.get("__type__") == "update" and "value" not in box

        jpg = self.path("lib", "grid-0000.jpg")
        gradient().save(jpg, exif=exif_bytes())
        before = raw(jpg)
        for mode in (self.mr.MODE_FOLDER, self.mr.MODE_COPY):
            self.opts.mr_output_mode = mode
            box, status = self.mr.ib_delete_metadata(jpg)
            self.assertIn("Done.", status)
            self.assertTrue(unchanged(box), f"{mode}: {box!r}")
        avif = self.path("lib", "x.avif")  # listed by the Image Browser, not cleaned here
        with open(avif, "wb") as fh:
            fh.write(b"never decoded " + SECRET_B)
        for selected in (avif, ""):
            box, status = self.mr.ib_delete_metadata(selected)
            self.assertTrue(unchanged(box), repr(box))
            self.assertIn("supported image", status)
        with mock.patch.object(self.mr, "strip_file", side_effect=OSError("file locked")), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            for mode in (self.mr.MODE_FOLDER, self.mr.MODE_COPY, self.mr.MODE_OVERWRITE):
                self.opts.mr_output_mode = mode
                box, status = self.mr.ib_delete_metadata(jpg)
                self.assertTrue(unchanged(box), f"{mode}: {box!r}")
                self.assertIn("Error", status)
        self.assertEqual(raw(jpg), before)
        # Overwritten: the selected file itself is clean now.
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        box, status = self.mr.ib_delete_metadata(jpg)
        self.assertEqual(box, "")
        self.assertNoSecret(jpg)

    def test_cleaning_the_same_image_again_keeps_one_copy(self):
        # Every click wrote another byte-identical 00016-385795048_1.png, _2.png, ...
        src = self.path("lib", "00016-385795048.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        out = os.path.join(self.root, "Metadata Removal")
        self.mr.ib_delete_metadata(src)
        _, status = self.mr.ib_delete_metadata(src)
        self.assertEqual(files_in(out), ["00016-385795048.png"])
        self.assertIn("00016-385795048.png", status)
        upload = self.path("upload", "photo.png")
        gradient().save(upload, pnginfo=png_info(parameters=SECRET))
        for _ in range(2):
            self.mr.clean_single(upload)
            self.mr.clean_batch([upload])
        self.assertEqual(files_in(out), ["00016-385795048.png", "photo.png"])
        self.assertNoSecret(os.path.join(out, "photo.png"))

    def test_a_different_file_in_the_dedicated_folder_is_never_replaced(self):
        # Every way into the dedicated folder: a file already there under the clean copy's name
        # (another picture) keeps its bytes, and the copy gets the next free name (_1).
        out = self.mr._extension_dir()  # the path exactly as the extension builds it
        taken = ["photo.png", "one.png", "a.png", "sub/c.png", "00016-1.png", "shot.png"]
        before = {}
        for seed, name in enumerate(taken):
            path = os.path.join(out, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            noise(seed=seed).save(path)
            before[path] = raw(path)
        for name in ("upload/photo.png", "upload/one.png", "album/a.png", "album/sub/c.png", "lib/00016-1.png"):
            gradient().save(self.path(*name.split("/")), pnginfo=png_info(parameters=SECRET))
        _, _, download = self.mr.clean_single(self.path("upload", "photo.png"))
        _, files = self.mr.clean_batch([self.path("upload", "one.png")])
        report = self.mr.clean_directory(os.path.join(self.tmp, "album"), True)  # subfolders kept
        _, ib_status = self.mr.ib_delete_metadata(self.path("lib", "00016-1.png"))
        shot = gradient()
        shot.info["parameters"] = SECRET
        pnginfo_download, _ = self.mr.pnginfo_clean(shot, "shot.png")
        for path, data in before.items():
            self.assertTrue(raw(path) == data, f"{path} was replaced")
        self.assertEqual(download.get("value"), os.path.join(out, "photo_1.png"))
        self.assertEqual(files.get("value"), [os.path.join(out, "one_1.png")])
        self.assertIn("cleaned: 2 — errors: 0", report)
        self.assertIn("<code>00016-1_1.png</code>", ib_status)
        self.assertEqual(pnginfo_download.get("value"), os.path.join(out, "shot_1.png"))
        copies = ["photo_1.png", "one_1.png", "a_1.png", "sub/c_1.png", "00016-1_1.png", "shot_1.png"]
        self.assertEqual(files_in(out), sorted(taken + copies))
        for name in copies:
            self.assertNoSecret(os.path.join(out, *name.split("/")))

    def test_buttons_work_on_a_console_that_is_not_utf8(self):
        src = self.path("upload", "photo.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        folder = os.path.dirname(self.path("album-猫", "a.png"))
        gradient().save(os.path.join(folder, "a.png"), pnginfo=png_info(parameters=SECRET))
        lib = self.path("lib", "00017-1-猫.png")
        gradient().save(lib, pnginfo=png_info(parameters=SECRET))
        with cp1252_console():
            _, _, download = self.mr.clean_single(src)
            _, files = self.mr.clean_batch([src])
            pnginfo_download, _ = self.mr.pnginfo_clean(gradient(), "shot.png")
            report = self.mr.clean_directory(folder, False)
            self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
            _, ib_status = self.mr.ib_delete_metadata(lib)
        self.assertNoSecret(download.get("value"))
        self.assertEqual(len(files.get("value")), 1)
        self.assertTrue(pnginfo_download.get("visible"))
        self.assertIn("cleaned: 1", report)
        self.assertIn("Done.", ib_status)
        self.assertNoSecret(lib)

    # The web UI runs several requests at once (Gradio worker threads): a Batch from Directory
    # run, an Image Browser click, an upload, a PNG Info click.
    def test_a_name_handed_out_is_not_handed_out_again_until_released(self):
        out = os.path.dirname(self.path("out", "x.png"))
        first = self.mr._unique_dst(out, "x.png", set())
        second = self.mr._unique_dst(out, "x.png", set())  # another request, nothing written yet
        self.assertEqual([os.path.basename(first), os.path.basename(second)], ["x.png", "x_1.png"])
        self.mr._release_dst(first)
        self.mr._release_dst(second)
        self.assertEqual(self.mr._unique_dst(out, "x.png", set()), first)

    def test_requests_at_the_same_time_never_share_a_name(self):
        # Both found "00001-1234.png" free: one clean copy replaced the other, and the Image
        # Browser message named a file holding the other picture.
        red = self.path("day1", "00001-1234.png")
        blue = self.path("day2", "00001-1234.png")
        for path, colour in ((red, "red"), (blue, "blue")):
            Image.new("RGB", (16, 16), colour).save(path, pnginfo=png_info(parameters=SECRET))
        out = self.mr._extension_dir()  # the path exactly as the extension builds it
        target = os.path.join(out, "00001-1234.png")
        real_lexists = os.path.lexists
        both = threading.Barrier(2, timeout=2)

        def lexists(path):
            found = real_lexists(path)
            if path == target:
                with contextlib.suppress(threading.BrokenBarrierError):
                    both.wait()  # both requests have looked at the name before either takes it
            return found

        results = {}
        runs = [threading.Thread(target=lambda: results.update(dir=self.mr.clean_directory(os.path.dirname(red), False))),
                threading.Thread(target=lambda: results.update(ib=self.mr.ib_delete_metadata(blue)))]
        with mock.patch.object(os.path, "lexists", lexists):
            for t in runs:
                t.start()
            for t in runs:
                t.join(30)
        self.assertEqual(files_in(out), ["00001-1234.png", "00001-1234_1.png"])
        colours = {}
        for name in files_in(out):
            with Image.open(os.path.join(out, name)) as im:
                colours[im.convert("RGB").getpixel((0, 0))] = name
            self.assertNoSecret(os.path.join(out, name))
        self.assertEqual(sorted(colours), [(0, 0, 255), (255, 0, 0)])
        self.assertIn("errors: 0", results["dir"])
        self.assertIn(f"<code>{colours[(0, 0, 255)]}</code>", results["ib"][1])
        # A name handed out and not written yet: an upload of the same name gets another one.
        held = self.mr._unique_dst(out, "photo.png", set())
        upload = self.path("upload", "photo.png")
        gradient().save(upload, pnginfo=png_info(parameters=SECRET))
        _, _, download = self.mr.clean_single(upload)
        self.assertEqual(download.get("value"), os.path.join(out, "photo_1.png"))
        self.mr._release_dst(held)


class FilePermissions(Base):
    """On Linux/macOS every file the extension wrote became mode 0o600 (tempfile.mkstemp):
    other users and services (a web server, a shared group) could no longer read images that
    were readable before the cleaning."""

    def spy(self, posix=True):
        """Record the permissions each temporary file is created with, and the copymode calls."""
        created, copied = [], []
        real_open, real_copymode = os.open, shutil.copymode

        def spy_open(path, flags, mode=0o777, *args, **kwargs):
            if flags & os.O_CREAT and os.path.basename(os.fspath(path)).startswith(self.mr._TMP_PREFIX):
                created.append(mode)
            return real_open(path, flags, mode, *args, **kwargs)

        def spy_copymode(src, dst, **kwargs):
            copied.append((src, os.path.dirname(dst) == os.path.dirname(src), os.path.getsize(dst) > 0))
            return real_copymode(src, dst, **kwargs)

        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.object(self.mr, "_POSIX", posix, create=True))
        stack.enter_context(mock.patch.object(os, "open", spy_open))
        stack.enter_context(mock.patch.object(shutil, "copymode", spy_copymode))
        self.addCleanup(stack.close)
        return created, copied

    def test_written_files_get_the_permissions_of_a_normal_save(self):
        created, copied = self.spy()
        src = self.path("in", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        self.mr.strip_file(src, self.path("out", "a.png"))  # a new file (dedicated folder, copy)
        self.assertEqual((created, copied), ([0o666], []))  # 0o666 less the umask, as the host's saves
        self.mr.strip_file(src, src)  # a file replaced (auto-clean, overwrite): keeps its permissions
        self.assertEqual(copied, [(src, True, True)])
        # The sidecar .txt and the videos are written the same way.
        txt = self.path("in", "a.txt")
        self.mr._write_text(txt, "new")
        self.mr._write_text(txt, "again")
        video = self.path("in", "a.mp4")
        with open(video, "wb") as fh:
            fh.write(b"video-" + SECRET_B)

        def ffmpeg(cmd, **kwargs):
            with open(cmd[-1], "wb") as fh:
                fh.write(b"video-")
            return subprocess.CompletedProcess(cmd, 0, b"", b"")
        with mock.patch.object(subprocess, "run", ffmpeg):
            self.mr._strip_video(video)
        self.assertEqual(created, [0o666] * 5)
        self.assertEqual([c[0] for c in copied], [src, txt, video])
        self.assertEqual(sorted(os.listdir(os.path.dirname(src))), ["a.mp4", "a.png", "a.txt"])

    def test_permissions_untouched_on_windows_or_when_not_supported(self):
        src = self.path("in", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        created, copied = self.spy(posix=False)  # Windows: only a read-only flag, never copied
        self.mr.strip_file(src, src)
        self.assertEqual(copied, [])
        self.assertNoSecret(src)
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        with mock.patch.object(self.mr, "_POSIX", True, create=True), \
                mock.patch.object(shutil, "copymode", side_effect=OSError("no permission bits here")):
            self.mr.strip_file(src, src)  # a filesystem without permission bits: still cleaned
        self.assertNoSecret(src)
        self.assertEqual(os.listdir(os.path.dirname(src)), ["a.png"])

    def access_list(self, path):
        """The access list of a file on Windows, as Windows gives it (not read with the extension)."""
        import ctypes
        buf, size = ctypes.create_string_buffer(1 << 17), ctypes.c_ulong()
        if not ctypes.WinDLL("advapi32").GetFileSecurityW(path, 4, buf, len(buf), ctypes.byref(size)):
            self.skipTest("this drive has no permissions")
        return buf.raw[:size.value]

    def own_access(self, path, mask):
        """Give a file permissions of its own (not its folder's): these rights, one entry."""
        import ctypes
        sd = (struct.pack("<BBHIIII", 1, 0, 0x9004, 0, 0, 0, 20) + struct.pack("<BBHHH", 2, 0, 28, 1, 0)
              + struct.pack("<BBHI", 0, 0, 20, mask) + b"\1\1\0\0\0\0\0\1\0\0\0\0")  # S-1-1-0: everyone
        usual = self.access_list(path)
        if not ctypes.WinDLL("advapi32").SetFileSecurityW(path, 4, sd) or self.access_list(path) == usual:
            self.skipTest("this drive has no permissions")
        return self.access_list(path)

    @unittest.skipUnless(os.name == "nt", "Windows access lists")
    def test_a_rewritten_image_keeps_its_own_permissions_on_windows(self):
        # os.replace put a new file, with the permissions of the folder, in place of an image
        # readable only by its owner: whoever can read the folder could then open it.
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        import ctypes
        import msvcrt
        CreateFileW = ctypes.WinDLL("kernel32").CreateFileW
        CreateFileW.restype = ctypes.c_void_p
        watched, real_mkstemp = [], self.mr._mkstemp

        def mkstemp(*args):  # another user who opens every temporary file as soon as it is there
            fd, tmp = real_mkstemp(*args)
            handle = CreateFileW(tmp, 1 << 31, 7, None, 3, 0, None)  # to read; shared for everything
            watched.append(msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY))
            return fd, tmp

        def nothing_seen():
            self.assertTrue(watched)
            for fd in watched:
                self.assertEqual(os.read(fd, 9), b"")
                os.close(fd)
            watched.clear()

        def ffmpeg(cmd, **_kwargs):
            with open(cmd[-1], "wb") as fh:
                fh.write(b"new")
            return subprocess.CompletedProcess(cmd, 0, b"", b"")
        self.addCleanup(setattr, self.mr, "_mkstemp", real_mkstemp)
        self.mr._mkstemp = mkstemp
        for name, mask in (("full", 0x1F01FF), ("read", 0x1200A9 | 0x10000)):  # not even writable
            with self.subTest(name):
                src = self.path("pics", name, "a.png")
                gradient().save(src, pnginfo=png_info(parameters=SECRET))
                own = self.own_access(src, mask)
                with contextlib.redirect_stdout(io.StringIO()):
                    report = self.mr.clean_directory(os.path.dirname(src), False)
                self.assertIn("cleaned: 1 — errors: 0", report)
                self.assertNoSecret(src)
                self.assertEqual(self.access_list(src), own)
                nothing_seen()  # nor could others read the clean file while it is written
                self.assertEqual(os.listdir(os.path.dirname(src)), ["a.png"])
                # The entries of an image moved here from another folder stay marked as inherited.
                moved = own[:2] + (0x8404).to_bytes(2, "little") + own[4:]  # 0x400: made by inheritance
                self.assertTrue(self.mr._set_permissions(src, moved))
                self.assertEqual(self.access_list(src), moved)
                # The other files written here, the same way.
                for other, write in (("a.txt", lambda p: self.mr._write_text(p, "new")),
                                     ("a.mp4", self.mr._strip_video)):
                    path = self.path("pics", name, other)
                    with open(path, "wb") as fh:
                        fh.write(b"old")
                    own = self.own_access(path, mask)
                    with mock.patch.object(self.mr.subprocess, "run", ffmpeg):
                        write(path)
                    self.assertEqual((raw(path), self.access_list(path)), (b"new", own))
                    nothing_seen()

    @unittest.skipUnless(os.name == "nt", "Windows access lists")
    def test_a_private_image_in_the_deepest_folder_keeps_its_permissions_on_windows(self):
        # Its path has 259 characters, the most that opens with long paths off: the temporary file,
        # made again with other permissions, has the shortest name (e.g. "a.tmp") there too.
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        for start in ("", "\U0001F600" * 8):  # an emoji counts as two
            with self.subTest(start):
                folder = os.path.join(self.tmp, "deep", start)
                folder += "e" * (253 - len(folder.encode("utf-16-le")) // 2)
                os.makedirs("\\\\?\\" + folder)
                src = os.path.join(folder, "a.png")
                gradient().save("\\\\?\\" + src, pnginfo=png_info(parameters=SECRET))
                own = self.own_access(src, 0x1F01FF)
                with contextlib.redirect_stdout(io.StringIO()):
                    report = self.mr.clean_directory(folder, False)
                self.assertIn("cleaned: 1 \u2014 errors: 0", report)
                self.assertNoSecret(src)
                self.assertEqual(self.access_list(src), own)
                self.assertEqual(os.listdir(folder), ["a.png"])

    @unittest.skipUnless(os.name == "nt", "Windows access lists")
    def test_an_image_whose_permissions_cannot_be_kept_is_left_as_it_is_on_windows(self):
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        src = self.path("pics", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        own, before, real = self.own_access(src, 0x1200A9), raw(src), self.mr._new_file  # read only
        for name, patch in (("refused", {"_new_file": lambda *a: False}),
                            ("not writable", {"_new_file": lambda path, _permissions: real(path, own)}),
                            ("refused at the end", {"_set_permissions": lambda *a: False}),
                            ("not readable", {"_get_permissions": lambda p: None if p.endswith("a.png") else b""})):
            with self.subTest(name), mock.patch.multiple(self.mr, **patch), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                report = self.mr.clean_directory(os.path.dirname(src), False)
                box, status = self.mr.ib_delete_metadata(src)
            # The Image Browser button said only "Error while cleaning a.png (see console)".
            self.assertEqual(box, {"__type__": "update"})
            self.assertIn(f"<code>a.png</code> was NOT cleaned: {self.mr._PERMISSIONS_ERROR}.", status)
            self.assertIn("cleaned: 0 — errors: 1", report, name)
            self.assertIn("does not let the clean file have the permissions of the original", report)
            self.assertEqual((raw(src), self.access_list(src)), (before, own))
            self.assertEqual(os.listdir(os.path.dirname(src)), ["a.png"])
        # A replacement that fails (here a program that holds the image open) leaves no temporary
        # file, though the permissions it was given do not let it be deleted.
        real_remove, given = os.remove, []

        def fail(tmp, dst):
            given.append(self.access_list(tmp))
            raise PermissionError(13, "in use")

        def remove(path):
            self.assertNotEqual(self.access_list(path), own)
            real_remove(path)
        with mock.patch.object(os, "replace", fail), mock.patch.object(os, "remove", remove), \
                contextlib.redirect_stdout(io.StringIO()):
            report = self.mr.clean_directory(os.path.dirname(src), False)
        self.assertIn("in use", report)
        self.assertEqual((given, raw(src), self.access_list(src)), ([own], before, own))
        self.assertEqual(os.listdir(os.path.dirname(src)), ["a.png"])

    @unittest.skipUnless(os.name == "nt", "Windows access lists")
    def test_a_drive_with_other_owners_still_cleans_a_private_image_on_windows(self):
        # A network drive may not take the caller for the owner of the file: a temporary file that
        # only its owner can write is then made again with the permissions of the original.
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        src = self.path("pics", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        read_only, own = self.own_access(src, 0x1200A9), self.own_access(src, 0x1F01FF)
        real, asked = self.mr._new_file, []

        def new_file(path, permissions):
            asked.append(permissions)
            return real(path, read_only if permissions == self.mr._OWNER_ONLY else permissions)
        with mock.patch.object(self.mr, "_new_file", new_file), contextlib.redirect_stdout(io.StringIO()):
            report = self.mr.clean_directory(os.path.dirname(src), False)
        self.assertIn("cleaned: 1 — errors: 0", report)
        self.assertEqual(asked, [self.mr._OWNER_ONLY, own])
        self.assertNoSecret(src)
        self.assertEqual(self.access_list(src), own)
        self.assertEqual(os.listdir(os.path.dirname(src)), ["a.png"])

    @unittest.skipUnless(os.name == "nt", "Windows access lists")
    def test_usual_permissions_are_never_written_on_windows(self):
        # An image with the permissions of its folder, or on a drive without permissions (exFAT):
        # nothing to keep, so nothing that a drive could refuse.
        refuse = mock.Mock(return_value=False)
        for name, patch in (("usual", {}), ("no permissions", {"_get_permissions": lambda p: None})):
            src = self.path("pics", "a.png")
            gradient().save(src, pnginfo=png_info(parameters=SECRET))
            with self.subTest(name), mock.patch.multiple(self.mr, _set_permissions=refuse, _new_file=refuse, **patch):
                self.mr.strip_file(src, src)
            self.assertNoSecret(src)
        refuse.assert_not_called()

    @unittest.skipUnless(os.name == "posix", "POSIX permission bits")
    def test_real_permissions_on_posix(self):
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        src = self.path("in", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        os.chmod(src, 0o640)
        self.mr.strip_file(src, src)
        self.assertEqual(stat.S_IMODE(os.stat(src).st_mode), 0o640)
        dst = self.path("out", "a.png")
        self.mr.strip_file(src, dst)
        self.assertEqual(stat.S_IMODE(os.stat(dst).st_mode), 0o644)


class StealthInfotext(Base):
    """A prompt hidden inside the pixels survives the pixel-exact rewrite: the file must be
    reported as not clean instead of passing the check."""

    def stamped(self, name, rgb=False, compressed=True):
        img = stealth(gradient("RGBA", (64, 64)), '{"prompt": "%s"}' % SECRET, rgb, compressed)
        path = self.path("in", name)
        img.save(path, pnginfo=png_info(Software="NovelAI", Comment=SECRET))
        return img, path

    def test_stealth_infotext_is_reported(self):
        for name, rgb, compressed in (("alpha.png", False, True), ("alpha-text.png", False, False),
                                      ("rgb.png", True, True)):
            img, src = self.stamped(name, rgb, compressed)
            dst = self.path("out", name)
            self.mr.strip_file(src, dst)
            self.assertNotIn(SECRET_B, raw(dst))
            self.assertNotEqual(self.mr._residual_metadata(dst), [], name)
        # Every report says so: uploads, Batch from Directory, the PNG Info and Image Browser buttons.
        status, _, _ = self.mr.clean_single(src)
        self.assertIn("still detected", status)
        status, _ = self.mr.clean_batch([src])
        self.assertIn("still detected", status)
        self.assertIn("rgb.png</code></li>", status)
        self.assertIn("still detected", self.mr.clean_directory(os.path.dirname(src), False))
        _, status = self.mr.pnginfo_clean(img.copy(), "rgb.png")
        self.assertIn("still detected", status)
        _, status = self.mr.ib_delete_metadata(src)
        self.assertIn("still detected", status)

    def test_copy_without_its_original_gets_no_rename_advice_for_a_prompt_in_its_pixels(self):
        # Copy mode, the original deleted: its clean copy, whose only leftover is the prompt in
        # its pixels, was listed with the advice to rename it to clean it. A new cleaning keeps
        # the pixels: following the advice gave the same copy, listed again on the next run.
        self.opts.mr_output_mode = self.mr.MODE_COPY
        _, src = self.stamped("a.png")
        folder = os.path.dirname(src)
        first = self.mr.clean_directory(folder, False)
        self.assertIn("still detected", first)  # reported when the copy is made
        self.assertIn("a_clean.png", first)
        os.remove(src)
        report = self.mr.clean_directory(folder, False)
        self.assertIn("clean copies", report)
        self.assertNotIn("rename them", report)
        # A copy that also holds metadata a new cleaning removes is still named.
        stealth(gradient("RGBA", (64, 64)), SECRET).save(os.path.join(folder, "b_clean.png"),
                                                         pnginfo=png_info(parameters=SECRET))
        report = self.mr.clean_directory(folder, False)
        self.assertIn("<code>b_clean.png</code>", report)
        self.assertIn("rename them", report)
        self.assertNotIn("<code>a_clean.png</code>", report)

    def test_stealth_infotext_is_reported_by_auto_clean(self):
        p = types.SimpleNamespace()
        script = self.mr.MetadataRemovalScript()
        script.process(p, True)
        img, path = self.stamped("00001-123.png")
        self.mr._on_image_saved(forge_stubs.ImageSaveParams(img, p, path, {"parameters": SECRET}))
        self.assertEqual(p._mr_failed, [path])
        processed = types.SimpleNamespace(images=[], comments="")
        script.postprocess(p, processed, True)
        self.assertIn("could NOT be cleaned", processed.comments)
        # An ordinary image (random lowest bits) is not reported.
        p = types.SimpleNamespace()
        script.process(p, True)
        path = self.path("in", "00002-123.png")
        noise("RGBA", (64, 64)).save(path, pnginfo=png_info(parameters=SECRET))
        self.mr._on_image_saved(forge_stubs.ImageSaveParams(img, p, path, {"parameters": SECRET}))
        self.assertNoSecret(path)
        self.assertEqual(p._mr_failed, [])


class Settings(Base):
    def test_defaults_registered(self):
        self.assertEqual(self.opts.mr_output_mode, self.mr.MODE_FOLDER)
        info = self.opts._infos["mr_output_mode"]  # all three modes can be picked in Settings
        self.assertIs(info.component, forge_stubs.gradio.Radio)
        self.assertEqual(info.component_args,
                         {"choices": [self.mr.MODE_FOLDER, self.mr.MODE_COPY, self.mr.MODE_OVERWRITE]})
        self.assertEqual(self.opts.mr_folder_name, "Metadata Removal")
        self.assertTrue(self.opts.mr_preserve_structure)
        self.assertEqual(self.opts.mr_copy_suffix, "_clean")
        self.assertTrue(self.opts.mr_remove_sidecar_txt)

    def test_auto_clean_checkbox_is_off_by_default(self):
        # Owner decision: auto-clean is OFF by default (README, module docstring). Turned on by
        # mistake, every user's generated images would lose their prompt without being asked.
        for is_img2img in (False, True):
            with self.subTest(img2img=is_img2img):
                start = len(forge_stubs.COMPONENTS)
                ret = self.mr.MetadataRemovalScript().ui(is_img2img)
                box = next(c for c in forge_stubs.COMPONENTS[start:]
                           if c.label == "Strip metadata from saved images")
                self.assertEqual(ret, [box])  # the checkbox that process() receives
                self.assertIs(box.value, False)

    def test_checkbox_help_is_short_and_names_wan_only_with_videos(self):
        # Owner decision (24/10/2026): the text below the checkbox was one block of about 210 words,
        # and on AUTOMATIC1111 (no videos) it also spoke of Wan videos and their .txt. A few short
        # sentences stay, the details are in the README, the video sentence only where videos exist.
        def help_text():
            start = len(forge_stubs.COMPONENTS)
            self.mr.MetadataRemovalScript().ui(False)
            texts = [a for c in forge_stubs.COMPONENTS[start:] if type(c).__name__ == "HTML"
                     for a in c.args if isinstance(a, str)]
            self.assertEqual(len(texts), 1)  # one plain block
            return " ".join(re.sub(r"<[^>]+>", " ", texts[0]).split())

        self.assertFalse(hasattr(self.opts, "outdir_videos"))  # AUTOMATIC1111
        plain = help_text()
        self.assertLess(len(plain.split()), 90, plain)
        self.assertNotIn("Wan", plain)
        self.assertNotIn("video", plain)
        for part in ("File and folder names are not changed", "stealth infotext", f"last {self.mr._MR_JOBS_MAX} ", "log.csv",
                     "params.txt", "README"):
            self.assertIn(part, plain)
        self.assertNotRegex(plain, r"\*\*|`|\]\(")  # no inline markdown
        self.opts.outdir_videos = ""  # Forge Neo: a videos setting, also when left empty
        wan = help_text()
        self.assertLess(len(wan.split()), 110, wan)
        self.assertIn("every image and video", wan)
        self.assertIn("With save_txt on, the .txt next to a Wan video keeps the prompt: it is not removed.", wan)

    def test_mode_strings_stay_stable(self):
        # These strings are stored in the users' config.json: changing them breaks saved settings.
        self.assertEqual(self.mr.MODE_FOLDER, "Save to the «Metadata Removal» folder (in the images root)")
        self.assertEqual(self.mr.MODE_COPY, "Save a clean copy in the same folder")
        self.assertEqual(self.mr.MODE_OVERWRITE, "Overwrite the original image")

    def test_module_docstring_describes_every_save_mode_and_button(self):
        # The published source said on-disk operations either overwrite or save a copy next to
        # the original, and listed three places: the default dedicated folder and the PNG Info
        # button (which writes into it too) were missing.
        doc = " ".join(self.mr.__doc__.split())
        for text in (f'"{self.mr.MODE_FOLDER}" (default)', self.mr.MODE_COPY, self.mr.MODE_OVERWRITE,
                     '4) A "Remove metadata" button in the PNG Info tab'):
            self.assertTrue(text in doc, text)
        self.assertIn("dedicated folder", " ".join(self.mr.clean_directory.__doc__.split()))

    def test_ui_builds(self):
        tabs = self.mr.on_ui_tabs()
        self.assertEqual(tabs[0][1], "Metadata Removal")

    def test_every_part_is_hooked_into_the_web_ui(self):
        # The web UI builds the tab and the two buttons only through the registered callbacks, and
        # shows the txt2img/img2img section only when show() gives AlwaysVisible. The other tests
        # call these functions directly: without a hook its part would be missing unnoticed.
        gr, registered = forge_stubs.gradio, forge_stubs.REGISTERED
        self.assertEqual([tab[1] for fn in registered.get("on_ui_tabs", []) for tab in fn()], ["Metadata Removal"])
        for component in (gr.Image(elem_id="pnginfo_image"),
                          gr.Button("Delete", elem_id="t_image_browser_del_img_btn"),
                          gr.Textbox(label="Generation Info"),
                          gr.Textbox(label="File Name")):
            for fn in registered.get("on_after_component", []):
                fn(component)
        ids = [c.elem_id for c in forge_stubs.COMPONENTS]
        self.assertEqual(ids.count("metadata_removal_pnginfo_btn"), 1)
        self.assertEqual(ids.count("t_metadata_removal_btn"), 1)
        for is_img2img in (False, True):
            self.assertIs(self.mr.MetadataRemovalScript().show(is_img2img), self.mr.scripts.AlwaysVisible)

    def tab_handlers(self):
        """Every function the top tab wires to an event."""
        start = len(forge_stubs.COMPONENTS)
        tabs = self.mr.on_ui_tabs()
        self.assertEqual(tabs[0][1], "Metadata Removal")
        return [call["fn"] for c in forge_stubs.COMPONENTS[start:] for ev in c.events for call in ev.calls]

    def test_ui_builds_on_gradio_3_and_4(self):
        # AUTOMATIC1111 1.10 runs Gradio 3.41: gr.File(type="filepath") raised there, so the
        # whole tab was missing, and the PNG Info button's js= argument raised too (swallowed:
        # the button showed and did nothing).
        for version, js_name in (("3.41.2", "_js"), ("4.40.0", "js")):
            with self.subTest(gradio=version):
                self.mr = forge_stubs.load_extension(self.root, gradio_version=version)
                handlers = self.tab_handlers()
                # clean_single wired once, in a step with its progress bar
                wired = [fn for fn in handlers
                         if inspect.getclosurevars(fn).nonlocals.get("clean") is self.mr.clean_single]
                self.assertEqual(len(wired), 1)
                self.assertTrue(any(isinstance(p.default, forge_stubs.Progress)
                                    for p in inspect.signature(wired[0]).parameters.values()))
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    self.mr._on_after_component(forge_stubs.gradio.Image(elem_id="pnginfo_image"))
                self.assertEqual(err.getvalue(), "")
                button = next(c for c in forge_stubs.COMPONENTS if c.elem_id == "metadata_removal_pnginfo_btn")
                self.assertEqual([ev.kind for ev in button.events], ["click"])
                self.assertIn("pnginfo_image", button.events[0].calls[0][js_name])
        # Gradio 3 hands the uploads over as file objects (their .name is the path).
        src = self.path("upload", "photo.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        _, _, download = self.mr.clean_single(types.SimpleNamespace(name=src))
        self.assertNoSecret(download.get("value"))
        _, files = self.mr.clean_batch([types.SimpleNamespace(name=src)])
        self.assertEqual(files.get("value"), [download.get("value")])

    def test_batch_from_directory_button_sends_its_own_fields(self):
        # The steps of the click, run with the fields they are wired to: with the two fields
        # swapped, or one left out, no folder could be cleaned from the tab.
        folder = os.path.dirname(self.path("photos", "top.png"))
        for name in ("top.png", "sub/deep.png"):
            gradient().save(self.path("photos", *name.split("/")), pnginfo=png_info(parameters=SECRET))
        for version in ("3.41.2", "4.40.0"):
            for recursive, cleaned in ((False, 1), (True, 2)):
                with self.subTest(gradio=version, recursive=recursive):
                    self.mr = forge_stubs.load_extension(self.root, gradio_version=version)
                    self.mr.on_ui_tabs()
                    parts = forge_stubs.COMPONENTS
                    after = parts[next(i for i, c in enumerate(parts) if c.label == "Input directory"):]
                    at = next(i for i, c in enumerate(after) if c.args == ("Clean metadata",))
                    button, box = after[at:at + 2]  # the button and the message below it
                    values = {"Input directory": folder, "Include subfolders": recursive, None: set()}  # None: a state
                    shown = []
                    for call in button.events[0].calls[:2]:  # the third: see the Image Browser's tests
                        self.assertEqual(call.get("outputs"), [box])
                        shown.append(call["fn"](*[values[c.label] for c in call.get("inputs", [])]))
                    self.assertIn("Cleaning metadata", shown[0])
                    self.assertIn(f"cleaned: {cleaned} ", shown[-1])

    def test_ui_on_gradio_3_without_its_queue(self):
        # AUTOMATIC1111 --no-gradio-queue: Gradio 3 refuses to start the whole web UI when an
        # event handler takes a gr.Progress, so the tab's handlers are wired without it there.
        def takes_progress(fn):
            return any(isinstance(p.default, forge_stubs.Progress) for p in inspect.signature(fn).parameters.values())

        self.mr = forge_stubs.load_extension(self.root, gradio_version="3.41.2")
        forge_stubs.CMD_OPTS.no_gradio_queue = True
        handlers = self.tab_handlers()
        self.assertEqual([fn for fn in handlers if takes_progress(fn)], [])
        folder = os.path.dirname(self.path("in", "a.png"))
        gradient().save(os.path.join(folder, "a.png"), pnginfo=png_info(parameters=SECRET))
        clean_dir = handlers[-2]  # Batch from Directory, the last button (its last step: _ib_signal)
        self.assertIn("cleaned: 1", clean_dir(folder, False))
        self.assertNoSecret(os.path.join(self.root, "Metadata Removal", "a.png"))
        # Gradio 4 (Forge Neo) has no such check: the progress bar stays.
        self.mr = forge_stubs.load_extension(self.root)
        forge_stubs.CMD_OPTS.no_gradio_queue = True
        self.assertIn(self.mr.clean_directory, self.tab_handlers())

    def test_uploads_take_dropped_images_with_an_upper_case_extension(self):
        # Gradio 4 (Forge Neo) checks the extension of a DROPPED file against file_types letter
        # case included: a camera or phone photo (IMG_1234.JPG), Logo.PNG or Scan.TIF was refused
        # ("Invalid file type") by Single Image and Batch Process, which clean such files.
        start = len(forge_stubs.COMPONENTS)
        self.mr.on_ui_tabs()
        uploads = [c for c in forge_stubs.COMPONENTS[start:] if "file_types" in c.kw]
        self.assertEqual([c.label for c in uploads], ["Image", "Images (drop here or click to choose)"])
        for c in uploads:
            for ext in sorted(self.mr.SUPPORTED_EXTS):
                self.assertIn(ext, c.kw["file_types"], c.label)
                self.assertIn(ext.upper(), c.kw["file_types"], c.label)
                # Only the first letter upper-case (Photo.Jpg, Logo.Png): refused as well.
                self.assertIn(ext[:2].upper() + ext[2:], c.kw["file_types"], c.label)
        for name in ("IMG_1234.JPG", "Photo.Jpg"):
            src = self.path("upload", name)
            gradient().save(src, format="JPEG", exif=exif_bytes())
            _, _, download = self.mr.clean_single(src)
            self.assertNoSecret(download.get("value"))
            _, files = self.mr.clean_batch([src])
            self.assertEqual(files.get("value"), [download.get("value")])


# --------------------------------------------------------------------------- public texts
class PublicTexts(Base):
    """README.md, CHANGELOG.md and the extension's own texts say what the code does."""

    def test_example_paths_are_generic(self):
        # The README gave one install's own images folder (drive letter included) as the
        # example of the dedicated folder, and the Batch from Directory placeholder a folder
        # on a given drive. A bare drive root (the refused "C:\" examples) is fine.
        drive_path = re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]\w")
        names = ["README.md", "CHANGELOG.md", "LICENSE"]
        for folder in ("scripts", "tests"):
            names += [os.path.join(folder, n) for n in sorted(os.listdir(os.path.join(REPO, folder)))
                      if n.endswith(".py")]
        found = [f"{name}:{n}" for name in names
                 for n, line in enumerate(repo_text(name).splitlines(), 1) if drive_path.search(line)]
        self.assertEqual(found, [])

    def test_batch_from_directory_example_names_the_folder_of_both_hosts(self):
        # The placeholder named one host's images folder, so on the other one it led to no
        # folder: Forge Neo keeps its images in "output", AUTOMATIC1111 in "outputs" (their
        # default_output_dir). It first named "outputs", then "output" alone.
        start = len(forge_stubs.COMPONENTS)
        self.mr.on_ui_tabs()
        box = next(c for c in forge_stubs.COMPONENTS[start:] if c.label == "Input directory")
        parts = re.split(r"[\\/\s()]+", box.kw["placeholder"])
        self.assertIn("output", parts)
        self.assertIn("outputs", parts)
        self.assertIn("AUTOMATIC1111", parts)
        self.assertEqual(parts.count("txt2img-images"), 1, parts)

    def test_docs_tie_the_xyz_plot_console_only_case_to_grid_saving(self):
        # The warning for the X/Y/Z plot's images after the first cell reaches the gallery through
        # its grid save (AutoClean.test_failure_notice_of_xyz_plot_cells_after_the_first_is_shown):
        # the docs said it was only ever listed in the console, as it still is with grid saving off.
        # With the img2img Batch tab that goes for every image of the later input images too
        # (AutoClean.test_failure_notice_of_xyz_plots_in_the_img2img_batch_tab_reaches_the_result_shown):
        # the docs named only the images after the first cell.
        grid_saving = re.compile(r"grids? (?:are not|is) saved|save (?:all|every) generated image grid", re.I)
        batch_tab = re.compile(r"Batch\W+tab\W.*later input images", re.I)
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__))
        for name, text in texts:
            blocks = [" ".join(b.split()) for b in text_blocks(text)]
            blocks = [b for b in blocks if "after the first cell" in b]
            self.assertTrue(blocks, name)
            for block in blocks:
                self.assertTrue(grid_saving.search(block), f"{name}: {block[:120]}")
                self.assertTrue(batch_tab.search(block), f"{name}: {block[:120]}")

    def test_tab_placement_names_the_one_time_setting(self):
        # The installation steps and the feature list said the tab appears between Extras and
        # PNG Info: the web UI puts an extension tab there only once it is added to Settings ->
        # UI Tab Order (README "Tab position"); until then it follows the web UI's own tabs.
        placement = re.compile(r"between\W+Extras\W+and\W+PNG Info", re.I)
        manual = re.compile(r"UI Tab Order|Tab position", re.I)
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__))
        for name, text in texts:
            for block in text_blocks(text):
                if placement.search(block):
                    self.assertTrue(manual.search(block), f"{name}: {' '.join(block.split())[:100]}")

    def test_tab_position_steps_give_the_order_they_promise(self):
        # Step 2 said to add Metadata Removal "right after Extras", but UI Tab Order is empty on
        # a new install. Both hosts put the tabs in that list first, in its order, and every
        # other tab after them in its own order (modules/ui.py: sorted(interfaces,
        # key=lambda x: tab_order.get(x[1], 9999))): added alone, the tab became the first one.
        title = self.mr.on_ui_tabs()[0][1]
        native = ["txt2img", "img2img", "Extras", "PNG Info", "Checkpoint Merger",
                  "Train", title, "Settings", "Extensions"]  # "Train": AUTOMATIC1111 only
        readme = repo_text("README.md")
        section = readme[readme.index("## Tab position"):]
        section = section[:section.index("\n## ")]
        steps = "\n".join(line for line in section.splitlines() if re.match(r"\d+\. ", line))
        result = re.search(r"Result: `([^`]*)`", section).group(1)
        promised = [t.strip() for t in result.split("·") if t.strip() != "…"]
        self.assertEqual(promised[3:5], [title, "PNG Info"])
        source = repo_text("scripts", "metadata_stripper.py")
        comment = source[source.index("# Tab positioning"):]
        comment = comment[comment.index("UI Tab Order ->"):comment.index("# ----")]
        for name, picked in (("README Tab position steps", re.findall(r"`([^`]+)`", steps)),
                             ("module comment", re.findall(r'"([^"]+)"', comment))):
            order = {k: i for i, k in enumerate(picked)}
            tabs = sorted(native, key=lambda t: order.get(t, 9999))
            self.assertEqual(tabs[:len(promised)], promised, f"{name}: {picked}")
        notes = [" ".join(b.split()) for b in text_blocks(unreleased(repo_text("CHANGELOG.md")))]
        self.assertTrue(any("Tab position" in b and "txt2img, img2img, Extras and Metadata Removal, in this order"
                            in b for b in notes))

    def test_auto_clean_docs_name_what_keeps_the_prompt(self):
        # The docs said every generated image is saved without metadata. The gallery's Save
        # and Zip buttons make new copies later: clean only for the generations the extension
        # still remembers (the last _MR_JOBS_MAX run with the checkbox on), and the log.csv
        # those buttons write holds the prompt whatever the checkbox says.
        # Every one of the last _MR_JOBS_MAX jobs is checked, so the number the docs promise is
        # proved at the boundary: the oldest of them is still remembered, the one before is not.
        script, state, stamps = self.mr.MetadataRemovalScript(), forge_stubs.STATE, []
        for n in range(self.mr._MR_JOBS_MAX + 1):
            state.job, state.job_timestamp, state.time_start = "task(1)", f"2026091912{n:04d}", float(n)
            script.process(type("P", (), {})(), True)
            stamps.append(state.job_timestamp)
        state.job = ""
        for n, ts in enumerate(stamps):
            kept = n == 0
            path = self.path("log", "images", f"{ts}.png")
            ForgeSave(self.mr)(gradient(), path, types.SimpleNamespace(job_timestamp=ts))  # gallery Save
            self.assertEqual(SECRET_B in raw(path), kept, ts)
        start = len(forge_stubs.COMPONENTS)
        script.ui(False)
        accordion = " ".join(a for c in forge_stubs.COMPONENTS[start:] for a in c.args if isinstance(a, str))
        readme, doc = repo_text("README.md"), self.mr.__doc__
        limit = f"last {self.mr._MR_JOBS_MAX} "
        for name, text in (("README point 1", readme[readme.index("1. **"):readme.index("2. **")]),
                           ("module docstring item 1", doc[doc.index("1)"):doc.index("2)")]),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")))):
            text = " ".join(text.split())
            self.assertTrue("log.csv" in text and limit in text, name)
        # The text below the checkbox too: it named only the log.csv, so the Save copies looked
        # always clean.
        accordion = " ".join(accordion.split())
        self.assertTrue("log.csv" in accordion and limit in accordion, "accordion text")

    def test_orientation_docs_name_the_16bit_png_exception(self):
        # The docs said without exception that the EXIF orientation is applied to the pixels: a
        # 16-bit colour PNG is kept bit for bit instead and displays as stored (see
        # test_16bit_colour_png_with_an_orientation_keeps_its_samples_as_stored).
        applied = re.compile(r"orientation.*applied to the pixels", re.I | re.S)
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__))
        found = 0
        for name, text in texts:
            for block in text_blocks(text):
                if applied.search(block):
                    found += 1
                    self.assertTrue("16-bit colour PNG" in " ".join(block.split()), f"{name}: {' '.join(block.split())[:100]}")
        self.assertEqual(found, 3)

    def test_orientation_docs_name_the_animation_exception(self):
        # The docs promised every image with an EXIF orientation stays upright, with only the
        # 16-bit PNG and the AUTOMATIC1111 AVIF exceptions: an APNG or animated WEBP has its tag
        # removed but its frames kept as stored (see
        # test_animation_with_an_exif_orientation_keeps_its_frames_as_stored).
        applied = re.compile(r"orientation.*applied to the pixels", re.I | re.S)
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__))
        found = 0
        for name, text in texts:
            for block in text_blocks(text):
                block = " ".join(block.split())
                if applied.search(block):
                    found += 1
                    self.assertIn("animated WEBP", block, f"{name}: {block[:100]}")
                    self.assertIn("APNG", block, f"{name}: {block[:100]}")
        self.assertEqual(found, 3)

    def test_avif_rotation_docs_name_the_automatic1111_exception(self):
        # The docs said without exception that an AVIF with a rotation named .jpg stays upright:
        # the AVIF plugin of AUTOMATIC1111 does not read the rotation box that Forge Neo writes,
        # so there it is cleaned as it is stored (see
        # test_avif_rotation_box_alone_as_forge_neo_writes_it).
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__),
                 ("_orientation_turn docstring", self.mr._orientation_turn.__doc__))
        found = 0
        for name, text in texts:
            for block in text_blocks(text):
                block = " ".join(block.split())
                if "AVIF" in block and "rotation" in block:
                    found += 1
                    self.assertIn("AUTOMATIC1111", block, f"{name}: {block[:100]}")
        self.assertEqual(found, 4)

    def test_sidecar_docs_say_a_caption_can_be_replaced(self):
        # The docs said a .txt with the image's name, such as a training caption, "is never
        # touched": with the sidecar setting off the .txt is written as the web UI writes it,
        # replacing a caption with that name (see
        # test_caption_txt_is_replaced_as_the_web_ui_does_when_the_setting_is_off). Every
        # paragraph or list item on such a caption says so, not only those that say "never" (the
        # CHANGELOG says "no longer deleted"), in every version of the CHANGELOG.
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md", repo_text("CHANGELOG.md")),
                 ("module docstring", self.mr.__doc__),
                 ("_sidecar_txt docstring", self.mr._sidecar_txt.__doc__))
        found = []
        for name, text in texts:
            for block in text_blocks(text):
                block = " ".join(block.split())
                if re.search(r"caption", block, re.I) and ".txt" in block:
                    found.append(name)
                    self.assertNotIn("never touched", block, f"{name}: {block[:100]}")
                    self.assertRegex(block, re.compile(r"replac", re.I), f"{name}: {block[:100]}")
        self.assertEqual(sorted(set(found)), sorted(name for name, _ in texts))

    def test_gif_docs_name_the_256_colour_limit(self):
        # The docs said every animated GIF without transparency keeps its exact colours and its
        # size: only one whose frames each show at most 256 colours keeps its colours (see
        # test_gif_animation_keeps_its_colours_and_size). The GIF encoder reduces a frame with
        # more (small update frames with their own palettes, e.g. from gifski) to 256 colours
        # again. No GIF is sure to keep its size: the encoder stores the whole changed area of
        # each frame, so a GIF with transparency grows more than ten times on both web UIs, and
        # on AUTOMATIC1111 (its older Pillow) also an optimized one without transparency. The
        # docs gave limits that were too low ("about its size", "up to several times").
        keeps = re.compile(r"GIF.*keeps? (its|their) (exact )?colours", re.I)
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__))
        found = 0
        for name, text in texts:
            for block in text_blocks(text):
                block = " ".join(block.split())
                if keeps.search(block):
                    found += 1
                    self.assertTrue("256 colours" in block and re.search(r"may [^.]*grow", block),
                                    f"{name}: {block[:100]}")
                    self.assertNotRegex(block, r"colours and about (its|their) size", name)
                    self.assertNotIn("several times", block, name)
                    self.assertIn("more than ten times", block, name)
                    self.assertIn("AUTOMATIC1111", block, name)
        self.assertEqual(found, 3)

    def test_docs_say_where_the_batch_tab_with_a_script_reports_later_inputs(self):
        # The img2img Batch tab shows the result of its first input image; a script that builds
        # its own result (Loopback, Prompts from file, SD upscale) makes it from p's comments
        # before the later inputs run, so their failure notice never reaches the gallery
        # (see test_failure_notice_reaches_results_that_scripts_build_themselves; the console
        # lists them, AUTOMATIC1111 also shows the pop-up): the docs said the warning
        # appears below the gallery for the Batch tab and those scripts alike.
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__))
        for name, text in texts:
            blocks = [" ".join(b.replace("*", "").split()) for b in text_blocks(text)]
            hits = [b for b in blocks if re.search(r"Batch tab and a script that builds its own result", b)]
            self.assertEqual(len(hits), 1, name)
            for part in ("Loopback", "Prompts from file", "SD upscale", "later input images", "console"):
                self.assertIn(part, hits[0], f"{name}: {part}")

    def test_docs_say_palette_images_are_rewritten_in_full_colour(self):
        # A palette PNG (e.g. made smaller with pngquant), an 8-bit BMP or a palette TIFF is
        # rebuilt as RGB/RGBA (see _build_clean_static): the pixels stay the same but the file
        # grew about two (PNG) to three (BMP) times, for good in overwrite mode, while the docs
        # spoke of growth only for JPEG, WEBP and GIF.
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__))
        for name, text in texts:
            blocks = [" ".join(b.split()) for b in text_blocks(text)]
            hits = [b for b in blocks if re.search(r"palette[^.]*full colour", b)]
            self.assertTrue(hits, name)
            for part in ("PNG", "BMP", "TIFF", "grow", "three times", "overwrite"):
                self.assertTrue(any(part in b for b in hits), f"{name}: {part}")
            # Not a ceiling: a noisy 4-bit palette PNG grew about three times, a 1-bit one more
            # than four; a TIFF is rewritten with LZW, so it may grow several times or get smaller.
            for part in ("up to about twice", "2.6 times"):
                self.assertFalse(any(part in b for b in blocks), f"{name}: {part}")
            # The TIFF's growth comes from its LZW rewrite, palette or not: see
            # test_every_tiff_is_rewritten_with_lzw_compression.

    def test_every_tiff_is_rewritten_with_lzw_compression(self):
        # Every TIFF is written again with LZW, whatever its mode: one saved with ZIP/Deflate,
        # JPEG or CCITT Group 4 compression grew (a JPEG-compressed photo about ten times), for
        # good in overwrite mode, while the docs spoke of a TIFF's growth only for palette images.
        cases = (("deflate.tif", gradient(size=(64, 48)), "tiff_adobe_deflate"),
                 ("jpeg.tif", gradient(size=(64, 48)), "jpeg"),
                 ("page.tif", noise(size=(64, 48)).convert("1"), "group4"),
                 ("raw.tif", noise(size=(64, 48)).convert("L"), "raw"))
        def stored_as(path):  # read through a file object: never memory-mapped, so never kept open
            with open(path, "rb") as fh, Image.open(fh) as im:
                return im.info.get("compression")

        for name, img, compression in cases:
            src = self.path("in", name)
            img.save(src, compression=compression, description=SECRET)
            self.assertEqual(stored_as(src), compression, name)
            want = pages(src)
            for dst in (self.path("out", name), src):  # a copy, then in place
                self.mr.strip_file(src, dst)
                self.assertNoSecret(dst)
                self.assertEqual(stored_as(dst), "tiff_lzw", f"{name} {dst}")
                self.assertEqual(pages(dst), want, name)
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__))
        for name, text in texts:
            blocks = [" ".join(b.split()) for b in text_blocks(text)]
            hits = [b for b in blocks if re.search(r"[Ee]very TIFF[^.]*rewritten with LZW compression", b)]
            self.assertTrue(hits, name)
            for part in ("ZIP/Deflate", "JPEG", "CCITT Group 4", "predictor", "ten times", "smaller",
                         "overwrite", "dedicated folder"):
                self.assertTrue(any(part in b for b in hits), f"{name}: {part}")
            # The sentence used to hang on the palette images only.
            self.assertFalse(any("a TIFF, rewritten with LZW compression" in b for b in blocks), name)

    def test_size_limit_docs_name_the_image_library_limit(self):
        # The README said images are refused over about 268 megapixels "whatever other extensions
        # set", the CHANGELOG that the limit "no longer depends on other extensions": unless the
        # web UI or an extension raised Pillow's own limit (the X/Y/Z plot, some extensions),
        # Pillow already refuses an image over about 179 megapixels when it is opened.
        src = self.path("in", "big.png")  # 196 Mpx, header only (nothing could be decoded)
        ihdr = struct.pack(">IIBBBBB", 14000, 14000, 8, 2, 0, 0, 0)
        with open(src, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) + png_chunk(b"IEND", b""))
        self.addCleanup(setattr, Image, "MAX_IMAGE_PIXELS", Image.MAX_IMAGE_PIXELS)
        Image.MAX_IMAGE_PIXELS = 89478485  # Pillow's default
        dst = self.path("out", "big.png")
        with self.assertRaisesRegex(Image.DecompressionBombError, "178956970"):
            self.mr.strip_file(src, dst)
        self.assertEqual(os.listdir(os.path.dirname(dst)), [])
        readme = [b for b in text_blocks(repo_text("README.md")) if "Malicious images" in b]
        changes = [b for b in text_blocks(unreleased(repo_text("CHANGELOG.md"))) if "268 megapixels" in b]
        self.assertEqual((len(readme), len(changes)), (1, 1))
        for name, block in (("README.md", readme[0]), ("CHANGELOG.md (unreleased)", changes[0])):
            block = " ".join(block.split())
            self.assertIn("179 megapixels", block, name)
            self.assertNotIn("no longer depends on other extensions", block, name)

    def test_docs_promising_what_png_info_reads_name_the_prompt_in_the_pixels(self):
        # The README headline, the text below the checkbox and the tab header promised that
        # nothing PNG Info can read is left: a prompt hidden in the pixels (a stealth infotext) is
        # kept and only reported, and a web UI whose PNG Info reads it still shows it.
        start = len(forge_stubs.COMPONENTS)
        self.mr.MetadataRemovalScript().ui(False)
        self.mr.on_ui_tabs()
        ui = [a for c in forge_stubs.COMPONENTS[start:] for a in c.args if isinstance(a, str)]
        texts = [("README.md", b) for b in text_blocks(repo_text("README.md"))]
        texts += [("CHANGELOG.md (unreleased)", b) for b in text_blocks(unreleased(repo_text("CHANGELOG.md")))]
        texts += [("module docstring", b) for b in text_blocks(self.mr.__doc__)] + [("UI text", t) for t in ui]
        promise = re.compile(r"could read|can read|readable by|appears? in|should appear", re.I)
        found = 0
        for name, block in texts:
            block = " ".join(block.split())
            if "PNG Info" in block and promise.search(block):
                found += 1
                self.assertRegex(block, re.compile(r"pixel|stealth", re.I), f"{name}: {block[:100]}")
        self.assertGreaterEqual(found, 6)

    def test_docs_keep_the_pixel_exception_of_the_png_info_check(self):
        # Two parts of that correction could be deleted with the test above still passing (it
        # reads whole paragraphs, of the CHANGELOG's coming version only): the exception in the
        # README's Verification step ("no parameter should appear"; its next sentence names a
        # prompt in the pixels only as reported by the automatic check) and the CHANGELOG's note
        # on the correction, in whichever version it is. Only a sentence on what PNG Info shows
        # of an image is checked: a "should appear" on another subject (a progress bar, where
        # the tab lands among the others, even named "Metadata Removal") needs no exception.
        start = len(forge_stubs.COMPONENTS)
        self.mr.MetadataRemovalScript().ui(False)
        self.mr.on_ui_tabs()
        texts = [("UI text", " ".join(a.split())) for c in forge_stubs.COMPONENTS[start:] for a in c.args
                 if isinstance(a, str)]
        for name, text in (("README.md", repo_text("README.md")), ("CHANGELOG.md", repo_text("CHANGELOG.md")),
                           ("module docstring", self.mr.__doc__)):
            texts += [(name, " ".join(b.split())) for b in text_blocks(text)]
        pixels = re.compile(r"pixel|stealth", re.I)
        shown = re.compile(r"parameter|prompt|data|infotext|nothing|empty", re.I)
        names = re.compile(r"Metadata[\s_-]Removal|(?:Remove|Delete) metadata", re.I)  # the extension's own names

        def on_what_it_shows(s):  # without its names, whose "data" is not what PNG Info shows
            return (re.search(r"should (?:appear|show)", s, re.I) and re.search(r"PNG Info", s, re.I)
                    and shown.search(names.sub("", s)))

        for s in ("Once Metadata Removal is in UI Tab Order, its tab should show between Extras and PNG Info.",
                  "The download box should show below the Remove metadata button of the PNG Info tab."):
            self.assertFalse(on_what_it_shows(s), s)  # correct, on the tab order and on a button
        self.assertTrue(on_what_it_shows("After Metadata Removal, the PNG Info tab should show no metadata."))
        should = [(name, s) for name, block in texts for s in re.split(r"(?<=[.!?])\s+(?=[A-Z*_`«(])", block)
                  if on_what_it_shows(s)]
        self.assertTrue(should)
        for name, sentence in should:  # qualified in the same sentence
            self.assertRegex(sentence, pixels, f"{name}: {sentence[:100]}")
        self.assertTrue(any(name == "CHANGELOG.md" and re.search(r"PNG Info", b, re.I) and pixels.search(b)
                            and re.search(r"still shows?\b", b, re.I) for name, b in texts),
                        "CHANGELOG.md: no note on the PNG Info promise and a prompt in the pixels")

    def test_docs_say_only_avif_and_jxl_are_saved_with_the_prompt(self):
        # The CHANGELOG listed HEIF among the formats Forge Neo saves with the prompt inside: its
        # save_image_with_geninfo writes the infotext into AVIF and JXL only (as EXIF), a HEIF
        # file gets none. HEIF is still listed as a format the extension cannot clean.
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module source", repo_text("scripts", "metadata_stripper.py")))
        found = 0
        for name, text in texts:
            text = " ".join(text.split())
            for claim in re.findall(r"[^().;:]*with the prompt inside[^().;:]*", text):
                found += 1
                self.assertNotIn("HEI", claim.split("which")[0], f"{name}: {claim}")
        self.assertGreaterEqual(found, 1)

    def test_pnginfo_button_docs_name_what_its_copy_loses(self):
        # The docs named only the lost frames. The web UI hands the button an image it already
        # decoded and converted (AUTOMATIC1111: RGB, without the upload's name; Forge Neo:
        # RGBA): the copy is an 8-bit PNG, without transparency on AUTOMATIC1111, and a 16-bit
        # image (e.g. a depth map) comes out almost white. Single Image keeps all of it.
        src = self.path("upload", "logo.png")
        logo = gradient("RGBA")
        logo.putpixel((0, 0), (255, 0, 0, 0))
        logo.save(src)
        with Image.open(src) as im:
            handed = ImageOps.exif_transpose(im).convert("RGB")  # Gradio 3.41 (AUTOMATIC1111)
        download, _ = self.mr.pnginfo_clean(handed, "")  # its upload box passes no name
        dst = download.get("value")
        self.assertEqual(os.path.basename(dst), "cleaned.png")
        with Image.open(dst) as out:
            self.assertEqual(out.mode, "RGB")
        deep = self.path("upload", "depth.png")  # 16-bit grayscale, every sample 45000
        rows = b"".join(b"\x00" + struct.pack(">H", 45000) * 8 for _ in range(4))
        with open(deep, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 4, 16, 0, 0, 0, 0))
                     + png_chunk(b"IDAT", zlib.compress(rows)) + png_chunk(b"IEND", b""))
        with Image.open(deep) as im:
            handed = ImageOps.exif_transpose(im).convert("RGBA")  # Gradio 4.40 (Forge Neo)
        download, _ = self.mr.pnginfo_clean(handed, "depth.png")
        dst = download.get("value")
        self.assertEqual(png_chunks(dst)[0][1][8], 8)  # IHDR bit depth
        with Image.open(dst) as out:
            self.assertEqual(out.convert("L").getextrema(), (255, 255))
        readme, doc = repo_text("README.md"), " ".join(self.mr.__doc__.split())
        point4 = " ".join(readme[readme.index("4. **"):readme.index("## Where cleaned")].split())
        item4 = doc[doc.index("4) A"):doc.index("Where are cleaned")]
        for name, text in (("README point 4", point4), ("module docstring item 4", item4)):
            for word in ("8-bit", "AUTOMATIC1111", "transparen", "16-bit", "cleaned.png"):
                self.assertIn(word, text, name)
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__))
        found = 0
        for name, text in texts:
            for block in text_blocks(text):
                block = " ".join(block.split())
                if "PNG Info" in block and "first frame" in block:
                    found += 1
                    self.assertTrue("8-bit" in block and "AUTOMATIC1111" in block, f"{name}: {block[:100]}")
        self.assertGreaterEqual(found, 5)

    def test_docs_keep_what_the_png_info_copy_loses_on_automatic1111(self):
        # Two parts of that correction could be deleted with the test above still passing: the
        # exception to the README's promise to keep the transparency (alpha) channel, in its own
        # item or above the items of "What is kept", and the CHANGELOG's note that on AUTOMATIC1111
        # the copy has no transparency and is named cleaned.png, in whichever version it is.
        def has(text, *patterns):
            return all(re.search(p, text, re.I) for p in patterns)

        notes = [" ".join(b.split()) for b in text_blocks(repo_text("CHANGELOG.md"))]
        notes = [b for b in notes if has(b, r"PNG Info", r"first frame")]
        self.assertTrue(any(has(b, r"AUTOMATIC1111[^.]*transparen", r"AUTOMATIC1111[^.]*cleaned\.png") for b in notes),
                        f"CHANGELOG.md: {notes}")
        readme = repo_text("README.md")
        kept = readme[readme.index("## What is kept"):]
        kept = kept[:kept.index("\n## ")]
        lead = " ".join(kept.split("\n- ", 1)[0].split())
        alpha = [" ".join(b.split()) for b in text_blocks(kept) if has(b, r"\balpha\b")]
        self.assertTrue(alpha)
        for block in alpha:
            self.assertTrue(has(block, r"PNG Info[^.]*AUTOMATIC1111") or has(lead, r"PNG Info[^.]*AUTOMATIC1111"),
                            f"README.md: {block[:100]}")

    def test_what_is_kept_opens_with_the_png_info_copy_exception(self):
        # "What is kept" promised 16-bit PNG pixels kept losslessly, the alpha channel, the
        # orientation and the real format with no word on the PNG Info button, whose copy loses
        # them (see test_pnginfo_button_docs_name_what_its_copy_loses), and exceptions added item
        # by item always left one out. One sentence above the items, in the README and in the
        # module docstring, names the simplified copy once for all of them.
        readme = repo_text("README.md")
        kept = readme[readme.index("## What is kept"):]
        kept = kept[:kept.index("\n## ")]
        doc = self.mr.__doc__
        item = doc[doc.index("What is kept"):]
        for name, lead in (("README.md", kept.split("\n- ", 1)[0]),
                           ("module docstring", item.split("\n  - ", 1)[0])):
            lead = " ".join(lead.split())
            for word in ("PNG Info", "8-bit", "first frame", "AUTOMATIC1111", "transparen", "16-bit"):
                self.assertIn(word, lead, name)
            self.assertRegex(lead, r"see (point )?4\b", name)

    def test_reuse_docs_say_the_identical_copy_is_kept_at_the_same_place(self):
        # The README said that cleaning the same image again with Batch from Directory, the Image
        # Browser button, Single Image or Batch Process adds no duplicate. An identical copy is
        # kept only at the same place: Batch from Directory (with the subfolder structure, the
        # default) saves under the image's path relative to the folder it scans, the other tools
        # at the top of the dedicated folder, so one image cleaned both ways has two clean copies.
        src = self.path("outputs", "txt2img-images", "2026-09-23", "x.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        out = os.path.join(self.root, "Metadata Removal")
        self.mr.clean_directory(self.root, True)
        self.mr.ib_delete_metadata(src)
        _, status = self.mr.ib_delete_metadata(src)
        self.assertEqual(files_in(out), ["txt2img-images/2026-09-23/x.png", "x.png"])  # no x_1.png
        self.assertIn("Identical clean copy already", status)
        nested, flat = (os.path.join(out, *n.split("/")) for n in files_in(out))
        self.assertEqual(raw(nested), raw(flat))
        self.assertNoSecret(flat)
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__))
        found = []
        for name, text in texts:
            for block in text_blocks(text):
                block = " ".join(re.sub(r"(?m)^\s*>", "", block).split())  # README note: "> " lines
                if "same image again" in block:
                    found.append(name)
                    self.assertIn("same place", block, f"{name}: {block[:100]}")
                    if name == "README.md":
                        self.assertIn("top of the dedicated folder", block)
                        self.assertIn("relative to the folder", block)
        self.assertEqual(found, ["README.md", "CHANGELOG.md (unreleased)", "module docstring"])

    def test_docs_say_file_names_keep_the_seed_and_can_keep_the_prompt(self):
        # The text below the checkbox said every image is saved "without prompt": the web UI names
        # the files and folders and every cleaning keeps those names. The default name holds the
        # seed (00012-1234567890.png) and, with "Save images to a subdirectory" off, a [prompt_words]
        # pattern or an empty folder name pattern, the prompt's words too.
        start = len(forge_stubs.COMPONENTS)
        self.mr.MetadataRemovalScript().ui(False)
        accordion = " ".join(a for c in forge_stubs.COMPONENTS[start:] for a in c.args if isinstance(a, str))
        readme, doc = repo_text("README.md"), self.mr.__doc__
        note = readme[readme.index("> **File names:**"):]
        note = note[:note.index("\n\n")]
        texts = (("text below the checkbox", accordion),
                 ("README point 1", readme[readme.index("1. **"):readme.index("2. **")]),
                 ("README File names note", note),
                 ("module docstring item 1", doc[doc.index("1)"):doc.index("2)")]),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))))
        for name, text in texts:
            text = " ".join(re.sub(r"(?m)^\s*>", "", text).split())
            self.assertRegex(text, r"folder names are not changed\b.{0,300}\bseed\b.{0,300}prompt's words", name)
        for name, text in texts[1:2] + texts[3:4]:  # the settings that put the prompt in a name
            text = " ".join(text.split())
            for setting in ("Save images to a subdirectory", "[prompt_words]", "folder name pattern"):
                self.assertIn(setting, text, name)

    def test_tiff_orientation_note_names_every_mode_it_fixed(self):
        # The note on sideways uncompressed TIFFs named grayscale, RGBA and 16-bit grayscale only:
        # Forge Neo's image library memory-maps palette and CMYK pages too and scrambled them the
        # same way (see test_multipage_tiff_pages_are_turned_by_their_orientation).
        notes = [" ".join(b.split()) for b in text_blocks(unreleased(repo_text("CHANGELOG.md")))
                 if "uncompressed TIFF" in b and "sideways" in b]
        self.assertEqual(len(notes), 1)
        for mode in ("grayscale", "palette", "RGBA", "CMYK", "16-bit"):
            self.assertIn(mode, notes[0])

    def test_copy_of_a_copy_note_says_when_a_new_file_appeared(self):
        # The note on the Image Browser button on a clean copy (copy mode) said it added "one more
        # file on every click": each click on a_clean.png wrote the same a_clean_clean.png again
        # (the copy's name is reserved), and a longer name appeared only when that new copy was
        # clicked in turn (see test_image_browser_button_makes_no_copy_of_a_clean_copy).
        notes = [" ".join(b.split()) for b in text_blocks(unreleased(repo_text("CHANGELOG.md")))
                 if "Image Browser" in b and "a_clean_clean.png" in b]
        self.assertEqual(len(notes), 1)
        self.assertNotIn("every click", notes[0])
        self.assertIn("copy of the copy", notes[0])

    def test_upload_name_docs_say_which_characters_the_web_ui_removes(self):
        # The README promised that the clean copy of an upload keeps its name and named only the
        # 200-byte cut: both web UIs' Gradio also drop from an upload's name every character that
        # is not a letter, a digit, ".", "_", "-" or a space, so the copy of "photo (2).png" (a
        # browser's second download) is "photo 2.png", and an emoji-only name leaves only ".png"
        # (see test_an_upload_whose_name_is_only_an_extension_is_saved_as_cleaned).
        src = self.path("upload", "x", "photo 2.png")  # as Gradio stores an upload named "photo (2).png"
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        _, _, download = self.mr.clean_single(src)
        self.assertEqual(os.path.basename(download.get("value")), "photo 2.png")
        readme = repo_text("README.md")
        texts = [("README.md", b) for b in text_blocks(readme)]
        texts += [("module docstring", b) for b in text_blocks(self.mr.__doc__)]
        found = []
        for name, block in texts:
            block = " ".join(re.sub(r"(?m)^\s*>", "", block).split())  # README notes: "> " lines
            if "200 bytes" in block:
                found.append(name)
                for text in ("photo (2).png", "photo 2.png", "cleaned.png"):
                    self.assertIn(text, block, f"{name}: {block[:100]}")
        self.assertEqual(found, ["README.md", "module docstring"])
        note = readme[readme.index("> **File names:**"):]
        note = " ".join(re.sub(r"(?m)^\s*>", "", note[:note.index("\n\n")]).split())
        self.assertNotIn("uploaded image's name", note)
        notes = [" ".join(b.split()) for b in text_blocks(unreleased(repo_text("CHANGELOG.md")))]
        self.assertTrue(any("photo (2).png" in b and "photo 2.png" in b for b in notes))

    def test_docs_on_drives_without_file_ids_give_the_real_reason(self):
        # The CHANGELOG and the strip_file docstring said that on a drive that reports no file ids a
        # JPEG or WEBP holding nothing but the image is encoded again "since it cannot be told from
        # another file there": strip_file tells it there by its resolved path (the image keeps its
        # date), but only file ids are trusted to leave it as it is.
        src = self.path("drive", "a.jpg")
        noise(size=(64, 48)).save(src, quality=85)
        old = 978307200  # 2001-01-01
        os.utime(src, (old, old))
        with no_file_ids():
            self.assertIs(self.mr.strip_file(src, src), True)  # encoded again...
        self.assertEqual(int(os.path.getmtime(src)), old)  # ...as the same file: its date kept
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__),
                 ("strip_file docstring", self.mr.strip_file.__doc__))
        found = []
        for name, text in texts:
            for block in text_blocks(text):
                block = " ".join(block.split())
                if "no file ids" in block and re.search(r"encoded again|re-encoded", block):
                    found.append(name)
                    self.assertNotIn("cannot be told", block, f"{name}: {block[:100]}")
                    if name in ("CHANGELOG.md (unreleased)", "strip_file docstring"):  # the ones giving a reason
                        self.assertIn("trusted", block, f"{name}: {block[:100]}")
        self.assertEqual(found, [n for n, _ in texts])

    def test_changelog_describes_each_change_once_against_the_release(self):
        # The coming release notes are read against the published 1.0.0. They gave some changes
        # twice (the checkbox text, the hard-link report, the video's temporary file, the failure
        # notice) and told as the "before" states that existed only between unpublished commits
        # (a checkbox text naming only the log.csv, a video temporary file ending in .mp4, while
        # 1.0.0 had neither; a copy-mode run calling a clean copy "an image this extension did not
        # make" and the image library's raw message for a long APNG frame, while 1.0.0 always
        # replaced the copy and saved such an APNG as its first frame without a word; a JPEG
        # refused or saved with its quantization tables swapped or not turned, while 1.0.0 wrote
        # every JPEG at quality 95; an endless GIF that played once, while 1.0.0 wrote an endless
        # loop whenever Pillow read none; Batch from Directory runs on AUTOMATIC1111, where the
        # tab of 1.0.0 did not load; an Image Browser button that found nothing to remove in a PSD
        # named .png, while 1.0.0 always made a copy; a HEIC with two photos of different sizes that
        # became an animation also as .jpg and kept its pages as .tif, while 1.0.0 did the first only
        # as .png or .gif and kept just the first photo under the other names). Each change is now
        # one bullet under Fixed, Changed or Added.
        notes = unreleased(repo_text("CHANGELOG.md"))
        self.assertEqual(re.findall(r"(?m)^### (\w+)", notes), ["Fixed", "Changed", "Added"])
        blocks = [" ".join(b.split()) for b in text_blocks(notes)]
        for topic in ("log.csv", "hard links", "ffmpeg", ".mp4.tmp", "hires-fix",
                      "automatic cleaning could not clean"):
            self.assertEqual(len([b for b in blocks if topic in b]), 1, topic)
        text = " ".join(blocks)
        for phrase in ("named only their `log.csv`", "and the console none", "ended in `.mp4`",
                       "decoded twice", "advice to rename", "There was none",
                       "as before the check for large compressed text",
                       "followed only the generation that was upscaled", "an AVIF holding PNG data",
                       "written 4:2:2 again", "every video but the last", "copied unscaled",
                       "would refuse to start the web UI", "only the console listed them",
                       "and named only the cut to 200 bytes", "did not make\".",
                       "the image library's own message", "'H' format requires",
                       "stay unnamed endpoints, as before", "too many quantization tables",
                       "tables swapped", "they were kept as stored", "cleaned copy played only once",
                       "the whole share was scanned", "on Forge Neo and on AUTOMATIC1111 alike",
                       "button said it held nothing to remove", "each picture still becomes a page"):
            with self.subTest(phrase=phrase):
                self.assertNotIn(phrase, text)
        # What the clean copy keeps now is still told.
        for phrase in ("numbers its quantization tables in an unusual way",
                       "gets its quantization tables turned with its pixels", "`ANIMEXTS1.0` variant",
                       "`\\\\?\\UNC\\server\\share\\`) is refused too", "Such a click showed",
                       "`.jpg`, `.webp`, `.bmp` or `.tif` only its first photo was kept",
                       "With a `.tif` name each picture now becomes a page",
                       "*Batch from Directory* did not name it"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_changelog_gives_no_before_state_to_files_1_0_0_never_wrote(self):
        # 1.0.0 never wrote a sidecar .txt (it only deleted one) nor touched a video: only its
        # cleaned images became readable by their owner alone and left a tmpXXXXXXXX.png behind.
        # The .txt and the videos are new in this release, so their permissions and temporary
        # file belong to the bullets that add them. A documentation fix of a change listed in
        # its own bullet (the Save copies of the last generations, the prompt inside the pixels)
        # is told in that bullet, not again under Fixed.
        notes = unreleased(repo_text("CHANGELOG.md"))
        blocks = [" ".join(b.split()) for b in text_blocks(notes)]
        owner = [b for b in blocks if "readable only by their owner" in b]
        self.assertEqual(len(owner), 1)
        self.assertNotIn(".txt", owner[0])
        self.assertNotIn("video", owner[0])
        anonymous = [b for b in blocks if "tmpXXXXXXXX" in b]
        self.assertEqual(len(anonymous), 1)
        self.assertNotRegex(anonymous[0], r"\.(mp4|mkv)\.tmp")
        video = [b for b in blocks if ".mp4.tmp" in b]
        self.assertTrue(len(video) == 1 and "Wan videos" in video[0], video)
        for topic, also in ((f"last {self.mr._MR_JOBS_MAX} ", "log.csv"),
                            ("inside the pixels", "README")):
            found = [b for b in blocks if topic in b]
            self.assertEqual(len(found), 1, topic)
            self.assertIn(also, found[0], topic)
            self.assertFalse(found[0].startswith("- Documentation:"), topic)

    def test_folder_name_docs_give_no_params_txt_as_a_file_in_the_images_root(self):
        # Both hosts write params.txt to the web UI's own folder (processing.py), not to the images
        # root (its "output"/"outputs" subfolder): a dedicated folder named "params.txt" is created
        # as usual. The README and the release notes gave it as the example of a name taken by a
        # file already in the images root, against README point 1.
        for name, text in (("README.md", repo_text("README.md")),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")))):
            blocks = [" ".join(b.split()) for b in text_blocks(text)]
            found = [b for b in blocks if "already in the images root" in b]
            self.assertEqual(len(found), 1, name)
            self.assertNotIn("params.txt", found[0], name)

    def test_auto_clean_docs_name_the_params_txt_of_the_web_ui(self):
        # Both hosts write the last generation's whole infotext to params.txt in their own folder
        # (processing.py: unless launched with --no-prompt-history), outside the image callbacks.
        # The places said to keep the prompt named only the log.csv, the API's JSON and a video's
        # .txt, so the list read as complete.
        # The text below the checkbox is short (owner decision): it names params.txt, and the .txt of
        # a Wan video only on a host with videos (see test_checkbox_help_is_short_and_names_wan_only_with_videos).
        self.opts.outdir_videos = ""  # Forge Neo
        start = len(forge_stubs.COMPONENTS)
        self.mr.MetadataRemovalScript().ui(False)
        accordion = " ".join(a for c in forge_stubs.COMPONENTS[start:] for a in c.args if isinstance(a, str))
        accordion = " ".join(accordion.split())
        self.assertIn("params.txt", accordion)
        blocks = [b for b in re.split(r"(?<=[.;])\s", accordion) if "save_txt" in b and "video" in b]
        self.assertTrue(any("not removed" in b for b in blocks), blocks)
        readme, doc = repo_text("README.md"), self.mr.__doc__
        for name, text in (("README point 1", readme[readme.index("1. **"):readme.index("2. **")]),
                           ("module docstring item 1", doc[doc.index("1)"):doc.index("2)")]),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")))):
            text = " ".join(text.split())
            self.assertIn("params.txt", text, name)
            self.assertIn("--no-prompt-history", text, name)
            # Forge Neo's save_video writes the whole infotext to a .txt next to a Wan video when
            # save_txt is on, outside the image callbacks: it keeps the prompt too. The text below
            # the checkbox said every video is saved without prompt and the docstring said "the
            # save_txt sidecar is not written".
            blocks = [b for b in re.split(r"(?<=[.;])\s", text) if "save_txt" in b and "video" in b]
            self.assertTrue(blocks, name)
            self.assertTrue(any(w in b for b in blocks for w in ("not removed", "still holds the prompt",
                                                                 "keeps the prompt")), (name, blocks))
            # That .txt is named by the file name pattern alone: with "Append an ascending number to
            # the filename" on (the default) it is -1234.txt next to 00005-1234.mp4 (images.py
            # save_video), rewritten by every video with the same name after its number, so a user
            # looking for 00005-1234.txt to delete it did not find it.
            self.assertTrue(any("without the video's number" in b and "-1234.txt" in b for b in blocks),
                            (name, blocks))

    def test_sidecar_docs_say_the_zip_leaves_out_the_txt_kept_by_the_setting(self):
        # With the setting that deletes the sidecar .txt off, a gallery Save/Zip of a generation
        # made with the checkbox on writes the .txt next to the copy, but the web UI builds the Zip
        # and its list of files to download from the infotext the extension took away
        # (ui_common.save_files): the .txt is on disk and missing from both. The README said only
        # "the .txt is still written as the web UI writes it".
        readme, doc = repo_text("README.md"), self.mr.__doc__
        setting = readme[readme.index("- Also delete the sidecar `.txt`"):]
        for name, text in (("README setting", setting[:setting.index("\n\n")]),
                           ("module docstring item 1", doc[doc.index("1)"):doc.index("2)")]),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")))):
            blocks = [" ".join(b.split()) for b in text_blocks(text)]
            self.assertTrue(any("Zip" in b and ".txt" in b and "not include" in b for b in blocks),
                            (name, blocks))

    def test_docs_say_the_dedicated_folder_is_skipped_only_in_its_own_mode(self):
        # The dedicated folder (where the uploads are always saved) is skipped, or explained when
        # pointed at, only in the dedicated-folder mode: in copy mode Batch from Directory makes
        # upload_clean.png there. The CHANGELOG said under "Copy mode" that pointing it at the
        # dedicated folder "now explains why nothing is cleaned there", and "skips it" unbounded.
        gradient().save(self.path("outputs", "Metadata Removal", "upload.png"), pnginfo=png_info(parameters=SECRET))
        self.opts.mr_output_mode = self.mr.MODE_COPY
        with contextlib.redirect_stdout(io.StringIO()):
            report = self.mr.clean_directory(self.root, True)
        self.assertNotIn("dedicated folder", report)
        self.assertEqual(files_in(self.root), ["Metadata Removal/upload.png", "Metadata Removal/upload_clean.png"])
        blocks = [" ".join(b.split()) for b in text_blocks(unreleased(repo_text("CHANGELOG.md")))]
        told = [b for b in blocks if "explains why nothing is cleaned" in b or "skips it" in b]
        self.assertTrue(told)
        for b in told:
            self.assertIn("dedicated-folder mode", b)
            self.assertFalse(b.startswith("- **Copy mode**"), b)
            self.assertIn("copy and overwrite modes", b)
        readme = repo_text("README.md")
        copy_mode = " ".join(readme[readme.index("- **Save a clean copy in the same folder**"):
                                    readme.index("- **Overwrite the original image**")].split())
        self.assertIn("is a folder like any other", copy_mode)
        doc = " ".join(self.mr.__doc__.split())
        self.assertIn("The dedicated folder (where the uploads are always saved) is not skipped in this mode", doc)

    def test_copy_mode_note_says_which_images_under_the_copy_name_are_still_replaced(self):
        # An image with no metadata under the exact copy name is still taken for a clean copy
        # made earlier and replaced (BatchFromDirectory.test_copy_mode_never_replaces_an_image_it_did_not_make
        # keeps only images with metadata of their own or another letter case): the note opened
        # with "Copy mode no longer replaces an image the extension did not make".
        blocks = [" ".join(b.split()) for b in text_blocks(unreleased(repo_text("CHANGELOG.md")))]
        found = [b for b in blocks if "**Copy mode**" in b and "letter case" in b]
        self.assertEqual(len(found), 1, found)
        self.assertNotIn("an image the extension did not make", found[0])
        self.assertRegex(found[0], r"no metadata under the exact copy name[^.]* still replaced")

    def test_text_check_docs_say_which_text_is_found(self):
        # The docs said text placed where the image data of a JPEG or WEBP ends "is found" and that
        # such a file "is checked without decoding its whole picture": only text that ends with 16
        # printable ASCII characters is found (a prompt ending with a line break, with accented
        # letters near its end or stored as UTF-16 stays in a file left as it is), each such place
        # is checked by decoding the picture, and past six places the file is encoded again.
        self.assertEqual(self.mr._MAX_TEXT_CHECKS, 6)  # "more than six" below
        base = self.path("tail", "base.jpg")
        noise().save(base, quality=85)
        data = raw(base)
        for tail, found in ((SECRET_B, True), (SECRET_B + b"\n", False), (SECRET.encode("utf-16-le"), False)):
            path = self.path("tail", "t.jpg")
            with open(path, "wb") as fh:
                fh.write(data[:-2] + tail + data[-2:])  # just before the end of the image
            self.assertEqual(self.mr._bare_jpeg_or_webp(path), not found, tail[-8:])
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                 ("module docstring", self.mr.__doc__))
        found = []
        for name, text in texts:
            for block in text_blocks(text):
                block = " ".join(block.split())
                if "where its image data ends" in block:
                    found.append(name)
                    for words in ("16 printable ASCII characters", "more than six", "line break", "UTF-16"):
                        self.assertIn(words, block, name)
                    self.assertNotIn("without decoding its whole picture", block, name)
        self.assertEqual(sorted(found), sorted(name for name, _ in texts))

    def test_docs_say_the_colour_profile_is_removed(self):
        # The ICC profile (and a PNG's other colour chunks) is not written again, so a photo with
        # a wide-gamut profile can look different in colour-managed programs: "What is removed"
        # named only text, EXIF, XMP and comments.
        img, icc = noise(), b"\x00" * 128
        colour = (png_chunk(b"gAMA", struct.pack(">I", 45455)) + png_chunk(b"cHRM", bytes(32))
                  + png_chunk(b"sRGB", b"\x00"))
        for ext, kwargs in ((".png", {}), (".jpg", {"quality": 85}), (".webp", {"quality": 80}), (".tif", {})):
            src, dst = self.path("icc", "in" + ext), self.path("icc", "out" + ext)
            img.save(src, icc_profile=icc, **kwargs)
            if ext == ".png":
                data = raw(src)
                with open(src, "wb") as fh:
                    fh.write(data[:33] + colour + data[33:])  # after IHDR
            self.mr.strip_file(src, dst)
            with Image.open(dst) as out:
                self.assertNotIn("icc_profile", out.info, ext)
            if ext == ".png":
                self.assertEqual([k for k, _ in png_chunks(dst)], [b"IHDR", b"IDAT", b"IEND"])
        readme, doc = repo_text("README.md"), self.mr.__doc__
        for name, text in (("README What is removed", readme[readme.index("## What is removed"):
                                                             readme.index("## What is kept")]),
                           ("module docstring", doc[doc.index("What is removed"):doc.index("What is kept")]),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")))):
            blocks = [" ".join(b.split()) for b in text_blocks(text) if "colour profile" in b]
            self.assertTrue(blocks, name)
            self.assertTrue(any("ICC" in b and "gAMA" in b and "Display P3" in b for b in blocks), name)

    def test_docs_say_an_hdr_png_loses_its_hdr(self):
        # The cICP, mDCV and cLLI chunks of an HDR PNG (e.g. a frame taken from an HDR video) are
        # not written again either, so it shows as an ordinary SDR image: the docs named only the
        # ICC profile and the gAMA, cHRM and sRGB chunks, with colours "usually duller".
        hdr = (png_chunk(b"cICP", bytes((9, 16, 0, 1))) + png_chunk(b"mDCV", bytes(24))
               + png_chunk(b"cLLI", bytes(8)))
        rows = png16_rows(6, 3, 6, 0, random.Random(7))
        deep = (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 6, 3, 16, 2, 0, 0, 0))
                + png_chunk(b"IDAT", zlib.compress(rows)) + png_chunk(b"IEND", b""))
        buf = io.BytesIO()
        noise().save(buf, format="PNG")
        for name, data in (("hdr8.png", buf.getvalue()), ("hdr16.png", deep)):  # Pillow's writer, _save_png16
            src, dst = self.path("hdr", name), self.path("hdr", "out-" + name)
            with open(src, "wb") as fh:
                fh.write(data[:33] + hdr + data[33:])  # after IHDR
            self.assertEqual([k for k, _ in png_chunks(src)][1:4], [b"cICP", b"mDCV", b"cLLI"], name)
            self.mr.strip_file(src, dst)
            self.assertEqual([k for k, _ in png_chunks(dst)], [b"IHDR", b"IDAT", b"IEND"], name)
        readme, doc = repo_text("README.md"), self.mr.__doc__
        for name, text in (("README What is removed", readme[readme.index("## What is removed"):
                                                             readme.index("## What is kept")]),
                           ("module docstring", doc[doc.index("What is removed"):doc.index("What is kept")]),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")))):
            blocks = [" ".join(b.split()) for b in text_blocks(text) if "colour profile" in b]
            self.assertTrue(any(all(w in b for w in ("cICP", "mDCV", "cLLI", "HDR", "SDR")) for b in blocks),
                            name)

    def test_docs_say_the_web_ui_keeps_the_uploaded_originals(self):
        # Gradio stores every uploaded file, metadata included, in its own temporary upload folder
        # and the hosts do not empty it (but for the .png files below): a user who cleaned an
        # upload and deleted the original still has its prompt on this PC. The docs spoke only
        # of "temporary copies".
        readme, doc = repo_text("README.md"), self.mr.__doc__
        for name, text, start in (("README", readme, "work on *uploaded* files"),
                                  ("module docstring", doc, "work on uploads"),
                                  ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")),
                                   "GRADIO_TEMP_DIR")):
            blocks = [" ".join(b.replace("\n>", "\n").split()) for b in text_blocks(text) if start in b]
            self.assertTrue(blocks, name)
            self.assertTrue(any(all(w in b for w in ("GRADIO_TEMP_DIR", "metadata included", "restart"))
                                for b in blocks), name)
            # The Image Browser's gallery gives the web UI the paths of the originals, which it copies
            # into the same folder: after "Delete metadata" in overwrite mode the copy keeps the prompt.
            self.assertTrue(any(all(w in b for w in ("GRADIO_TEMP_DIR", "Image Browser", "gallery",
                                                     "Use optimized images in the thumbnail interface",
                                                     "Delete metadata"))
                                for b in blocks), name)
            # Even with that setting on, the image selected with a click (the one Delete metadata
            # cleans) is put back in the gallery as the original and copied there, prompt included.
            self.assertTrue(any("Use optimized images in the thumbnail interface" in b
                                and "selected with a click" in b and "still copied" in b
                                for b in blocks), name)
            self.assertFalse(any("unless its" in b for b in blocks), name)
            # Its thumbnails are JPEG files saved from the opened image, and Pillow writes that
            # image's comment into them: the thumbnail of a GIF of the web UI (or of a JPEG with a
            # comment) holds the prompt, stays in the "optimized" folder after "Delete metadata"
            # and is not a .png. The docs called the thumbnails "without metadata".
            self.assertFalse(any("thumbnails without metadata" in b for b in blocks), name)
            self.assertTrue(any("Use optimized images in the thumbnail interface" in b
                                and re.search(r"[`\"]optimized[`\"]", b)
                                and re.search(r"thumbnail of a GIF or a JPEG can keep the file's comment", b)
                                for b in blocks), name)
            # The Image Browser sets Python's temporary folder to the web UI's "Directory for
            # temporary images" when it is not empty ("tmp" in the web UI folder by default on
            # Forge Neo), so the upload folder is tmp\gradio there, and not the one in the system
            # TEMP folder; Forge Neo deletes the .png files in it at every start (its "Clean up the
            # temporary directory above when starting webui", on by default) and keeps the others.
            self.assertTrue(any(all(w in b for w in ("Image Browser", "Directory for temporary images",
                                                     "Clean up the temporary directory above when starting webui",
                                                     ".png", "JPEG"))
                                and re.search(r"[`\"]tmp[`\"\\]", b) for b in blocks), name)
            self.assertFalse(any("not even after a restart" in b
                                 and "Clean up the temporary directory above when starting webui" not in b
                                 for b in blocks), name)
            self.assertFalse(any("by default the `gradio` folder inside the system TEMP folder" in b
                                 or 'by default the "gradio" folder inside the system TEMP folder' in b
                                 for b in blocks), name)
        # The overwrite mode, where the README says the Image Browser's index forgets the old
        # parameters, points to that folder too.
        block = next(" ".join(b.split()) for b in text_blocks(readme) if "own index (its *EXIF keyword" in b)
        self.assertIn("GRADIO_TEMP_DIR", block)
        self.assertIn("tmp\\gradio", block)
        # The characters the web UI keeps are those of the upload's name: after the sentence on the
        # upload folder, "spaces in it" read as the folder.
        block = next(" ".join(b.split()) for b in text_blocks(doc) if "work on uploads" in b)
        self.assertNotIn("spaces in it", block)
        self.assertIn('"-" and spaces in the name of an upload', block)

    def test_tab_intro_names_the_files_left_as_they_are_and_the_colour_profile(self):
        # The text at the top of the tab, the first one a user reads, named only the 16-bit colour
        # TIFF as left as it is (a 16-bit animated PNG is too) and said nothing about the colour
        # profile, which is removed (the colours of a Display P3 photo change).
        start = len(forge_stubs.COMPONENTS)
        self.mr.on_ui_tabs()
        intro = next(c for c in forge_stubs.COMPONENTS[start:] if type(c).__name__ == "HTML" and c.args)
        text = " ".join(intro.args[0].split())
        for part in ("a 16-bit colour TIFF and a 16-bit animated PNG are left as they are and listed as an error",
                     "a TIFF with an extra channel that cannot be kept",
                     "one that shows a thumbnail and hides the full photo behind it",
                     "a scientific grayscale TIFF whose values cannot be kept",
                     "The colour profile (ICC) is removed too"):
            self.assertIn(part, text)
        # On AUTOMATIC1111 an animated PNG it cannot write as an animation (a fade, a frame of
        # 65.5 s or more) is left as it is and listed as an error too: the list named only the
        # two 16-bit cases.
        listed = text[text.index("PNG, lossless WEBP and TIFF are rewritten losslessly"):text.index("JPEG keeps")]
        # Only a fade of the transparency alone: an opaque fade is cleaned with all its frames.
        for part in ("AUTOMATIC1111", "a fade", "65.5 seconds", "transparency", "where its colours do not",
                     "identical frames in a row"):
            self.assertIn(part, listed)
        # the error those files get (test_16bit_apng_is_left_as_it_is) uses the same words
        self.assertTrue(self.mr._APNG_DEEP_ERROR.startswith("16-bit animated PNG"))

    def test_docs_name_identical_frames_in_a_row_with_the_apng_duration_limit(self):
        # Pillow 9.5 merges identical frames in a row into one and sums their durations, so an APNG
        # with no single frame of 65.5 s is left as it is too: the error said so, the README, the
        # description at the top of the source file and the text of the tab spoke of one frame only.
        readme, doc = repo_text("README.md"), self.mr.__doc__
        for name, text in (("README Security and robustness", readme[readme.index("## Security and robustness"):]),
                           ("module docstring", doc[doc.index("What is kept"):]),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")))):
            blocks = [" ".join(b.split()) for b in text_blocks(text) if "65.5" in " ".join(b.split())]
            self.assertTrue(blocks, name)
            for block in blocks:
                self.assertIn("identical frames in a row", block, name)
        self.assertIn("identical frames in a row", self.mr._APNG_DURATION_ERROR)

    def test_pop_up_docs_name_the_gradio_queue_it_needs(self):
        # Gradio 3 (AUTOMATIC1111) shows gr.Warning only with its queue on (helpers.log_message:
        # without it only warnings.warn), and AUTOMATIC1111 launched with --no-gradio-queue has
        # none: the docs said "AUTOMATIC1111 also shows the pop-up" without exception.
        texts = (("README.md", repo_text("README.md")),
                 ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))))
        for name, text in texts:
            blocks = [" ".join(b.split()) for b in text_blocks(text)]
            blocks = [b for b in blocks if "pop-up" in b and "AUTOMATIC1111" in b]
            self.assertTrue(blocks, name)
            for block in blocks:
                self.assertIn("--no-gradio-queue", block, f"{name}: {block[:120]}")
        self.assertIn("--no-gradio-queue", " ".join(self.mr._show_notice.__doc__.split()))

    def test_docs_name_the_apng_transparency_limit_of_automatic1111(self):
        # The README and the CHANGELOG said APNG frames "look as they do in a browser" without an
        # exception, while on AUTOMATIC1111 (Pillow 9.5) an APNG whose transparency changes where
        # its colours do not (a fade) cannot be written: it is now listed as an error
        # (test_apng_whose_transparency_changes_alone_is_never_flattened_in_silence).
        self.assertIn("transparency changes where its colours do not", self.mr._APNG_ALPHA_ERROR)
        readme, doc = repo_text("README.md"), self.mr.__doc__
        texts = (("README Animated images", [b for b in text_blocks(readme) if "**Animated images**" in b]),
                 ("README Security", [b for b in text_blocks(readme) if "**Animated GIFs**" in b]),
                 ("CHANGELOG.md (unreleased)", text_blocks(unreleased(repo_text("CHANGELOG.md")))),
                 ("module docstring", text_blocks(doc[doc.index("What is kept"):])))
        for name, blocks in texts:
            blocks = [" ".join(b.split()) for b in blocks]
            self.assertTrue(any("AUTOMATIC1111" in b and "transparency changes where its colours do not" in b
                                for b in blocks), name)
            for block in blocks:
                if "look as they do in a browser" in block:
                    self.assertIn("transparency changes where its colours do not", block, name)

    def test_params_txt_docs_say_an_existing_file_stays(self):
        # --no-prompt-history only stops the web UI from writing params.txt (processing.py of both
        # hosts; nothing deletes it): a params.txt already there keeps the last prompt. The texts
        # said only that the option stops the web UI from creating the file. (The short text below
        # the checkbox leaves this detail to the README.)
        readme, doc = repo_text("README.md"), self.mr.__doc__
        for name, text in (("README point 1", readme[readme.index("1. **"):readme.index("2. **")]),
                           ("module docstring item 1", doc[doc.index("1)"):doc.index("2)")]),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")))):
            text = " ".join(text.split())
            at = text.index("--no-prompt-history")
            near = text[max(0, at - 300):at + 300]
            self.assertIn("delete", near, name)
            self.assertIn("already there", near, name)

    def test_docs_say_an_overwritten_image_keeps_its_permissions(self):
        # Also on Windows, where the clean file got the permissions of the folder; an image whose
        # permissions cannot be kept is an error, and the description of the mode says so.
        for name, text in (("README.md", repo_text("README.md")), ("module docstring", self.mr.__doc__),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")))):
            blocks = [" ".join(b.split()) for b in text_blocks(text) if "verwrite" in b]
            self.assertTrue(any("permissions" in b and re.search(
                r"given to the clean file.{0,60} reported as an error and left as it is", b) for b in blocks), name)
            self.assertNotRegex(" ".join(text.split()), r"gets those of its folder|permissions on Linux/macOS")

    def test_docs_say_the_print_resolution_is_not_kept(self):
        # A rewritten image gets no print resolution (PNG pHYs, JPEG density, TIFF resolution tags;
        # a BMP gets Pillow's default): a 300 dpi scan comes out without its 300 dpi. "What is
        # removed" and "What is kept" said nothing about it.
        for ext in (".png", ".jpg", ".tif", ".bmp"):
            src, dst = self.path("dpi", "in" + ext), self.path("dpi", "out" + ext)
            noise().save(src, dpi=(300, 300))
            with Image.open(src) as im:
                self.assertEqual(round(im.info["dpi"][0]), 300, ext)
            self.mr.strip_file(src, dst)
            with Image.open(dst) as out:
                self.assertNotEqual(round((out.info.get("dpi") or (0, 0))[0]), 300, ext)
        readme, doc = repo_text("README.md"), self.mr.__doc__
        for name, text in (("README What is removed", readme[readme.index("## What is removed"):
                                                             readme.index("## What is kept")]),
                           ("module docstring", doc[doc.index("What is removed"):doc.index("What is kept")]),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")))):
            blocks = [" ".join(b.split()) for b in text_blocks(text) if "print resolution" in b]
            self.assertTrue(any("dpi" in b and "pHYs" in b and "TIFF" in b for b in blocks), name)

    def test_docs_say_what_else_the_cleaning_removes_and_that_overwrite_loses_it(self):
        # Only the image is written again: the layers of a Photoshop TIFF, the second image of an
        # MPF JPEG (the gain map of an Ultra HDR photo) and the video of a Motion Photo are gone,
        # for good in overwrite mode, while the docs spoke only of metadata.
        from PIL import TiffImagePlugin
        ifd = TiffImagePlugin.ImageFileDirectory_v2()
        ifd[37724] = b"Adobe Photoshop Document Data Block\x00" + b"8BIMLr16" + bytes(400)
        ifd.tagtype[37724] = 7  # UNDEFINED
        layered = self.path("lost", "layered.tif")
        gradient().save(layered, "TIFF", tiffinfo=ifd)
        hdr = self.path("lost", "hdr.jpg")
        gradient().save(hdr, "MPO", save_all=True, append_images=[noise()])
        motion = self.path("lost", "PXL_motion.jpg")
        gradient().save(motion, "JPEG", exif=exif_bytes())
        with open(motion, "ab") as fh:
            fh.write(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + bytes(300))
        with Image.open(layered) as im:
            self.assertIn(37724, im.tag_v2)
        with Image.open(hdr) as im:
            self.assertEqual(im.n_frames, 2)
        for path in (layered, hdr, motion):
            self.assertIsNot(self.mr.strip_file(path, path), False)  # overwrite: the file itself
        with Image.open(layered) as im:
            self.assertNotIn(37724, im.tag_v2)
        with Image.open(hdr) as im:
            self.assertEqual(getattr(im, "n_frames", 1), 1)
        self.assertNotIn(b"ftypmp42", raw(motion))
        readme, doc = repo_text("README.md"), self.mr.__doc__
        for name, text in (("README What is removed", readme[readme.index("## What is removed"):
                                                             readme.index("## What is kept")]),
                           ("module docstring", doc[doc.index("What is removed ("):doc.index("What is kept")]),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md")))):
            blocks = [" ".join(b.split()) for b in text_blocks(text) if "Motion Photo" in b]
            self.assertTrue(any(all(w in b for w in ("layers", "Photoshop", "MPF", "Ultra HDR", "overwrite"))
                                for b in blocks), name)
        # The overwrite mode itself says it, where a user chooses it.
        for name, text in (("README", readme), ("module docstring", doc)):
            blocks = [" ".join(b.split()) for b in text_blocks(text) if "Overwrite the original image" in b]
            self.assertTrue(any("Motion Photo" in b and "lost for good" in b for b in blocks), name)

    def test_docs_name_the_total_pixel_limit_of_animations_and_pages(self):
        # Animations and multi-page TIFF files are refused over about 268 megapixels summed over
        # all their frames or pages (a 1024x1024 GIF of 260 frames, a 17-page 4000x4000 scan),
        # not only with "a huge number of frames"; the refusal of a TIFF said "Animated image".
        self.assertEqual((self.mr._MAX_FRAMES, self.mr._MAX_ANIM_TOTAL_PIXELS), (2000, 256 * 1024 * 1024))
        src = self.path("pages", "scan.tif")
        pages = [noise(), noise(), noise()]
        pages[0].save(src, save_all=True, append_images=pages[1:], description=SECRET)
        before = raw(src)
        w, h = pages[0].size
        with mock.patch.object(self.mr, "_MAX_ANIM_TOTAL_PIXELS", w * h * 2):
            with self.assertRaisesRegex(ValueError, "total-pixel") as caught:
                self.mr.strip_file(src, src)
        self.assertNotIn("Animated", str(caught.exception))
        self.assertIn("frames or pages", str(caught.exception))
        self.assertTrue(raw(src) == before)
        with mock.patch.object(self.mr, "_MAX_FRAMES", 2):
            with self.assertRaisesRegex(ValueError, "too many frames") as caught:
                self.mr.strip_file(src, src)
        self.assertNotIn("Animated", str(caught.exception))
        readme, doc = repo_text("README.md"), self.mr.__doc__
        for name, blocks in (("README Security", [b for b in text_blocks(readme) if "Malicious images" in b]),
                             ("README What is kept", [b for b in text_blocks(readme) if "**Animated images**" in b]),
                             ("module docstring", text_blocks(doc)),
                             ("CHANGELOG.md (unreleased)", text_blocks(unreleased(repo_text("CHANGELOG.md"))))):
            blocks = [" ".join(b.split()) for b in blocks]
            self.assertTrue(any("2000 frames" in b and "multi-page TIFF" in b and "summed over" in b
                                for b in blocks), name)
        # The 1.0.0 README never mentioned multi-page TIFF files (only the first page was kept);
        # the note said it promised every page.
        notes = [" ".join(b.split()) for b in text_blocks(unreleased(repo_text("CHANGELOG.md")))
                 if b.lstrip().startswith("- Documentation:") and "2000 frames" in b]
        self.assertEqual(len(notes), 1)
        self.assertNotRegex(notes[0], r"README said [^.]*multi-page TIFF")

    def test_changelog_says_how_a_palette_tiff_with_alpha_lost_its_colours(self):
        # Rebuilt without its palette, such a TIFF came out black on Forge Neo (Pillow 12) and, on
        # AUTOMATIC1111 (Pillow 9.5), each pixel took the grey of its palette index, up to white
        # for a 256-colour palette: not "black or near-black grey".
        blocks = [" ".join(b.split()) for b in text_blocks(unreleased(repo_text("CHANGELOG.md")))
                  if "palette TIFF with an alpha channel" in b]
        self.assertEqual(len(blocks), 1)
        self.assertNotIn("near-black", blocks[0])
        self.assertIn("grey of their palette index", blocks[0])
        self.assertIn("AUTOMATIC1111", blocks[0])
        self.assertNotIn("near-black " + "greys", repo_text("tests", "test_metadata_stripper.py"))

    def test_docs_saying_a_file_is_not_decoded_name_the_jpeg_xl_plugin(self):
        # On Forge Neo the JPEG XL plugin of the image library decodes a file while opening it,
        # before any size check: a JPEG XL image behind a .png or .jpg name is decoded before it
        # is refused, and also when it is only checked for metadata. The CHANGELOG said a huge
        # image is never decoded, the README that the check reads a file without decoding it.
        changes = [b for b in text_blocks(unreleased(repo_text("CHANGELOG.md"))) if "268 megapixels" in b]
        readme = [b for b in text_blocks(repo_text("README.md")) if "without decoding the picture" in b]
        self.assertEqual((len(changes), len(readme)), (1, 1))
        for name, block in (("CHANGELOG.md (unreleased)", changes[0]), ("README.md", readme[0])):
            block = " ".join(block.split())
            self.assertNotIn("never decodes one", block, name)
            self.assertIn("JPEG XL", block, name)
            self.assertIn("Forge Neo", block, name)

    def test_every_public_text_tying_the_size_limit_to_memory_names_the_jpeg_xl_plugin(self):
        # The size limit does not keep memory free of a JPEG XL image under another name on Forge
        # Neo: its plugin decodes the whole picture while opening it, before the limit is checked.
        # The CHANGELOG and one README paragraph said so, the README's «Malicious images» item
        # still gave the limit as a guard for memory without it. Any README, unreleased CHANGELOG
        # or module docstring paragraph naming the limit and memory or decoding must say it.
        texts = {"README.md": repo_text("README.md"),
                 "CHANGELOG.md (unreleased)": unreleased(repo_text("CHANGELOG.md")),
                 "module docstring": self.mr.__doc__}
        checked = []
        for name, text in texts.items():
            for block in text_blocks(text):
                block = " ".join(block.split())
                if (re.search(r"268 (?:megapixels|million pixels)|decompression", block, re.I)
                        and re.search(r"memory|decod", block, re.I)):
                    checked.append(name)
                    self.assertIn("JPEG XL", block, f"{name}: {block[:80]}")
                    self.assertIn("Forge Neo", block, f"{name}: {block[:80]}")
        self.assertIn("README.md", checked)
        self.assertIn("CHANGELOG.md (unreleased)", checked)

    def test_changelog_documentation_notes_do_not_retell_the_old_texts(self):
        # The unreleased Documentation notes ended with "They said / spoke / listed / did not ..."
        # about several 1.0.0 texts at once, and some were wrong: the 1.0.0 description at the
        # top of the source file named no upload names and no frame limit. Only the Tab position
        # note tells what one old text said (the 1.0.0 README's step "right after Extras").
        notes = [" ".join(b.split()) for b in text_blocks(unreleased(repo_text("CHANGELOG.md")))
                 if b.lstrip().startswith("- Documentation:")]
        self.assertTrue(notes)
        found = [m.group(0) for note in notes
                 for m in re.finditer(r"\bThey (said|spoke|listed|did not)\b[^.]*", note, re.I)]
        self.assertEqual(found, [])
        tab = [n for n in notes if "*Tab position* steps" in n]
        self.assertEqual(len(tab), 1)
        self.assertIn("The 1.0.0 steps said to add Metadata Removal right after Extras", tab[0])

    def test_changelog_does_not_promise_jfif_files_to_the_image_browser(self):
        # The images-browser extension lists only .png, .jpg, .jpeg, .bmp, .gif, .webp, .svg and
        # .avif files (image_ext_list): a .jfif, .jpe or .apng file never shows there, so its
        # button cannot reach one. The note said the Image Browser button now cleans them.
        blocks = [" ".join(b.split()) for b in text_blocks(unreleased(repo_text("CHANGELOG.md")))
                  if "`.jfif`" in b]
        self.assertTrue(blocks)
        for block in blocks:
            self.assertNotIn("the Image Browser button,", block)
            if "Image Browser" in block:
                self.assertIn("does not list", block)

    def test_docs_tie_heic_and_jxl_files_to_their_plugin(self):
        # Only Forge Neo has the HEIC and JXL plugins (pillow_heif, pillow-jxl-plugin): on
        # AUTOMATIC1111 a HEIC photo named .jpg cannot be opened, is listed as an error and keeps
        # its prompt. The README and the CHANGELOG gave it as an example of a file rewritten in the
        # format of its name.
        readme, doc = repo_text("README.md"), self.mr.__doc__
        found = 0
        for name, text in (("README.md", readme), ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                           ("module docstring", doc)):
            for block in text_blocks(text):
                block = " ".join(block.split())
                if "saved as `.jpg`" in block or "named .jpg" in block:
                    found += 1
                    if re.search(r"\b(HEIC|JXL)\b", block):
                        self.assertIn("AUTOMATIC1111", block, name)
                        self.assertIn("listed as an error", block, name)
        self.assertGreaterEqual(found, 3)

    def test_docs_tie_the_batch_process_skipped_uploads_to_the_hosts_that_let_them_through(self):
        # Forge Neo's upload box (Gradio 4) refuses a dropped file whose extension is not in its
        # list (e.g. a phone's HEIC photo) with its own "Invalid file type" pop-up, so the file never
        # reaches Batch Process: the README said such an upload is named in the summary.
        found = 0
        for name, text in (("README.md", repo_text("README.md")),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                           ("module docstring", self.mr.__doc__)):
            for block in text_blocks(text):
                block = " ".join(block.split())
                if "Batch Process" in block and ("named in the summary" in block
                                                 or "names the uploads it cannot clean" in block):
                    found += 1
                    self.assertIn("AUTOMATIC1111", block, name)
                    self.assertIn('"All files"', block, name)
        self.assertGreaterEqual(found, 3)

    def test_docs_say_the_image_browser_keeps_the_rows_of_an_image_moved_before_the_cleaning(self):
        # The Image Browser moves an image without touching its database: the rows of the old path
        # keep the prompt, and only those of the path being rewritten are removed. The docs said
        # that no older copy of that text stays in the database.
        found = 0
        for name, text in (("README.md", repo_text("README.md")),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                           ("module docstring", self.mr.__doc__)):
            for block in text_blocks(text):
                block = " ".join(block.split())
                if "Image Browser" in block and "compacted" in block:
                    found += 1
                    self.assertRegex(block, r"moved, renamed or deleted .*old path", name)
                    if name == "README.md":  # what removes them, and the button that does not
                        self.assertIn("`wib.sqlite3`", block)
                        self.assertIn("*Rebuild exif cache* does not remove them", block)
                        # When the database is missing, the Image Browser fills the new one from the
                        # file its early versions kept the parameters in.
                        self.assertRegex(block, r"delete that file .*`exif_data\.json`.* read back")
        self.assertEqual(found, 3)

    def test_docs_say_only_an_unrelated_image_saved_after_the_generation_is_left_alone(self):
        # The CHANGELOG said that any image saved once the generation is over is left alone, while
        # the gallery's Save and Zip copies made then are cleaned, as the same entry says above.
        found = 0
        for name, text in (("README.md", repo_text("README.md")),
                           ("CHANGELOG.md (unreleased)", unreleased(repo_text("CHANGELOG.md"))),
                           ("module docstring", self.mr.__doc__)):
            for sentence in re.split(r"(?<=[.:;]) ", " ".join(text.split())):
                if re.search(r"saved (once|after) the generation is over", sentence):
                    found += 1
                    self.assertRegex(sentence, r"^An unrelated image saved", name)
        self.assertGreaterEqual(found, 1)


if __name__ == "__main__":
    unittest.main()
