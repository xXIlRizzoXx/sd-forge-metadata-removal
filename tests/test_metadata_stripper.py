# -*- coding: utf-8 -*-
"""Offline tests for scripts/metadata_stripper.py.

Run from the repository root with the Python of the host web UI (it provides Pillow):
    python -m unittest discover -s tests -v
Nothing is downloaded and nothing is written outside the system temp folder.
"""
from __future__ import annotations

import io
import os
import shutil
import struct
import tempfile
import unittest

from PIL import Image, PngImagePlugin

import forge_stubs

SECRET = "SECRET-PROMPT-a-red-fox-in-the-snow"
SECRET_B = SECRET.encode()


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


def exif_bytes(description=SECRET):
    exif = Image.Exif()
    exif[0x010E] = description  # ImageDescription
    exif[0x013B] = "artist-" + description  # Artist
    return exif.tobytes()


def raw(path):
    with open(path, "rb") as fh:
        return fh.read()


def add_jpeg_xmp(path, text=SECRET):
    """Insert an XMP APP1 segment right after SOI (Pillow 9.5 cannot write XMP)."""
    data = raw(path)
    payload = b"http://ns.adobe.com/xap/1.0/\x00" + f"<x:xmpmeta>{text}</x:xmpmeta>".encode()
    seg = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    with open(path, "wb") as fh:
        fh.write(data[:2] + seg + data[2:])


class ForgeSave:
    """Mimics Forge's images.save_image for the callbacks the extension uses:
    before_image_saved -> write the file with params.pnginfo -> image_saved."""

    def __init__(self, mod):
        self.mod = mod

    def __call__(self, image, path, p, info=SECRET):
        params = forge_stubs.ImageSaveParams(image, p, path, {"parameters": info})
        for fn in forge_stubs.REGISTERED.get("on_before_image_saved", []):
            fn(params)
        geninfo = params.pnginfo.get("parameters", None)
        ext = os.path.splitext(params.filename)[1].lower()
        if ext == ".png":
            existing = params.pnginfo or {}
            existing["parameters"] = geninfo
            meta = PngImagePlugin.PngInfo()
            for key, value in existing.items():
                meta.add_text(key, str(value))
            image.save(params.filename, format="PNG", pnginfo=meta)
        else:
            kwargs = {}
            if geninfo is not None:
                kwargs["exif"] = exif_bytes(geninfo)
            image.save(params.filename, quality=85, **kwargs)
        image.already_saved_as = params.filename
        for fn in forge_stubs.REGISTERED.get("on_image_saved", []):
            fn(params)
        return params.filename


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

    def test_in_place_rewrite_keeps_no_temp_files(self):
        src = self.path("in", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        self.mr.strip_file(src, src)
        self.assertNoSecret(src)
        self.assertEqual(sorted(os.listdir(os.path.dirname(src))), ["a.png"])

    def test_oversized_image_is_refused_without_output(self):
        # A PNG header that declares 100000 x 100000 pixels (a decompression bomb).
        src = self.path("in", "bomb.png")
        ihdr = struct.pack(">IIBBBBB", 100000, 100000, 8, 2, 0, 0, 0)
        import zlib
        chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
        with open(src, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\x00" * 16)) + chunk(b"IEND", b""))
        dst = self.path("out", "bomb.png")
        with self.assertRaises(Exception):
            self.mr.strip_file(src, dst)
        self.assertFalse(os.path.exists(dst))

    def test_residual_check_detects_metadata(self):
        src = self.path("in", "a.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        self.assertIn("parameters", self.mr._residual_metadata(src))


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

    def test_copy_mode_creates_suffixed_copies_once(self):
        folder = self.make_folder()
        self.opts.mr_output_mode = self.mr.MODE_COPY
        self.mr.clean_directory(folder, False)
        self.mr.clean_directory(folder, False)
        names = sorted(os.listdir(folder))
        self.assertEqual(names, ["a.png", "a_clean.png", "b.jpg", "b_clean.jpg", "sub"])
        self.assertNoSecret(os.path.join(folder, "a_clean.png"))

    def test_overwrite_mode_cleans_in_place(self):
        folder = self.make_folder()
        self.opts.mr_output_mode = self.mr.MODE_OVERWRITE
        self.mr.clean_directory(folder, True)
        self.assertNoSecret(os.path.join(folder, "a.png"))
        self.assertNoSecret(os.path.join(folder, "sub", "c.png"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "Metadata Removal")))

    def test_missing_and_empty_input(self):
        self.assertIn("Please enter", self.mr.clean_directory("", False))
        self.assertIn("not found", self.mr.clean_directory(os.path.join(self.tmp, "nope"), False))

    def test_drive_root_with_subfolders_is_refused(self):
        root = os.path.abspath(os.sep)
        report = self.mr.clean_directory(root, True)
        self.assertIn("Refusing", report)

    def test_folder_name_cannot_escape_images_root(self):
        self.opts.mr_folder_name = os.path.join("..", "..", "escaped")
        out = self.mr._extension_dir()
        root = os.path.realpath(self.root)
        self.assertEqual(os.path.commonpath([os.path.realpath(out), root]), root)


class UploadsAndButtons(Base):
    def test_single_image_saved_in_dedicated_folder(self):
        src = self.path("upload", "photo.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        status, preview, download = self.mr.clean_single(src)
        dst = os.path.join(self.root, "Metadata Removal", "photo.png")
        self.assertNoSecret(dst)
        self.assertEqual(download.get("value"), dst)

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

    def test_pnginfo_button_uses_the_uploaded_name(self):
        img = gradient("RGBA")
        img.info["parameters"] = SECRET
        download, status = self.mr.pnginfo_clean(img, "00061-332599617.png")
        dst = download.get("value")
        self.assertEqual(os.path.basename(dst), "00061-332599617.png")
        self.assertNoSecret(dst)

    def test_image_browser_button_default_mode_keeps_original(self):
        src = self.path("lib", "00016-385795048.png")
        gradient().save(src, pnginfo=png_info(parameters=SECRET))
        before = raw(src)
        result = self.mr.ib_delete_metadata(src)
        self.assertIsInstance(result, tuple)
        self.assertNoSecret(os.path.join(self.root, "Metadata Removal", "00016-385795048.png"))
        self.assertEqual(raw(src), before)


class Settings(Base):
    def test_defaults_registered(self):
        self.assertEqual(self.opts.mr_output_mode, self.mr.MODE_FOLDER)
        self.assertEqual(self.opts.mr_folder_name, "Metadata Removal")
        self.assertTrue(self.opts.mr_preserve_structure)
        self.assertEqual(self.opts.mr_copy_suffix, "_clean")
        self.assertTrue(self.opts.mr_remove_sidecar_txt)

    def test_mode_strings_stay_stable(self):
        # These strings are stored in the users' config.json: changing them breaks saved settings.
        self.assertEqual(self.mr.MODE_FOLDER, "Save to the «Metadata Removal» folder (in the images root)")
        self.assertEqual(self.mr.MODE_COPY, "Save a clean copy in the same folder")
        self.assertEqual(self.mr.MODE_OVERWRITE, "Overwrite the original image")

    def test_ui_builds(self):
        tabs = self.mr.on_ui_tabs()
        self.assertEqual(tabs[0][1], "Metadata Removal")


if __name__ == "__main__":
    unittest.main()
