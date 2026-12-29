# -*- coding: utf-8 -*-
"""
Metadata Removal — extension for Stable Diffusion WebUI Forge (branch "neo").

What it adds:
  1) A "Metadata Removal" accordion section inside txt2img and img2img.
     When the checkbox is on, it automatically strips metadata from images
     generated in that tab (OFF by default). In this case the freshly
     generated file is ALWAYS cleaned in place (overwritten; a JPEG or WEBP
     the web UI wrote without any metadata is left as it is). The web UI is
     also told to write no infotext at all, which covers the X/Y/Z plot grid,
     the JPG copy of large images ("export_for_4chan"), AVIF/JXL outputs,
     names given a number suffix and the images handed back without a file
     (gallery previews, API images). Copies made later by the gallery's Save
     and Zip buttons are clean for the last 16 generations made with the
     checkbox on since the web UI started (an image of the hires-fix Upscale
     button: when it was on for that click or for the generation it upscaled, as is
     every image of a script selected for that click, e.g. X/Y/Z plot: on Forge Neo
     its grid only when grids are saved automatically, the default);
     the log.csv those buttons write keeps the prompt, and so does the params.txt the
     web UI rewrites in its own folder at every generation (the last generation's whole
     infotext, untouched here; the web UI launched with --no-prompt-history does not
     create it, but a params.txt already there stays until it is deleted: the option only
     stops the web UI from writing it). The "save_txt" sidecar
     is not written (or kept, if the setting says so), and one left by an earlier
     generation whose image is written over is deleted when it holds the same text (one
     with other generation parameters is only reported), also when "save_txt" was turned
     off since; while an older image or video has the same name in another format (e.g.
     123.png, 123.tga or 123.mp4, when the new image is 123.jpg; every image format
     Pillow knows counts) it is never deleted, only reported
     (in the console alone when that file holds the same text); any other .txt file with
     the same name (e.g. a training caption) is never deleted (with the setting
     off the sidecar is written as the web UI would, replacing a file with that
     name; next to a Save copy too, but the Zip and the list of files to download do not
     include that .txt). The videos of Wan models
     (Forge Neo) are rewritten without their metadata by a stream copy with the
     web UI's own ffmpeg (also one written over an older video with the same name, when
     "Append an ascending number to the filename" is off), each one as soon as the next
     batch starts (the last one at the end: a generation that stops with an error does not
     reach it); the .txt the web UI's
     "save_txt" option writes next to a video still holds the whole infotext and is not
     removed (with "Append an ascending number to the filename" on, the default, it is named
     without the video's number, for example -1234.txt next to 00005-1234.mp4, and every
     later video with the same name after its number writes over it). A file that could not
     be cleaned is reported below the image gallery
     (and in the console; only there for the X/Y/Z plot's images after the first cell, with the img2img Batch tab also those
     of the later input images, when grids are not saved automatically: their notice
     reaches the result shown through the grid's save; and, with the img2img Batch tab and a
     script that builds its own result, such as Loopback, Prompts from file or SD upscale,
     for the later input images, since the result shown is made before they run).
     File and folder names are not changed: they follow the web UI's naming settings,
     so the default image name holds the seed, and the names hold the prompt's words
     too with "Save images to a subdirectory" off (and an empty file name pattern),
     with a prompt token such as [prompt_words] in a name pattern, or with an empty
     folder name pattern.

  2) A top-level "Metadata Removal" tab (between «Extras» and «PNG Info» once it is placed
     there in Settings → UI Tab Order) with three Extras-style sub-tabs:
       - Single Image        → cleans a single uploaded image (saved into the dedicated
         folder, also downloadable; with a preview, none for a TIFF, which web browsers
         cannot show);
       - Batch Process       → cleans several uploaded images (saved into the dedicated
         folder, also downloadable; an upload it cannot clean is named in the summary
         when the web UI lets it through: on AUTOMATIC1111, or with a file dialog set to
         "All files"; Forge Neo's upload box refuses a dropped one with its own message);
         in both, the result of the last clean goes when another image is uploaded, and a
         click while a clean is still running does not start another one; if another image
         was uploaded meanwhile, the result of that clean does not appear and a message asks
         to click «Clean metadata» again;
       - Batch from Directory → cleans every image in a folder on disk, also JPEG files
         named .jfif or .jpe and animated PNG files named .apng (with subfolders: also those
         reached through a junction or a symlink, each folder once; a link to a folder above
         the scanned one is listed, not followed; without subfolders, a folder with no
         images of its own says its subfolders were not scanned, e.g. txt2img-images with
         its dated subfolders). Images in a format it cannot clean
         (AVIF, JXL, HEIF), videos (only auto-clean cleans one: a Wan video, on Forge Neo)
         and folders it cannot read are listed in the summary, an image it cannot open (e.g.
         a path too long for Windows: 260 characters or more with long paths off, an emoji
         counting as two) or whose clean copy would have such a path among the
         errors; every file the summary names (e.g. an image that failed or still holds
         metadata) is named with its subfolder (all of them in the console). The
         summary and every other final message name the folder; one folder at a time (a
         click while a folder is still being cleaned starts nothing and says so, also as a
         pop-up; a summary appears only in the browser tab that started its run).
         Disabled when the web UI is launched with --hide-ui-dir-config.
     The tab works with Gradio 3 (AUTOMATIC1111) and Gradio 4 (Forge Neo); on AUTOMATIC1111
     launched with --no-gradio-queue it has no progress bar (and no pop-ups).

  3) A "Delete metadata" button inside the Image Browser extension
     (AlUlkesh/stable-diffusion-webui-images-browser), next to "Delete":
     it cleans the currently selected image (one in a format it cannot clean, e.g. AVIF,
     or refused for another reason, e.g. a 16-bit colour TIFF, is left as it is and the
     message says why). The message names the image and goes
     when another image is selected. One image at a time: a click while another image is
     still being cleaned starts nothing and says the selected image was NOT cleaned (also
     as a pop-up; a click again on that image says it is still being cleaned; the message of
     the image being cleaned appears only in the browser tab that started its cleaning, and
     the console logs "Image Browser: done" when it ends). With --hide-ui-dir-config it
     cleans only images in the web UI's output folders (when the images root is a whole
     drive, only the one named «Metadata Removal» there and those set in Settings).

  4) A "Remove metadata" button in the PNG Info tab, below the source image: it saves
     an 8-bit PNG of the first frame of the uploaded image as the web UI decoded it (the
     web UI hands over one decoded frame: on AUTOMATIC1111 without transparency; a 16-bit
     image loses its depth), under the name the web UI gave the upload (see below) with the
     .png extension (cleaned.png when the web UI does not pass the name, as for an upload on
     AUTOMATIC1111), into the dedicated folder, and offers it for download. Single Image
     keeps the format, every frame, the transparency and the bit depth. The message and the
     download go when another image is loaded (also the result of a clean still running then,
     which says that the new image was not cleaned: a click meanwhile is dropped by Gradio).

Where are cleaned images saved? For ON-DISK operations (Batch from Directory and the
Image Browser button) a single setting in Settings → Metadata Removal chooses one of
three modes (an unknown value counts as the default):
  - "Save to the «Metadata Removal» folder (in the images root)" (default): a dedicated
    folder next to txt2img-images, extras-images, ...; the originals stay intact.
    Cleaning the same image again into the same place keeps the identical copy already
    there instead of adding a duplicate (identical: the same bytes; another version of the image
    library can compress the same pixels another way, e.g. Forge Neo and AUTOMATIC1111 on one
    images folder, and then adds a numbered copy, once; Batch from Directory saves under the image's path
    relative to the folder it scans when the subfolder structure is kept, the other tools
    at the top of the folder: one image cleaned both ways gets a copy in each place), and
    two operations running at the same time never take the same name. The Image Browser
    button on an image already in the dedicated folder makes no new copy of it (one that
    still holds metadata a cleaning would remove gets a clean copy: see _removable_metadata for
    what is looked at; text hidden inside the compressed image data is not). A junction or
    symlink the user put in the images root under the folder's name is followed; while it
    leads nowhere (e.g. a disconnected drive) these operations clean nothing and say so, and
    Single Image, Batch Process and the PNG Info button use a temporary folder and say why.
  - "Save a clean copy in the same folder": the copy has a suffix in its name (a file already
    under that name is replaced only when it can be a clean copy made here: one with metadata
    of its own or in a format not written here (e.g. a PSD named .png), one that cannot be read, or
    on Windows one named so in another letter case, is
    reported as an error and left as it is, and no copy is made). Images whose name ends with
    the suffix are treated as clean copies (the summary counts them
    and names any that still holds metadata a new cleaning would remove, or that cannot be
    read, without its original next to it; the Image Browser button makes no copy of a clean
    copy, but one that holds such metadata or cannot be read is copied clean or reported as an error; text
    hidden inside the compressed image data is not looked for, as in the dedicated folder).
    The dedicated folder (where the uploads are always saved) is not skipped in this mode
    nor in the overwrite one: Batch from Directory and the Image Browser button treat it as
    any other folder.
  - "Overwrite the original image": what the cleaning removes besides the text (the colour
    profile, the dpi, the layers of a Photoshop TIFF, the second
    image of a JPEG, the video of a Motion Photo: see the list of what is removed, below) is lost for good. A
    <name>.txt next to an image that still holds the prompt (the web UI's "save_txt" file)
    is reported, never deleted (through a file symlink, also the one next to the image it
    points to). When "Delete metadata" or Batch from Directory ends, the images selected in the
    tabs of the Image Browser are loaded again, so its "Send to" buttons send the clean image,
    and the "Additional Generation Info" of the rewritten ones, if shown, says "Nothing found in
    the image."; in another browser tab an image already selected must be selected again first
    (until then they can still send the old copy, prompt included). On AUTOMATIC1111 a large image may not
    reach the page again (they then send no image, until it is selected again), and the
    "Generation Info" of a rewritten image can stay empty, even with a .txt next to it: select
    another image, then this one again. The images that were not rewritten stay as they are.
    The image keeps its modification date (and on Windows its Hidden flag) and its permissions
    (on Windows, one whose permissions cannot be given to the clean file, e.g. on some network
    drives, is reported as an error and left as it is), a file symlink has the image it points
    to rewritten (a file in a format not written here, e.g. an AVIF, is reported as an error and
    left as it is), and an image with other names (hard links) is reported (by Batch from
    Directory with its subfolder, all of them in the console): those names still lead to the
    old file. An image moved, renamed or deleted while it is
    being cleaned is reported as an error, with nothing written at its old path, and so is one
    changed or replaced meanwhile, whose new version is left as it is. The Image Browser's
    own index of the parameters (its EXIF keyword search and sorting) forgets the old ones
    (the text of its removed database rows is overwritten in the file, and the file is then
    compacted so that no older copy of that text stays in it; a busy database is logged). The
    rows of an image moved, renamed or deleted after the Image Browser had listed it stay in
    that database under its old path, prompt included.
Single Image, Batch Process and the PNG Info button work on uploads: they always save
into the dedicated folder, under the name the web UI gave the upload. The web UI keeps each
uploaded file, metadata included, in its temporary upload folder: GRADIO_TEMP_DIR if it is
set, otherwise the "gradio" folder inside Python's temporary folder, usually the system TEMP
folder. With the Image Browser extension installed, Python's temporary folder is the web UI
setting "Directory for temporary images" when that is not empty: on Forge Neo it is "tmp" in
the web UI folder by default, so the upload folder is the "gradio" folder inside it. The web
UI does not remove these files, not even after a restart, with one exception: with "Clean up
the temporary directory above when starting webui" on (Forge Neo's default; on AUTOMATIC1111
"Cleanup non-default temporary directory when starting webui", off by default), it deletes
at every start the files ending in ".png" (in lower case) inside the "Directory for
temporary images", its "gradio" folder included, and keeps the JPEG, WEBP, GIF and other
files (on Forge Neo all this also holds for the image given to PNG Info). It also copies there,
metadata included, every image shown in the Image Browser's gallery and every image selected
in it. With its "Use optimized images in the thumbnail interface" setting on (off by default)
the gallery shows small JPEG thumbnails, which the Image Browser keeps in the "optimized"
folder inside Python's temporary folder (inside "tmp" on Forge Neo by default), but the image
selected with a click, the one "Delete metadata" cleans, is still copied. The thumbnail of a
GIF or a JPEG can keep the file's comment, and the web UI writes the prompt of a GIF right
there; being a .jpg, it is not deleted at a start either. "Delete metadata" touches neither
those copies nor the thumbnails, not even in overwrite mode: delete the content of the upload
folder and of "optimized" (if unsure which ones, of the "gradio" and "optimized" folders both
in the system TEMP folder and in "tmp" in the web UI folder) if the originals and their
prompts must not stay on this PC, also after cleaning images from the Image Browser. The web
UI keeps only
letters, digits,
".", "_", "-" and spaces in the name of an upload (the copy of "photo (2).png" is
"photo 2.png"; a name with nothing left before the extension, e.g. one made only of emoji,
gives "cleaned.png", "cleaned.jpg", ...). An upload whose name the web UI cut to 200 bytes
(a long one loses its .png or .jpg) is cleaned by the format read from the file (only the
formats cleaned here are tried: a file in another one is refused without being decoded).
The PNG Info button replaces only an image extension with ".png": such a cut name is kept
whole, also after a dot inside it (e.g. the "1.2" of a prompt weight).

What is removed (everything the "PNG Info" tab could read, except a prompt hidden in
the pixels, see below):
  - PNG : all text chunks (parameters, prompt, workflow, Comment,
          Description, Software, XMP, ...) and any embedded EXIF.
  - JPEG/WEBP : EXIF (including UserComment with prompt and parameters), XMP, comments.
  - The colour profile : the ICC profile of PNG, JPEG, WEBP and TIFF files and a PNG's
          gAMA, cHRM and sRGB chunks. The pixel values stay, but a photo with a wide-gamut
          profile (e.g. Display P3, Adobe RGB) can look different in colour in colour-managed
          programs (web browsers, photo editors); in overwrite mode the profile is lost.
          Auto-clean also keeps an input image's profile out of the AVIF and HEIF files it saves.
          The cICP, mDCV and cLLI chunks of an HDR PNG go too: in a program that reads them
          it then shows as an ordinary SDR image, with very different brightness and colours.
  - The print resolution (dpi) of a rewritten image : a PNG's pHYs chunk, a JPEG's density
          and a TIFF's resolution tags are not written again (a BMP gets the usual 96 dpi):
          a 300 dpi scan comes out without its stated resolution; in overwrite mode it is lost.
  - What a file holds next to its image : only the image is written again. The layers of a
          TIFF saved with them by Photoshop (tag 37724) are dropped, the flattened image stays (a
          Photoshop file, PSD, with an image's name, e.g. .png, is refused: see _open_image);
          a JPEG with a second image (MPF: the HDR gain map of an Ultra HDR phone photo, the
          second view of a 3D photo) keeps its main image only; the video of a Motion Photo
          (after the end of the JPEG) is removed. In overwrite mode they are lost.
  - Videos (auto-clean) : the container metadata (the prompt is its "description").
  Not removed: a prompt hidden inside the pixels (the "stealth" infotext of NovelAI
  images, the stealth-pnginfo extension, some Forge versions: the lowest bit of the
  pixel values). The rewrite keeps the pixels exactly, so such a file is reported as
  still holding metadata.

What is kept (the PNG Info button makes a simplified copy instead, see 4: an 8-bit PNG of
the first frame only, on AUTOMATIC1111 also without transparency, and a 16-bit image loses
its depth):
  - The alpha (transparency) channel, when present, also as a PNG colour key or
    in a 32-bit BMP.
  - The pixels: for PNG (also 16-bit colour), lossless WebP and TIFF the rewrite
    is lossless (a 16-bit colour TIFF, which Pillow reads with 8 bits per sample, a 16-bit
    animated PNG, whose frames are rebuilt with 8, a TIFF with an extra channel that Pillow
    does not read, e.g. a mask saved by a photo editor, a TIFF whose first image is a thumbnail
    of a photo kept in a SubIFD, where Pillow does not look, e.g. a raw photo file renamed .tif,
    a grey TIFF whose values would change
    sign, i.e. unsigned 32-bit ones from 2147483648 up or negative 8-bit ones, which Pillow
    cannot write, and a multi-page TIFF that mixes float pages
    whose zero is white with pages of other kinds, except 1 to 8-bit grey, are reported as an
    error and left as they are; a 12-bit grey TIFF is rewritten with 16 bits per sample, every
    shade kept; a palette PNG, BMP or TIFF, such as a PNG made smaller with pngquant or an 8-bit BMP,
    is rewritten in full colour, RGB or RGBA, with the same pixels (on AUTOMATIC1111 an
    RLE-compressed BMP that skips pixels, or that has 4 bits per pixel and a run of an odd number
    of single pixels, which Pillow 9.5 misreads, is instead reported as an error and left as it
    is, as is on both web UIs one that Pillow cannot read whole, e.g. with an empty row or an end
    before the last row), so it may grow: a PNG often
    about twice, much more for one with few colours or very varied pixels; an 8-bit BMP about
    three times; and in overwrite mode its palette form is lost; every TIFF, palette or not,
    is rewritten with LZW compression, so one saved with another compression, ZIP/Deflate,
    JPEG, CCITT Group 4 or LZW with a predictor, may grow, more than ten times for a
    JPEG-compressed one, or get smaller if it was not compressed, and in overwrite mode its
    smaller form is lost: clean such files into the dedicated folder or as a copy to keep
    it); JPEG keeps its own quality settings
    (quantization tables, subsampling) and its progressive layout, with coding tables made
    for the image (about its size; a subsampling Pillow cannot write, 4:4:0 or 4:1:1, and a
    4:2:2 photo turned upright by its orientation get every colour sample, 4:4:4, and may
    grow a little); lossy WebP is re-encoded at quality 95 (an animated WebP with lossless
    frames among lossy ones is rewritten lossless as a whole; a JPEG
    or WebP that already holds nothing but the image is not encoded again when it is
    cleaned in place, by the overwrite mode (not on a drive that reports no file ids, e.g.
    some network or cloud drives) or by auto-clean, so cleaning it again adds no loss: text
    placed where its image data ends that ends with 16 printable ASCII characters is found and
    the file is encoded again, as are a few progressive JPEGs whose image data looks like such
    text there and a file with more than six such places (each checked by decoding it), but
    text there that ends otherwise (a line break, a NUL byte, accented letters, UTF-16) and
    text hidden elsewhere inside the image data, e.g. in a JPEG table the image never uses,
    stay); a
    GIF animation without transparency whose frames each show at most
    256 colours keeps its exact colours, and so does a GIF with transparency, still or
    animated, whose frames each show at most 255 colours; the GIF encoder reduces the
    colours of any other GIF again, e.g. one whose update frames carry their own palettes, as
    gifski makes them: it may shift in colour, a smooth gradient
    may turn into a few bands; any animated GIF may also grow, many times over (more than ten times),
    above all one with transparency and, on AUTOMATIC1111, also one without that stores
    only the pixels that change between frames.
  - The orientation of photos (also the rotation of an AVIF named .jpg): the EXIF
    Orientation is removed with the rest, so
    it is applied to the pixels (not in a 16-bit colour PNG, kept bit for bit: it
    displays as it is stored; nor in an animation, APNG or animated WEBP, whose frames are
    kept as stored: it may display sideways; nor, on AUTOMATIC1111, in an AVIF whose
    rotation is only a rotation box, as Forge Neo writes it: the AVIF plugin there does not
    read it).
  - Every frame of an animation (with its timings and loop; APNG frames as a browser draws
    them, on a canvas that starts clear; in a GIF with transparency, also on AUTOMATIC1111,
    opaque pixels of the colour its see-through ones have, e.g. a black outline, and the
    see-through areas of the frames after a fully opaque first frame) and every
    page of a multi-page TIFF, each page
    upright (the PNG Info button: an 8-bit PNG of the first frame, on AUTOMATIC1111 without
    transparency, see 4). An animated PNG or WebP that
    cannot be written as an animation (e.g. on AUTOMATIC1111 an APNG frame, or identical
    frames in a row, of 65.5 s or more, or an animation written as an APNG whose transparency changes where its colours
    do not, e.g. a fade: the image library there would lose that change) is reported as an
    error and left as it is; only a GIF becomes one clean frame (not when the disk or the
    RAM is full: it is then an error too, and left as it is). Animations and multi-page
    TIFF files with more than 2000 frames or pages, or over about 268 megapixels summed over
    all their frames or pages (e.g. 1024x1024 beyond 256 frames), are refused and left as
    they are, and so is one image over that size, also one held inside a file that declares a
    small size (e.g. an icon or a game texture named .png).
  - The real format of a file whose name says otherwise (e.g. a PNG named .jpg; one in a
    format not written here, e.g. an AVIF or ICO named .jpg, follows its name, or becomes a
    PNG where that would lose its transparency or frames, e.g. half-transparent pixels under
    a GIF name; a Photoshop file, PSD, is reported as an error and left as it is; one with
    several pictures of different sizes, e.g. a HEIC with two photos on Forge Neo (AUTOMATIC1111
    opens no HEIC), is listed as an error and left as it is, unless its name is a TIFF one), and
    the permissions of a file that is rewritten.

Dependencies: only Pillow, already included in Forge. No extra install (videos
use the ffmpeg the web UI itself needs to write them).
"""

from __future__ import annotations

import copy
import html
import io
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import weakref
import zlib
from contextlib import contextmanager

import gradio as gr
from PIL import Image

from modules import script_callbacks, scripts, shared

try:  # tqdm ships with Forge: we use it for the console progress bars
    from tqdm import tqdm as _tqdm
except Exception:  # fallback: no bar, plain iteration
    def _tqdm(it, **kwargs):
        return it


def _print(line: str) -> None:
    """print() that never raises: on a console that is not UTF-8 (e.g. the web UI's output
    redirected to a file on Windows) the characters it cannot show are escaped."""
    try:
        print(line)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        try:
            print(line.encode(enc, "backslashreplace").decode(enc))
        except Exception:
            pass
    except Exception:
        pass


def _log(msg: str) -> None:
    """Print to the console log what the extension is doing."""
    _print(f"[Metadata Removal] {msg}")


# ---------------------------------------------------------------------------
# Supported formats
# ---------------------------------------------------------------------------
# .jfif: the name web browsers on Windows often give a downloaded JPEG.
SUPPORTED_EXTS = {".png", ".apng", ".jpg", ".jpeg", ".jpe", ".jfif", ".webp", ".bmp", ".tiff", ".tif", ".gif"}
_IMG_TYPES = [".png", ".apng", ".jpg", ".jpeg", ".jpe", ".jfif", ".webp", ".bmp", ".tiff", ".tif", ".gif"]
_JPEG_EXTS = (".jpg", ".jpeg", ".jpe", ".jfif")
# The upload boxes of Gradio 4 check a dropped file's extension letter case included (IMG_1234.JPG,
# Photo.Jpg): the all upper-case and the first-letter-upper forms, not every mix (its refusal
# message lists every entry).
_IMG_TYPES += [e.upper() for e in _IMG_TYPES] + [e[:2].upper() + e[2:] for e in _IMG_TYPES]
# Image formats the web UI can save (Forge Neo: AVIF, JXL, HEIF, with the prompt in the EXIF of
# AVIF/JXL) that are not rewritten here: Batch from Directory lists them in its summary.
_UNCLEANABLE_EXTS = {".avif", ".jxl", ".heif", ".heic"}

# Keys that, if still present after cleaning, signal residual metadata.
_LEAK_KEYS = (
    "parameters", "prompt", "workflow", "exif", "comment", "Comment",
    "Description", "Software", "Title", "Author", "Copyright",
    "XML:com.adobe.xmp", "xmp",
)


def _is_supported(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in SUPPORTED_EXTS


# ---------------------------------------------------------------------------
# Safety limits against malicious images
#   - decompression "bombs" (huge dimensions that exhaust RAM);
#   - animations with a huge number of frames (a small file can declare
#     thousands of them).
# ---------------------------------------------------------------------------
_MAX_FRAMES = 2000                          # max frames per animated image
_MAX_ANIM_TOTAL_PIXELS = 256 * 1024 * 1024  # ~268 Mpx total (~1 GB in RGBA)
_MAX_IMAGE_PIXELS = 256 * 1024 * 1024       # ~268 Mpx: above the web UIs' grid limits (100/200 MP)
_BUDGET_ERROR = ("Image exceeds the total-pixel safety budget: about 268 megapixels summed over "
                 "all its frames or pages.")
_FRAMES_ERROR = "Image has too many frames or pages"


def _pixel_cap() -> int:
    """Pixel threshold above which we refuse the image (anti decompression-bomb).

    Our own limit, not Pillow's global Image.MAX_IMAGE_PIXELS: other code changes that at run
    time (an extension may raise it to 1 gigapixel, the X/Y/Z plot script resets it)."""
    return _MAX_IMAGE_PIXELS


class _TooLarge(ValueError):
    """An image over _pixel_cap, refused before it is decoded."""


def _check_bomb(size) -> None:
    """Raise ValueError if the image has too many pixels (possible decompression bomb)."""
    w, h = (size or (0, 0))
    if w and h and w * h > _pixel_cap():
        raise _TooLarge(
            f"Image too large ({w}x{h}px) — refused to avoid excessive memory use."
        )


# Of _open_image, in this thread: .opening, True while Image.open runs; .held, how many images are open
# (a count, not the state before each: _not_image_data closes two of them in the order they were opened).
_guarded = threading.local()


def _guard_size_checks() -> None:
    """Make Pillow's own size check (Image._decompression_bomb_check) also apply _pixel_cap, only
    in a thread where _open_image holds an image. Pillow asks it, before decoding, for every image,
    frame or canvas whose size differs from the one the file declares (e.g. the picture inside an
    icon, a BLP texture or an IPTC file), but compares it only with its global limit, which other
    code raises or turns off. Neither that limit nor other threads are touched."""
    current = getattr(Image, "_decompression_bomb_check", None)
    if current is None or getattr(current, "_mr_guard", None) is _guarded:
        return
    real = getattr(current, "_mr_real", current)  # after "Reload UI": in place of the old one

    def check(size, *args, **kwargs):
        opening, held = getattr(_guarded, "opening", False), getattr(_guarded, "held", 0)
        # Not when Image.open itself asks (not a format's reader): that is the size the file
        # declares, nothing is decoded yet, and who only reads the metadata may go on.
        if (opening or held) and not (opening and sys._getframe(1).f_globals is vars(Image)):
            _check_bomb(size)
        return real(size, *args, **kwargs)

    check._mr_guard, check._mr_real = _guarded, real
    Image._decompression_bomb_check = check


@contextmanager
def _open_image(source, path: str = "", photoshop: bool = True, **kwargs):
    """`with Image.open(...)` for every image file read here (source: a path or an open file). An
    image over _pixel_cap held inside a file that declares a small size is refused (_TooLarge)
    before it is decoded, while the file is opened, loaded or moved to another frame inside the
    block (see _guard_size_checks). The size the file declares is not checked here: im.size goes
    through _check_bomb before anything that decodes the image. The JPEG XL plugin of Forge Neo
    decodes the image before any check. Read through a file object, never by name: Pillow then does
    not memory-map the file (a mapping blocks its replacement on Windows; Pillow 12 also decodes a
    mapped TIFF page turned by an EXIF Orientation of 5-8 into scrambled pixels). A file it cannot
    read is named by its path, as by name.
    photoshop=False (a cleaning): a Photoshop file, under any name, raises ValueError before Pillow
    sees it: Pillow reads only a preview of it, and not a faithful one (a saved selection becomes
    transparency, soft edges keep the white they were blended with, some channels and the look of
    some modes are lost)."""
    _guard_size_checks()
    if isinstance(source, str):
        path, source = path or source, open(source, "rb")
    with source:
        head = source.read(30)
        source.seek(0)
        if head[:4] == b"8BPS" and not photoshop:
            raise ValueError(_PSD_ERROR)
        if head[:4] == b"RIFF" and head[8:16] == b"WEBPVP8X" and len(head) == 30:
            # Pillow 9.5 reserves the canvas a WebP declares without asking its size check.
            _check_bomb([int.from_bytes(head[i:i + 3], "little") + 1 for i in (24, 27)])
        _guarded.opening = True
        try:
            im = Image.open(source, **kwargs)
        except Image.UnidentifiedImageError:
            raise Image.UnidentifiedImageError(f"cannot identify image file {path!r}") from None
        finally:
            _guarded.opening = False
        mine = vars(_guarded)  # this thread's own, also if another one closes the image (e.g. gc)
        mine["held"] = mine.get("held", 0) + 1
        try:
            with im:
                yield im
        finally:
            mine["held"] -= 1


# ---------------------------------------------------------------------------
# Core: rebuild an image without any metadata and save it
# ---------------------------------------------------------------------------
def _build_clean_static(src: Image.Image) -> Image.Image:
    """Rebuild a static frame with the same pixels but no metadata.

    paste() copies the pixels exactly (lossless) and does NOT copy the .info
    dictionary (unlike copy(), which keeps the metadata).
    Palette ('P', and 'PA' with an alpha channel, e.g. a TIFF) images are converted to RGB/RGBA:
    this preserves the appearance (and any transparency) while avoiding palette-handling
    differences across Pillow versions (a new 'PA' image would not get the palette).
    The pixels stay the same, but the file grows (documented in "What is kept").
    """
    work = src
    if work.mode in ("P", "PA"):
        work = work.convert("RGBA" if work.mode == "PA" or "transparency" in work.info else "RGB")
    clean = Image.new(work.mode, work.size)
    clean.paste(work)
    if work is src and getattr(src, "format", None) and src.info.get("transparency") is not None:
        # A PNG tRNS colour key (RGB/grayscale) is how the image is drawn, not metadata. Only
        # for an image read from a file: in one converted from a palette (e.g. by Gradio for
        # PNG Info) the value only names the colour of the transparent entry.
        clean.info["transparency"] = src.info["transparency"]
    return clean


_TIFF_DEEP_ERROR = ("16-bit colour TIFF (more than 8 bits per sample): it cannot be rewritten here "
                    "without losing its bit depth, so it is left as it is")
_TIFF_CHANNEL_ERROR = ("TIFF with an extra channel (e.g. a saved mask) that the image library of this web UI does "
                       "not read: it cannot be rewritten here without losing it, so it is left as it is")
_TIFF_PHOTO_ERROR = ("TIFF that shows a thumbnail and holds the full photo where the image library of this web UI does "
                     "not read it (e.g. a renamed raw photo file): only the thumbnail could be written, so it is "
                     "left as it is")
_TIFF_SIGN_ERROR = ("grayscale TIFF whose values would change sign (unsigned 32-bit ones from 2147483648 up, or "
                    "negative 8-bit ones): the image library of this web UI cannot write them, so it is left "
                    "as it is")
_TIFF_WHITE_ERROR = ("multi-page TIFF with float pages whose zero is white next to other pages: they cannot "
                     "be rewritten together here without turning some into a negative, so it is left as it is")
_GONE_ERROR = ("the image was moved, renamed or deleted while it was being cleaned: nothing was written "
               "(moved or renamed, it still holds its metadata)")
_CHANGED_ERROR = ("the image was changed or replaced while it was being cleaned: its new version was left as it "
                  "is, clean it again")
_APNG_DEEP_ERROR = ("16-bit animated PNG: its frames cannot be rewritten here without losing their "
                    "bit depth, so it is left as it is")
_PSD_ERROR = ("Photoshop file (PSD), whatever its name says: rewritten here it would lose any layers and its "
              "picture could change, so it is left as it is, metadata included. Export it as a PNG or JPEG from "
              "a photo editor and clean that image")
_FRAME_SIZES_ERROR = ("file with several pictures of different sizes (e.g. a HEIC file with more than one photo): "
                      "they cannot be written as the frames of one animation without cropping some, so it is left "
                      "as it is")
_FORMAT_ERROR = "is in a format that cannot be cleaned here"  # after the name of the file


def _tiff_depth_lost(im: Image.Image) -> bool:
    """True for a TIFF page stored with more than 8 bits per sample that Pillow reads with 8
    (16-bit RGB, RGBA, CMYK): rewritten, it would keep only the high byte of each sample. Pillow
    keeps the depth of grayscale pages only (modes I;16, I, F)."""
    try:
        bits = im.tag_v2.get(258) or (1,)  # BitsPerSample of the current page
        bits = bits if isinstance(bits, tuple) else (bits,)
        return max(bits) > 8 and im.mode not in ("I", "F") and not im.mode.startswith("I;16")
    except Exception:
        return False


def _tiff_channel_lost(im: Image.Image) -> bool:
    """True for a TIFF page that stores more channels than Pillow reads: it skips, without a word,
    one that the file calls "unspecified" (e.g. a mask or an alpha channel added in a photo
    editor), and the page would be rewritten without it. Which ones depends on its version."""
    try:
        return (im.tag_v2.get(277) or 1) > len(im.getbands())  # SamplesPerPixel of the current page
    except Exception:
        return False


def _tiff_photo_lost(im: Image.Image) -> bool:
    """True for a TIFF page that is a reduced version of another image and has images of its own
    in a SubIFD: a thumbnail with the photo behind it, as raw photo files (TIFF/EP, NEF, DNG) are
    built. Pillow neither reads nor counts those, so only the thumbnail would be written. In a
    pyramid the page is the full image (bit 0 of NewSubfileType off): nothing is lost there."""
    try:
        return bool((im.tag_v2.get(254) or 0) & 1 and im.tag_v2.get(330))  # NewSubfileType, SubIFDs
    except Exception:
        return False


def _tiff_sign_lost(im: Image.Image) -> bool:
    """True for a loaded grey TIFF page with values that would change sign: Pillow holds unsigned
    32-bit ones as signed and signed 8-bit ones as unsigned (Pillow 9.5 does not open these) and
    declares them so in the file it writes. Lower values come out the same: they are rewritten."""
    try:
        bits, form = ((v[0] if isinstance(v, tuple) else v)  # of the current page
                      for v in (im.tag_v2.get(258), im.tag_v2.get(339) or 1))  # BitsPerSample, SampleFormat
        return ((im.mode == "I" and (bits, form) == (32, 1) and im.getextrema()[0] < 0)
                or (im.mode == "L" and (bits, form) == (8, 2) and im.getextrema()[1] > 127))
    except Exception:
        return False


def _clean_page(im: Image.Image) -> Image.Image:
    """_build_clean_static for a still image or a page read from a file: a deep grey TIFF page
    also keeps its look. Pillow reads two kinds of them without a word on what their values mean
    and writes them as "zero is black, 16 bits per sample". So does a palette page whose colour
    table was written with 8-bit values (0-255) by an old program: Pillow takes them for 16-bit
    ones, all black; as libtiff does, a table with no value over 255 is read as an 8-bit one."""
    tags = getattr(im, "tag_v2", None) or {}  # of the current page of a TIFF
    table = tags.get(320) if im.mode in ("P", "PA") else None  # ColorMap
    if table and 0 < max(table) < 256:
        n = len(table) // 3  # all the reds, then the greens, then the blues
        im.load()  # first: it would put Pillow's palette back
        im.putpalette([table[band * n + i] for i in range(n) for band in range(3)])
    clean = _build_clean_static(im)
    white = tags.get(262) == 0  # PhotometricInterpretation: zero is white
    if im.mode.startswith("I;16"):
        if white:  # 65535 - value (Pillow turns the 1 to 8-bit ones itself)
            clean = Image.frombytes(clean.mode, clean.size,
                                    clean.tobytes().translate(bytes(range(255, -1, -1))))
        elif tags.get(258) in (12, (12,)):  # BitsPerSample: values 0-4095, each shade stays apart
            clean = clean.point(lambda i: i * (65535 / 4095) + 0.5)
    elif im.mode == "F" and white:
        clean.info["zero_is_white"] = True  # no exact turn for floats: strip_file writes the tag
    return clean


def _clean_frames(im: Image.Image, keep_mode: bool = False, grey_key=None, apng: bool = False):
    """Extract ALL frames of an animated image, cleaned of metadata.

    Caps the frame count and the total pixels so a malicious animated image
    (a small file can declare thousands of frames) cannot exhaust memory.
    keep_mode (the pages of a multi-page TIFF): each page keeps its own mode and
    size, e.g. 16-bit grayscale, instead of becoming RGBA.
    grey_key: the colour key of a 1/2/4-bit greyscale APNG, scaled as Pillow holds its pixels.
    apng: an APNG, drawn here as the PNG specification does, on a canvas that starts clear.
    Pillow draws a frame OVER the one before as a paste with a mask, which also mixes the alpha
    (half-transparent pixels come out darker and more see-through) and ignores a grey colour key;
    it clears an area to the first palette colour or to opaque black (background disposal, in
    palette, grey and RGB files) and lets a still image that is not part of the animation show
    where the first frame does not reach.
    """
    n = getattr(im, "n_frames", 1)
    if n > _MAX_FRAMES:
        raise ValueError(f"{_FRAMES_ERROR} ({n} > {_MAX_FRAMES}).")
    frames, durations = [], []
    budget = _MAX_ANIM_TOTAL_PIXELS
    # Every frame of these formats is as big as the canvas (a GIF's can only grow): refused before
    # the first ones are decoded.
    if im.format in ("GIF", "PNG", "WEBP") and n * im.size[0] * im.size[1] > budget:
        raise ValueError(_BUDGET_ERROR)
    # Pillow's own drawing is turned off through its blend_op attribute (Pillow 9.5 to 12): where
    # it has none, Pillow's frames are used as before.
    canvas = Image.new("RGBA", im.size) if apng and hasattr(im, "blend_op") else None
    first = 1 if im.info.get("default_image") else 0  # the still image is not part of the animation
    for i in range(n):
        im.seek(i)
        w, h = im.size
        budget -= (w or 0) * (h or 0)
        if budget < 0:
            raise ValueError(_BUDGET_ERROR)
        if keep_mode:
            if _tiff_photo_lost(im):
                raise ValueError(_TIFF_PHOTO_ERROR)
            if _tiff_depth_lost(im):
                raise ValueError(_TIFF_DEEP_ERROR)
            if _tiff_channel_lost(im):
                raise ValueError(_TIFF_CHANNEL_ERROR)
            # Pillow 9.5 turns a page by its EXIF Orientation only when it decodes it, which
            # changes its size: decoded first, the page and its copy have the same size.
            im.load()
            if _tiff_sign_lost(im):
                raise ValueError(_TIFF_SIGN_ERROR)
            frames.append(_clean_page(im))
            durations.append(0)
            continue
        if grey_key is not None:
            im.info["transparency"] = grey_key  # after every seek: going back to frame 0 restores the stored key
        if canvas is not None:
            blend, disposal = im.info.get("blend"), im.info.get("disposal")
            box = im.info.get("bbox") or (0, 0) + im.size
            im.blend_op = 0  # SOURCE: the frame's own pixels inside box, not Pillow's mix
        frame = im.convert("RGBA")
        if canvas is not None and i >= first:
            part = frame.crop(box)
            before = canvas.copy() if disposal == 2 else None  # 2: the canvas is given back after it
            if blend == 1 and i > first:
                canvas.alpha_composite(part, box[:2])
            else:  # SOURCE, and the first frame (drawn on a clear canvas)
                canvas.paste(part, box[:2])
            frame = canvas.copy()
            if disposal == 1:  # BACKGROUND: the frame's area is cleared to fully transparent
                canvas.paste((0, 0, 0, 0), box)
            elif before is not None:
                canvas = before
        clean = Image.new("RGBA", frame.size)
        clean.paste(frame)
        frames.append(clean)
        durations.append(im.info.get("duration", 100))
    return frames, durations


_APNG_ALPHA_ERROR = ("animation whose transparency changes where its colours do not: the image library "
                     "of this web UI (Pillow 9.5, e.g. on AUTOMATIC1111) would lose that change when "
                     "writing it as an APNG, so it is left as it is")
_APNG_DURATION_ERROR = ("an APNG frame (or identical frames in a row) shown for 65.5 seconds or more cannot be "
                        "written by the image library of this web UI (Pillow 9.5, e.g. on AUTOMATIC1111), so "
                        "it is left as it is")
_apng_alpha_writer = []  # the probe's result, once it has run


def _apng_writer_sees_alpha() -> bool:
    """True if Pillow's APNG writer compares frames with their alpha (Pillow 12). Pillow 9.5
    compares only their colours: a frame that changes only in transparency is merged into the one
    before, and a change of transparency outside the area where the colours change is not written.
    Probed once, by writing two frames that differ only in alpha (a failed probe is not kept)."""
    if _apng_alpha_writer:
        return _apng_alpha_writer[0]
    try:
        buf = io.BytesIO()
        Image.new("RGBA", (1, 1), (255, 255, 255, 255)).save(
            buf, format="PNG", save_all=True,
            append_images=[Image.new("RGBA", (1, 1), (255, 255, 255, 128))])
        buf.seek(0)
        with Image.open(buf) as im:
            _apng_alpha_writer.append(getattr(im, "n_frames", 1) == 2)
    except Exception:
        return False  # the frames are then checked
    return _apng_alpha_writer[0]


_BMP_RLE_ERROR = ("RLE-compressed BMP that the image library of this web UI (Pillow 9.5, e.g. on "
                  "AUTOMATIC1111) reads with wrong pixels, so it is left as it is")
_bmp_rle_reader = []  # the probe's result, once it has run


def _bmp_rle_reader_ok() -> bool:
    """True if Pillow reads every command of an RLE-compressed BMP (Pillow 13). Pillow 9.5 misreads
    two of them without an error (see _bmp_rle_misread). Probed once, by reading an 8x1 image that
    holds both (a failed probe is not kept)."""
    if _bmp_rle_reader:
        return _bmp_rle_reader[0]
    # 2 pixels skipped, the single pixels 1 2 3, the pixel 7 three times, the end
    data = b"\x00\x02\x02\x00" b"\x00\x03\x12\x30" b"\x03\x77" b"\x00\x01"
    head = b"BM" + struct.pack("<IHHIIiiHHIIiiII", 118 + len(data), 0, 0, 118,
                               40, 8, 1, 1, 4, 2, len(data), 0, 0, 16, 0)
    colours = b"".join(bytes((i, 0, 0, 0)) for i in range(16))
    try:
        with Image.open(io.BytesIO(head + colours + data)) as im:
            blue = im.convert("RGB").getchannel("B").tobytes()
        _bmp_rle_reader.append(blue == bytes((0, 0, 1, 2, 3, 7, 7, 7)))
    except Exception:
        return False  # the file's commands are then checked
    return _bmp_rle_reader[0]


def _bmp_rle_misread(path: str, offset: int, rle4: bool) -> bool:
    """True if the RLE commands of a BMP (from that offset of the file) hold one that Pillow 9.5
    misreads: a jump over some pixels ("delta") or, with 4 bits per pixel, a run of an odd number
    of single pixels."""
    with open(path, "rb") as fh:
        fh.seek(offset)
        data = fh.read()
    pos = 0
    while pos + 1 < len(data):
        count, code = data[pos], data[pos + 1]
        pos += 2
        if count or code == 0:  # one pixel repeated, end of the line
            continue
        if code == 1:  # end of the image
            return False
        if code == 2 or (rle4 and code % 2):
            return True
        size = code // 2 if rle4 else code
        pos += size + size % 2  # padded to an even number of bytes
    return False


def _apng_alpha_lost(frames, first: int) -> bool:
    """True if a colour-only APNG writer would lose a change of transparency between two
    consecutive full-canvas RGBA frames (from frames[first]: a hidden still image is not compared)."""
    from PIL import ImageChops
    for a, b in zip(frames[first:], frames[first + 1:]):
        box = ImageChops.subtract_modulo(b.convert("RGB"), a.convert("RGB")).getbbox()
        alpha = ImageChops.difference(a.getchannel("A"), b.getchannel("A"))
        if box:
            alpha.paste(0, box)  # the writer stores that area whole, alpha included
        if alpha.getbbox():
            return True
    return False


def _gif_exact_palette(img: Image.Image):
    """A palette copy of an RGBA image with every colour exact, and the index of its see-through
    entry (None when no pixel is see-through); None when its pixels are not all fully see-through
    or opaque, its visible pixels show more than 255 colours, or none is visible.

    The GIF encoder reduces an RGBA image with a lossy octree (a gradient of 200 shades with a
    see-through band became 13 bands); an RGB image it reduces exactly up to 256 colours.
    """
    from PIL import ImageChops
    alpha = img.getchannel("A")
    box = alpha.getbbox()
    if box is None or any(alpha.histogram()[1:255]):
        return None
    rgb = img.convert("RGB")
    # See-through pixels take the colour of a visible one: they add no colour of their own.
    row = alpha.crop((box[0], box[1], box[2], box[1] + 1))
    fill = rgb.getpixel((box[0] + row.getbbox()[0], box[1]))
    flat = Image.new("RGB", img.size, fill)
    flat.paste(rgb, (0, 0), alpha)
    if flat.getcolors(255) is None:
        return None
    p = flat.convert("P", palette=getattr(Image, "Palette", Image).ADAPTIVE, colors=255)
    if ImageChops.difference(p.convert("RGB"), flat).getbbox() is not None:
        return None
    if alpha.getextrema()[0] == 255:
        return p, None
    index = p.histogram().index(0)  # an entry no pixel uses
    p.paste(index, (0, 0) + img.size, ImageChops.invert(alpha))
    pal = (p.getpalette() + [0] * 768)[:768]
    pal[3 * index:3 * index + 3] = fill
    p.putpalette(pal)
    return p, index


def _gif_keyed_frames(frames):
    """Palette copies of the RGBA frames of an animated GIF with transparency, for either writer:
    Pillow 9.5's compares frames by their colours only, the one of Pillow 12 reduces RGBA frames
    with a lossy octree.

    Each frame keeps its colours exactly when it can (see _gif_exact_palette), and is reduced as
    the writer does itself otherwise. Its see-through entry comes first and gets a colour no visible pixel of the animation has: the writer then tells
    a see-through pixel from an opaque one. A frame with nothing visible after the first gets a
    second such colour, or the writer would find it equal to its background and write a broken
    file. A fully opaque frame gets an unused see-through entry too, if its palette has room (the
    first frame always): Pillow reads the areas cleared around a frame without one as opaque. The
    palettes hold no other unused colour: the writer must not shrink them (optimize=False), as
    Pillow 9.5 then drops the see-through entry of a frame whose cropped area does not use it.
    """
    adaptive = getattr(Image, "Palette", Image).ADAPTIVE
    work, used = [], set()
    for j, f in enumerate(frames):
        seen = f.getchannel("A").point(lambda a: 255 if a else 0)
        g = Image.new("RGBA", f.size)
        g.paste(f, (0, 0), seen)  # every see-through pixel becomes (0, 0, 0, 0): one entry
        exact = _gif_exact_palette(g)
        if exact is not None:  # its colours kept exactly, with the see-through entry as above
            p, index = exact
            rgb = (p.getpalette() + [0] * 768)[:768]
            p.putpalette([v for i in range(256) for v in rgb[3 * i:3 * i + 3] + [0 if i == index else 255]],
                         "RGBA")
        else:
            p = g.convert("P", palette=adaptive)
        pal, hist = p.getpalette("RGBA"), p.histogram()
        live = [i for i in range(len(pal) // 4) if hist[i]]
        clear = [i for i in live if not pal[4 * i + 3]]
        if j == 0 and not clear and len(live) > 255:  # room for the entry frames are cleared to
            p = g.convert("P", palette=adaptive, colors=255)
            pal, hist = p.getpalette("RGBA"), p.histogram()
            live = [i for i in range(len(pal) // 4) if hist[i]]
        used.update(tuple(pal[4 * i:4 * i + 3]) for i in live if pal[4 * i + 3])
        work.append((p, pal, live, clear))
    free = ((i >> 16, (i >> 8) & 255, i & 255) for i in range(len(used) + 2))
    key, blank_key = [c for c in free if c not in used][:2]
    out = []
    for j, (p, pal, live, clear) in enumerate(work):
        added = not clear and len(live) < 256  # an unused see-through entry at 0, the one frames are cleared to
        order = clear[:1] + [i for i in live if i not in clear[:1]]
        if added:
            order = [min(set(range(256)) - set(live))] + live
        p = p.remap_palette(order)
        colour = blank_key if clear and len(order) == 1 and j > 0 else key
        rgb = []
        for n, i in enumerate(order):
            rgb += colour if not pal[4 * i + 3] or (added and n == 0) else tuple(pal[4 * i:4 * i + 3])
        p.putpalette(rgb)
        p.info = {"transparency": 0} if clear or added else {}
        out.append(p)
    return out


# Formats that support multiple frames (for animated images)
_ANIMATION_FORMATS = {"GIF", "WEBP", "PNG"}

# Extension whose format a file is written in, from its real (detected) format.
_FORMAT_EXT = {"PNG": ".png", "JPEG": ".jpg", "MPO": ".jpg", "WEBP": ".webp", "TIFF": ".tif",
               "BMP": ".bmp", "GIF": ".gif"}


def _jpeg_sampling(im: Image.Image) -> int:
    """The chroma subsampling a JPEG is written with: its own (-1: the encoder's default, e.g. for
    grayscale or CMYK), or 4:4:4 (every colour sample) for one Pillow cannot write (4:4:0, 4:1:1)."""
    try:
        from PIL import JpegImagePlugin
        sampling = JpegImagePlugin.get_sampling(im)
    except Exception:
        return -1
    return 0 if sampling == -1 and getattr(im, "layers", 0) == 3 else sampling


def _webp_is_lossless(path: str) -> bool:
    """True if the WebP file holds a lossless (VP8L) image: its image chunk, or for an
    animation any of its frames (a "mixed" one, lossy and lossless frames, as gif2webp -mixed
    makes, is rewritten lossless as a whole, so its exact frames stay exact)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(12)
            if len(head) < 12 or head[:4] != b"RIFF" or head[8:12] != b"WEBP":
                return False
            animated = False
            while True:
                chunk = fh.read(8)
                if len(chunk) < 8:
                    return False
                fourcc, size = chunk[:4], int.from_bytes(chunk[4:], "little")
                if fourcc == b"VP8L":
                    return True
                if fourcc == b"VP8 " and not animated:
                    return False
                if fourcc == b"ANMF":
                    animated = True
                    fh.seek(16, 1)  # frame header: the frame's own chunks follow
                    continue
                fh.seek(size + (size & 1), 1)
    except OSError:
        return False


def _riff_chunks(fh, start: int, end: int):
    """(type, start of its data, size) of each chunk of a RIFF file from start to end, or None
    when the chunks do not fill exactly that part of the file."""
    found, pos = [], start
    while pos < end:
        fh.seek(pos)
        head = fh.read(8)
        if len(head) < 8:
            return None
        size = int.from_bytes(head[4:], "little")
        found.append((head[:4], pos + 8, size))
        pos += 8 + size + (size & 1)
    return found if pos == end else None


def _webp_flag_alpha(path: str) -> None:
    """Set the alpha flag of an extended (VP8X) WebP file that lacks it. The animation encoder
    leaves it out when no frame it writes holds transparency (e.g. a first frame cropped to an
    opaque rectangle on the transparent canvas): readers then show the see-through part opaque."""
    with open(path, "r+b") as fh:
        head = fh.read(21)
        if len(head) == 21 and head[:4] == b"RIFF" and head[8:16] == b"WEBPVP8X" and not head[20] & 0x10:
            fh.seek(20)
            fh.write(bytes((head[20] | 0x10,)))


# Text where a decoder stops reading the image data (before a JPEG marker, at the end of a WebP
# image chunk): a crafted file can keep a prompt there and still show its picture. The image data
# of ordinary files can end with such a run too (e.g. a flat or striped area, whose blocks all
# give the same bytes), so a run counts as text only once _not_image_data confirms it.
_TEXT_TAIL = re.compile(rb"[\x20-\x7e]{16}")
# Such runs checked in one file, each by decoding it twice: ordinary files have at most 4 (of 12451
# measured, both web UIs). One with more (e.g. a large progressive JPEG with fine stripes and
# restart markers: hundreds, a minute of decoding) is encoded again without more checks.
_MAX_TEXT_CHECKS = 6


def _decoded_frames(data: bytes):
    """(mode, size, pixels) of each frame of the image file held in data, within the limits of
    a cleaning (ValueError beyond them)."""
    with _open_image(io.BytesIO(data)) as im:
        n = getattr(im, "n_frames", 1)
        if n > _MAX_FRAMES:
            raise ValueError(f"{_FRAMES_ERROR} ({n} > {_MAX_FRAMES}).")
        budget = _MAX_ANIM_TOTAL_PIXELS
        for i in range(n):
            im.seek(i)
            _check_bomb(im.size)
            budget -= im.size[0] * im.size[1]
            if budget < 0:
                raise ValueError(_BUDGET_ERROR)
            yield im.mode, im.size, im.tobytes()


def _not_image_data(data: bytes, end: int, sizes=()) -> bool:
    """True when the 16 bytes that end at offset `end` of the image file held in data carry
    nothing of its picture: without them (each RIFF size at the offsets in `sizes` made 16
    smaller) it decodes to the same frames. True too when the file itself does not decode
    within the limits of a cleaning (it is then rewritten, or reported, as any other)."""
    cut = bytearray(data[:end - 16] + data[end:])
    for at in sizes:
        cut[at:at + 4] = (int.from_bytes(cut[at:at + 4], "little") - 16).to_bytes(4, "little")
    whole, other = _decoded_frames(data), _decoded_frames(bytes(cut))
    try:
        while True:
            try:
                frame = next(whole, None)
            except Exception:
                return True
            try:
                if next(other, None) != frame:
                    return False
            except Exception:  # those bytes are needed to decode the picture
                return False
            if frame is None:
                return True
    finally:
        whole.close()
        other.close()


def _read_all(fh) -> bytes:
    fh.seek(0)
    return fh.read()


def _text_checked(fh, end: int, left: list, sizes=()) -> bool:
    """_not_image_data for the file open as fh, while left[0] (the checks still allowed for this
    file, see _MAX_TEXT_CHECKS) lasts: past that, True (counted as text, so the file is encoded
    again) without decoding it."""
    left[0] -= 1
    return left[0] < 0 or _not_image_data(_read_all(fh), end, sizes)


def _text_at_end(fh, chunks, left: list, parents=()) -> bool:
    """True when an image chunk (VP8, VP8L, ALPH) among chunks (from _riff_chunks; inside the
    chunks whose data starts at the offsets in parents) ends with text (_TEXT_TAIL) that is not
    image data (left: see _text_checked)."""
    for kind, start, n in chunks:
        if kind in (b"VP8 ", b"VP8L", b"ALPH") and n >= 16:
            fh.seek(start + n - 16)
            if _TEXT_TAIL.fullmatch(fh.read(16)) and _text_checked(
                    fh, start + n, left, [4, start - 4] + [at - 4 for at in parents]):
                return True
    return False


def _bare_jpeg_or_webp(path: str, text: bool = True) -> bool:
    """True for a JPEG or WebP file that holds the image and nothing else: no EXIF, XMP, ICC
    profile, comment or any other extra segment or chunk, nothing after the image's end (as the
    web UI writes these formats when it has no infotext, and as strip_file writes them), and no
    text where the image data ends (before a JPEG marker or restart marker, at the end of a WebP
    image chunk): 16 printable characters there that the picture decodes the same without (each
    such place is checked by decoding the file twice, at most _MAX_TEXT_CHECKS of them: a file
    with more gives False).
    Anything unexpected gives False. Bytes elsewhere inside the compressed image data (e.g. in
    a JPEG table the image never uses) are not looked at. text=False: that text is not looked
    for either (nothing is decoded; a few ordinary progressive JPEGs, also written by
    strip_file, look like they hold such text)."""
    left = [_MAX_TEXT_CHECKS]
    try:
        with open(path, "rb") as fh:
            size = os.fstat(fh.fileno()).st_size
            head = fh.read(12)
            if head[:3] == b"\xff\xd8\xff":  # JPEG: the segments before the image data
                fh.seek(2)
                data = start = None
                while True:
                    seg = fh.read(4)
                    if len(seg) < 4 or seg[0] != 0xFF or int.from_bytes(seg[2:], "big") < 2:
                        return False
                    marker, length = seg[1], int.from_bytes(seg[2:], "big")
                    body = fh.read(length - 2)
                    if marker == 0xDA:  # a scan (a progressive JPEG has several), the end last
                        pos = fh.tell()
                        if data is None:  # the file from the first scan on, read once
                            start, data = pos, fh.read()
                        i = data.find(b"\xff", pos - start)
                        while i != -1:  # in the image data a 0xFF byte is followed by 0 or RSTn
                            code = data[i + 1:i + 2]
                            if (text and code != b"\x00" and i - 16 >= pos - start and _TEXT_TAIL.fullmatch(data, i - 16, i)
                                    and _text_checked(fh, start + i, left)):
                                return False  # text between this scan's image data and a marker
                            if code == b"\xd9":
                                return i + 2 == len(data)
                            if not (code == b"\x00" or b"\xd0" <= code <= b"\xd7"):
                                break  # a segment: checked as those before the first scan
                            i = data.find(b"\xff", i + 2)
                        if i == -1:
                            return False
                        fh.seek(start + i)
                        continue
                    if marker == 0xE0:  # JFIF header without a thumbnail
                        if body[:5] != b"JFIF\x00" or len(body) != 14:
                            return False
                    elif marker == 0xEE:  # the colour transform of a CMYK JPEG: 12 fixed bytes
                        if body[:5] != b"Adobe" or len(body) != 12:
                            return False
                    elif marker not in (0xC0, 0xC1, 0xC2, 0xC4, 0xDB, 0xDD):  # frame, tables, restart
                        return False  # APPn (EXIF, XMP, ICC, IPTC, ...), COM
            if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
                chunks = _riff_chunks(fh, 12, size) if int.from_bytes(head[4:8], "little") + 8 == size else None
                kinds = [kind for kind, _start, _n in chunks or ()]
                if kinds in ([b"VP8 "], [b"VP8L"]):  # one image chunk, nothing else
                    return not (text and _text_at_end(fh, chunks, left))
                if kinds[:1] != [b"VP8X"] or chunks[0][2] != 10:
                    return False
                fh.seek(chunks[0][1])
                flags = fh.read(1)[0]  # alpha 0x10, animation 0x02 (ICC 0x20, EXIF 0x08, XMP 0x04)
                if flags == 0x10:  # a still image with transparency
                    return kinds[1:] == [b"ALPH", b"VP8 "] and not (text and _text_at_end(fh, chunks, left))
                if flags not in (0x02, 0x12) or kinds[1:2] != [b"ANIM"] or chunks[1][2] != 6 or len(kinds) < 3:
                    return False
                for kind, start, n in chunks[2:]:  # the frames: a 16-byte header, then the image
                    frame = _riff_chunks(fh, start + 16, start + n) if kind == b"ANMF" and n > 16 else None
                    if [k for k, _start, _n in frame or ()] not in ([b"VP8 "], [b"VP8L"], [b"ALPH", b"VP8 "]):
                        return False
                    if text and _text_at_end(fh, frame, left, (start,)):
                        return False
                return True
    except (OSError, ValueError, IndexError):
        pass
    return False


_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG16_COLOUR_BPP = {2: 6, 4: 4, 6: 8}  # bytes per pixel: RGB, grey + alpha, RGBA
_ADAM7 = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))


def _png16_colour(path: str):
    """(width, height, colour type, interlace) of a 16-bit colour PNG (RGB, grey + alpha,
    RGBA), else None: Pillow holds those with only 8 bits per sample."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(29)
    except OSError:
        return None
    if len(head) < 29 or head[:8] != _PNG_SIGNATURE or head[12:16] != b"IHDR":
        return None
    w, h, depth, ctype, _compression, _filter, interlace = struct.unpack(">IIBBBBB", head[16:29])
    if depth != 16 or ctype not in _PNG16_COLOUR_BPP:
        return None
    return w, h, ctype, interlace


def _png_grey_depth(path: str) -> int:
    """Bit depth of a greyscale PNG without alpha (colour type 0), else 0."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(26)
    except OSError:
        return 0
    if len(head) < 26 or head[:8] != _PNG_SIGNATURE or head[12:16] != b"IHDR" or head[25] != 0:
        return 0
    return head[24]


def _text_too_big(kind: bytes, body: bytes, limit: int) -> bool:
    """True if Pillow refuses to read this zTXt / iTXt / iCCP chunk: compressed text (or colour
    profile) that inflates beyond limit (Pillow's own test; nothing beyond limit is ever inflated)."""
    _key, _sep, rest = body.partition(b"\0")
    if kind != b"iTXt":  # zTXt, iCCP: the compression method, then the zlib stream
        data = rest[1:]
    else:  # iTXt: compression flag and method, language\0, translated keyword\0, text
        fields = rest[2:].split(b"\0", 2)
        if len(rest) < 2 or not rest[0] or len(fields) < 3:
            return False
        data = fields[2]
    inflater = zlib.decompressobj()
    try:
        inflater.decompress(data, limit)
    except zlib.error:
        return False
    return bool(inflater.unconsumed_tail)


def _png_without_huge_text(path: str):
    """The bytes of a PNG without the compressed text chunks Pillow refuses to read (larger
    than PngImagePlugin.MAX_TEXT_CHUNK, 1 MiB, once inflated: e.g. a big workflow graph saved
    compressed; also a colour profile, iCCP, as big, e.g. a calibrated monitor's in a
    screenshot), or None when the file has none. They are metadata, removed anyway; every
    other chunk is kept byte for byte."""
    try:
        from PIL import PngImagePlugin
        limit = int(getattr(PngImagePlugin, "MAX_TEXT_CHUNK", 1024 * 1024))
        drop = []
        with open(path, "rb") as fh:
            if fh.read(8) != _PNG_SIGNATURE:
                return None
            size, pos = os.fstat(fh.fileno()).st_size, 8
            while True:
                head = fh.read(8)
                if len(head) < 8:
                    break
                length, kind = struct.unpack(">I4s", head)
                # Never more than the file holds: read(n) reserves n bytes first, and a crafted
                # header can declare 4 GiB.
                body = min(length, max(0, size - pos - 8))
                if kind in (b"zTXt", b"iTXt", b"iCCP") and _text_too_big(kind, fh.read(body), limit):
                    drop.append((pos, pos + 12 + length))
                elif kind == b"IEND":
                    break
                pos += 12 + length
                fh.seek(pos)
            if not drop:
                return None
            fh.seek(0)
            data = fh.read()
    except (OSError, ValueError, ImportError):
        return None
    kept, start = [], 0
    for begin, end in drop:
        kept.append(data[start:begin])
        start = end
    kept.append(data[start:])
    return b"".join(kept)


def _save_png16(src_path: str, tmp: str, header) -> None:
    """Rewrite a 16-bit colour PNG keeping every sample bit for bit.

    Only IHDR, a tRNS colour key and the pixel data are written (every other chunk is
    dropped, as in the normal PNG rewrite). The pixel data is recompressed, cut to the
    exact size the header declares, so nothing hidden after it survives.
    """
    w, h, ctype, interlace = header
    with open(src_path, "rb") as fh:
        data = fh.read()
    pos, ihdr, trns, idat = 8, b"", None, []
    while pos + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        if len(body) < length:
            raise ValueError("truncated PNG chunk")
        # Only the bytes Pillow reads (13 of IHDR, the 6 of an RGB colour key): text put after
        # them stayed in the clean file.
        if kind == b"IHDR":
            ihdr = body[:13]
        elif kind == b"tRNS" and ctype == 2:
            trns = body[:6] if len(body) >= 6 else None
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
        pos += 12 + length
    data = None
    bpp, need = _PNG16_COLOUR_BPP[ctype], 0
    for x0, y0, dx, dy in (_ADAM7 if interlace else ((0, 0, 1, 1),)):
        pw, ph = (w - x0 + dx - 1) // dx, (h - y0 + dy - 1) // dy
        if pw > 0 and ph > 0:
            need += ph * (1 + pw * bpp)  # each scanline: filter byte + samples
    pixels = zlib.decompressobj().decompress(b"".join(idat), need)
    if len(pixels) < need:
        raise ValueError("the PNG pixel data is truncated")

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    with open(tmp, "wb") as fh:
        fh.write(_PNG_SIGNATURE + chunk(b"IHDR", ihdr) + (chunk(b"tRNS", trns) if trns else b"")
                 + chunk(b"IDAT", zlib.compress(pixels, 9)) + chunk(b"IEND", b""))


def _save_bmp_alpha(img: Image.Image, tmp: str) -> None:
    """Save an RGBA image as a BMP that keeps its alpha channel.

    Pillow writes the 32-bit pixels under a plain header that declares no alpha, so
    readers show the image opaque: that header becomes a BITMAPV4 header with the
    alpha mask (the pixel bytes stay the same).
    """
    buf = io.BytesIO()
    img.save(buf, format="BMP")
    data = buf.getvalue()
    if len(data) >= 54 and data[:2] == b"BM":
        size, _w, _h, _planes, bits, compression = struct.unpack_from("<IiiHHI", data, 14)
        if (size, bits, compression) == (40, 32, 0):
            extra = struct.pack("<4I", 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000)
            extra += b"BGRs" + bytes(48)  # sRGB colour space, no end points or gamma
            head = bytearray(data[:54])
            for pos in (2, 10):  # file size, offset of the pixels
                struct.pack_into("<I", head, pos, struct.unpack_from("<I", head, pos)[0] + len(extra))
            struct.pack_into("<I", head, 14, 108)  # BITMAPV4HEADER
            struct.pack_into("<I", head, 30, 3)    # BI_BITFIELDS
            data = bytes(head) + extra + data[54:]
    with open(tmp, "wb") as fh:
        fh.write(data)


def _save_static(img: Image.Image, tmp: str, out_format: str, save_kwargs: dict) -> None:
    """Save a single frame (handling JPEG's lack of transparency)."""
    if out_format == "JPEG" and img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGB")  # JPEG has no transparency
    if out_format == "BMP" and img.mode == "RGBA":
        _save_bmp_alpha(img, tmp)
        return
    if out_format == "GIF" and img.mode == "RGBA":
        exact = _gif_exact_palette(img)  # else the encoder's own lossy reduction
        if exact is not None:
            img, index = exact
            if index is not None:
                save_kwargs = dict(save_kwargs, transparency=index)
    img.save(tmp, format=out_format, **save_kwargs)


def _orientation_turn(im: Image.Image):
    """The transpose that shows a photo upright per its EXIF Orientation, or None.

    The tag is removed with the rest of the metadata, so the pixels are turned instead.
    Only formats whose decoder leaves the turn to the viewer: Pillow already turns a TIFF
    while decoding it (and Pillow 9.5 still reports the tag afterwards). An AVIF (e.g. one
    named .jpg) has its rotation box reported as the Orientation by Pillow's AVIF plugin, its
    pixels as stored; pillow_heif turns a HEIF itself. The pillow_avif plugin of
    AUTOMATIC1111 reports only a rotation in the AVIF's EXIF, not the rotation box: such an
    AVIF is cleaned as it is stored. A JPEG XL (one with another name) made losslessly from a
    JPEG is read as that JPEG, its pixels as stored (im.jpeg); the decoder turns any other one.
    """
    if (im.format not in ("JPEG", "MPO", "PNG", "WEBP", "AVIF")
            and not (im.format == "JXL" and getattr(im, "jpeg", False))):
        return None
    try:
        t = getattr(Image, "Transpose", Image)  # Image.Transpose: Pillow >= 9.1
        return {2: t.FLIP_LEFT_RIGHT, 3: t.ROTATE_180, 4: t.FLIP_TOP_BOTTOM, 5: t.TRANSPOSE,
                6: t.ROTATE_270, 7: t.TRANSVERSE, 8: t.ROTATE_90}.get(im.getexif().get(0x0112))
    except Exception:
        return None


# Linux/macOS: files have permission bits (Windows only a read-only flag, which must not be
# copied onto a temporary file).
_POSIX = os.name == "posix"

# Start of the name of every temporary file (".metadata-removal-1a2b3c4d.png.tmp"): one left
# behind when the web UI is killed while a file is written says what made it, and its ".tmp"
# end keeps it out of the image lists (Batch from Directory, the Image Browser). In a folder so
# deep that Windows would not open that name, a short one is used (".1a2b.tmp" or "a.tmp", see
# _mkstemp).
_TMP_PREFIX = ".metadata-removal-"
_TMP_LETTERS = "0123456789abcdefghijklmnopqrstuvwxyz"


def _too_long(path: str) -> bool:
    """True for a path that Windows opens only with its long paths on (off by default): 260
    characters or more, counted as Windows does (an emoji is two)."""
    return os.name == "nt" and _name_units(os.path.abspath(path)) > 259


def _make_folder(folder: str) -> None:
    """os.makedirs(folder, exist_ok=True), also for a folder of 248 characters or more, which Windows
    makes with long paths off (the default) only when it is named as \\\\?\\D:\\...: a clean file in
    it can still have a path that every program opens. Only the folder is named so, never a file."""
    full = os.path.abspath(folder)
    if os.name == "nt" and _name_units(full) > 247 and not full.startswith(("\\\\?\\", "\\\\.\\")):
        folder = "\\\\?\\UNC" + full[1:] if full.startswith("\\\\") else "\\\\?\\" + full
    os.makedirs(folder, exist_ok=True)


def _mkstemp(folder: str, suffix: str):
    """Like tempfile.mkstemp, (fd, path), but the file gets the permissions of a normal new file
    (0o666 less the umask, as the web UI's own saves) instead of 0o600: an image it replaces
    stays readable to other users and services (a web server, a shared group).
    On Windows with long paths off (the default) no path of 260 characters or more opens: where
    the usual name would pass that limit a short one is used, as an image's own name may still
    fit there. The shortest is as long as the shortest image name ("a.png"): it always fits
    where the clean file does."""
    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    for _ in range(100):
        path = os.path.join(folder, f"{_TMP_PREFIX}{os.urandom(4).hex()}{suffix}")
        if _too_long(path):
            # Another suffix (a video's) is the extension ffmpeg picks the container from: kept.
            end = ".tmp" if suffix.endswith(".tmp") else suffix
            path = os.path.join(folder, f".{os.urandom(2).hex()}{end}")
            shortest = os.path.join(folder, f"{_TMP_LETTERS[os.urandom(1)[0] % len(_TMP_LETTERS)]}{end}")
            if _too_long(path) and not _too_long(shortest):  # a folder of 250 to 253 characters
                path = shortest
        try:
            return os.open(path, flags, 0o666), path
        except FileExistsError:
            continue
    raise FileExistsError(f"no free temporary file name in {folder}")


# Windows permissions (an access list, handled as the bytes of a security descriptor). This one
# gives full control to the owner of the file and nothing to anyone else.
_OWNER_ONLY = (struct.pack("<BBHIIII", 1, 0, 0x9004, 0, 0, 0, 20) + struct.pack("<BBHHH", 2, 0, 28, 1, 0)
               + struct.pack("<BBHI", 0, 0, 20, 0x1F01FF) + b"\1\1\0\0\0\0\0\3\4\0\0\0")
_PERMISSIONS_ERROR = "Windows does not let the clean file have the permissions of the original, which is left as it is"


def _get_permissions(path: str):
    """The permissions of a file on Windows, or None when they cannot be read."""
    try:
        import ctypes
        buf, size = ctypes.create_string_buffer(1 << 17), ctypes.c_ulong()
        # 4: DACL_SECURITY_INFORMATION, who can do what (not the owner, nor the auditing).
        if ctypes.WinDLL("advapi32").GetFileSecurityW(path, 4, buf, len(buf), ctypes.byref(size)):
            return buf.raw[:size.value]
    except Exception:
        pass
    return None


def _set_permissions(path: str, permissions: bytes) -> bool:
    """Give a file the permissions read by _get_permissions; False when Windows refuses."""
    try:
        import ctypes
        flags = int.from_bytes(permissions[2:4], "little")
        if flags & 0x400:  # inherited entries stay marked as such only when this is asked for
            permissions = permissions[:2] + (flags | 0x100).to_bytes(2, "little") + permissions[4:]
        return bool(ctypes.WinDLL("advapi32").SetFileSecurityW(path, 4, permissions))
    except Exception:
        return False


def _other_permissions(tmp: str, dst: str):
    """Windows: the permissions of the file dst that tmp is about to replace when they are not
    those tmp has, else None (also on Linux/macOS and on a drive without permissions, e.g. exFAT).
    Raises OSError when they cannot be read: the file would silently get those of its folder."""
    if _POSIX or not os.path.isfile(dst):
        return None
    new = _get_permissions(tmp)
    if new is None:  # not even those of a file made here
        return None
    old = _get_permissions(dst)
    if old is None:
        raise OSError(_PERMISSIONS_ERROR)
    # 0x1000: inheritance is off; the other flags of the list say nothing about who has access.
    return None if old[4:] == new[4:] and not (old[3] ^ new[3]) & 0x10 else old


def _new_file(path: str, permissions: bytes) -> bool:
    """Windows: make an empty file that has these permissions, and only them, from the start."""
    try:
        import ctypes

        class Attributes(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("permissions", ctypes.c_char_p), ("inherit", ctypes.c_int)]
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.CreateFileW.restype = ctypes.c_void_p
        # 0x10: nothing is added from the folder. 1<<30: open to write; 1: only if there is none.
        permissions = permissions[:3] + bytes([permissions[3] | 0x10]) + permissions[4:]
        attributes = Attributes(ctypes.sizeof(Attributes), permissions, 0)
        handle = kernel32.CreateFileW(path, 1 << 30, 0, ctypes.byref(attributes), 1, 0x80, None)
        if handle in (None, ctypes.c_void_p(-1).value):
            return False
        kernel32.CloseHandle(ctypes.c_void_p(handle))
        return True
    except Exception:
        return False


def _protect_tmp(tmp: str, dst: str) -> None:
    """Windows: when the file dst that tmp (still empty) will replace has permissions of its own,
    make tmp again, so that only its owner has access to it while it is written: whoever opened the
    first one, which had those of the folder, would go on reading it if they were only changed.
    _replace then gives it those of dst, which may not let it be written or deleted; it has them
    at once where its owner cannot write it (a network drive with other owners)."""
    other = _other_permissions(tmp, dst)
    if other is None:
        return
    for permissions in (_OWNER_ONLY, other):
        os.remove(tmp)
        if not _new_file(tmp, permissions):
            break
        try:
            open(tmp, "r+b").close()
            return
        except OSError:
            pass
    raise OSError(_PERMISSIONS_ERROR)


def _replace(tmp: str, dst: str) -> None:
    """os.replace(tmp, dst), where a file that is replaced keeps its permissions. On Windows, if
    they cannot be kept it is not replaced (OSError): others could then open a private image."""
    if _POSIX and os.path.isfile(dst):
        try:
            shutil.copymode(dst, tmp)
        except OSError:
            pass  # e.g. a filesystem without permission bits: the file is still cleaned
    other = _other_permissions(tmp, dst)
    if other is None:
        os.replace(tmp, dst)
        return
    if not _set_permissions(tmp, other):
        raise OSError(_PERMISSIONS_ERROR)
    try:
        os.replace(tmp, dst)
    except OSError:
        _set_permissions(tmp, _OWNER_ONLY)  # those of dst may not let the caller delete tmp
        raise


def _keep_file_dates(tmp: str, st) -> None:
    """Give the temporary file that replaces a file (st: its os.stat) that file's access and
    modification times and, on Windows, its Hidden flag: a cleaned image keeps its date (e.g.
    its place in a gallery sorted by date). Best effort: never makes the cleaning fail."""
    try:
        os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
    except OSError:
        pass
    if getattr(st, "st_file_attributes", 0) & 0x2:  # FILE_ATTRIBUTE_HIDDEN (Windows only)
        try:
            import ctypes
            attrs = (os.stat(tmp).st_file_attributes & ~0x80) | 0x2  # 0x80 "normal": no other flag
            ctypes.windll.kernel32.SetFileAttributesW(tmp, attrs)
        except Exception:
            pass


def strip_file(src_path: str, dst_path: str, ext: str = None) -> bool:
    """Read src_path, remove every metadata field and write to dst_path.

    Writes to a temporary file first and then replaces it, so an interruption
    never leaves a corrupted file in place of the original.
    Animated images (GIF/WEBP/APNG) keep all frames, timings and the loop (an APNG or WebP
    the encoder cannot write raises, as does one whose transparency changes where its colours
    do not under Pillow 9.5, whose APNG writer would lose that change; a GIF falls back to one
    clean frame, but raises when the disk or the memory is full); a GIF frame that goes past the
    canvas is cropped to it, as a browser shows it;
    for PNG the rewrite is lossless. A multi-page TIFF keeps every page; a 16-bit colour TIFF
    raises ValueError (Pillow reads it with 8 bits per sample), and so do one with a channel that
    Pillow does not read (see _tiff_channel_lost), one that holds a thumbnail with the photo
    behind it (see _tiff_photo_lost), a grey one whose values would change sign (see
    _tiff_sign_lost), an RLE-compressed BMP that Pillow 9.5 misreads (see _bmp_rle_misread) and a
    TIFF that mixes float
    pages whose zero is white with pages it cannot be written with, and every Photoshop file, under
    any name (see _open_image). So does a file with pictures of different sizes (a HEIC one
    with several photos, under another name), unless it becomes a TIFF: the frames of an animation
    have one size. The file keeps
    its real format, also when its name says otherwise (e.g. a PNG named .jpg; for a format
    not written here see `kind` below). A file rewritten in place keeps its dates; one moved,
    deleted, changed or replaced meanwhile raises OSError and is not written back. ext: the
    extension dst_path stands for, when it is a temporary name (default: its own).
    Returns False when the file is left as it is: cleaned in place, a JPEG or WebP that holds
    nothing but the image (as written here) is not encoded again, which would only lose detail
    (except on a drive that reports no file ids: only they are trusted to tell it is cleaned in
    place). Text placed where its image data ends counts as more than the image (it is then
    encoded again) when it ends with 16 printable ASCII characters; other text there and text
    hidden elsewhere inside the image data stays (see _bare_jpeg_or_webp).
    A 16-bit animated PNG raises ValueError (its frames would be rebuilt with 8 bits per sample).
    """
    ext = (ext or os.path.splitext(dst_path)[1]).lower()
    try:  # the same file (in place, or through a link): its dates are given back (_keep_file_dates)
        st = os.stat(src_path)
        # A drive that reports no file ids (st_ino 0, e.g. some network or cloud drives) makes
        # any two of its files compare as one: there only the same path counts, links resolved (a
        # file symlink rewritten in overwrite mode is src, the file it points to is dst).
        in_place = (os.path.samestat(st, os.stat(dst_path)) if st.st_ino else
                    os.path.normcase(os.path.realpath(src_path)) == os.path.normcase(os.path.realpath(dst_path)))
    except OSError:
        st, in_place = None, False
    # Not encoded again only where file ids tell it is the same file (on a drive without them it
    # is rewritten as any other).
    if in_place and st.st_ino and _bare_jpeg_or_webp(src_path):
        return False
    text_free = _png_without_huge_text(src_path)  # None for almost every file
    source = open(src_path, "rb") if text_free is None else io.BytesIO(text_free)
    with _open_image(source, src_path, photoshop=False) as im:
        _check_bomb(im.size)  # refuse oversized images (anti decompression-bomb)
        if im.format not in _FORMAT_EXT and ext not in SUPPORTED_EXTS:
            # Only through a file symlink (overwrite mode) to e.g. an AVIF, HEIC or TGA file: it
            # is not rewritten in another format under its own name.
            raise OSError(f"{os.path.basename(dst_path)} {_FORMAT_ERROR} "
                          f"({im.format or 'unknown'}): left as it is")
        for tile in getattr(im, "tile", None) or ():  # (decoder, box, offset, args), until loaded
            if tile[0] == "bmp_rle" and not _bmp_rle_reader_ok() and _bmp_rle_misread(src_path, tile[2], tile[3][1]):
                raise ValueError(_BMP_RLE_ERROR)
        im.load()
        src_format = im.format
        # Written in its real format: converting a mislabeled file by its name would drop
        # its transparency or animation. A format not written here (e.g. an AVIF, HEIC or ICO
        # named .jpg) follows the name, or becomes a PNG where that format would drop them.
        kind = _FORMAT_EXT.get(src_format)
        if kind is None:
            # Transparent pixels, not only an alpha channel: one that is 255 everywhere (e.g. a
            # 32-bit TGA or ICO) loses nothing in a JPEG, and as a PNG it would be several times the size.
            see_through = "transparency" in im.info or (
                im.mode in ("RGBA", "LA", "PA") and im.getchannel("A").getextrema()[0] < 255)
            animated = getattr(im, "n_frames", 1) > 1
            # A GIF keeps only fully see-through or fully opaque pixels: half-transparent ones
            # (e.g. the soft edge of an AVIF sticker named .gif) would become opaque. Every frame
            # of an animation is looked at: a fade can start from an opaque one.
            soft = False
            if ext == ".gif":
                count = getattr(im, "n_frames", 1) if animated else 1
                budget = _MAX_ANIM_TOTAL_PIXELS
                for i in range(count if count <= _MAX_FRAMES else 0):  # more are refused below
                    if count > 1:  # a still image is not moved
                        im.seek(i)
                    budget -= im.size[0] * im.size[1]
                    if count > 1 and budget < 0:  # refused below too (_clean_frames)
                        break
                    alpha = (im if im.mode in ("RGBA", "LA", "PA") else im.convert("RGBA")
                             if isinstance(im.info.get("transparency"), bytes) else None)  # a palette's tRNS
                    if alpha is not None and any(alpha.getchannel("A").histogram()[1:255]):
                        soft = True
                        break
                if count > 1:
                    im.seek(0)
            kind = ".png" if ((see_through and ext in _JPEG_EXTS) or soft
                              or (animated and ext in _JPEG_EXTS + (".bmp",))) else ext
        # A JPEG keeps its own quantization tables and subsampling (no added loss from a
        # different quality) and its progressive layout.
        qtables = getattr(im, "quantization", None) if src_format in ("JPEG", "MPO") else None
        used = [c[3] for c in getattr(im, "layer", None) or []]  # the table number of each component
        if qtables and used and all(n in qtables for n in used):
            # Pillow gives its writer's tables to the components in order, the last one also to
            # the components left: listed as the components use them, whatever their numbers.
            while len(used) > 1 and qtables[used[-1]] == qtables[used[-2]]:
                used.pop()
            qtables = {i: qtables[n] for i, n in enumerate(used)}
        sampling = _jpeg_sampling(im) if qtables else -1
        progressive = bool(qtables) and bool(im.info.get("progressive") or im.info.get("progression"))
        # An MPO (phone JPEG with a second MPF image) is written as its primary image only.
        is_anim = (src_format != "MPO" and getattr(im, "is_animated", False)
                   and getattr(im, "n_frames", 1) > 1)
        if is_anim:
            if src_format == "PNG" and (_png16_colour(src_path) or _png_grey_depth(src_path) == 16):
                raise ValueError(_APNG_DEEP_ERROR)  # the frames are rebuilt as 8-bit RGBA
            loop = im.info.get("loop")  # None: a GIF without a loop block plays once
            if loop is None and src_format == "GIF":  # a loop block Pillow does not read (see _gif_walk)
                loop = _gif_walk(src_path)[1]
            elif loop is None and src_format not in _FORMAT_EXT:
                # An AVIF or HEIF sequence (e.g. named .gif): Pillow does not tell how often it
                # repeats. For ever, as a PNG or WebP without a number does.
                loop = 0
            # APNG whose still (IDAT) image is not part of the animation: read at frame 0.
            hidden_default = bool(im.info.get("default_image"))
            # A 1/2/4-bit grey APNG's colour key, scaled as in a still image below (0/255 for
            # 1 bit too: the frames become RGBA).
            key = im.info.get("transparency")
            depth = _png_grey_depth(src_path) if src_format == "PNG" and isinstance(key, int) else 0
            top = (1 << depth) - 1
            grey_key = (key & top) * (255 // top) if depth in (1, 2, 4) else None
            frames, durations = _clean_frames(im, keep_mode=kind in (".tiff", ".tif"), grey_key=grey_key,
                                              apng=src_format == "PNG")
            # The photos of a HEIC file (Forge Neo) count as frames, each with its own size: the
            # encoders crop those larger than the first one. A TIFF keeps each page's size.
            if kind not in (".tiff", ".tif") and len({f.size for f in frames}) > 1:
                if src_format not in _FORMAT_EXT:
                    raise ValueError(_FRAME_SIZES_ERROR)
                # A GIF: from a frame that goes past the canvas on, Pillow 13 enlarges the image.
                size = frames[0].size
                frames = [f if f.size == size else f.crop((0, 0) + size) for f in frames]
        else:
            if src_format == "TIFF" and _tiff_photo_lost(im):
                raise ValueError(_TIFF_PHOTO_ERROR)
            if src_format == "TIFF" and _tiff_depth_lost(im):
                raise ValueError(_TIFF_DEEP_ERROR)
            if src_format == "TIFF" and _tiff_channel_lost(im):
                raise ValueError(_TIFF_CHANNEL_ERROR)
            if src_format == "TIFF" and _tiff_sign_lost(im):
                raise ValueError(_TIFF_SIGN_ERROR)
            clean = _clean_page(im)
            key = clean.info.get("transparency")
            depth = _png_grey_depth(src_path) if src_format == "PNG" and isinstance(key, int) else 0
            if depth in (1, 2, 4):
                # Pillow holds 1/2/4-bit grey as 8-bit values (0/255 in mode "1") but keeps the
                # colour key as stored: scaled like the pixels, it still marks the same ones.
                top = (1 << depth) - 1
                clean.info["transparency"] = (key & top) * (1 if clean.mode == "1" else 255 // top)
            turn = _orientation_turn(im)
            if turn is not None:
                clean = clean.transpose(turn)
                t = getattr(Image, "Transpose", Image)
                quarter = turn in (t.TRANSPOSE, t.ROTATE_270, t.TRANSVERSE, t.ROTATE_90)
                if quarter and qtables:
                    # Each table weighs the across and down detail of an 8x8 block (in natural
                    # order): turned with the pixels, the same detail keeps the same weight.
                    qtables = {k: [v[(i % 8) * 8 + i // 8] for i in range(64)]
                               for k, v in qtables.items()}
                if sampling == 1 and quarter:
                    # 4:2:2 turned a quarter: kept, it would also halve the colour detail the
                    # source keeps whole (along its height). 4:4:4 keeps every colour sample.
                    sampling = 0
    # Pillow memory-maps uncompressed sources (8-bit BMP, raw TIFF) opened by name, and a mapping
    # would block the in-place os.replace below on Windows: read through a file object, nothing
    # is mapped, and close() releases the source at once. The frames and the clean image are
    # copies. (Not inside the block: Pillow 9.5 then fails.)
    im.close()

    if kind in _JPEG_EXTS:
        out_format, save_kwargs = "JPEG", {"quality": 95}
        if qtables:
            # Huffman tables made for the image (as in most photos): only how the same values
            # are stored changes, the pixels are those of a plain save, the size stays about
            # the source's.
            save_kwargs = {"qtables": qtables, "optimize": True}
            if sampling != -1:
                save_kwargs["subsampling"] = sampling
            if progressive:
                save_kwargs["progressive"] = True
    elif kind == ".webp":
        out_format, save_kwargs = "WEBP", {"quality": 95, "method": 6}
        if src_format == "WEBP" and _webp_is_lossless(src_path):
            # Lossless stays lossless; "exact" keeps the colour of fully transparent pixels.
            save_kwargs = {"lossless": True, "method": 4, "exact": True}
    elif kind in (".tiff", ".tif"):
        out_format, save_kwargs = "TIFF", {"compression": "tiff_lzw"}  # lossless, avoids huge TIFFs
        tiff_pages = frames if is_anim else [clean]
        if any(f.info.get("zero_is_white") for f in tiff_pages):
            # Written for every page of the file: Pillow turns the values of 1 and 8-bit pages to
            # match, not those of the other kinds.
            if not all(f.info.get("zero_is_white") or f.mode in ("1", "L") for f in tiff_pages):
                raise ValueError(_TIFF_WHITE_ERROR)
            save_kwargs["tiffinfo"] = {262: 0}
    elif kind == ".bmp":
        out_format, save_kwargs = "BMP", {}
    elif kind == ".gif":
        out_format, save_kwargs = "GIF", {}
    else:
        out_format, save_kwargs = "PNG", {"optimize": True}
    # 16-bit colour PNG: rewritten at chunk level (Pillow would keep only 8 bits per sample).
    png16 = _png16_colour(src_path) if out_format == src_format == "PNG" and not is_anim else None

    dst_dir = os.path.dirname(dst_path) or "."
    os.makedirs(dst_dir, exist_ok=True)

    fd, tmp = _mkstemp(dst_dir, (ext or ".png") + ".tmp")  # the format is always given to save()
    os.close(fd)
    try:
        _protect_tmp(tmp, dst_path)
        if is_anim and out_format == "TIFF":
            # Every page; no single-page fallback: an error keeps the original untouched.
            frames[0].save(tmp, format=out_format, save_all=True, append_images=frames[1:],
                           **save_kwargs)
        elif is_anim and out_format in _ANIMATION_FORMATS:
            # GIF: opaque frames reach the encoder as RGB, so up to 256 colours per frame
            # are kept exactly (RGBA is re-quantized with a lossy octree).
            gif_opaque = out_format == "GIF" and all(
                f.getchannel("A").getextrema()[0] == 255 for f in frames)
            if gif_opaque:
                for i, f in enumerate(frames):
                    frames[i] = f.convert("RGB")
            anim_kwargs = dict(save_kwargs)
            anim_kwargs.update(save_all=True, append_images=frames[1:], duration=durations)
            first_frame = frames[0]
            if out_format == "GIF" and not gif_opaque and len(frames) > 1:
                # Pillow 9.5 (e.g. on AUTOMATIC1111) would drop opaque pixels of the colour it
                # gives see-through ones (a black outline) and merge a frame that changes only in
                # transparency (blinking black text) into the one before. Pillow 12 would reduce
                # the colours of RGBA frames (200 shades became 13) and give an opaque frame no
                # see-through entry: a viewer that clears a frame to the background colour (Pillow
                # itself, so also a second cleaning) shows the see-through areas of the later
                # frames as opaque.
                try:
                    keyed = _gif_keyed_frames(frames)
                except MemoryError:
                    raise
                except Exception:  # e.g. a Pillow older than 9.1 (no RGBA palettes): written as before
                    keyed = None
                if keyed:
                    first_frame = keyed[0]
                    anim_kwargs.update(append_images=keyed[1:], optimize=False)
            if loop is not None:  # left out, not None: Pillow 9.5 cannot write loop=None
                anim_kwargs["loop"] = loop
            if out_format == "GIF":
                # Disposal as a SCALAR: frames are already complete (full-frame) and a
                # LIST crashes the encoder when Pillow collapses to a single frame those
                # that became identical after cleaning. An opaque frame covers the previous
                # one, so it is not disposed (1): the encoder then stores only what changed.
                anim_kwargs["disposal"] = 1 if gif_opaque else 2
            elif out_format == "PNG" and hidden_default:
                # frames[0] stays the hidden still image; Pillow then times the appended frames only.
                anim_kwargs.update(default_image=True, duration=durations[1:])
            if (out_format == "PNG" and not _apng_writer_sees_alpha()
                    and _apng_alpha_lost(frames, 1 if hidden_default else 0)):
                # Not flattened in silence (a fade would become one still frame): as for an
                # error of the writer, the original stays untouched.
                raise ValueError(_APNG_ALPHA_ERROR)
            try:
                first_frame.save(tmp, format=out_format, **anim_kwargs)
            except Exception as exc:
                # Robust fallback for a GIF only: if the GIF encoder still fails, save a single
                # CLEAN frame (what matters is removing the metadata). An APNG or WebP (e.g. an
                # APNG frame of 65.5 s or more, which Pillow 9.5 cannot write) is not flattened
                # in silence: the error keeps the original untouched, as for a TIFF. So does a full
                # disk (as any error of the system, it has an errno) or memory, also for a GIF: the
                # encoder can write that animation once there is room again.
                if (out_format == "PNG" and isinstance(exc, struct.error)
                        and sum((d or 0) for d in (durations[1:] if hidden_default else durations)) > 65535):
                    # Pillow 9.5 stores an APNG delay in 16 bits of milliseconds, after merging
                    # identical frames in a row into one (their delays add up): its own message
                    # ("'H' format requires 0 <= number <= 65535") says nothing to the user.
                    raise ValueError(_APNG_DURATION_ERROR) from None
                if out_format != "GIF" or isinstance(exc, MemoryError) or getattr(exc, "errno", None):
                    raise
                _save_static(frames[0], tmp, out_format, save_kwargs)
            if out_format == "WEBP" and any(f.getchannel("A").getextrema()[0] < 255 for f in frames):
                _webp_flag_alpha(tmp)  # the frames are RGBA: see-through pixels stay see-through
        elif png16:
            _save_png16(src_path, tmp, png16)
        else:
            try:
                _save_static(frames[0] if is_anim else clean, tmp, out_format, save_kwargs)
            except OSError:
                # An optimized or progressive JPEG is encoded in one buffer of about 2 bytes per
                # pixel: a bigger one (e.g. pure noise at quality 100) is written as a plain
                # baseline JPEG with the standard tables.
                if out_format != "JPEG" or not save_kwargs.pop("optimize", False):
                    raise
                save_kwargs.pop("progressive", None)
                _save_static(frames[0] if is_anim else clean, tmp, out_format, save_kwargs)
        if os.path.getsize(tmp) <= 0:
            raise OSError("the cleaned file is unexpectedly empty (0 bytes)")
        if in_place:
            # The source was closed before the encoding, so it can be moved or deleted meanwhile
            # (e.g. with the Image Browser's own buttons): not written back at its old path. Nor
            # over a new version saved meanwhile (e.g. by a photo editor).
            if not os.path.isfile(dst_path):
                raise OSError(_GONE_ERROR)
            now = os.stat(dst_path)
            if (now.st_mtime_ns, now.st_size) != (st.st_mtime_ns, st.st_size):
                raise OSError(_CHANGED_ERROR)
            _keep_file_dates(tmp, st)
        _replace(tmp, dst_path)  # atomic replacement
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return True


# "Stealth" infotext: a prompt hidden in the lowest bit of the pixel values (NovelAI images, the
# sd-webui-stealth-pnginfo extension, some Forge versions), column by column after a 15-byte
# signature: one bit per pixel in the alpha value, or three in R, G and B.
_STEALTH_ALPHA = (b"stealth_pnginfo", b"stealth_pngcomp")
_STEALTH_RGB = (b"stealth_rgbinfo", b"stealth_rgbcomp")


def _has_stealth_infotext(im: Image.Image) -> bool:
    """True if the pixels start with a stealth infotext. The rewrite keeps the pixels exactly,
    so it keeps such a prompt too: it can only be reported. Reads the first 120 pixels (the
    image library decodes the whole image for them: never one over _pixel_cap, which no cleaning
    accepts, so a crafted file cannot exhaust memory here)."""
    try:
        if im.format in ("JPEG", "MPO"):
            return False  # lossy: the lowest bits do not survive
        w, h = im.size
        if w * h < 40 or w * h > _pixel_cap():
            return False
        region = im.crop((0, 0, min(w, -(-120 // h)), h)).convert("RGBA")
        cols, data = region.size[0], region.tobytes()

        def signature(pixels, bands):  # 15 bytes from those lowest bits, column by column
            bits = [data[4 * ((i % h) * cols + i // h) + b] & 1 for i in range(pixels) for b in bands]
            return bytes(int("".join(map(str, bits[k:k + 8])), 2) for k in range(0, 120, 8))

        return (signature(40, (0, 1, 2)) in _STEALTH_RGB
                or (w * h >= 120 and signature(120, (3,)) in _STEALTH_ALPHA))
    except Exception:
        return False


def _stealth_in_file(path: str) -> bool:
    """_has_stealth_infotext for an image file (its first frame)."""
    try:
        with _open_image(path) as im:
            return _has_stealth_infotext(im)
    except Exception:
        return False


def _residual_metadata(path: str):
    """Reopen the file and return the metadata keys still present (best-effort
    check): PNG text, known info keys, EXIF, typical TIFF tags and a stealth infotext. An image
    over _pixel_cap (refused by every cleaning) is not decoded: only what the image library reads
    when it opens the file is looked at (a PNG's text after its pixels, EXIF and a stealth
    infotext need the image decoded). One held inside a file that declares a small size is refused
    (see _open_image): [], or for a GIF its blocks (_gif_extra_blocks)."""
    try:
        with _open_image(path) as im:
            big = (im.size[0] or 0) * (im.size[1] or 0) > _pixel_cap()
            info = dict(im.info)
            text = {} if big else dict(getattr(im, "text", {}) or {})
            leftovers = list(text.keys())
            for key in _LEAK_KEYS:
                if key in info and key not in leftovers:
                    leftovers.append(key)
            try:
                # For TIFF the main IFD holds STRUCTURAL tags (dimensions,
                # compression, ...): those are not metadata. So we exclude TIFF from
                # this check; its real metadata is checked on tag_v2 below.
                if (not big and getattr(im, "format", None) != "TIFF" and len(im.getexif())
                        and "exif" not in leftovers):
                    leftovers.append("exif")
            except Exception:
                pass
            tagv2 = getattr(im, "tag_v2", None)
            if tagv2:
                # 270 ImageDescription, 305 Software, 315 Artist, 33432 Copyright,
                # 700 XMP, 33723 IPTC, 37510 UserComment.
                for t in (270, 305, 315, 33432, 700, 33723, 37510):
                    if t in tagv2:
                        leftovers.append(f"tiff:{t}")
    except _TooLarge:
        return _gif_extra_blocks(path)  # [] unless it is a GIF
    except Exception:
        return []
    if not big and _stealth_in_file(path):
        leftovers.append("stealth infotext (in the pixels)")
    return leftovers


# The chunks strip_file writes into a PNG (an APNG's too): any other one is removed by a cleaning.
_PNG_IMAGE_CHUNKS = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND", b"acTL", b"fcTL", b"fdAT"}


def _png_text_keys(path: str):
    """The keys of the text chunks of a PNG file ("exif" for an EXIF chunk), also after the
    pixels, read from its list of chunks: nothing is decoded. Every other chunk a cleaning
    removes (e.g. C2PA "caBX", an ICC profile "iCCP") is named "png:<type>", and anything after
    the image's end (IEND), where Pillow stops reading (chunks or other bytes), "png:after end".
    So are an IHDR longer than its 13 bytes, a tRNS longer than its colour type needs (2 bytes
    for grey, 6 for RGB, one per palette entry; none with an alpha channel), a PLTE outside
    a palette image or, in one, longer than the whole entries its bit depth allows (2 ** bit
    depth, at most 256, of 3 bytes each), and an APNG's acTL longer than 8 bytes or fcTL longer
    than 26: Pillow reads only those bytes, the rest (e.g. a prompt) is dropped."""
    keys = []
    try:
        with open(path, "rb") as fh:
            if fh.read(8) != _PNG_SIGNATURE:
                return keys
            pos, ctype, depth, colours = 8, None, 8, None
            while True:
                head = fh.read(8)
                if len(head) < 8:
                    break
                length, kind = struct.unpack(">I4s", head)
                if kind == b"IHDR":
                    header = fh.read(13)
                    ctype = header[9] if len(header) == 13 else None
                    depth = header[8] if len(header) == 13 and header[8] < 9 else 8
                    if length > 13:
                        keys.append("png:IHDR")
                elif kind == b"PLTE":
                    colours = length // 3
                    if ctype is not None and ctype != 3:  # a suggested palette, not part of the image
                        keys.append("png:PLTE")
                    elif ctype == 3 and (length % 3 or colours > min(256, 1 << depth)):
                        keys.append("png:PLTE")  # more than whole entries the bit depth allows
                elif (kind == b"acTL" and length > 8) or (kind == b"fcTL" and length > 26):
                    keys.append("png:" + kind.decode("latin-1"))  # an APNG control chunk with bytes after its own
                elif kind == b"tRNS":
                    need = {0: 2, 2: 6, 3: colours}.get(ctype, 0)
                    if ctype is not None and need is not None and length > need:
                        keys.append("png:tRNS")
                elif kind in (b"tEXt", b"zTXt", b"iTXt"):
                    keys.append(fh.read(min(length, 80)).partition(b"\0")[0].decode("latin-1"))
                elif kind == b"eXIf":
                    keys.append("exif")
                elif kind == b"IEND":
                    fh.seek(pos + 12 + length)
                    if fh.read(1):
                        keys.append("png:after end")
                    break
                elif kind not in _PNG_IMAGE_CHUNKS:
                    keys.append("png:" + kind.decode("latin-1"))
                pos += 12 + length
                fh.seek(pos)
    except (OSError, ValueError):
        pass
    return keys


def _removable_metadata(path: str):
    """The metadata a new cleaning of the file would remove, found without decoding the image
    (quick enough for every clean copy of a folder, checked before its progress bar starts): what
    Pillow reads when it opens the file (also an ICC profile); for a PNG every chunk besides the
    image's own ones, also after the pixels (text, EXIF, C2PA, ...), the bytes of IHDR, PLTE,
    tRNS, acTL and fcTL the image does not use (see _png_text_keys), and anything after its end;
    for a JPEG or WebP every segment or chunk besides the image and its JFIF or Adobe header (also
    those Pillow keeps out of its info: IPTC, C2PA, and XMP on Pillow 9.5) and any data after the
    image's end; for a GIF every comment, text or application block (the loop count aside) and
    any data after its end; for a BMP any data after the size its header gives; for a TIFF, on
    every page, the tags in _TIFF_META_TAGS (text such as the description, document and page
    names or the Windows XP comment, XMP, IPTC, Photoshop, ICC, EXIF and GPS blocks). Other TIFF
    tags are not looked at, nor text hidden inside the image data itself (see
    _bare_jpeg_or_webp), nor a prompt hidden in the pixels: cleaning cannot remove that. A file in
    a format strip_file does not write (e.g. a PSD or ICO named .png) always counts as one to
    clean: it is no copy made here, and Pillow does not tell all it holds (e.g. a PSD's XMP). None
    when the file cannot be read (unknown, never "nothing to remove"), unless it is a PNG with
    text chunks (e.g. one Pillow refuses to open: a huge compressed text, a damaged chunk), and
    for a file _open_image refuses (e.g. an icon that holds an image over _pixel_cap)."""
    try:
        with _open_image(path) as im:
            leftovers = [key for key in _LEAK_KEYS + ("icc_profile",) if key in im.info]
            if im.format not in _FORMAT_EXT:
                leftovers.append(f"format:{im.format}")
            if im.format == "PNG":
                leftovers += [key for key in _png_text_keys(path) if key not in leftovers]
            for app, data in getattr(im, "applist", None) or ():  # a JPEG (strip_file writes only the header)
                if not (app == "APP0" and data[:5] == b"JFIF\x00" or app == "APP14" and data[:5] == b"Adobe"):
                    leftovers.append(f"jpeg:{app}")
            if im.format in ("JPEG", "WEBP") and not leftovers and not _bare_jpeg_or_webp(path, text=False):
                leftovers.append(f"{im.format.lower()}:extra data")  # e.g. data after the image's end
            if im.format == "GIF":
                leftovers += [key for key in _gif_extra_blocks(path) if key not in leftovers]
            elif im.format == "BMP" and _bmp_after_end(path):
                leftovers.append("bmp:after end")
            if getattr(im, "tag_v2", None) is not None:  # a TIFF: each page has its own tags
                for page in range(min(getattr(im, "n_frames", 1), _MAX_FRAMES)):
                    im.seek(page)  # reads the page's tags only
                    leftovers += [f"tiff:{t}" for t in _TIFF_META_TAGS
                                  if t in im.tag_v2 and f"tiff:{t}" not in leftovers]
    except Exception:
        return _png_text_keys(path) or None
    return leftovers


# TIFF tags that hold text or metadata blocks (strip_file writes none of them): 269 DocumentName,
# 270 ImageDescription, 271 Make, 272 Model, 285 PageName, 305 Software, 306 DateTime, 315 Artist,
# 316 HostComputer, 700 XMP, 33432 Copyright, 33723 IPTC, 34377 Photoshop, 34665 EXIF, 34675 ICC,
# 34853 GPS, 37510 UserComment, 37724 ImageSourceData (Photoshop layers), 40091-40095 the Windows
# XP title, comment, author, keywords and subject.
_TIFF_META_TAGS = (269, 270, 271, 272, 285, 305, 306, 315, 316, 700, 33432, 33723, 34377, 34665, 34675,
                   34853, 37510, 37724, 40091, 40092, 40093, 40094, 40095)


def _gif_extra_blocks(path: str):
    """What a cleaning removes from a GIF file, read from its list of blocks (nothing is decoded),
    also after the first frame, where Pillow does not read when it opens the file: a comment
    ("gif:comment"), a plain text block ("gif:text") or an application block other than the loop
    count ("gif:application", e.g. XMP), and anything that is not a block or comes after the end
    ("gif:extra data", "gif:after end")."""
    return _gif_walk(path)[0]


def _gif_walk(path: str):
    """(the keys of _gif_extra_blocks, the loop count of the first loop block or None). Pillow
    reads the loop count only from a NETSCAPE2.0 block before the first frame: a later one, or
    the ANIMEXTS1.0 variant, is read here."""
    keys, count = [], None
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return keys, count

    def table(flags):  # bytes of the colour table a descriptor's flags announce
        return 3 << ((flags & 7) + 1) if flags & 0x80 else 0

    def blocks_end(pos):  # past a series of data sub-blocks, ended by an empty one
        while data[pos]:
            pos += 1 + data[pos]
        return pos + 1

    try:
        if data[:3] != b"GIF":
            return keys, count
        pos = 13 + table(data[10])
        while True:
            kind = data[pos]
            if kind == 0x3B:  # the end
                if pos + 1 < len(data):
                    keys.append("gif:after end")
                break
            if kind == 0x2C:  # an image: its descriptor, colour table, LZW code size, data
                pos = blocks_end(pos + 10 + table(data[pos + 9]) + 1)
                continue
            if kind != 0x21:
                keys.append("gif:extra data")
                break
            label = data[pos + 1]
            if label == 0xFE:
                key = "gif:comment"
            elif label == 0x01:
                key = "gif:text"
            elif label == 0xFF:
                loop = data[pos + 2:pos + 14] in (b"\x0bNETSCAPE2.0", b"\x0bANIMEXTS1.0")
                key = None if loop else "gif:application"
                if loop and count is None and data[pos + 14] >= 3 and data[pos + 15] == 1:
                    count = int.from_bytes(data[pos + 16:pos + 18], "little")  # 0: endless
            else:
                key = None  # 0xF9: a frame's timing and transparency
            if key and key not in keys:
                keys.append(key)
            pos = blocks_end(pos + 2)
    except IndexError:  # cut short: there is nothing more to read
        pass
    return keys, count


def _bmp_after_end(path: str) -> bool:
    """True when a BMP file is longer than the size its header gives (e.g. a prompt added at the
    end)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(6)
            size = os.fstat(fh.fileno()).st_size
    except OSError:
        return False
    declared = int.from_bytes(head[2:6], "little")
    return head[:2] == b"BM" and 0 < declared < size


def _read_geninfo(path: str) -> str:
    """Read the parameters text (to refresh the Image Browser's info box)."""
    try:
        with _open_image(path) as im:
            return im.info.get("parameters", "") or ""
    except Exception:
        return ""


def _params_txt(image_path: str):
    """The <image name>.txt next to an image when it holds generation parameters (the web UI's
    "save_txt" file: its infotext always has a "Steps: " line, a training caption has not),
    else None. Only reported by the on-disk operations, never deleted: they did not create it."""
    txt = os.path.splitext(image_path)[0] + ".txt"
    try:
        with open(txt, encoding="utf8", errors="ignore") as fh:
            return txt if "Steps: " in fh.read(1 << 20) else None
    except OSError:
        return None


def _params_txts(src: str, dst: str) -> list:
    """The .txt files with generation parameters (see _params_txt) next to an image overwritten as
    src, each once: also the one next to dst, the image a file symlink src points to."""
    found = {_canon(txt): txt for txt in map(_params_txt, dict.fromkeys((dst, src))) if txt}
    return list(found.values())


def _has_other_names(path: str) -> bool:
    """True if the file has other names (hard links). Rewriting it in place gives only THIS name
    the clean file: the other names keep the old one, metadata included (it cannot be rewritten
    in place safely, the write would no longer be atomic), so it is reported."""
    try:
        return os.stat(path).st_nlink > 1
    except (OSError, AttributeError):
        return False


def _image_browser_forget(paths) -> None:
    """After an overwrite: make the Image Browser (images-browser extension) forget the old
    parameters of these files. It reads the parameters of each image it lists once and keeps them,
    in memory and in its database, for its EXIF keyword search and sorting: an image overwritten
    clean was still found by its old prompt. Its entries for them get its own value for an image
    without parameters, and their database rows are removed (after a restart it reads the files
    again). Best effort: nothing happens without that extension, and it never raises."""
    try:
        wanted = {_canon(p) for p in paths}
        names = {os.path.normcase(os.path.basename(p)) for p in paths}
        loaded = getattr(sys.modules.get("modules.script_loading"), "loaded_scripts", None) or {}
        for module in list(loaded.values()):
            cache, db = getattr(module, "exif_cache", None), getattr(module, "wib_db", None)
            if not isinstance(cache, dict) or not hasattr(db, "transaction"):
                continue
            # Its entries under any spelling of these paths (same name first: only those are resolved).
            keys = [k for k in list(cache) if isinstance(k, str)
                    and os.path.normcase(os.path.basename(k)) in names and _canon(k) in wanted]
            if not keys:
                continue
            aes = getattr(module, "aes_cache", None)
            for key in keys:
                cache[key] = "0"  # assigned, not removed: a listing running meanwhile still finds the key
                if isinstance(aes, dict) and key in aes:
                    aes[key] = "0"
            with db.transaction() as cursor:
                # Otherwise SQLite keeps the text of removed rows in the free space of the file
                # (only this connection: the Image Browser opens a new one for each transaction).
                cursor.execute("PRAGMA secure_delete = ON")
                cursor.executemany("DELETE FROM exif_data WHERE file = ?", [(k,) for k in keys])
            # SQLite may also have left older copies of the same text in the free space of the
            # file (pages it reorganised while writing the rows, rows the Image Browser itself
            # deleted and wrote again): the file is rebuilt without them.
            _image_browser_vacuum(db)
    except Exception as e:  # noqa: BLE001
        _log(f"Image Browser: could not update its index of the old parameters ({e})")


_IB_VACUUM_TIMEOUT = 5  # seconds to wait for the Image Browser's database while it is busy


def _image_browser_vacuum(db) -> None:
    """VACUUM the Image Browser's database file (wib_db.db_file) on a new connection, outside
    its transactions, then let it copy the file back if it works on a temporary copy
    (--image-browser-tmp-db). Best effort: without that file nothing happens, and a busy or
    unwritable database is only logged."""
    db_file = getattr(db, "db_file", None)
    if not isinstance(db_file, str) or not os.path.isfile(db_file):
        return
    try:
        import sqlite3
        conn = sqlite3.connect(db_file, timeout=_IB_VACUUM_TIMEOUT)
        try:
            conn.isolation_level = None
            conn.execute("VACUUM")
        finally:
            conn.close()
        backup = getattr(db, "backup_tmp_db", None)
        if callable(backup):
            backup()
    except Exception as e:  # noqa: BLE001
        _log("Image Browser: could not compact its database, older copies of the removed text "
             f"may stay in the file until it is compacted ({e})")


# Name shown for the section, the tab and the Settings submenu.
TAB_TITLE = "Metadata Removal"

# Output mode (for on-disk operations), chosen in Settings.
MODE_FOLDER = "Save to the «Metadata Removal» folder (in the images root)"
MODE_COPY = "Save a clean copy in the same folder"
MODE_OVERWRITE = "Overwrite the original image"


def _output_settings():
    """Read the save mode and the copy suffix from Settings."""
    mode = getattr(shared.opts, "mr_output_mode", MODE_FOLDER)
    if mode not in (MODE_FOLDER, MODE_COPY, MODE_OVERWRITE):
        # The web UI keeps any stored value (a hand-edited config.json, the API, a null):
        # use the default, which never touches the originals.
        _log(f"Unknown save mode {mode!a} in Settings: using the dedicated folder.")
        mode = MODE_FOLDER
    suffix = getattr(shared.opts, "mr_copy_suffix", "_clean") or "_clean"
    # The suffix is glued to a FILE NAME: a path separator, a drive or stream «:», another
    # character Windows refuses in names or a control character would move the copy to another
    # folder (or onto another file), so such a value falls back to the default.
    if not isinstance(suffix, str) or any(c in '\\/:*?"<>|' or ord(c) < 32 for c in suffix):
        _log(f"Invalid copy suffix {suffix!a} in Settings (it must be a plain name part): using '_clean'.")
        suffix = "_clean"
    elif _name_units(suffix) > _MAX_SUFFIX:
        # e.g. a prompt pasted into the box by mistake: no copy name could hold it (see _copy_taken).
        _log(f"Copy suffix in Settings too long (over {_MAX_SUFFIX} {_NAME_UNIT}): using '_clean'.")
        suffix = "_clean"
    return mode, suffix


_MAX_SUFFIX = 100  # _name_units of a copy suffix (a file name holds at most 255)
# What _name_units counts, for the messages: an accented letter is two bytes, a Chinese one three.
_NAME_UNIT = "characters" if os.name == "nt" else "bytes"


def _name_units(name: str) -> int:
    """The length of a file or folder name as the system limits it (255): UTF-16 units on
    Windows, bytes elsewhere."""
    if os.name == "nt":
        return len(name.encode("utf-16-le", "surrogatepass")) // 2
    try:  # an undecodable byte of a name read from the disk counts as that one byte
        return len(name.encode("utf-8", "surrogateescape"))
    except UnicodeError:  # a lone surrogate (half an emoji pasted, the API): 3 bytes, no error
        return len(name.encode("utf-8", "surrogatepass"))


def _images_root():
    """Root where Forge saves images (where txt2img-images, extras-images, ... live).

    Resolves any junction/symlink (e.g. Stability Matrix) to the real path.
    """
    try:
        master = (getattr(shared.opts, "outdir_samples", "") or "").strip()
        if master:
            return os.path.realpath(os.path.abspath(master))
        for key in ("outdir_txt2img_samples", "outdir_img2img_samples", "outdir_extras_samples"):
            d = (getattr(shared.opts, key, "") or "").strip()
            if d:
                return os.path.dirname(os.path.realpath(os.path.abspath(d)))
    except Exception:
        pass
    return os.path.realpath(os.path.abspath("output"))


# Windows device names: never a folder, also when followed by an extension («nul.txt»).
_WIN_DEVICE_NAMES = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    f"{kind}{n}" for kind in ("COM", "LPT") for n in "123456789¹²³"}


def _extension_dir():
    """Dedicated folder (by default «Metadata Removal») inside the images root.

    The name is reduced to a SINGLE safe segment: path separators, drive
    letters (e.g. «C:») and «..» are neutralized, so a wrong value in Settings
    cannot write outside the images root. On Windows a name it cannot create (a
    character such as «:» or «?», a device name such as «NUL») falls back to the
    default too, and trailing dots and spaces are dropped as Windows does. On every
    system so does a name longer than 255 characters (bytes on Linux and macOS) or the name
    of a file already in the images root.
    """
    raw = getattr(shared.opts, "mr_folder_name", TAB_TITLE)
    if not isinstance(raw, str):
        # The web UI keeps any stored value (a hand-edited config.json, the API): not a name.
        raw = TAB_TITLE
    raw = raw.strip() or TAB_TITLE
    name = os.path.basename(raw.replace("\\", "/").rstrip("/")).strip()
    if os.name == "nt":
        name = name.rstrip(" .")
        if (any(c in '<>:"|?*' or ord(c) < 32 for c in name)
                or name.split(".")[0].strip().upper() in _WIN_DEVICE_NAMES):
            name = ""
    if not name or name in (".", "..") or os.path.splitdrive(name)[0]:
        name = TAB_TITLE
    # Longer than a folder name can be (255 UTF-16 units on Windows, 255 bytes elsewhere), e.g. a
    # prompt pasted into the box by mistake, or the name of a FILE already in the images root
    # (e.g. «notes.txt»): no folder can be created under it either.
    if _name_units(name) > 255 or os.path.isfile(os.path.join(_images_root(), name)):
        name = TAB_TITLE
    # A single segment: always a folder right inside the images root. A link the user put there
    # under that name (e.g. the folder moved to another disk) is followed, whatever the name.
    return os.path.join(_images_root(), name)


_FALLBACK_DIR = []  # the temporary folder used while the dedicated one cannot be created


def _ensure_output_dir():
    """Return the dedicated folder, creating it; fall back to a temp folder if it fails
    (the same one for the whole session, not a new one on every upload)."""
    out_dir = _extension_dir()
    try:
        os.makedirs(out_dir, exist_ok=True)
        return out_dir
    except Exception:
        if not (_FALLBACK_DIR and os.path.isdir(_FALLBACK_DIR[0])):
            _FALLBACK_DIR[:] = [tempfile.mkdtemp(prefix="metadata_removal_")]
        return _FALLBACK_DIR[0]


def _dedicated_folder_problem(out_dir):
    """The dedicated folder exists only as a link (e.g. a junction or symlink the user put in the
    images root to keep the copies on another disk) to a location that is not there now, such as
    a disconnected drive, or a file has that name: no folder can be created under it. The HTML to
    say so, else ""."""
    try:
        if not os.path.lexists(out_dir) or os.path.isdir(out_dir):
            return ""
        is_file = os.path.isfile(out_dir)  # a file, or a link to one: not a missing location
    except (OSError, ValueError):
        return ""
    if is_file:
        return (f"The dedicated folder <code>{html.escape(out_dir)}</code> cannot be created: a file with that "
                "name is in the images root. Rename or move that file, or change the folder name in "
                "Settings → Metadata Removal.")
    return (f"The dedicated folder <code>{html.escape(out_dir)}</code> is not available: it is a link to a "
            "location that does not exist (e.g. a disconnected drive). Connect it, or change the folder name "
            "in Settings → Metadata Removal.")


def _fallback_note(out_dir):
    """Single Image / Batch Process / PNG Info: a line saying why their files went to the temporary
    folder of _ensure_output_dir instead of the dedicated folder ("" when they did not)."""
    if not (_FALLBACK_DIR and out_dir == _FALLBACK_DIR[0]):
        return ""
    ext_dir = _extension_dir()
    why = (_dedicated_folder_problem(ext_dir)
           or f"The dedicated folder <code>{html.escape(ext_dir)}</code> could not be created.")
    return f"<br>{why} A temporary folder was used instead."


def _disk_dst(src_path: str, mode: str, suffix: str, used=None) -> str:
    """Destination path on disk based on the mode chosen in Settings.

    In «dedicated folder» and «overwrite» the file KEEPS its ORIGINAL NAME; in the
    dedicated folder, if a file with that name already exists, a numeric suffix
    (_1, _2, …) is added so nothing is ever overwritten. Only in «save a clean copy
    in the same folder» mode is the Settings suffix used.
    """
    if mode == MODE_OVERWRITE:
        # A file symlink: the file it points to is rewritten (the link keeps pointing to it);
        # replacing the link itself would leave that original with its metadata.
        return os.path.realpath(src_path) if os.path.islink(src_path) else src_path
    if mode == MODE_FOLDER:
        base = os.path.basename(src_path)
        if used is not None:
            return _unique_dst(_extension_dir(), base, used)
        return os.path.join(_extension_dir(), base)
    # «Copy» mode: name = <original><suffix><.ext> in the same folder. The suffix
    # (default «_clean») is RESERVED for clean copies: if a file with that name
    # already exists it is replaced (idempotent — re-cleaning updates the copy,
    # without creating duplicates «_clean_1», «_clean_2», …), unless it cannot be
    # a copy made here (see _copy_taken).
    root, ext = os.path.splitext(src_path)
    return f"{root}{suffix}{ext}"


def _copy_original(copy_path: str, suffix: str) -> str:
    """The original a «copy» mode name <original><suffix><.ext> is made from (see _disk_dst)."""
    root, ext = os.path.splitext(copy_path)
    return f"{root[: len(root) - len(suffix)]}{ext}"


def _copy_taken(dst: str, suffix: str, listed=None):
    """«Copy» mode: why the clean copy must not be written over the file already at dst, else None.
    A file there is replaced only when it can be a clean copy made here: its name as it is on disk
    ends with the suffix (on Windows dst also names photo_CLEAN.png, an image cleaned as an
    original) and it holds no metadata a cleaning would remove (a copy made here holds none, and is
    in one of the formats written here).
    listed: normcase(path) -> path of the images of dst's folder as on disk (else it is listed; so
    is a file not in it: one made after the scan, e.g. by an Image Browser click meanwhile).
    Also why no copy can be written at dst: its name is longer than a file name can be."""
    if _name_units(os.path.basename(dst)) > 255:  # else the system's own error, e.g. "[WinError 123] ..."
        return (f"its clean copy's name would be longer than a file name can be (255 {_NAME_UNIT}): "
                "shorten the copy suffix in Settings → Metadata Removal, or the image's name")
    if not os.path.lexists(dst):
        return None
    folder = os.path.dirname(dst) or "."
    if listed is None or os.path.normcase(dst) not in listed:
        try:
            listed = {os.path.normcase(os.path.join(folder, e)): os.path.join(folder, e) for e in os.listdir(folder)}
        except OSError:
            listed = {}
    name = os.path.basename(listed.get(os.path.normcase(dst)) or "")
    if os.path.splitext(name)[0].endswith(suffix):
        found = _removable_metadata(dst)
        if found == []:
            return None
        if found is None:  # unknown (e.g. an empty or damaged file), never "nothing to remove"
            return (f"its clean copy would replace {name}, a file that cannot be read (e.g. empty or "
                    "damaged), so both are left as they are; remove or rename that file to make the copy")
    return (f"its clean copy would replace {name or os.path.basename(dst)}, an image this extension did not "
            "make (it holds metadata of its own or is in a format it does not write, or its name differs only "
            "in letter case), so both are left as they are; rename that image to make the copy")


# ---------------------------------------------------------------------------
# Videos (Forge Neo, Wan models): the web UI writes them with ffmpeg and puts the
# infotext into the container's "description" tag.
# ---------------------------------------------------------------------------
_VIDEO_EXTS = (".mp4", ".mkv")
# Listed in the summary of Batch from Directory, which cleans neither: images in a format not
# rewritten here (.hif: the HEIF photos of some cameras), and videos (only auto-clean rewrites a
# video, one the web UI wrote, with its ffmpeg), also those of other programs: every video format
# the Image Browser shows.
_LISTED_EXTS = _UNCLEANABLE_EXTS | {".hif"} | set(_VIDEO_EXTS) | {
    ".webm", ".mov", ".m4v", ".avi", ".wmv", ".flv", ".mpeg", ".mpg", ".3gp", ".ogv"}


def _video_folder():
    """Where the web UI saves generated videos; None on hosts without videos (AUTOMATIC1111)."""
    videos = getattr(shared.opts, "outdir_videos", None)
    if videos is None:
        return None
    return (getattr(shared.opts, "outdir_samples", "") or videos or "").strip() or None


def _video_files(folder):
    """{normalized path: (path, (modification time, size))} of the videos in folder; None if it
    cannot be read."""
    found = {}
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if os.path.splitext(entry.name)[1].lower() in _VIDEO_EXTS and entry.is_file():
                    try:
                        st = entry.stat()
                        sig = (st.st_mtime_ns, st.st_size)
                    except OSError:
                        sig = None
                    found[os.path.normcase(os.path.abspath(entry.path))] = (entry.path, sig)
    except FileNotFoundError:
        pass  # the web UI creates it with the first video
    except OSError:
        return None
    return found


def _own_video_names(p, folder):
    """{normalized path} of the videos of this job that the web UI names without a number (the
    setting "Append an ascending number to the filename" off): named after the file name pattern
    alone (e.g. the seed), each one is written over a video with that name left by an earlier run
    (the same seed generated again). Named as the web UI's images.save_video names them, one per
    Batch count; empty when the names are new anyway or cannot be known."""
    opts = shared.opts
    if getattr(opts, "save_images_add_number", True):
        return set()  # every video gets a new name
    try:
        from modules.images import FilenameGenerator
        pattern = (getattr(opts, "samples_filename_pattern", "")
                   or ("[seed]" if getattr(opts, "save_to_dirs", True) else "[seed]-[prompt_spaces]"))
        ext = getattr(opts, "video_container", "mp4")
        size = max(int(getattr(p, "batch_size", 1) or 1), 1)  # a Wan video: its frames are the batch
        names = set()
        # [generation_number] is counted from p.iteration, which is already the next batch's when a
        # video is looked for: set as it was for each video, on a copy (the web UI is using p).
        # p.batch_index is still that of the last frame written, the same in every video.
        job = copy.copy(p)
        for n, (seed, prompt) in enumerate(zip(p.all_seeds[::size], p.all_prompts[::size])):  # each batch's first
            job.iteration = n
            name = FilenameGenerator(job, seed, prompt, image=None, basename="").apply(pattern)
            if name:
                names.add(os.path.normcase(os.path.abspath(os.path.join(folder, f"{name}.{ext}"))))
        return names
    except Exception:
        return set()


def _job_videos(p, processed):
    """The videos this job wrote: the ones new in the videos folder since process() (one
    per Batch count), the ones it wrote over a video with the same name (see _own_video_names),
    plus processed.video_path (the last one). Older videos are never touched."""
    found = {}
    snapshot = getattr(p, "_mr_videos", None)
    if snapshot:
        folder, before = snapshot
        rewritten = {}
        for key, (path, sig) in (_video_files(folder) or {}).items():
            if key not in before:
                found[key] = path
            elif before[key][1] != sig:  # a file with that name written again during the job
                rewritten[key] = path
        if rewritten:
            for key in _own_video_names(p, folder) & set(rewritten):
                found[key] = rewritten[key]
    last = getattr(processed, "video_path", None)
    if isinstance(last, str) and os.path.isfile(last):
        found.setdefault(os.path.normcase(os.path.abspath(last)), last)
    return list(found.values())


def _strip_video(path: str) -> None:
    """Rewrite a video without its container metadata: a stream copy (no re-encoding) with
    the ffmpeg the web UI itself used to write it; temporary file in the same folder, then
    os.replace, so a failure never touches the original."""
    # The container is given to ffmpeg (-f), so the temporary file can end in ".tmp": named
    # .mp4/.mkv, one left by a killed web UI would be listed by the Image Browser as a video.
    # Another extension (not written by the web UI): ffmpeg picks the container from it.
    ext = os.path.splitext(path)[1]
    muxer = {".mp4": "mp4", ".mkv": "matroska"}.get(ext.lower())
    fd, tmp = _mkstemp(os.path.dirname(path) or ".", ext + ".tmp" if muxer else ext)
    os.close(fd)
    try:
        _protect_tmp(tmp, path)
        done = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", path,
             "-map", "0", "-map_metadata", "-1", "-map_chapters", "-1", "-c", "copy"]
            + (["-f", muxer] if muxer else []) + [tmp],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=600)
        if done.returncode != 0:
            detail = (done.stderr or b"").decode("utf-8", "replace").strip()[-300:]
            raise OSError(f"ffmpeg failed (exit code {done.returncode}) {detail}".strip())
        if os.path.getsize(tmp) <= 0:
            raise OSError("the cleaned video is unexpectedly empty (0 bytes)")
        _replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


# ===========================================================================
# 1) Automatic cleaning after generation (section in txt2img / img2img)
#    In this case the freshly generated file is ALWAYS cleaned in place (never copied).
# ===========================================================================

# Recent jobs run with auto-clean on: job timestamp (shared.state.job_timestamp) ->
# (job start time, thread that ran it). Some saves of such a job reach the callbacks with
# a p that process() never saw: the X/Y/Z plot grid (p = a Processed object), PiD results
# (their own processing object), SD Upscale "Save to Extras folder" (no p at all).
_MR_JOBS = {}
_MR_JOBS_MAX = 16
# Infotexts of the images made by the hires-fix Upscale button in such a job (job timestamp
# -> infotexts): the gallery keeps the upscaled generation's timestamp for them, so a Save
# copy is recognized by its infotext.
_MR_UPSCALES = {}
# The p of such a job (job timestamp -> weak reference), where the failures of its saves
# made without that p are reported.
_MR_JOB_P = {}
# How many files the postprocess calls of such a job listed as not cleaned (job timestamp ->
# count): the X/Y/Z plot shows a copy of its first cell's result, made before the other cells
# ran, and saves its grid with it, which then gets the notice for the later cells.
_MR_FAILS = {}
# The first result such a job's X/Y/Z plot grid was saved with (job timestamp -> weak
# reference): the img2img Batch tab runs an X/Y/Z plot for every input image and shows the
# first one's result, to which the later ones add only their images.
_MR_SHOWN = {}


def _current_job():
    """(timestamp, start time) of the web UI's current job; the timestamp is None before any job."""
    state = getattr(shared, "state", None)
    ts = getattr(state, "job_timestamp", None)
    return (ts if ts and ts != "0" else None), getattr(state, "time_start", None)


def _remember_job(enabled: bool, p=None) -> None:
    ts, start = _current_job()
    if ts is None:
        return
    if enabled:
        if _MR_JOBS.get(ts, (start,))[0] != start:
            _MR_FAILS.pop(ts, None)  # another job, started within the same second (same timestamp)
            _MR_SHOWN.pop(ts, None)
        _MR_JOBS[ts] = (start, threading.get_ident())
        try:
            _MR_JOB_P[ts] = weakref.ref(p)
        except TypeError:  # an object that cannot be referenced weakly
            _MR_JOB_P.pop(ts, None)
        while len(_MR_JOBS) > _MR_JOBS_MAX:
            _MR_JOBS.pop(next(iter(_MR_JOBS)))
    elif ts in _MR_JOBS and _MR_JOBS[ts][0] != start:
        # Another job, started within the same second (same timestamp), has auto-clean off.
        del _MR_JOBS[ts]
    for known in (_MR_UPSCALES, _MR_JOB_P, _MR_FAILS, _MR_SHOWN):
        for key in [k for k in known if k not in _MR_JOBS]:
            del known[key]


def _job_running() -> bool:
    """True while the web UI runs a job. Its state alone does not tell: wrap_gradio_call, on both
    hosts, empties job and job_count at the end of every button it wraps, also while a generation
    runs (e.g. Agent Scheduler's Save, "Load from" in the Extensions tab). It leaves alone the id
    of the running task, which the UI, the API and Agent Scheduler set and clear. The API does not
    clear it when the generation stops with an error: it counts only while the lock they all hold
    for the whole generation is taken."""
    state = getattr(shared, "state", None)
    if getattr(state, "job", None) or getattr(state, "job_count", 0):
        return True
    try:
        from modules import progress
        if getattr(progress, "current_task", None) is None:
            return False
    except Exception:
        return False
    try:
        from modules.call_queue import queue_lock
        # Both hosts' FIFOLock keeps a threading.Lock inside; it has no locked() of its own.
        return bool(getattr(queue_lock, "_lock", queue_lock).locked())
    except Exception:  # a host without that lock: rather clean one image too many than leave a prompt
        return True


def _running_job_p():
    """The p of the job with auto-clean on that is running, when called from its own thread."""
    if not _job_running():
        return None
    ts, start = _current_job()
    if ts is None or _MR_JOBS.get(ts) != (start, threading.get_ident()) or ts not in _MR_JOB_P:
        return None
    return _MR_JOB_P[ts]()


def _xyz_shown(result):
    """The result the UI shows for the job of an X/Y/Z plot grid saved with result as p: the
    first one of that job (result itself for a single X/Y/Z plot)."""
    ts = getattr(result, "job_timestamp", None)
    if ts not in _MR_JOBS:
        return result
    shown = _MR_SHOWN[ts]() if ts in _MR_SHOWN else None
    if shown is None:
        try:
            _MR_SHOWN[ts] = weakref.ref(result)
        except TypeError:  # an object that cannot be referenced weakly
            pass
        shown = result
    return shown


def _auto_clean_wanted(p, info=None) -> bool:
    """True when the image being saved (infotext: info) belongs to a generation with
    auto-clean on."""
    enabled = getattr(p, "_mr_enabled", None)
    if enabled is not None:
        return bool(enabled)
    ts = getattr(p, "job_timestamp", None)  # Processed (X/Y/Z grid), gallery Save copies
    if ts:
        return ts in _MR_JOBS or (isinstance(info, str) and any(info in t for t in _MR_UPSCALES.values()))
    # No usable p: only while that very job runs, and only from its own thread (never an
    # unrelated save made at the same time, e.g. by another extension's button).
    if not _job_running():
        return False
    ts, start = _current_job()
    return ts is not None and _MR_JOBS.get(ts) == (start, threading.get_ident())


class MetadataRemovalScript(scripts.Script):
    def title(self):
        return TAB_TITLE

    def show(self, is_img2img):
        return scripts.AlwaysVisible

    def ui(self, is_img2img):
        with gr.Accordion(TAB_TITLE, open=False):
            enabled = gr.Checkbox(
                value=False,
                label="Strip metadata from saved images",
            )
            # Short: the details are in the README. Wan videos exist only on a host with a videos
            # setting (Forge Neo; see _video_folder).
            video = getattr(shared.opts, "outdir_videos", None) is not None
            gr.HTML(
                "<div style='opacity:.7;font-size:.9em;line-height:1.4'>"
                "When enabled, every image" + (" and video" if video else "") + " generated in this tab "
                "is saved without prompt, parameters or other data readable by «PNG Info». Leave it off "
                "to save normally. File and folder names are not changed (they can hold the seed and the "
                "prompt's words). A prompt hidden in the pixels (stealth infotext) cannot be removed, only "
                "reported below the gallery. The gallery's Save and Zip copies are clean only for the "
                f"last {_MR_JOBS_MAX} generations made with this on; the log.csv they write and "
                "params.txt keep the prompt. "
                + ("With save_txt on, the .txt next to a Wan video keeps the prompt: it is not removed. "
                   if video else "")
                + "Details: see the README.</div>"
            )
        return [enabled]

    def process(self, p, enabled):
        # ADetailer runs process() again on a copy of the p this job already set up (and
        # postprocess() on another copy, see there): such a copy never takes p's place as the
        # job's p, where saves made without a p report their failures. Nor does the new img2img
        # object ADetailer runs every script on for each face, with its "Apply only selected
        # scripts" off (marked _ad_inner; _ad_disabled is set on the job's own p too).
        copy_of_job = getattr(p, "_mr_owner", id(p)) != id(p) or bool(getattr(p, "_ad_inner", False))
        p._mr_owner = id(p)
        # Read by the global callbacks _on_before_image_saved / _on_image_saved.
        p._mr_enabled = bool(enabled)
        p._mr_stripped = []
        p._mr_failed = []
        p._mr_done = False  # set by postprocess: later failures are reported one by one
        folder = _video_folder() if p._mr_enabled else None
        videos = _video_files(folder) if folder else None
        p._mr_videos = (folder, videos) if videos is not None else None
        p._mr_videos_done = {}  # see _clean_job_videos
        if not copy_of_job:
            _remember_job(p._mr_enabled, p)

    def before_process_batch(self, p, *args, **kwargs):
        # The web UI writes a video at the end of every batch, but calls postprocess only after
        # the last one: a job that stops with an error (e.g. out of video memory) never gets
        # there, so the videos of the batches done so far are cleaned before the next one.
        if getattr(p, "_mr_enabled", False) and getattr(p, "_mr_owner", None) == id(p):
            _clean_job_videos(p, None)

    def postprocess(self, p, processed, enabled):
        if not getattr(p, "_mr_enabled", False):
            return
        # ADetailer calls postprocess() on a copy of the job's p before the first image of every
        # batch: the copy shares p's lists, and p itself lists the job's videos and failures.
        own = getattr(p, "_mr_owner", id(p)) == id(p)

        # AUTOMATIC1111's «Interrogate CLIP» button does not wait for the running generation and
        # gives the web UI's state a new timestamp, which this result, and so its Save and Zip
        # copies, then carry: recorded as the job's too.
        result_ts = getattr(processed, "job_timestamp", None)
        if own and result_ts and result_ts == _current_job()[0] and result_ts not in _MR_JOBS:
            _remember_job(True, p)

        # The hires-fix Upscale button: its images go back into the gallery of the generation
        # they upscale, whose Save copies then carry the infotexts recorded here. Added to, not
        # replaced: a script selected for the click (X/Y/Z plot, Prompts from file) runs one
        # generation per cell or line, each with its own postprocess.
        ts = _current_job()[0]
        if getattr(p, "txt2img_upscale", False) and ts in _MR_JOBS:
            try:
                texts = list(getattr(processed, "infotexts", None) or []) + [getattr(processed, "info", None)]
                _MR_UPSCALES.setdefault(ts, set()).update(t for t in texts if isinstance(t, str))
            except Exception:
                traceback.print_exc()

        # Images handed back in memory also carry the infotext in .info: the gallery writes
        # it into the preview of an image that has no file (saving off), the API into every
        # base64 image. Drop every text entry, and the comment of a JPEG or GIF input image handed
        # back as it is (bytes): Pillow's JPEG writer copies it by itself into the API's JPEG.
        try:
            returned = list(getattr(processed, "images", None) or [])
            returned += list(getattr(processed, "extra_images", None) or [])
            for img in returned:
                info = getattr(img, "info", None)
                if isinstance(info, dict):
                    for key in [k for k, v in info.items()
                                if k == "comment" or (isinstance(k, str) and isinstance(v, str))]:
                        del info[key]
        except Exception:
            traceback.print_exc()

        # Videos (Forge Neo, Wan models) never reach the image callbacks and carry the
        # infotext in their "description" tag.
        if own:
            _clean_job_videos(p, processed)

        if getattr(p, "_mr_result", None) is None:
            p._mr_result = processed  # not reset by process(): the first result made with this p
        failed = getattr(p, "_mr_failed", []) or []
        if failed and own:
            _log("WARNING: %d file(s) could NOT be cleaned "
                 "and may still contain metadata:" % len(failed))
            for f in failed:
                _print(f"    - {f}")
            # VISIBLE warning in the UI (not just the console): whoever enabled cleaning
            # to avoid leaking prompts must notice if a file was left dirty.
            msg = _failed_notice(len(failed))
            _show_notice(processed, msg)
            try:
                # The img2img Batch tab runs the same p for every input and shows the first result.
                first = p._mr_result
                if first is not processed and isinstance(getattr(first, "comments", None), str):
                    first.comments += msg + "\n"
                # Loopback, Prompts from file, ...: the result shown is built later from p's
                # comments, where identical lines are merged (so no count in that line).
                if callable(getattr(p, "comment", None)):
                    p.comment(_failed_notice("file(s)"))
            except Exception:
                pass
            if ts in _MR_JOBS:  # X/Y/Z plot: its grid save adds those of the later cells, see _on_image_saved
                _MR_FAILS[ts] = _MR_FAILS.get(ts, 0) + len(failed)
                try:
                    processed._mr_listed = _MR_FAILS[ts]  # the ones this result already names
                except Exception:
                    pass
        p._mr_done = True


def _clean_job_videos(p, processed) -> None:
    """Clean the videos the job of p wrote so far (see _job_videos), each one once: one cleaned
    (or that failed) before a batch is skipped later, unless the web UI wrote it again since."""
    done = getattr(p, "_mr_videos_done", None)
    if done is None:
        done = p._mr_videos_done = {}
    for video in _job_videos(p, processed):
        key = os.path.normcase(os.path.abspath(video))
        if key in done and done[key] == _file_sig(video):
            continue
        try:
            _strip_video(video)
        except Exception as e:
            _auto_clean_failed(p, video, f"error: {_why(e)}")
        else:
            _log(f"auto-clean: stripped metadata from {os.path.basename(video)}")
        done[key] = _file_sig(video)


def _failed_notice(n=None) -> str:
    """n: how many files (None: one; a text: says that instead of a number)."""
    what = n if isinstance(n, str) else ("%d file(s)" % n if n else "a file")
    return (f"Metadata Removal: {what} could NOT be cleaned and may still contain "
            "metadata (see console for the list).")


def _show_notice(result, msg: str) -> None:
    """Show msg in the UI, in the text under the image gallery: the generation result's
    comments (Processed.comments, or p.comment() while the result is not built yet).
    Also as a Gradio warning: AUTOMATIC1111 shows it, Forge Neo does not (its generations
    run outside the Gradio request). Gradio 3 shows it only with its queue on, so
    AUTOMATIC1111 launched with --no-gradio-queue does not either."""
    try:
        comments = getattr(result, "comments", None)
        if isinstance(comments, str):
            result.comments = comments + msg + "\n"
        elif callable(getattr(result, "comment", None)):
            result.comment(msg)
    except Exception:
        pass
    try:
        gr.Warning(msg)
    except Exception:
        pass


def _write_text(path: str, text: str) -> None:
    """Write a small text file atomically (temporary file in the same folder, then replace)."""
    fd, tmp = _mkstemp(os.path.dirname(path) or ".", ".tmp")
    os.close(fd)
    try:
        _protect_tmp(tmp, path)
        with open(tmp, "w", encoding="utf8") as fh:
            fh.write(text)
        _replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _sidecar_txt(params, path: str) -> None:
    """The webui's "save_txt" sidecar (<image name>.txt with the infotext).

    With the infotext dropped by _on_before_image_saved the webui writes none. Setting on:
    a .txt the webui still wrote for THIS image (e.g. another extension put the infotext
    back) is deleted; one that was already there under the name of this image is left to
    _earlier_txt. Any other .txt with that name, such as a caption in a training dataset, is
    never deleted. Setting off: it is written as the webui would have done (replacing a file
    with that name)."""
    save_txt = bool(getattr(shared.opts, "save_txt", False))
    # With save_txt off the webui wrote no .txt for this image.
    written = [f"{v}\n" for v in (params.pnginfo or {}).values() if v is not None] if save_txt else []
    try:
        if bool(getattr(shared.opts, "mr_remove_sidecar_txt", True)):
            # Where the webui writes it: next to image.already_saved_as, on both hosts.
            host = getattr(params.image, "already_saved_as", None) or params.filename
            txt = os.path.splitext(host)[0] + ".txt"
            if not os.path.isfile(txt):
                return
            try:
                with open(txt, encoding="utf8") as fh:
                    text = fh.read(1 << 20)
            except (OSError, UnicodeError):
                text = None
            if text in written:
                _delete_txt(params.p, txt)
            # Not with the "number suffix" action of AUTOMATIC1111: there that .txt goes with the
            # older image, left as it is under that name.
            elif os.path.splitext(host)[0] == os.path.splitext(path)[0]:
                _earlier_txt(params, txt, text)
        elif save_txt and not written:
            infos = getattr(params, "_mr_info", None) or {}
            info = infos.get("parameters")
            if info is None and infos is not getattr(params.image, "info", None):
                # Saved under another key (SD Upscale's "Save to Extras folder": "extras"):
                # the generation's infotext. Not for a copy of an input image (its own info).
                found = [v for v in infos.values() if isinstance(v, str) and "Steps: " in v]
                info = found[0] if len(found) == 1 else None
            if info is not None:
                _write_text(os.path.splitext(path)[0] + ".txt", f"{info}\n")
    except (OSError, UnicodeError):
        pass


def _earlier_txt(params, txt: str, text) -> None:
    """A .txt with generation parameters that was already there under the name of the image just
    saved (text: what it holds, None if unreadable). It is deleted only when it holds the very
    infotext of this image and no other image or video has that name; when one has (123.png or
    123.mp4 next to the new 123.jpg) the .txt can be the only record of it, and nothing on disk
    says for which of the two it was written. Whatever stays is said: in the console alone when a
    file this save did not touch still holds the same text, else as a file not cleaned."""
    stem = os.path.splitext(txt)[0]
    if not _params_txt(txt):
        return  # e.g. a training caption
    before = getattr(params, "_mr_beside", {}).get(stem, {})
    now = {f: _file_sig(f) for f in _other_formats(stem, os.path.splitext(params.filename)[1])}
    # Not what this save wrote too (the JPG copy of a large image). A file not looked at before the
    # save counts as an older one.
    beside = [f for f, sig in now.items() if sig and before.get(f, sig) == sig]
    owner = next((f for f in beside if text and _holds_text(f, text[:-1])), None)
    if owner:
        _log(f"auto-clean: {os.path.basename(txt)} was left as it is: {os.path.basename(owner)}, an "
             "older file with this name, holds the same generation parameters")
        return
    if not beside and text in [f"{v}\n" for v in (getattr(params, "_mr_info", None) or {}).values()]:
        _delete_txt(params.p, txt)
        return
    why = _TXT_KEPT
    if beside:
        why = (f"it holds generation parameters, maybe those of {os.path.basename(beside[0])}, an older "
               "file with this name; not deleted")
    _txt_failed(params.p, txt, why)


_TXT_KEPT = "it holds the generation parameters of an image with this name; not deleted"


def _txt_failed(p, txt: str, why: str) -> None:
    """Report a .txt left with generation parameters, once per job."""
    if txt not in (getattr(p, "_mr_failed", None) or ()):
        _auto_clean_failed(p, txt, why)


def _delete_txt(p, txt: str) -> None:
    try:
        os.remove(txt)
    except OSError:
        if _params_txt(txt):
            _txt_failed(p, txt, _TXT_KEPT)
        return
    failed = getattr(p, "_mr_failed", None)
    if failed and txt in failed:  # reported with an earlier image of the job
        failed.remove(txt)


# Extensions Pillow registers that are not of images: documents and scientific or IPTC data.
_NOT_IMAGE_EXTS = {".pdf", ".ps", ".bufr", ".grib", ".h5", ".hdf", ".iim"}


def _other_formats(stem: str, ext: str) -> list:
    """The names an image or a video called stem can have in the formats other than ext: the ones
    known here and every image format Pillow knows (TGA, JPEG 2000, PPM, ICO, ...)."""
    known = SUPPORTED_EXTS | _LISTED_EXTS | set(Image.registered_extensions())
    return [stem + e for e in sorted(known - _NOT_IMAGE_EXTS) if e != ext.lower()]


def _holds_text(path: str, text: str) -> bool:
    """True if an image or a video holds text in its metadata, in any of the encodings the webuis
    write it with (PNG and GIF text, the UTF-16 comment of the EXIF, a video's description)."""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
        if data[:3] == b"GIF":  # its comment is stored in pieces
            with _open_image(path) as im:
                data = im.info.get("comment") or b""
    except Exception:
        return False
    return any(text.encode(enc, "surrogatepass" if "utf" in enc else "replace") in data
               for enc in ("utf-8", "latin-1", "utf-16-be", "utf-16-le"))


def _auto_clean_failed(p, path: str, why: str) -> None:
    """Record a generated file that auto-clean could not clean (listed by postprocess).
    A save no postprocess will list is reported right away: one made after it (SD Upscale's
    final image) or with a result object as p (the X/Y/Z plot grid). A save made without the
    job's p (SD Upscale's "Save to Extras folder", PiD's own processing object) is reported
    with that job's p."""
    failed = getattr(p, "_mr_failed", None)
    if failed is None and not isinstance(getattr(p, "comments", None), str):
        job = _running_job_p()
        if getattr(job, "_mr_failed", None) is not None:
            p, failed = job, job._mr_failed
    if failed is not None:
        failed.append(path)
    _log(f"auto-clean: could NOT clean {path} ({why})")
    if failed is None or getattr(p, "_mr_done", False):
        _show_notice(p, _failed_notice())
        try:
            first = getattr(p, "_mr_result", None)  # a result already built (the Prompt matrix grid)
            if failed is None and isinstance(getattr(p, "comments", None), str):
                first = _xyz_shown(p)  # the X/Y/Z plot grid of a later img2img Batch input image
            if first is not p and isinstance(getattr(first, "comments", None), str):
                first.comments += _failed_notice() + "\n"
        except Exception:
            pass


def _on_before_image_saved(params):
    """Runs before the webui writes an image: when auto-clean applies, have the webui write
    no infotext at all. This also covers files the image_saved pass below never sees or
    cannot rewrite: the JPG copy of large images (export_for_4chan), AVIF/JXL outputs."""
    info = (params.pnginfo or {}).get("parameters")
    if not _auto_clean_wanted(params.p, info):
        return
    ts = getattr(params.p, "job_timestamp", None)
    if isinstance(info, str) and isinstance(ts, str) and ts in _MR_UPSCALES:
        # An image of an Upscale click saved with its result as p (the X/Y/Z plot grid): its own
        # infotext reached no postprocess, and its Save copy is recognized by it too.
        _MR_UPSCALES[ts].add(info)
    params._mr_info = params.pnginfo or {}  # the original infotext
    params.pnginfo = {}
    own = getattr(params.image, "info", None)
    if isinstance(own, dict):
        # Pillow's JPEG writer copies the image's own comment (e.g. of an img2img input image
        # saved by "Save a copy of the init image") into the JPG copy of large images; the JXL
        # writer (pillow-jxl-plugin), given exif=None, writes im.getexif(): the EXIF of the file a
        # gallery's Save copy was opened from. The HEIF writer (pillow_heif) and AUTOMATIC1111's
        # AVIF writer (pillow_avif) copy the image's own XMP (e.g. of such an input image), and they
        # and Pillow's AVIF writer its colour profile (the other formats are rewritten without it).
        # The HEIF writer also copies the other metadata blocks of a HEIF input image ("metadata").
        own.pop("comment", None)
        own.pop("exif", None)
        own.pop("xmp", None)
        own.pop("XML:com.adobe.xmp", None)
        own.pop("icc_profile", None)
        own.pop("metadata", None)
        try:
            params.image.getexif().clear()  # what Pillow already read (e.g. opening a JPEG)
        except Exception:
            pass
    if getattr(params.image, "format", None) == "JPEG" and getattr(params.image, "filename", ""):
        # A JPEG opened from a file (a gallery's Save copy): the JXL writer rebuilds it from that
        # file's bytes, EXIF included. A copy (no format) has its pixels encoded instead; both
        # hosts save params.image.
        try:
            params.image = params.image.copy()
        except Exception:
            pass
    # A file already at the target must be replaced by this save, or it is left alone: with
    # the "number suffix" replace action the webui writes "<name>-N" (the first free N)
    # without updating params.filename (AUTOMATIC1111 not even image.already_saved_as).
    target, free = params.filename, None
    if target and os.path.exists(target):
        base, ext = os.path.splitext(target)
        n = 1
        while os.path.exists(f"{base}-{n}{ext}"):
            n += 1
        free = f"{base}-{n}{ext}"
    params._mr_prev = (target, _file_sig(target), free)
    # The files with that name in another format, see _earlier_txt. They are about 80
    # names to look for: without a .txt (nearly every save) only the one this save can write too,
    # the JPG copy.
    params._mr_beside = {}
    for stem, ext in (os.path.splitext(f) for f in (target, free) if f):
        names = _other_formats(stem, ext) if os.path.exists(stem + ".txt") else [stem + ".jpg"]
        params._mr_beside[stem] = {f: _file_sig(f) for f in names}


def _file_sig(path):
    """Identity of a file on disk (None if missing), to tell whether a save replaced it."""
    try:
        st = os.stat(path)
    except (OSError, TypeError, ValueError):
        return None
    return st.st_mtime_ns, st.st_size, st.st_ino


def _unrewritable_metadata(path):
    """A file in a format not rewritten here (e.g. AVIF/JXL) that Pillow can open: True if it
    holds EXIF tags besides the orientation, XMP, a comment or (HEIF) another metadata block.
    False if it cannot be read, True if it is over _pixel_cap (not looked at, so not called clean)."""
    try:
        with _open_image(path) as im:
            _check_bomb(im.size)  # getexif() decodes a PNG
            return (any(tag != 0x0112 for tag in im.getexif())
                    or any(im.info.get(key) for key in ("xmp", "XML:com.adobe.xmp", "comment", "metadata")))
    except _TooLarge:
        return True
    except Exception:
        return False


def _on_image_saved(params):
    """Runs after the webui has saved an image: clean it in place."""
    p = params.p
    info = (getattr(params, "_mr_info", None) or params.pnginfo or {}).get("parameters")  # before the hook
    if not _auto_clean_wanted(p, info):
        return
    if getattr(p, "_mr_enabled", None) is None and isinstance(getattr(p, "comments", None), str):
        # The X/Y/Z plot grid, saved with the result it shows: a copy of its first cell's, made
        # before the other cells ran. Their failures are added to it (once: a sub-grid adds none),
        # and to the result the img2img Batch tab shows for the later input images' X/Y/Z plots.
        try:
            total, shown = _MR_FAILS.get(getattr(p, "job_timestamp", None), 0), _xyz_shown(p)
            for result in (p,) if shown is p else (p, shown):
                listed = getattr(result, "_mr_listed", 0)
                if total > listed:
                    result.comments += _failed_notice(total - listed) + "\n"
                    result._mr_listed = total
        except Exception:
            pass

    # The file really written: image.already_saved_as has the "-N" of the "number suffix"
    # replace action on Forge; an older file the save did not replace is never rewritten.
    path = getattr(params.image, "already_saved_as", None) or params.filename
    prev = getattr(params, "_mr_prev", None)
    if prev and prev[1] is not None and path == prev[0] and _file_sig(path) == prev[1]:
        if not (prev[2] and os.path.isfile(prev[2])):
            _auto_clean_failed(p, path, "the new image was saved under another name; "
                                        "this existing file was left untouched")
            return
        path = prev[2]
    if not path or not os.path.isfile(path):
        return
    _sidecar_txt(params, path)
    if not _is_supported(path):
        # Not rewritable here (e.g. AVIF/JXL): clean only if the webui wrote no infotext, and the
        # file holds no EXIF or XMP of its own (the JXL writer rebuilds a JPEG opened from a file
        # with all its bytes).
        if (hasattr(params, "_mr_info") and all(v is None for v in (params.pnginfo or {}).values())
                and not _unrewritable_metadata(path)):
            _log(f"auto-clean: {os.path.basename(path)} was saved without metadata")
        else:
            _auto_clean_failed(p, path, "format not supported")
        return

    # A JPEG or WEBP the webui wrote with nothing but the image is left as it is: encoding
    # it again would only lose more detail (and make a lossy WEBP bigger).
    bare = (hasattr(params, "_mr_info") and os.path.splitext(path)[1].lower() in (".jpg", ".jpeg", ".webp")
            and _bare_jpeg_or_webp(path))
    try:
        if not bare:
            strip_file(path, path)  # auto-clean: always in place
    except Exception as e:
        traceback.print_exc()
        _auto_clean_failed(p, path, f"error: {_why(e)}")
    else:
        if _stealth_in_file(path):  # e.g. written by a "stealth infotext" option of the web UI
            _auto_clean_failed(p, path, "a prompt is still hidden in the pixels (stealth infotext)")
            return
        stripped = getattr(p, "_mr_stripped", None)
        if stripped is not None:
            stripped.append(path)
        if bare:
            _log(f"auto-clean: {os.path.basename(path)} was saved without metadata")
        else:
            _log(f"auto-clean: stripped metadata from {os.path.basename(path)}")


# ===========================================================================
# 2) Top tab: batch cleaning (Extras-style)
# ===========================================================================
def _canon(path: str) -> str:
    """The resolved, case-normalized form of a folder path: the same folder typed another way
    (other letter case on Windows, through a junction, a symlink or a mapped drive) gives the
    same value. On macOS the letter case stays as typed: see _in_folder."""
    path = os.path.realpath(os.path.abspath(path))
    if os.name == "nt":
        # Typed with the long-path prefix (\\?\D:\..., \\?\UNC\server\share\...), the resolved
        # path keeps it: dropped, as in the path of the same folder typed without it.
        if path[:8].upper() in ("\\\\?\\UNC\\", "\\\\.\\UNC\\"):
            path = "\\\\" + path[8:]
        elif path[:4] in ("\\\\?\\", "\\\\.\\") and path[5:6] == ":":
            path = path[4:]
    return os.path.normcase(path)


def _is_drive_root(path: str) -> bool:
    """True for a drive root (C:\\, D:\\, \\\\server\\share, /), also when a link leads there. Raises
    OSError or ValueError for a path that cannot be resolved."""
    norm = os.path.abspath(path)
    # _canon also without the long-path prefix: Python 3.10 sees no root in \\?\UNC\server\share\
    return any(os.path.dirname(f) == f for f in (norm, os.path.realpath(norm), _canon(path)))


def _is_within(canon_path: str, canon_folder: str) -> bool:
    """True if canon_path is canon_folder or lies inside it (both from _canon)."""
    return (canon_path.rstrip(os.sep) + os.sep).startswith(canon_folder.rstrip(os.sep) + os.sep)


def _dir_id(path: str):
    """(device, inode) of a folder (or file) on disk: the same whatever the letter case its path is
    typed in. None when unknown (a missing folder, a filesystem without inode numbers)."""
    try:
        st = os.stat(path)
    except (OSError, ValueError):
        return None
    return (st.st_dev, st.st_ino) if st.st_ino else None


def _in_folder(canon_path: str, canon_folder: str, folder_id) -> bool:
    """_is_within, also where the letter case of a path is kept as typed on a volume that ignores
    it (macOS): the part of canon_path as deep as canon_folder is then compared with that folder
    on disk (folder_id, from _dir_id)."""
    if _is_within(canon_path, canon_folder):
        return True
    depth = len(canon_folder.rstrip(os.sep).split(os.sep))
    parts = canon_path.rstrip(os.sep).split(os.sep)
    return (folder_id is not None and depth > 1 and len(parts) >= depth
            and _dir_id(os.sep.join(parts[:depth])) == folder_id)


def _inside_by_id(path: str, folder_id) -> bool:
    """True if the folder path, or a folder above it, is the folder on disk whose _dir_id is
    folder_id: the same folder typed as a path _canon does not resolve to the local one, e.g. a
    network path to this PC (\\\\localhost\\C$\\..., \\\\PC-NAME\\share\\...)."""
    if folder_id is None:
        return False
    path = os.path.abspath(path)
    while True:
        if _dir_id(path) == folder_id:
            return True
        parent = os.path.dirname(path)
        if parent == path:
            return False
        path = parent


def _dangling_folder_link(path: str) -> bool:
    """True for a symlink whose target is missing (a removed folder, a drive that is not
    connected): os.walk lists it among the files. On Windows a link to a missing file is not
    one (the link itself says whether it is a folder); elsewhere every such link counts."""
    try:
        if not os.path.islink(path) or os.path.exists(path):
            return False
        attrs = getattr(os.lstat(path), "st_file_attributes", None)  # Windows only
    except OSError:
        return False
    return attrs is None or bool(attrs & 0x10)  # FILE_ATTRIBUTE_DIRECTORY


# The error of an image its folder lists but the system finds nothing at (Windows says "No such
# file or directory", as for a missing one).
_UNREACHABLE = ("cannot be opened, although its folder lists it (e.g. a path of 260 characters or more, an "
                "emoji counting as two, while Windows long paths are off, a disconnected drive, or a file "
                "removed meanwhile)")


def _collect_folder_files(folder: str, recursive: bool, skip_suffix=None, skip_dir=None,
                          skipped=None, unreadable=None, copies=None):
    """List the supported images. Skip files with the suffix (copy mode; they are added to
    `copies`) and files inside skip_dir (the output folder, in dedicated-folder mode).

    Folders are compared by their resolved path: skip_dir is skipped however it is reached,
    and the images of a subfolder reached through a junction or a symlink are listed once
    (also when one of its links cannot be listed; a link back to the input folder or to a
    folder above it is not followed). Images in a format that cannot be cleaned here, and videos,
    are added to `skipped`; subfolders that cannot be listed (or that are a link to a whole drive,
    to a folder above the input folder, or a link that leads nowhere) to `unreadable`, as
    (path, reason). An input folder that cannot be listed raises,
    as without subfolders. A file its folder lists but that cannot be reached (see
    _UNREACHABLE) is listed as any other: its cleaning gives an error with its name."""
    found = []
    skip_c = _canon(skip_dir) if skip_dir else None
    skip_id = _dir_id(skip_dir) if skip_dir else None
    top_c = _canon(folder)
    if skip_c and (_in_folder(top_c, skip_c, skip_id) or _inside_by_id(folder, skip_id)):
        return found
    seen = {top_c}  # resolved paths of the folders listed so far
    pending = {}  # subfolder path -> its resolved path, until os.walk lists it
    failed = []
    listed = False

    def not_listed(path, reason):
        failed.append((path, reason))  # reported at the end (see below)

    def walk_error(err):
        if not listed:
            raise err  # the input folder itself
        not_listed(getattr(err, "filename", None) or "?", err.strerror or str(err))

    walker = (os.walk(folder, onerror=walk_error, followlinks=True) if recursive
              else [(folder, [], os.listdir(folder))])
    for root, dirs, fnames in walker:
        root_c = pending.pop(root, None)  # None: the input folder
        if root_c is not None:
            if root_c in seen:  # reached again through a second link: listed already
                dirs[:] = []
                continue
            seen.add(root_c)
        listed = True
        keep = []
        for d in dirs:
            sub = os.path.join(root, d)
            try:
                sub_c = _canon(sub)
            except (OSError, ValueError) as e:
                not_listed(sub, str(e))
                continue
            sub_id = _dir_id(sub)
            # (also by its id: the output folder reached by a path that resolves elsewhere, e.g. a
            # network path to this PC)
            if (skip_c and (_in_folder(sub_c, skip_c, skip_id) or (skip_id is not None and sub_id == skip_id))
                    or sub_c in seen):
                continue  # the output folder, or a folder already listed (loop, second link)
            if os.path.dirname(sub_c) == sub_c:
                not_listed(sub, "a link to a whole drive")
                continue
            if _in_folder(top_c, sub_c, sub_id):  # a link up: the folders around the chosen one
                not_listed(sub, "a link to a folder that contains the scanned one")
                continue
            # Seen only once listed: a link that cannot be listed (e.g. the "Application Data"
            # junction of a Windows profile) must not hide the folder it points to.
            pending[sub] = sub_c
            keep.append(d)
        dirs[:] = keep
        for fn in fnames:
            full = os.path.join(root, fn)
            # (a link to a missing file does exist: it is still skipped)
            is_file = os.path.isfile(full) or not os.path.lexists(full)
            if not (is_file and _is_supported(full)):
                if recursive and _dangling_folder_link(full):
                    not_listed(full, "the link leads nowhere (missing target or disconnected drive)")
                elif (skipped is not None and os.path.splitext(fn)[1].lower() in _LISTED_EXTS
                        and is_file):
                    skipped.append(full)
                continue
            if skip_suffix and os.path.splitext(fn)[0].endswith(skip_suffix):
                if copies is not None:
                    copies.append(full)
                continue  # avoid re-cleaning (and re-suffixing) copies already created
            found.append(full)
    for path, reason in failed:
        if pending.get(path) in seen:
            continue  # a link that cannot be listed, to a folder listed through another path
        _log(f"Batch from Directory: folder not scanned: {path} ({reason})")
        if unreadable is not None:
            unreadable.append((path, reason))
    return found


# The web UI runs several requests at once (worker threads): a Batch from Directory run, an
# Image Browser click, an upload. A name in the dedicated folder is chosen and taken under this
# lock, so two of them never pick the same free name (one clean copy would replace the other).
_DST_LOCK = threading.Lock()
_DST_BUSY = set()  # names handed out by _unique_dst whose file is not written yet (normcase)


def _unique_dst(out_dir, base, used):
    """A free path in out_dir, avoiding name collisions, also with a name another request was
    given and is still writing. Call _release_dst(path) once the file is written (or failed)."""
    with _DST_LOCK:
        dst = os.path.join(out_dir, base)
        i = 1
        while dst in used or os.path.normcase(dst) in _DST_BUSY or os.path.exists(dst):
            name, ext = os.path.splitext(base)
            dst = os.path.join(out_dir, f"{name}_{i}{ext}")
            i += 1
        used.add(dst)
        _DST_BUSY.add(os.path.normcase(dst))
    return dst


def _release_dst(dst):
    """The file of a name from _unique_dst is written (or failed): from now on the file on
    disk alone keeps the name taken."""
    with _DST_LOCK:
        _DST_BUSY.discard(os.path.normcase(dst))


def _same_bytes(a: str, b: str) -> bool:
    """True if the two files hold exactly the same bytes (read every time: no cache)."""
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                chunk = fa.read(1 << 20)
                if chunk != fb.read(1 << 20):
                    return False
                if not chunk:
                    return True
    except OSError:
        return False


# A clean copy that ends up empty or missing (a cleaning that wrote nothing) is an error, never
# a file reported as cleaned.
_NOT_WRITTEN = "the clean copy was not written (empty or missing)"


def _has_data(path: str) -> bool:
    """True if path is a file that holds at least one byte."""
    try:
        return os.path.isfile(path) and os.path.getsize(path) > 0
    except OSError:
        return False


def _long_path_error(e) -> str:
    """What to say of an error met while a clean file was written, when it is that its path (the
    copy's suffix or folder make it longer than the image's) does not fit in Windows' limit; "" for
    any other error. Windows' own text only says it cannot find a path, about a .tmp file. Only
    after an error: with long paths on such a file is written."""
    if os.name == "nt" and isinstance(e, FileNotFoundError):
        path = e.filename2 or e.filename  # os.replace: the clean file; os.makedirs: its folder
        if e.winerror == 206 or (isinstance(path, str) and _too_long(path)):
            return ("the path of its clean file is too long for Windows (its limit is 260 characters "
                    "with long paths off, its default; an emoji counts as two)")
    return ""


def _why(e) -> str:
    """What to say of an error met while an image was cleaned, never an empty text (a MemoryError
    of the image library has none of its own)."""
    text = _long_path_error(e) or str(e)
    if not text and isinstance(e, MemoryError):
        text = "not enough free memory: close other programs or unload the model, then try again"
    return text or type(e).__name__


def _clean_into(src: str, out_dir: str, base: str, used):
    """Clean src into out_dir under `base` (a name, or a relative path when the folder
    structure is kept); returns (path, reused).

    Same name as the original, with a numeric suffix (_1, _2, …) when the name is taken, as
    _unique_dst. But a file already there with exactly the same bytes (the clean copy made by
    an earlier run) is kept and reused instead of adding a duplicate. A DIFFERENT file is
    never replaced, and a name already used in this run is never reused."""
    first = os.path.join(out_dir, base)
    folder = os.path.dirname(first) or "."
    if _too_long(first):  # Windows decides: with long paths off no folder is left that has no use
        os.makedirs(folder, exist_ok=True)
    else:
        _make_folder(folder)
    ext = os.path.splitext(base)[1]
    fd, tmp = _mkstemp(folder, (ext or ".png") + ".tmp")  # the clean file, before choosing its name
    os.close(fd)
    try:
        if strip_file(src, tmp, ext) is False or not _has_data(tmp):
            # Nothing written ("left as it is"): the empty temporary file never becomes the copy.
            raise OSError(_NOT_WRITTEN)
        return _place_clean(tmp, out_dir, base, used)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _place_clean(tmp: str, out_dir: str, base: str, used):
    """Give the clean file tmp (written in the folder of out_dir/base) its name, as described in
    _clean_into; returns (path, reused). When an identical file is reused, tmp is left for the
    caller to remove."""
    name, ext = os.path.splitext(base)
    dst, i = os.path.join(out_dir, base), 1
    with _DST_LOCK:  # the name is chosen and taken in one step (see _DST_LOCK)
        while True:
            if dst not in used and os.path.normcase(dst) not in _DST_BUSY:
                if not os.path.lexists(dst):
                    os.replace(tmp, dst)
                    used.add(dst)
                    return dst, False
                if os.path.isfile(dst) and _same_bytes(tmp, dst):
                    used.add(dst)
                    return dst, True
            dst = os.path.join(out_dir, f"{name}_{i}{ext}")
            i += 1


def _upload_name(path: str):
    """The name an uploaded image is cleaned under, or None when it is not an image in a
    supported format. Gradio keeps only letters, digits, ".", "_", "-" and spaces in the name of
    an upload (an emoji-only one arrives as ".png": it is saved as "cleaned.png") and cuts it to
    200 bytes from its end, so a long one (e.g. with a prompt in Chinese or Russian) arrives
    without its extension: the format is then read from the file and its extension added. Only
    the formats cleaned here are tried (an MPO opens as a JPEG): some plugins, e.g. Forge Neo's
    JPEG XL one, decode the whole image while opening it, before any size check."""
    name = os.path.basename(path)
    if name.startswith(".") and not os.path.splitext(name)[1]:
        name = "cleaned" + name  # nothing is left before the extension (".png", or a cut ".pn")
    if _is_supported(name):
        return name
    try:
        with _open_image(path, formats=("PNG", "JPEG", "WEBP", "TIFF", "BMP", "GIF")) as im:
            fmt = im.format
    except Exception:
        # A PNG with a compressed text Pillow refuses to read (see strip_file) is cleaned anyway.
        fmt = "PNG" if _png_without_huge_text(path) is not None else None
    if fmt not in _FORMAT_EXT:
        return None
    stem, ext = os.path.splitext(name)
    if ext and any(e.startswith(ext.lower()) for e in SUPPORTED_EXTS):
        name = stem  # the start of an extension that was cut (".pn")
    return name + _FORMAT_EXT[fmt]


def _browser_shows(path: str) -> bool:
    """False for a TIFF, also one under another name: web browsers other than Safari cannot show
    it, so its preview would be a broken image."""
    try:
        with _open_image(path) as im:
            return im.format != "TIFF"
    except Exception:
        return True


def clean_single(file_path, progress=gr.Progress()):
    """Single Image: clean an uploaded image and give a preview + download."""
    src = file_path if isinstance(file_path, str) else getattr(file_path, "name", None)
    if not src:
        return _msg("Please upload an image.", "warn"), gr.update(visible=False), gr.update(visible=False)
    base = _upload_name(src)
    if base is None:
        return _msg("Unsupported image format.", "warn"), gr.update(visible=False), gr.update(visible=False)

    progress(0.0, desc="Cleaning metadata")
    out_dir = _ensure_output_dir()
    _log(f"Single Image: cleaning {os.path.basename(src)} → {out_dir}")
    try:
        # same name (+ suffix on collision; an identical earlier copy is reused)
        dst, _ = _clean_into(src, out_dir, base, set())
    except Exception as e:  # noqa: BLE001
        why = _why(e)
        _log(f"Single Image: ERROR on {os.path.basename(src)}: {why}")
        return _msg(f"Error: {html.escape(why)}", "err"), gr.update(visible=False), gr.update(visible=False)
    progress(1.0, desc="Done")
    _log(f"Single Image: done → {os.path.basename(dst)}")

    residual = _residual_metadata(dst)
    head = (f"<b>Done.</b> Saved to <code>{html.escape(out_dir)}</code> (also downloadable below)."
            + _fallback_note(out_dir))
    shown = _browser_shows(dst)
    if not shown:
        head += "<br>No preview: web browsers cannot show a TIFF image."
    return (
        _msg(head + _residual_block(residual), "warn" if residual else "info"),
        gr.update(value=dst if shown else None, visible=shown),
        gr.update(value=dst, visible=True),
    )


def clean_batch(file_paths, progress=gr.Progress()):
    """Batch Process: clean several uploaded images and offer them for download."""
    if not file_paths:
        return _msg("Please add one or more images.", "warn"), gr.update(visible=False)
    paths = [f if isinstance(f, str) else getattr(f, "name", None) for f in file_paths]
    paths = [(p, _upload_name(p)) for p in paths if p]
    # Gradio 3, and a file dialog set to "All files", let any file through: named in the report.
    skipped = [p for p, base in paths if base is None]
    paths = [(p, base) for p, base in paths if base is not None]
    for p in skipped:
        _log(f"Batch Process: not cleaned (not a supported image): {os.path.basename(p)}")
    if not paths:
        return (_msg("No images in a supported format." + _skipped_block(skipped, why=_UPLOAD_SKIPPED), "warn"),
                gr.update(visible=False))

    out_dir = _ensure_output_dir()
    outputs, ok, errors, residual = [], 0, [], []
    used = set()
    n = len(paths)
    _log(f"Batch Process: cleaning {n} uploaded image(s) → {out_dir}")
    for i, (src, base) in enumerate(_tqdm(paths, desc="[Metadata Removal] Batch", unit="img")):
        progress(i / n, desc=f"Cleaning metadata ({i + 1}/{n})")
        try:
            # same name (+ suffix on collision; an identical earlier copy is reused)
            dst, _ = _clean_into(src, out_dir, base, used)
            outputs.append(dst)
            ok += 1
            if _residual_metadata(dst):
                residual.append(dst)
        except Exception as e:  # noqa: BLE001
            why = _why(e)
            errors.append((os.path.basename(src), why))
            _log(f"Batch Process: ERROR on {os.path.basename(src)}: {why}")
    progress(1.0, desc="Done")
    _log(f"Batch Process: done — {ok}/{n} cleaned, {len(errors)} error(s).")

    return (
        _batch_report(ok, errors, residual, len(paths) + len(skipped), out_dir, skipped),
        gr.update(value=(outputs or None), visible=bool(outputs)),
    )


# Batch from Directory runs one folder at a time. A click while a folder is still being cleaned
# starts nothing and says so: in the same browser tab both Gradio versions (Forge Neo's 4,
# AUTOMATIC1111's 3) drop the cleaning step of such a click without a word (its first step
# still runs), and from another tab, or by another person, a second folder would be cleaned at
# the same time.
_DIR_LOCK = threading.Lock()
_DIR_RUNNING = [""]  # the folder being cleaned ("" while its run is still starting)
_DIR_ENDED = [False]  # the run going on has logged its "done" line with its counts
# Also for a click from another tab, or after the page was reloaded: the summary of that run
# goes only to the page that started it (Gradio keeps running the function of a closed page).
_DIR_BUSY_TAIL = ("its summary appears only in the browser tab where it was started (the console "
                  "logs \"Batch from Directory: done\" when it ends): click again after that.")


def _dir_busy():
    """Batch from Directory: the message for a click while a folder is still being cleaned."""
    folder = _DIR_RUNNING[0]
    which = f": <code>{html.escape(folder)}</code>" if folder else ""
    return _msg(f"Another folder is still being cleaned{which}.<br>This click did not start a new "
                f"cleaning: {_DIR_BUSY_TAIL}", "warn")


def _toast(text, *names):
    """Show text, its {} filled in with names, also as a pop-up where the web UI shows one:
    the box of a click made while an earlier one still runs stays faded (Gradio's loading state
    of that run) until the earlier result replaces it. Gradio 4 shows the text of a pop-up as
    HTML, Gradio 3 as plain text."""
    try:
        esc = html.escape if _GRADIO_MAJOR >= 4 else str
        gr.Warning(_sendable(text.format(*(esc(n) for n in names))))
    except Exception:
        pass


def _dir_start():
    """Batch from Directory, first step of a click: "please wait", or, while a folder is still
    being cleaned, that this click starts nothing (also as a pop-up, see _toast)."""
    if not _DIR_LOCK.locked():
        return _msg("⏳ Cleaning metadata… please wait.", "info")
    folder = _DIR_RUNNING[0]
    _toast("Another folder is still being cleaned" + (": {}" if folder else "") + ". This click did not "
           "start a new cleaning: " + _DIR_BUSY_TAIL,
           *([folder] if folder else []))
    return _dir_busy()


def clean_directory(input_dir, recursive, rewritten=None, progress=gr.Progress()):
    """Batch from Directory: clean every image in a folder on disk.

    Where the cleaned files go (the dedicated folder, a clean copy in the same folder, or the
    original overwritten) depends on the Settings. One folder at a time (see _DIR_LOCK).
    rewritten: the page's set of the images overwritten (see _ib_rewrote), filled here (None: a call
    from no page, e.g. through the API).
    """
    if not _DIR_LOCK.acquire(blocking=False):
        return _dir_busy()
    _DIR_ENDED[0], failed = False, True
    try:
        result = _clean_directory(input_dir, recursive, progress, rewritten)
        failed = False
        return result
    finally:
        if not _DIR_ENDED[0]:  # every run ends with the line _DIR_BUSY_TAIL names
            _log("Batch from Directory: done — " + ("stopped by an error." if failed else "no image cleaned."))
        _DIR_RUNNING[0] = ""
        _DIR_LOCK.release()


def _clean_directory(input_dir, recursive, progress, page_rewritten=None):
    # A web UI launched with --hide-ui-dir-config forbids working on the server's folders from
    # the UI (its own batch-from-directory features refuse too). Checked first, so that not even
    # the existence of a folder can be probed.
    if getattr(getattr(shared, "cmd_opts", None), "hide_ui_dir_config", False):
        return _msg("Batch from Directory is disabled: the web UI was launched with "
                    "<code>--hide-ui-dir-config</code>.", "err")
    input_dir = (input_dir or "").strip().strip('"')
    if not input_dir:
        return _msg("Please enter an input directory.", "warn")
    drive, rest = os.path.splitdrive(input_dir)
    if drive.endswith(":") and not rest.startswith(("\\", "/")):
        # "F:" (or "F:photos") is relative to the current folder ON drive F: (for the web UI's own
        # drive, its install folder): read it from the drive root, as it is meant.
        input_dir = drive + os.sep + rest
    if not os.path.isdir(input_dir):
        return _msg(f"Input directory not found:<br><code>{html.escape(input_dir)}</code>", "err")
    _DIR_RUNNING[0] = os.path.abspath(input_dir)  # named to a click made meanwhile (_dir_busy)

    mode, suffix = _output_settings()

    # Safety: with subfolders on, refuse a drive root (e.g. C:\) in ANY mode:
    # overwrite would rewrite every image on the system; dedicated-folder/copy would
    # scan the whole drive creating a flood of copies. Also when a link leads there.
    if bool(recursive):
        try:
            whole_drive = _is_drive_root(input_dir)
        except (OSError, ValueError) as e:  # e.g. realpath of \\?\GLOBALROOT\... on Python 3.13
            return _msg(
                _folder_line(input_dir) + "Cannot read the directory (permissions or unavailable path):"
                f"<br><code>{html.escape(str(e))}</code>", "err")
        if whole_drive:
            return _msg(
                _folder_line(input_dir) + "Refusing to scan a whole drive root with subfolders. Choose a more "
                "specific folder, or turn off «Include subfolders».", "err")

    skip_suffix = suffix if mode == MODE_COPY else None
    # Read once, before the scan: the folder skipped is the one written into, also when the
    # Settings change while a large folder is scanned.
    skip_dir = _extension_dir() if mode == MODE_FOLDER else None
    # In dedicated-folder mode, if requested, recreate the source subfolder structure
    # inside the dedicated folder (instead of flattening everything).
    preserve = (mode == MODE_FOLDER) and bool(getattr(shared.opts, "mr_preserve_structure", True))

    skipped, unreadable, copies = [], [], []
    try:
        files = _collect_folder_files(input_dir, bool(recursive), skip_suffix=skip_suffix, skip_dir=skip_dir,
                                      skipped=skipped, unreadable=unreadable, copies=copies)
        input_c = _canon(input_dir)
        skip_c = _canon(skip_dir) if skip_dir else None
    except (OSError, ValueError, UnicodeError) as e:
        return _msg(
            _folder_line(input_dir) + "Cannot read the directory (permissions or unavailable path):"
            f"<br><code>{html.escape(str(e))}</code>", "err")
    if skip_c and (_in_folder(input_c, skip_c, _dir_id(skip_dir)) or _inside_by_id(input_dir, _dir_id(skip_dir))):
        return _msg(
            _folder_line(input_dir) + f"This folder is inside the dedicated folder <code>{html.escape(skip_dir)}</code>, where the "
            "clean copies are saved: its images are not cleaned again (that would only add more copies). "
            "To clean the images of this folder in place, choose «Overwrite the original image» in "
            "Settings → Metadata Removal.", "warn")
    # The summary names the first 20 files of each list with their subfolder; the console, every one.
    if skipped:
        _log(f"Batch from Directory: {len(skipped)} file(s) in a format that cannot be cleaned here "
             "(AVIF/JXL/HEIF/video), left as they are")
        for p in skipped:
            _log(f"Batch from Directory: not cleaned (format not supported here): {p}")
    # Names ending with the copy suffix are the clean copies of earlier runs. One without its
    # original next to it that still holds metadata a new cleaning would remove is not: it is
    # named in the summary (and not cleaned, so that a re-run never copies the copies), and so is
    # one that cannot be read (None: unknown, never "nothing to remove").
    checked = [(c, _removable_metadata(c)) for c in copies if not os.path.isfile(_copy_original(c, suffix))]
    dirty = [c for c, found in checked if found != []]
    damaged = {c for c, found in checked if found is None}
    if dirty:
        _log(f"Batch from Directory: {len(dirty)} image(s) named like clean copies still hold metadata "
             "or cannot be read, left as they are")
        for p in dirty:
            why = "cannot be read" if p in damaged else "still holds metadata"
            _log(f"Batch from Directory: named like a clean copy, {why}, left as it is: {p}")
    if not files:
        if copies:
            head = (f"No images to clean here: {len(copies)} image(s) have a name ending with the copy suffix "
                    f"<code>{html.escape(suffix)}</code>, so they are treated as clean copies made by this extension.")
        else:
            head = "No supported images found in this directory."
            if (skip_c and bool(recursive) and os.path.isdir(skip_dir)
                    and (_in_folder(skip_c, input_c, _dir_id(input_dir))
                         or _inside_by_id(skip_dir, _dir_id(input_dir)))):
                head += (f" The dedicated folder <code>{html.escape(skip_dir)}</code> inside it is skipped: "
                         "it holds the clean copies.")
            if not recursive and _has_subfolder(input_dir, skip_c):
                # The web UIs save into dated subfolders by default (txt2img-images\<date>).
                if _is_drive_root(input_dir):  # refused with subfolders on (see above)
                    head += " Its subfolders were not scanned: choose one of them to clean the images inside it."
                else:
                    head += (" Its subfolders were not scanned: turn on «Include subfolders» to clean "
                             "the images inside them.")
        return _msg(_folder_line(input_dir) + head + _copies_block(dirty, suffix, input_dir, damaged)
                    + _skipped_block(skipped, input_dir)
                    + _unreadable_block(unreadable, input_dir), "warn")

    ext_dir = skip_dir if mode == MODE_FOLDER else _extension_dir()
    input_abs = os.path.abspath(input_dir)
    offline = _dedicated_folder_problem(ext_dir) if mode == MODE_FOLDER else ""
    if offline:  # one message, not the same error for every image
        _log(f"Batch from Directory: the dedicated folder {ext_dir} is not available")
        return _msg(_folder_line(input_dir) + offline + "<br>Nothing was cleaned.", "err")

    used = set()
    listed = {os.path.normcase(p): p for p in files + copies} if mode == MODE_COPY else None  # see _copy_taken
    ok, reused, errors, residual = 0, 0, [], []
    sidecars = []  # overwrite mode: <name>.txt files next to the images that still hold the prompt
    seen_txt = set()  # their normcase paths
    # Overwrite mode: images with other names (hard links) that still lead to the old file, by the
    # (device, inode) of that old file, until all its names are cleaned in this run.
    linked = {}
    rewritten = []  # overwrite mode: (image, file rewritten: the image or the file its link leads to)
    n = len(files)
    _log(f"Batch from Directory: cleaning {n} image(s) from {input_abs} (mode: {mode}, preserve structure: {preserve})")
    for i, src in enumerate(_tqdm(files, desc="[Metadata Removal] Directory", unit="img")):
        progress(i / n, desc=f"Cleaning metadata ({i + 1}/{n})")
        try:
            if not os.path.lexists(src):
                raise OSError(_UNREACHABLE)
            if mode == MODE_FOLDER:
                # path relative to the input folder, recreated inside the dedicated folder
                # (or just the name, flat)
                base = os.path.relpath(os.path.abspath(src), input_abs) if preserve else os.path.basename(src)
                dst, same = _clean_into(src, ext_dir, base, used)
                reused += same
            else:
                dst = _disk_dst(src, mode, suffix, used)
                taken = _copy_taken(dst, suffix, listed) if mode == MODE_COPY else None
                if taken:
                    raise FileExistsError(taken)
                # Overwrite: a file symlink and the file it points to are one file, rewritten once.
                real = _canon(dst) if mode == MODE_OVERWRITE else dst
                if real not in used:
                    old = _dir_id(dst) if mode == MODE_OVERWRITE else None  # the file before its rewrite
                    shared_file = mode == MODE_OVERWRITE and _has_other_names(dst)
                    rewrote = strip_file(src, dst) is not False  # False: left as it is (clean already)
                    if rewrote and mode == MODE_OVERWRITE:
                        _ib_rewrote(page_rewritten, dst)
                    if not _has_data(dst):
                        raise OSError(_NOT_WRITTEN)
                    used.add(real)
                    if rewrote and not shared_file and old in linked:
                        del linked[old]  # the last name of that old file, cleaned too: none leads to it now
                    if shared_file and rewrote:
                        # Named with its folder, as the errors below; the console lists every one.
                        try:
                            shown = os.path.relpath(os.path.abspath(src), input_abs)
                        except ValueError:
                            shown = src
                        linked.setdefault(old or object(), []).append((shown, src))
                    if mode == MODE_OVERWRITE:
                        rewritten.append((src, dst))
                for txt in _params_txts(src, dst) if mode == MODE_OVERWRITE else []:
                    # Named once: x.png and its JPG copy x.jpg ("export_for_4chan") share x.txt.
                    if _canon(txt) not in seen_txt:
                        seen_txt.add(_canon(txt))
                        sidecars.append(txt)
                        _log(f"Batch from Directory: this .txt file still holds the prompt (left untouched): {txt}")
            ok += 1
            if _residual_metadata(dst):
                residual.append(dst)
                _log(f"Batch from Directory: metadata still detected on {dst}")
        except Exception as e:  # noqa: BLE001
            # Named with its folder (the same name repeats in every date folder); the console
            # lists every failed file, the summary the first 20.
            try:
                shown = os.path.relpath(os.path.abspath(src), input_abs)
            except ValueError:
                shown = src
            why = _why(e)
            errors.append((shown, why))
            _log(f"Batch from Directory: ERROR on {src}: {why}")
    linked = [entry for group in linked.values() for entry in group]
    for _shown, path in linked:
        _log(f"Batch from Directory: other names (hard links) of {path} still lead to the old file")
    linked = [shown for shown, _src in linked]
    still = set(residual)
    forget = [p for src, dst in rewritten if dst not in still for p in (src, dst)]
    if forget:
        _image_browser_forget(forget)
    progress(1.0, desc="Done")
    again = f" ({reused} already there)" if reused else ""
    _log(f"Batch from Directory: done — {ok}/{n} cleaned{again}, {len(errors)} error(s).")
    _DIR_ENDED[0] = True

    return _dir_report(ok, errors, residual, mode, suffix, len(files), reused, skipped, unreadable, input_dir,
                       sidecars=sidecars, copies=len(copies), dirty=dirty, linked=linked, damaged=damaged,
                       ext_dir=ext_dir, preserve=preserve)


def pnginfo_clean(pil_image, fname=""):
    """PNG Info: clean the uploaded image, save it into the dedicated folder and offer it
    as a downloadable copy (the PNG Info image is an upload, so it is always a copy).

    'fname' is the upload's name recovered from the frontend, as the web UI stored it (see
    _upload_name; the PIL object loses it)."""
    if pil_image is None:
        return gr.update(visible=False), _msg("Load an image into «PNG Info» first.", "warn")
    try:
        _check_bomb(getattr(pil_image, "size", None))
        # File name: first the one passed from the frontend (JS reads the image URL),
        # then the PIL .filename if any, finally "cleaned" (also for a name that is only an
        # extension, e.g. ".png" for an emoji-only one, see _upload_name). We always save as PNG.
        cand = os.path.basename((fname or "").strip())
        if not cand:
            cand = os.path.basename(getattr(pil_image, "filename", "") or "").strip()
        name, ext = os.path.splitext(cand)
        # Only an image extension (or the start of one, cut with the name to 200 bytes) is dropped:
        # a cut name ends anywhere, e.g. after the dot of a prompt weight («girl 1.2 red flowers»).
        ext = ext.lower()
        known = SUPPORTED_EXTS | {".avif", ".heic", ".heif", ".jxl"}
        if ext and not (ext in Image.registered_extensions() or any(e.startswith(ext) for e in known)):
            name = cand
        if name.startswith(".") and not os.path.splitext(cand)[1]:
            name = ""  # nothing is left before the extension
        name = name or "cleaned"
        clean = _build_clean_static(pil_image)
        out_dir = _ensure_output_dir()
        # A temporary file first, then its name (as every other save): an interrupted or empty
        # save never leaves a broken copy under the image's name.
        fd, tmp = _mkstemp(out_dir, ".png.tmp")
        os.close(fd)
        try:
            clean.save(tmp, format="PNG", optimize=True)
            if os.path.getsize(tmp) <= 0:
                raise OSError("the cleaned file is unexpectedly empty (0 bytes)")
            # same name (+ suffix on collision; an identical earlier copy is reused)
            dst, _ = _place_clean(tmp, out_dir, f"{name}.png", set())
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        _log(f"PNG Info: cleaned → {os.path.basename(dst)}")
        residual = _residual_metadata(dst)
        head = (f"<b>Done.</b> Saved to <code>{html.escape(out_dir)}</code> as "
                f"<code>{html.escape(os.path.basename(dst))}</code> (download below)." + _fallback_note(out_dir))
        return gr.update(value=dst, visible=True), _msg(head + _residual_block(residual), "warn" if residual else "info")
    except Exception as e:  # noqa: BLE001
        return gr.update(visible=False), _msg(f"Error: {html.escape(_why(e))}", "err")


# ---------------------------------------------------------------------------
# Messages / reports (simple readable HTML)
# ---------------------------------------------------------------------------
def _has_subfolder(folder, skip_c=None):
    """True if the folder holds a subfolder other than the dedicated one (canonical path skip_c);
    stops at the first one found and never enters it."""
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                try:
                    if entry.is_dir() and not (skip_c and _canon(entry.path) == skip_c):
                        return True
                except (OSError, ValueError):
                    continue
    except (OSError, ValueError):
        pass
    return False


def _sendable(text):
    """text with any lone surrogate (half an emoji in a Windows name, bytes that are not UTF-8 in
    a Linux one) written as \\udXXX: Gradio 4 encodes every message as UTF-8 and sends an error
    instead of one that cannot be."""
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def _msg(text, kind="info"):
    text = _sendable(text)
    color = {"info": "#3b82f6", "warn": "#d97706", "err": "#dc2626"}.get(kind, "#3b82f6")
    return (
        f"<div style='padding:10px 12px;border-left:4px solid {color};"
        f"background:rgba(127,127,127,.08);border-radius:4px'>{text}</div>"
    )


def _errors_block(errors):
    """errors: (name as shown, message); Batch from Directory shows the path inside the input folder."""
    if not errors:
        return ""
    rows = "".join(
        f"<li><code>{html.escape(p)}</code> — {html.escape(msg)}</li>"
        for p, msg in errors[:20]
    )
    extra = f"<li>… and {len(errors) - 20} more (all listed in the console)</li>" if len(errors) > 20 else ""
    return f"<p>⚠️ Errors ({len(errors)}):</p><ul>{rows}{extra}</ul>"


def _shown(path, top=None):
    """A file as a report names it: its name alone or, for Batch from Directory (top: the input
    folder), its path inside top (the same name repeats in every date folder); the full path
    when it lies outside top."""
    if not top:
        return os.path.basename(path)
    try:
        rel = os.path.relpath(path, top)
    except ValueError:  # another drive
        return path
    return path if rel.startswith(os.pardir) else rel


def _more(items, top=None):
    """The last line of a list cut at 20 files (Batch from Directory logs every one of them)."""
    if len(items) <= 20:
        return ""
    return f"<li>… and {len(items) - 20} more{' (all listed in the console)' if top else ''}</li>"


def _residual_block(residual, top=None):
    if not residual:
        return ""
    rows = "".join(f"<li><code>{html.escape(_shown(p, top))}</code></li>" for p in residual[:20])
    extra = _more(residual, top)
    return (
        f"<p>❗ Warning: metadata still detected on these files "
        f"({len(residual)}):</p><ul>{rows}{extra}</ul>"
    )


_UPLOAD_SKIPPED = "not an image in a supported format (PNG, JPEG, WEBP, BMP, TIFF, GIF)"


def _skipped_block(skipped, top=None, why=None):
    if not skipped:
        return ""
    if why is None:
        # Only a host with a videos setting (Forge Neo, Wan models; see _video_folder) cleans a
        # video, in automatic cleaning.
        video = getattr(shared.opts, "outdir_videos", None) is not None
        why = ("format not supported here (AVIF, JXL, HEIF; "
               + ("a Wan video is cleaned only by automatic cleaning)" if video
                  else "videos are not cleaned on this web UI)"))
    rows = "".join(f"<li><code>{html.escape(_shown(p, top))}</code></li>" for p in skipped[:20])
    extra = _more(skipped, top)
    return (
        f"<p>❗ Not cleaned, {why}: any metadata in these files is still there ({len(skipped)}):</p>"
        f"<ul>{rows}{extra}</ul>"
    )


def _copies_block(dirty, suffix, top=None, damaged=()):
    """damaged: those among dirty that cannot be read (e.g. a damaged file)."""
    if not dirty:
        return ""
    why = " — cannot be read (e.g. a damaged file)"
    rows = "".join(f"<li><code>{html.escape(_shown(p, top))}</code>{why if p in damaged else ''}</li>"
                   for p in dirty[:20])
    extra = _more(dirty, top)
    return (
        f"<p>❗ Not cleaned: named like clean copies (suffix <code>{html.escape(suffix)}</code>), but "
        f"metadata was detected (or they cannot be read, or are in a format this extension does not write) "
        f"and their original is not next to them; "
        f"any metadata in them is still there, rename them to clean them "
        f"({len(dirty)}):</p><ul>{rows}{extra}</ul>"
    )


def _sidecar_block(sidecars, top=None):
    if not sidecars:
        return ""
    rows = "".join(f"<li><code>{html.escape(_shown(p, top))}</code></li>" for p in sidecars[:20])
    extra = _more(sidecars, top)
    return (
        f"<p>❗ These .txt files next to the cleaned images still contain the prompt and the "
        f"parameters (e.g. written by the web UI's «save_txt» option); they were left untouched "
        f"({len(sidecars)}):</p><ul>{rows}{extra}</ul>"
    )


def _hardlink_block(linked):
    """linked: names as shown; Batch from Directory shows the path inside the input folder."""
    if not linked:
        return ""
    rows = "".join(f"<li><code>{html.escape(p)}</code></li>" for p in linked[:20])
    extra = f"<li>… and {len(linked) - 20} more (all listed in the console)</li>" if len(linked) > 20 else ""
    return (
        f"<p>❗ These images had other names (hard links): only the name cleaned here now leads to the "
        f"clean file, the other names still lead to the old one and may still hold its metadata "
        f"({len(linked)}):</p><ul>{rows}{extra}</ul>"
    )


def _unreadable_block(unreadable, top):
    if not unreadable:
        return ""
    rows = "".join(
        f"<li><code>{html.escape(_shown(p, top))}</code> — {html.escape(why)}</li>" for p, why in unreadable[:20]
    )
    extra = f"<li>… and {len(unreadable) - 20} more</li>" if len(unreadable) > 20 else ""
    return (
        f"<p>❗ Folders that could not be scanned, their images were not cleaned "
        f"({len(unreadable)}):</p><ul>{rows}{extra}</ul>"
    )


def _batch_report(ok, errors, residual, total, out_dir, skipped=()):
    """total: every file received, also those skipped (not a supported image)."""
    not_images = f" — not supported: {len(skipped)}" if skipped else ""
    head = (
        f"<b>Done.</b><br>"
        f"Images received: {total} — cleaned: {ok} — errors: {len(errors)}{not_images}.<br>"
        + (f"Saved to <code>{html.escape(out_dir)}</code> — also downloadable below." + _fallback_note(out_dir) if ok
           else "Nothing was saved.")
    )
    kind = "err" if errors else ("warn" if residual or skipped else "info")
    return _msg(head + _residual_block(residual) + _skipped_block(list(skipped), why=_UPLOAD_SKIPPED)
                + _errors_block(errors), kind)


def _folder_line(folder):
    """Batch from Directory: the line that names the folder of a run, at the top of its final
    message (a run can end after the folder box was changed and the button clicked again)."""
    return f"Folder: <code>{html.escape(os.path.abspath(folder))}</code><br>"


def _dir_report(ok, errors, residual, mode, suffix, total, reused=0, skipped=(), unreadable=(), top="",
                sidecars=(), copies=0, dirty=(), linked=(), damaged=(), ext_dir=None, preserve=None):
    if mode == MODE_OVERWRITE:
        where = "overwriting the originals"
    elif mode == MODE_FOLDER:
        # The folder and structure the run used (read when it started: Settings can change meanwhile).
        if preserve is None:
            preserve = getattr(shared.opts, "mr_preserve_structure", True)
        struct = " (subfolder structure preserved)" if preserve else ""
        where = f"in <code>{html.escape(ext_dir or _extension_dir())}</code>{struct}"
    else:
        where = f"as clean copies (suffix <code>{html.escape(suffix)}</code>) in the same folders"
    folder = _folder_line(top) if top else ""
    head = (
        f"<b>Done.</b><br>{folder}"
        f"Images found: {total} — cleaned: {ok} — errors: {len(errors)}.<br>"
        + (f"Saved {where}." if ok else "Nothing was saved.")
    )
    if reused:
        head += f"<br>Already there from an earlier run (identical copy kept, not saved again): {reused}."
    if copies:
        head += (f"<br>Skipped as clean copies (name ending with the suffix <code>{html.escape(suffix)}</code>): "
                 f"{copies}.")
    kind = "err" if errors else ("warn" if residual or skipped or unreadable or sidecars or dirty or linked
                                 else "info")
    return _msg(head + _residual_block(residual, top) + _sidecar_block(list(sidecars), top)
                + _hardlink_block(list(linked)) + _copies_block(list(dirty), suffix, top, damaged)
                + _skipped_block(list(skipped), top) + _unreadable_block(list(unreadable), top)
                + _errors_block(errors), kind)


# ---------------------------------------------------------------------------
# Top tab UI (Extras-style: Single Image / Batch Process / Batch from Directory)
# ---------------------------------------------------------------------------
# Gradio 3 (AUTOMATIC1111 1.10) and Gradio 4 (Forge Neo) name some arguments differently.
try:
    _GRADIO_MAJOR = int(str(getattr(gr, "__version__", "4")).split(".")[0])
except ValueError:
    _GRADIO_MAJOR = 4
_JS_ARG = "js" if _GRADIO_MAJOR >= 4 else "_js"  # the JavaScript run before an event handler


def _ui_fn(fn):
    """The handler to wire to a button of the tab. Gradio 3 without its queue (AUTOMATIC1111
    launched with --no-gradio-queue) refuses to start the web UI when a handler takes a
    gr.Progress: there the handler is wired without it (the same cleaning, no progress bar)."""
    if _GRADIO_MAJOR < 4 and getattr(getattr(shared, "cmd_opts", None), "no_gradio_queue", False):
        return lambda *args: fn(*args)
    return fn


def _no_result(shown: int):
    """Single Image / Batch Process / the PNG Info button: the message emptied, the other
    shown - 1 outputs (preview, download) hidden."""
    return ("",) + tuple(gr.update(visible=False) for _ in range(shown - 1))


def _upload_changed(count, shown: int):
    """The PNG Info button: another image loaded (or the image removed). Counted (a clean still
    running compares the count when it ends), and the last result goes."""
    return ((count or 0) + 1,) + _no_result(shown)


def _result_if_current(started, count, shown: int, image=None):
    """The PNG Info button, last step: a clean that was still running when another image was
    loaded (or the image removed) ends with its result about the previous image, which goes
    again; otherwise nothing changes. With an image loaded meanwhile, it says that image was not
    cleaned: both Gradio versions drop the cleaning step of a click on the button while the
    previous clean still runs (see the wiring in _on_after_component)."""
    if started == count:
        return tuple(gr.update() for _ in range(shown))
    if image is not None:
        return (_PNGINFO_CHANGED,) + _no_result(shown)[1:]
    return _no_result(shown)


_PNGINFO_CHANGED = _msg("Not cleaned: the image changed while the previous one was still being cleaned. "
                        "Click «Remove metadata» again.", "warn")


# Single Image / Batch Process. In one browser tab the web UI drops a click while the clean of
# the previous one is still running, but runs the first step of that click; and another image
# can be uploaded while a clean runs. So the clean shows no result itself: its result goes, with the upload it is about,
# into a ticket that the last step of the button shows only while that upload is still the one
# uploaded. The first step of every click empties the ticket.
_UPLOAD_CHANGED = _msg("Not cleaned: the upload changed while the previous clean was still running. "
                       "Click «Clean metadata» again.", "warn")
# Shown when the progress bar ends: the last step, which always replaces it, can take seconds
# (the web UI hashes and copies every upload and every cleaned file of a large Batch Process).
_PREPARING = _msg("⏳ Preparing the result… please wait.", "info")


def _upload_key(files):
    """Single Image / Batch Process: the upload a clean is about, as the paths Gradio hands over
    (a string on Gradio 4, a file object with .name on Gradio 3; the same path each time a step
    takes the same upload), or None without an upload."""
    items = files if isinstance(files, (list, tuple)) else ([] if files is None else [files])
    return tuple(str(f) if isinstance(f, str) else getattr(f, "name", None) for f in items) or None


def _ticketed(clean, shown: int, where: str):
    """Single Image / Batch Process, cleaning step of the button: the message box (where Gradio
    draws the progress bar) says the result is being prepared, and the result of `clean` goes into
    the ticket, with the upload it is about. An unexpected error becomes the message of the
    ticket. The step keeps the name of `clean`: Gradio 4 names the API endpoint of an event after
    its function (/clean_single, /clean_batch)."""
    def run(files, progress=gr.Progress()):
        key = _upload_key(files)
        try:
            result = tuple(clean(files, progress))
        except Exception as e:  # noqa: BLE001
            _log(f"{where}: ERROR: {_why(e)}")
            result = (_msg(f"Error: {html.escape(_why(e))}", "err"),) + _no_result(shown)[1:]
        return _PREPARING, (key, result)
    # Not functools.wraps: its __wrapped__ would make Gradio read the signature of `clean`.
    run.__name__ = run.__qualname__ = getattr(clean, "__name__", "run")
    return run


def _shown_if_current(ticket, current, shown: int):
    """Single Image / Batch Process, last step of the button (the only one that shows a result):
    the result in the ticket while its upload is still the one uploaded; a message asking to click
    again when another image was uploaded meanwhile; nothing without a ticket (a click came after
    that clean, or it failed) or without an upload."""
    if ticket is None:
        return _no_result(shown)
    key, result = ticket
    now = _upload_key(current)
    if key == now:
        # copies: Gradio changes the update dictionaries it is given
        return tuple(dict(v) if isinstance(v, dict) else v for v in result)
    if now is not None:
        return (_UPLOAD_CHANGED,) + _no_result(shown)[1:]
    return _no_result(shown)


def on_ui_tabs():
    with gr.Blocks(analytics_enabled=False) as ui_tab:
        gr.HTML(
            "<p style='opacity:.75;margin:.4em 0 1em'>Removes everything readable by "
            "«PNG Info» (prompt, parameters, EXIF, XMP, …) from your images, except a prompt "
            "hidden in the pixels themselves (a stealth infotext), which is only reported. "
            "PNG, lossless WEBP and TIFF are rewritten losslessly (a 16-bit colour TIFF and a "
            "16-bit animated PNG are left as they are and listed as an error, and so are a TIFF "
            "with an extra channel that cannot be kept, e.g. a saved mask, one that shows a "
            "thumbnail and hides the full photo behind it, e.g. a renamed raw file, a scientific "
            "grayscale TIFF whose values cannot be kept and, on "
            "AUTOMATIC1111, an animated PNG that cannot be written back as an animation, e.g. a "
            "fade of its transparency (its see-through parts change where its colours do not) or a "
            "frame (or identical frames in a row) shown for 65.5 seconds or more); JPEG keeps its "
            "original quality; lossy WEBP is re-encoded at high quality (95). The colour profile "
            "(ICC) is removed too, so a photo with a wide-gamut profile may look duller.</p>"
        )
        with gr.Tabs(elem_id="metadata_removal_tabs"):

            with gr.TabItem("Single Image", elem_id="mr_tab_single"):
                with gr.Row():
                    with gr.Column():
                        # No `type`: each Gradio's default hands over the upload's path (a string on
                        # Gradio 4, a file object with .name on Gradio 3, which refuses "filepath").
                        single_in = gr.File(
                            label="Image",
                            file_count="single",
                            file_types=_IMG_TYPES,
                        )
                        single_btn = gr.Button("Clean metadata", variant="primary")
                    with gr.Column():
                        single_preview = gr.Image(label="Cleaned image", interactive=False, height="50vh", visible=False)
                        single_download = gr.File(label="Download cleaned image", interactive=False, visible=False)
                single_status = gr.HTML()
                single_ticket = gr.State(value=None)  # the result of the last clean, and its upload
                single_btn.click(
                    fn=lambda: (None,) + _no_result(3),
                    outputs=[single_ticket, single_status, single_preview, single_download],
                ).then(
                    fn=_ui_fn(_ticketed(clean_single, 3, "Single Image")),
                    inputs=[single_in],
                    outputs=[single_status, single_ticket],
                ).then(
                    fn=lambda ticket, current: _shown_if_current(ticket, current, 3),
                    inputs=[single_ticket, single_in],
                    outputs=[single_status, single_preview, single_download],
                    show_progress="hidden",
                )
                # Another image loaded (or the image removed): the result of the previous one goes
                # (that of a clean still running then is not shown, see _shown_if_current).
                single_in.change(fn=lambda: _no_result(3),
                                 outputs=[single_status, single_preview, single_download],
                                 show_progress="hidden")

            with gr.TabItem("Batch Process", elem_id="mr_tab_batch"):
                batch_in = gr.File(
                    label="Images (drop here or click to choose)",
                    file_count="multiple",
                    file_types=_IMG_TYPES,
                    height=320,
                )
                batch_btn = gr.Button("Clean metadata", variant="primary")
                batch_status = gr.HTML()
                batch_download = gr.File(label="Download cleaned images", file_count="multiple", interactive=False, height=320, visible=False)
                batch_ticket = gr.State(value=None)  # the result of the last clean, and its uploads
                batch_btn.click(
                    fn=lambda: (None,) + _no_result(2),
                    outputs=[batch_ticket, batch_status, batch_download],
                ).then(
                    fn=_ui_fn(_ticketed(clean_batch, 2, "Batch Process")),
                    inputs=[batch_in],
                    outputs=[batch_status, batch_ticket],
                ).then(
                    fn=lambda ticket, current: _shown_if_current(ticket, current, 2),
                    inputs=[batch_ticket, batch_in],
                    outputs=[batch_status, batch_download],
                    show_progress="hidden",
                )
                # Other images loaded (or the images removed): the result of the previous ones goes
                # (that of a clean still running then is not shown, see _shown_if_current).
                batch_in.change(fn=lambda: _no_result(2),
                                outputs=[batch_status, batch_download], show_progress="hidden")

            with gr.TabItem("Batch from Directory", elem_id="mr_tab_dir"):
                dir_in = gr.Textbox(label="Input directory",
                                    placeholder=r"e.g. <web UI folder>\output\txt2img-images (outputs\ on AUTOMATIC1111)")
                dir_recursive = gr.Checkbox(value=False, label="Include subfolders")
                gr.HTML(
                    "<div style='opacity:.7;font-size:.9em;line-height:1.4'>"
                    "Where cleaned images are saved (dedicated folder / overwrite / copy in the "
                    "same folder) is configured in <b>Settings → Metadata Removal</b>.</div>"
                )
                dir_btn = gr.Button("Clean metadata", variant="primary")
                dir_status = gr.HTML()
                dir_done = gr.Textbox(visible=False)  # changes after an overwrite: see _wire_reload
                dir_rewritten = gr.State(set())  # the images overwritten: see _ib_rewrote
                _IB["signals"].append((dir_done, dir_rewritten))
                dir_btn.click(
                    # Immediate feedback + visible box: this gives Gradio's progress bar
                    # somewhere to draw (on an empty HTML it isn't visible and it looks
                    # like "nothing happens").
                    # (A click while a folder is still being cleaned starts nothing: said here.)
                    fn=_dir_start,
                    outputs=[dir_status],
                ).then(
                    fn=_ui_fn(clean_directory),
                    inputs=[dir_in, dir_recursive, dir_rewritten],
                    outputs=[dir_status],
                    api_name=False,  # its endpoint is the one below
                ).then(
                    fn=_ib_signal,
                    inputs=[dir_rewritten],
                    outputs=[dir_done],
                    show_progress="hidden",
                )
                if _GRADIO_MAJOR >= 4:
                    # The API endpoint /clean_directory, for programs: a call must give a value for every
                    # input of the event, a gr.State included, so it has an event of its own with only the
                    # two inputs of the function, on a button that is never shown. (Gradio 3 names no
                    # endpoint by itself.)
                    gr.Button("", visible=False).click(
                        fn=clean_directory,
                        inputs=[dir_in, dir_recursive],
                        outputs=[dir_status],
                        api_name="clean_directory",
                    )

    return [(ui_tab, TAB_TITLE, "metadata_removal_tab")]


# ===========================================================================
# 3) Image Browser integration (AlUlkesh): "Delete metadata" button
#    injected next to the "Delete" button, without modifying that extension.
# ===========================================================================
# The web UI's output folder settings (a host lacks some of them: hires and videos are Forge Neo's).
_OUTDIR_KEYS = ("outdir_samples", "outdir_txt2img_samples", "outdir_hires_samples", "outdir_img2img_samples",
                "outdir_extras_samples", "outdir_videos", "outdir_grids", "outdir_txt2img_grids",
                "outdir_img2img_grids", "outdir_save", "outdir_init_images")


def _in_output_folders(path):
    """True if the file path lies in the images root or in the folder of an output setting of the
    web UI (also typed through a junction, a symlink or in another letter case: see _canon).
    --hide-ui-dir-config locks all of them on both hosts (their components are hidden, and
    modules/options.py refuses to set such a setting), so none can be pointed elsewhere.
    An images root that is a whole drive (the txt2img folder is at the top of a drive)
    counts only when it is itself set as an output folder: else only «Metadata Removal» in it
    does, under that name (the flag does not lock the setting that changes it)."""
    root = _images_root()
    try:
        if _is_drive_root(root):
            root = os.path.join(root, TAB_TITLE)
    except (OSError, ValueError):
        root = ""
    folders = [root] + [getattr(shared.opts, key, "") for key in _OUTDIR_KEYS]
    try:
        canon = _canon(path)
    except (OSError, ValueError):
        return False
    for folder in folders:
        if isinstance(folder, str) and folder.strip():
            try:
                if _is_within(canon, _canon(folder.strip())):
                    return True
            except (OSError, ValueError):
                pass
    return False


# Why this extension refuses an image, in words of its own: the Image Browser button shows them.
_REFUSALS = (_BUDGET_ERROR, _FRAMES_ERROR, _FORMAT_ERROR, _FRAME_SIZES_ERROR, _PSD_ERROR, _BMP_RLE_ERROR,
             _TIFF_DEEP_ERROR, _TIFF_CHANNEL_ERROR, _TIFF_PHOTO_ERROR, _TIFF_SIGN_ERROR, _TIFF_WHITE_ERROR,
             _APNG_DEEP_ERROR, _APNG_ALPHA_ERROR, _APNG_DURATION_ERROR,
             _GONE_ERROR, _CHANGED_ERROR, _PERMISSIONS_ERROR)


def ib_delete_metadata(img_file_name, rewritten=None):
    """Clean the image selected in the Image Browser according to the Settings.

    Returns TWO values: the parameters text for the «Generation Info» box (emptied only when
    the image was overwritten, i.e. the selected file itself is clean now: the Image Browser can
    then write there the text of a .txt with the same name, see _ib_reload; left as it is when a
    copy was made or nothing was cleaned: the Image Browser read it from the file, e.g. from the
    EXIF of a JPEG, which this function cannot read back) and a confirmation HTML message
    to show below the button — so the action is visible even when the original stays
    intact (e.g. dedicated-folder mode). rewritten: the page's set of the images overwritten
    (see _ib_rewrote), filled here."""
    try:
        path = img_file_name
        if not path:
            return gr.update(), _msg("Select a supported image first.", "warn")
        if (getattr(getattr(shared, "cmd_opts", None), "hide_ui_dir_config", False)
                and not _in_output_folders(path)):
            # As Batch from Directory: the web UI forbids working on the server's folders from the
            # UI, and the path is the value the browser sends as the selected file (also through the
            # API). Checked before the file, so that not even its existence can be probed.
            _log(f"Image Browser: {path} not cleaned: outside the web UI's output folders "
                 "(--hide-ui-dir-config)")
            return gr.update(), _msg(f"<code>{html.escape(os.path.basename(path))}</code> was NOT cleaned: the "
                                     "web UI was launched with <code>--hide-ui-dir-config</code>, only images in "
                                     "its output folders can be cleaned.", "err")
        if not os.path.isfile(path):
            # Still shown by the Image Browser, but moved or deleted outside it (or on a drive
            # that is not connected now). Windows with long paths off says the same of a long path.
            why = "the file is not there any more (moved, deleted or on a disconnected drive)"
            if _too_long(path):
                why += ", or its path is too long for Windows (260 characters or more, an emoji counts as two)"
            _log(f"Image Browser: {path} not cleaned: {why}")
            return gr.update(), _msg(f"<code>{html.escape(os.path.basename(path))}</code> was NOT cleaned: {why}.",
                                     "warn")
        if not _is_supported(path):
            # The Image Browser also lists formats this extension does not rewrite (AVIF, SVG, videos).
            ext = os.path.splitext(path)[1] or "(none)"
            return gr.update(), _msg(f"Not a supported image format (<code>{html.escape(ext)}</code>): "
                                     f"<code>{html.escape(os.path.basename(path))}</code> was NOT cleaned, "
                                     "any metadata in it is still there.", "warn")
        mode, suffix = _output_settings()
        name = os.path.basename(path)
        if (mode == MODE_COPY and os.path.splitext(name)[0].endswith(suffix)
                and _removable_metadata(path) == []):
            # A clean copy (the Image Browser lists it next to its original): copying it again
            # would only add a_clean_clean.png. As Batch from Directory, it is left as it is; one
            # that still holds metadata a cleaning removes gets a clean copy below, and one that
            # cannot be read (None) is not called clean: it is cleaned or reported as an error.
            _log(f"Image Browser: {name} is already a clean copy, no new copy made")
            residual = [path] if _residual_metadata(path) else []
            return gr.update(), _msg(f"<code>{html.escape(name)}</code> is already a clean copy (its name ends "
                                     f"with the copy suffix <code>{html.escape(suffix)}</code>): no new copy "
                                     "was made." + _residual_block(residual), "warn" if residual else "info")
        reused, linked = False, []
        if mode == MODE_FOLDER:
            ext_dir = _extension_dir()
            offline = _dedicated_folder_problem(ext_dir)
            if offline:
                _log(f"Image Browser: {name} not cleaned: the dedicated folder {ext_dir} is not available")
                return gr.update(), _msg(f"<code>{html.escape(name)}</code> was NOT cleaned. {offline}", "err")
            if ((_in_folder(_canon(os.path.dirname(path)), _canon(ext_dir), _dir_id(ext_dir))
                    or _inside_by_id(os.path.dirname(path), _dir_id(ext_dir)))
                    and _removable_metadata(path) == []):
                # Already in the dedicated folder (the Image Browser can list it, e.g. in its Others
                # tab): cleaning it into that folder again would only add x_1.webp, a JPEG or WEBP
                # encoded once more. As Batch from Directory, it is left as it is; one that still
                # holds metadata a cleaning removes (e.g. put there by hand) gets a clean copy below.
                _log(f"Image Browser: {name} is already in the dedicated folder, no new copy made")
                residual = [path] if _residual_metadata(path) else []
                return gr.update(), _msg(f"<code>{html.escape(name)}</code> is already in the dedicated folder "
                                         f"<code>{html.escape(ext_dir)}</code>, with no metadata a cleaning "
                                         "would remove: no new copy was made." + _residual_block(residual),
                                         "warn" if residual else "info")
            # original name (+ suffix on collision; an identical earlier copy is reused)
            dst, reused = _clean_into(path, ext_dir, os.path.basename(path), set())
        else:
            dst = _disk_dst(path, mode, suffix, set())
            taken = _copy_taken(dst, suffix) if mode == MODE_COPY else None
            if taken:
                _log(f"Image Browser: {name} not copied: {taken}")
                return gr.update(), _msg(f"<code>{html.escape(name)}</code> was not copied: {html.escape(taken)}.",
                                         "err")
            shared_file = mode == MODE_OVERWRITE and _has_other_names(dst)
            rewrote = strip_file(path, dst) is not False  # False: left as it is (clean already)
            if mode == MODE_OVERWRITE:
                # Also when it was clean already: this click empties its «Generation Info», and the
                # copy in the page can be older than a cleaning made elsewhere.
                _ib_rewrote(rewritten, dst)
            if not _has_data(dst):
                raise OSError(_NOT_WRITTEN)
            linked = [os.path.basename(path)] if shared_file and rewrote else []
        _log(f"Image Browser: cleaned {os.path.basename(path)} → {os.path.basename(dst)} (mode: {mode})")
        sidecar = []
        if mode == MODE_OVERWRITE:
            note = f"Metadata removed from <code>{html.escape(os.path.basename(path))}</code> (original overwritten)."
            sidecar = _params_txts(path, dst)
        elif mode == MODE_FOLDER:
            saved = "Identical clean copy already" if reused else "Cleaned copy saved"
            note = (f"{saved} in <code>{html.escape(ext_dir)}</code> "
                    f"as <code>{html.escape(os.path.basename(dst))}</code>.")
        else:
            note = f"Clean copy saved as <code>{html.escape(os.path.basename(dst))}</code>."
        residual = [dst] if _residual_metadata(dst) else []
        if mode == MODE_OVERWRITE and not residual:
            _image_browser_forget([path, dst])
        box = _read_geninfo(path) if mode == MODE_OVERWRITE else gr.update()
        return box, _msg("<b>Done.</b> " + note + _residual_block(residual)
                         + _sidecar_block(sidecar, os.path.dirname(path))
                         + _hardlink_block(linked), "warn" if residual or sidecar or linked else "info")
    except Exception as e:  # noqa: BLE001
        _log(f"ERROR cleaning from Image Browser: {img_file_name}")
        traceback.print_exc()
        # Named: it can arrive after another image was selected.
        name = os.path.basename(img_file_name) if isinstance(img_file_name, str) else ""
        what = f" <code>{html.escape(name)}</code>" if name else ""
        # Other errors: "see console", which has their traceback.
        why = (_why(e) if _long_path_error(e) or isinstance(e, (MemoryError, _TooLarge))
               or any(reason in str(e) for reason in _REFUSALS) else "")
        if why:
            return gr.update(), _msg(f"{what.strip()} was NOT cleaned: {html.escape(why.rstrip('.'))}.", "err")
        return gr.update(), _msg(f"Error while cleaning{what} (see console).", "err")


# The Image Browser button cleans one image at a time. A click while an image is still being
# cleaned starts nothing and says so: in the same browser tab both Gradio versions drop the
# cleaning step of such a click without a word (its first step still runs), and the message of
# the earlier image then stood under the one selected meanwhile, which kept its prompt.
_IB_LOCK = threading.Lock()
_IB_RUNNING = [""]  # the path of the image being cleaned


def _ib_key(path):
    """The form of an image's path that tells whether two clicks are on the same file."""
    return os.path.normcase(os.path.abspath(path)) if isinstance(path, str) and path else ""


# Also for a click from another browser tab, or after the page was reloaded: the message of the
# image being cleaned goes only to the page whose click started it (as _DIR_BUSY_TAIL).
_IB_BUSY_TAIL = ("its message appears only in the browser tab where it was started (the console logs "
                 "\"Image Browser: done\" when it ends)")


def _ib_busy(img_file_name, toast=False):
    """Image Browser button: the message for a click while another image is still being cleaned
    (also as a pop-up with toast, see _toast). A click again on the image being cleaned is told
    where its message appears (an image with the same name in another folder is another image)."""
    name = os.path.basename(img_file_name) if isinstance(img_file_name, str) else ""
    other = os.path.basename(_IB_RUNNING[0])
    if name and _ib_key(img_file_name) == _ib_key(_IB_RUNNING[0]):
        if toast:
            _toast("{} is still being cleaned: " + _IB_BUSY_TAIL + ".", name)
        return _msg(f"<code>{html.escape(name)}</code> is still being cleaned: {_IB_BUSY_TAIL}.", "info")
    if toast:
        _toast(("{} was" if name else "This image was") + " NOT cleaned: another image"
               + (" ({})" if other else "") + " is still being cleaned: " + _IB_BUSY_TAIL
               + "; click again after that.", *[n for n in (name, other) if n])
    what = f"<code>{html.escape(name)}</code> was" if name else "This image was"
    which = f" (<code>{html.escape(other)}</code>)" if other else ""
    return _msg(f"{what} NOT cleaned: another image{which} is still being cleaned.<br>{_IB_BUSY_TAIL[0].upper()}"
                f"{_IB_BUSY_TAIL[1:]}; click again after that.", "warn")


def _ib_start(img_file_name):
    """Image Browser button, first step: "in progress", or that this click starts nothing."""
    if not _IB_LOCK.locked():
        return _msg("⏳ Cleaning metadata…", "info")
    return _ib_busy(img_file_name, toast=True)


def _ib_clean(img_file_name, rewritten=None):
    """Image Browser button, cleaning step: the message, and the new «Generation Info» together
    with the file it belongs to (kept for the last step). One image at a time (see _IB_LOCK).
    rewritten: as in ib_delete_metadata."""
    if not _IB_LOCK.acquire(blocking=False):
        return None, _ib_busy(img_file_name)
    try:
        _IB_RUNNING[0] = img_file_name if isinstance(img_file_name, str) else ""
        box, msg = ib_delete_metadata(img_file_name, rewritten)
    finally:
        _IB_RUNNING[0] = ""
        _IB_LOCK.release()
        # The line _IB_BUSY_TAIL names, whatever the result.
        _log("Image Browser: done" + (f" — {os.path.basename(img_file_name)}" if isinstance(img_file_name, str)
                                      and img_file_name else ""))
    return [img_file_name, box], msg


def _ib_show_info(current, result):
    """Image Browser button, last step: the new «Generation Info», only while the cleaned image is
    still the selected one (another image selected meanwhile keeps the info the Image Browser
    loaded for it)."""
    if isinstance(result, (list, tuple)) and len(result) == 2 and result[0] == current:
        return result[1]
    return gr.update()


# «Additional Generation Info» of a clean image, until it is selected again.
_IB_NOTHING_FOUND = "<div><p>Nothing found in the image.<p></div>"


def _ib_show_info_add(current, result):
    """_ib_show_info, plus the Image Browser's «Additional Generation Info» HTML box (filled from
    the file when an image is selected, see its option image_browser_info_add): after an
    overwrite it shows what this step writes in «Generation Info» (not the text of a .txt with the
    same name, which the Image Browser can put there next: see _ib_reload), in a text of this extension
    ("Nothing found in the image." for a clean image). When the image is selected again the
    Image Browser fills the box itself (with modules.extras.run_pnginfo, which always lists the
    "parameters" key: "parameters" and "None" for a clean image)."""
    box = _ib_show_info(current, result)
    if not isinstance(box, str):
        return box, gr.update()
    if not box:
        return box, _IB_NOTHING_FOUND
    return box, f"<div><p><b>parameters</b></p><p>{html.escape(box).replace(chr(10), '<br>')}</p></div>"


def _ib_rewrote(rewritten, path):
    """Note in rewritten that the image at path was overwritten, for _ib_forget_copies: its resolved
    path and its file id, so that the same image is recognized under another way to write its path.

    rewritten is the set of a gr.State of the button that cleans: each page of the browser has its
    own, so a cleaning started in one page never answers for another one. The cleaning fills it in
    place, one image at a time: what was overwritten counts also when the cleaning then stops with an
    error. Without tabs of the Image Browser in the page nobody would empty it: nothing is noted."""
    if rewritten is None or not _IB["wired"]:
        return
    try:
        rewritten.update(key for key in (_canon(path), _dir_id(path)) if key)
    except (OSError, ValueError):
        pass


def _ib_signal(rewritten):
    """Batch from Directory and Image Browser button, last step: a new value for the hidden box that
    has the images selected in the Image Browser loaded again (see _wire_reload), when the cleaning
    overwrote an image (see _ib_rewrote)."""
    return str(time.time()) if rewritten else gr.update()


def _ib_reloadable(name):
    """Whether name, the «File Name» of a tab of the Image Browser, is an image to load again. (It
    comes from the browser: with --hide-ui-dir-config the same limit as the button.)"""
    return (isinstance(name, str) and bool(name) and _is_supported(name) and os.path.isfile(name)
            and not (getattr(getattr(shared, "cmd_opts", None), "hide_ui_dir_config", False)
                     and not _in_output_folders(name)))


def _ib_forget_copies(rewritten, *names, adds=()):
    """After an overwrite, first step for the images selected in the tabs of the Image Browser (see
    _wire_reload): where the file was overwritten and holds nothing to clean any more, the copy made
    when it was selected and its «Generation Info» leave the page at once, all in one short message, and
    its «Additional Generation Info» box, if shown, says that nothing was found (see _ib_show_info_add).
    rewritten: the sets of this page's cleaning buttons (see _ib_rewrote), emptied here. An image that
    no cleaning of this page overwrote keeps them (on Gradio 3 an emptied box can stay empty, see
    _ib_reload: «Send to img2img» would send an empty prompt). On Gradio 3 the clean
    image can take seconds to arrive, and a large one may never do: meanwhile the «Send to» buttons
    send no image instead of the old one with its prompt. (It is loaded again below, also when its
    value is the same as before: on Forge Neo an image generated since the web UI was started is
    served from its own path.) adds: for each name, whether its tab shows the «Additional Generation
    Info» box. Returns the hidden images, the «Generation Info» boxes, then those boxes."""
    cleaned, done = [], set()
    for keys in rewritten:
        while keys:  # one by one: a cleaning still running can add to it meanwhile
            done.add(keys.pop())
    for name in names:
        try:
            clean = (_ib_reloadable(name) and (_canon(name) in done or _dir_id(name) in done)
                     and _removable_metadata(name) == [])
        except Exception:  # noqa: BLE001 - loaded again all the same
            clean = False
        cleaned.append(clean)
    return ([None if clean else gr.update() for clean in cleaned]
            + ["" if clean else gr.update() for clean in cleaned]
            + [_IB_NOTHING_FOUND if clean else gr.update() for clean, add in zip(cleaned, adds) if add])


def _ib_reload(*values):
    """After an overwrite, the next steps: the path of the image selected in a tab of the Image
    Browser for its hidden image, the copy its «Send to» buttons use, so that they send the file as
    it is now. values: what an earlier step already sent for each tab (None in the first), then the
    «File Name» of each. The last step only corrects a tab where another image was selected, or the
    same one cleaned, after the first. The Image Browser then reads the info again, as when an image
    is selected: without parameters in the image, the text of a .txt with the same name (if any)
    goes into «Generation Info» (on Gradio 3 that second reading can get lost: the box stays empty until
    another image is selected and then this one again; the same one alone gives the same value, and
    nothing is read). An image that was not cleaned (_ib_forget_copies left its copy) gives
    the same value: nothing happens in the page. Returns what was sent for each tab, then the hidden
    images."""
    half = len(values) // 2
    sents, images = [], []
    for sent, name in zip(values[:half], values[half:]):
        image = gr.update()
        try:
            if _ib_reloadable(name):
                info = os.stat(name)
                now = [name, info.st_size, info.st_ino]
                if now != sent:
                    sent, image = now, name
        except Exception:  # noqa: BLE001 - the tab stays as it is
            pass
        sents.append(sent)
        images.append(image)
    return sents + images


# State to hook the Image Browser components as they are created. "tabs": the «File Name», the
# hidden image, the «Generation Info» and the «Additional Generation Info» (None when the Image
# Browser's option image_browser_info_add does not show it) of each of its tabs; "signals": the
# hidden boxes that change after an overwrite, each with the state that holds the images overwritten (see
# _ib_rewrote); "wired": whether the signals reach a tab of the Image Browser.
_IB = {"last_base": None, "pending": {}, "tabs": [], "signals": [], "wired": False}
_DEL_SUFFIX = "_image_browser_del_img_btn"
_HIDDEN_SUFFIX = "_image_browser_hidden_image"


def _wire_reload():
    """Every signal has the images selected in the Image Browser loaded again (see
    _ib_forget_copies and _ib_reload), also in the tab where its button was clicked.

    Called at the web UI's footer, created after all the tabs: only there one event can reach the
    components of all the tabs. A tab hidden in the Settings (hidden_tabs) is not in the page: its
    components are left out, an event that names them would break the page."""
    from gradio.context import Context
    page = Context.root_block.blocks

    def there(component):
        return page.get(component._id) is component

    tabs = [t for t in _IB["tabs"] if all(there(c) for c in t if c is not None)]
    if not tabs:
        return
    signals = [s for s in _IB["signals"] if all(there(c) for c in s)]
    relay = gr.Textbox(visible=False)  # changes with any signal
    for signal, _ in signals:
        signal.change(fn=lambda value: value, inputs=[signal], outputs=[relay], show_progress="hidden")
    names, images, infos, boxes = (list(column) for column in zip(*tabs))
    adds = [box is not None for box in boxes]
    sents = [gr.State(None) for _ in tabs]
    # All the sets, not only the one of the signal: of two signals close together the page can drop one.
    sets = [rewritten for _, rewritten in signals]
    step = relay.change(fn=lambda *values: _ib_forget_copies(values[:len(sets)], *values[len(sets):], adds=adds),
                        inputs=sets + names, outputs=images + infos + [box for box in boxes if box is not None],
                        show_progress="hidden")
    for sent, name, image in zip(sents, names, images):
        # One tab after the other: Gradio 3 sends the image inside the message, and large messages
        # sent together get lost.
        step = step.then(fn=lambda now: _ib_reload(None, now), inputs=[name], outputs=[sent, image],
                         show_progress="hidden")
    step.then(fn=_ib_reload, inputs=sents + names, outputs=sents + images, show_progress="hidden")
    _IB["tabs"], _IB["signals"], _IB["wired"] = [], [], True  # wired once


def _on_after_component(component, **kwargs):
    """Inject the "Delete metadata" button next to the Image Browser's "Delete".

    For each of its tabs the Image Browser creates, in this order: the Delete button
    (elem_id "<base>_image_browser_del_img_btn"), the "Additional Generation Info" HTML box,
    the "Generation Info" Textbox, then the "File Name" Textbox (which holds the path). We
    capture these components (the HTML box only when it is there) and wire the click. The hidden
    image (elem_id "<base>_image_browser_hidden_image") comes later: it gets a step of its own.
    The web UI's footer comes last: there the tabs are wired to load it again (see _wire_reload).
    Everything in try/except: if something doesn't match, the Image Browser stays intact.
    """
    try:
        eid = getattr(component, "elem_id", None) or ""

        # --- "PNG Info" tab: "Remove metadata" button under the source image ---
        if eid == "pnginfo_image":
            mr_btn = gr.Button("Remove metadata", elem_id="metadata_removal_pnginfo_btn", variant="primary")
            mr_status = gr.HTML()
            mr_download = gr.File(label="Cleaned image (download)", interactive=False, visible=False)
            mr_fname = gr.Textbox(visible=False, elem_id="metadata_removal_pnginfo_fname")
            # The original name of the uploaded image doesn't reach the PIL object (Gradio
            # loses it). We recover it from the frontend by reading the URL of the image
            # shown in the PNG Info tab (Gradio keeps the name in the file path, without the
            # characters it drops from an upload's name, see _upload_name).
            grab_name_js = r"""(fname) => {
              try {
                const root = document.querySelector('#pnginfo_image');
                let name = '';
                if (root) {
                  for (const el of root.querySelectorAll('img')) {
                    if (el.src && el.src.indexOf('file=') !== -1) {
                      let u = decodeURIComponent(el.src.split('file=')[1].split('?')[0]);
                      u = u.replace(/\\/g, '/');
                      name = u.substring(u.lastIndexOf('/') + 1);
                      break;
                    }
                  }
                }
                return [name];
              } catch (e) { return ['']; }
            }"""
            mr_loads = gr.State(value=0)  # how many times the image changed
            mr_started = gr.State(value=0)  # that count when the last clean started
            # The name is read in a step of its own: Gradio 4 runs a step with a page script on
            # every click, also while it still runs for the click before, and drops only a step
            # without one (Gradio 3 drops both). So a click while the previous clean runs cleans
            # nothing on both, and the last step says the image loaded meanwhile was not cleaned.
            mr_btn.click(
                fn=lambda fname: fname,
                inputs=[mr_fname],
                outputs=[mr_fname],
                **{_JS_ARG: grab_name_js},
            ).then(
                fn=lambda img, fname, n: tuple(pnginfo_clean(img, fname)) + (n,),
                inputs=[component, mr_fname, mr_loads],
                outputs=[mr_download, mr_status, mr_started],
            ).then(
                fn=lambda started, n, img: _result_if_current(started, n, 2, img),
                inputs=[mr_started, mr_loads, component],
                outputs=[mr_status, mr_download],
                show_progress="hidden",
            )
            # Another image loaded (or the image removed): the result of the previous one goes,
            # also when its clean is still running (the last step above hides it again).
            component.change(fn=lambda n: _upload_changed(n, 2), inputs=[mr_loads],
                             outputs=[mr_loads, mr_status, mr_download], show_progress="hidden")
            return

        if eid.endswith(_DEL_SUFFIX):
            base = eid[: -len(_DEL_SUFFIX)]
            btn = gr.Button("Delete metadata", elem_id=f"{base}_metadata_removal_btn")
            status = gr.HTML()  # visual confirmation below the button
            _IB["pending"][base] = {"button": btn, "status": status, "info": None, "info_add": None,
                                    "add_next": False}
            _IB["last_base"] = base
            return

        if eid.endswith(_HIDDEN_SUFFIX):
            wired = _IB["pending"].get(eid[: -len(_HIDDEN_SUFFIX)], {}).pop("wired", None)
            if wired:
                last_step, name, info, info_add, rewritten = wired
                done = gr.Textbox(visible=False)  # changes after an overwrite: see _wire_reload
                last_step.then(fn=_ib_signal, inputs=[rewritten], outputs=[done], show_progress="hidden")
                _IB["tabs"].append((name, component, info, info_add))
                _IB["signals"].append((done, rewritten))
            return

        if eid == "footer":
            _wire_reload()
            return

        base = _IB["last_base"]
        if not base:
            return
        entry = _IB["pending"].get(base)
        if not entry:
            return

        label = getattr(component, "label", None)
        if isinstance(component, gr.HTML) and entry["info"] is None and entry["info_add"] is None:
            # Between Delete and «Generation Info»: the heading "Additional Generation Info", then
            # the HTML box it names (shown with the Image Browser's option image_browser_info_add).
            if entry["add_next"]:
                entry["info_add"], entry["add_next"] = component, False
            elif "Additional Generation Info" in str(getattr(component, "value", None) or ""):
                entry["add_next"] = True
        elif isinstance(component, gr.Textbox) and label == "Generation Info" and entry["info"] is None:
            entry["info"] = component
        elif isinstance(component, gr.Textbox) and label == "File Name":
            # "File Name" is the last of the three: now we wire the button.
            if entry["button"] is not None and entry["info"] is not None:
                result = gr.State(None)  # [cleaned file, its new «Generation Info»] of the last click
                rewritten = gr.State(set())  # the images overwritten: see _ib_rewrote
                last_step = entry["button"].click(
                    # Immediate "in progress" feedback: the box becomes visible and Gradio
                    # draws the loading animation on it while it works. (A click while an
                    # image is still being cleaned starts nothing: said here.)
                    fn=_ib_start,
                    inputs=[component],
                    outputs=[entry["status"]],
                ).then(
                    fn=_ib_clean,
                    inputs=[component, rewritten],
                    outputs=[result, entry["status"]],
                ).then(
                    # Reads «File Name» again: the user may have selected another image meanwhile.
                    fn=_ib_show_info_add if entry["info_add"] is not None else _ib_show_info,
                    inputs=[component, result],
                    outputs=[entry["info"]] + ([entry["info_add"]] if entry["info_add"] is not None else []),
                )
                # For the hidden image, created later. (The Image Browser always creates the HTML box,
                # in a panel shown only with its option.)
                shown = getattr(shared.opts, "image_browser_info_add", False)
                entry["wired"] = (last_step, component, entry["info"], entry["info_add"] if shown else None, rewritten)
                # Another image selected: the message about the previous one goes.
                component.change(fn=lambda: "", outputs=[entry["status"]], show_progress="hidden")
            _IB["last_base"] = None  # close the matching window for this tab
    except Exception:
        traceback.print_exc()


# ---------------------------------------------------------------------------
# Settings (the "Metadata Removal" submenu)
# ---------------------------------------------------------------------------
def on_ui_settings():
    section = ("metadata_removal", TAB_TITLE)
    shared.opts.add_option(
        "mr_output_mode",
        shared.OptionInfo(
            MODE_FOLDER,
            "When cleaning images on disk (Batch from Directory and the Image Browser button):",
            gr.Radio,
            {"choices": [MODE_FOLDER, MODE_COPY, MODE_OVERWRITE]},
            section=section,
        ),
    )
    shared.opts.add_option(
        "mr_folder_name",
        shared.OptionInfo(
            TAB_TITLE,
            "Dedicated folder name (created inside the images root, next to txt2img-images, extras-images, …)",
            section=section,
        ),
    )
    shared.opts.add_option(
        "mr_preserve_structure",
        shared.OptionInfo(
            True,
            "Dedicated-folder mode: recreate the source subfolder structure (Batch from Directory). "
            "If off, all cleaned images are placed flat into the dedicated folder.",
            section=section,
        ),
    )
    shared.opts.add_option(
        "mr_copy_suffix",
        shared.OptionInfo(
            "_clean",
            "Filename suffix for clean copies (used in 'Save a clean copy' mode)",
            section=section,
        ),
    )
    shared.opts.add_option(
        "mr_remove_sidecar_txt",
        shared.OptionInfo(
            True,
            "During automatic cleaning, also delete the sidecar .txt parameters file saved next to the image",
            section=section,
        ),
    )


# ---------------------------------------------------------------------------
# Tab positioning (between «Extras» and «PNG Info»):
# Forge orders the top tabs according to Settings -> UI Tab Order. An extension
# tab CANNOT be reliably inserted automatically among the native tabs: at extension
# startup the tab is not yet a valid "choice" and would be dropped. To position it,
# just set it ONCE (it stays saved):
#   Settings -> UI Tab Order -> pick "txt2img", "img2img", "Extras", "Metadata Removal"
#   in this order (listed tabs come first, the others after them)
#   -> Apply settings -> Reload UI
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Callback registration
# ---------------------------------------------------------------------------
script_callbacks.on_image_saved(_on_image_saved)
if hasattr(script_callbacks, "on_before_image_saved"):
    script_callbacks.on_before_image_saved(_on_before_image_saved)
script_callbacks.on_ui_tabs(on_ui_tabs)
script_callbacks.on_ui_settings(on_ui_settings)
script_callbacks.on_after_component(_on_after_component)
