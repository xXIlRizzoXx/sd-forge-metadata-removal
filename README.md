<div align="center">
  <img src="docs/img/cover.jpg" alt="Metadata Removal: removes prompt, parameters, seed, EXIF and XMP from Stable Diffusion images, for Forge Neo and AUTOMATIC1111" width="100%" />

  <br /><br />

  [![Forge Neo](https://img.shields.io/badge/Forge-Neo-7c3aed.svg)](https://github.com/Haoming02/sd-webui-forge-classic)
  [![AUTOMATIC1111](https://img.shields.io/badge/AUTOMATIC1111-1.10-7c3aed.svg)](https://github.com/AUTOMATIC1111/stable-diffusion-webui)
  [![License: MIT](https://img.shields.io/badge/license-MIT-a855f7.svg)](LICENSE)
</div>

# Metadata Removal — extension for Stable Diffusion WebUI Forge (Neo)

Removes **all** metadata from images generated with Stable Diffusion: prompt,
parameters, model, seed, and any other information the **PNG Info** tab could read
(including EXIF and XMP for JPEG/WEBP), except a prompt hidden inside the pixels themselves
(a *stealth* infotext), which is kept and reported (see *What is removed*).

Compatible with **Stable Diffusion WebUI Forge – Neo**
([Haoming02/sd-webui-forge-classic](https://github.com/Haoming02/sd-webui-forge-classic), branch `neo`)
and, in general, with AUTOMATIC1111-derived web UIs.

## ✨ At a glance

<img src="docs/img/01-automatic.jpg" alt="Automatic cleaning: the Metadata Removal section of txt2img with its checkbox on" width="100%" />

<img src="docs/img/02-pnginfo.jpg" alt="The Remove metadata button below an image in the PNG Info tab, next to the parameters it holds" width="100%" />

<img src="docs/img/03-batch.jpg" alt="Batch Process with several files and Batch from Directory with its folder box" width="100%" />

<img src="docs/img/04-settings.jpg" alt="The settings: dedicated folder, clean copy or overwrite, folder name and suffix" width="100%" />

## What it does

The extension works in **four places**:

1. **"Metadata Removal" section in txt2img / img2img**
   An accordion section with a checkbox:
   - **off by default** → images are saved normally;
   - **enabled** (*Strip metadata from saved images*) → every generated image is saved
     **without metadata** (the file is cleaned in place). This includes the **X/Y/Z plot
     grid**, the **JPG copy of large images** (*Save copies of large images as JPG*),
     **AVIF/JXL** outputs and names given a **number suffix**; images shown or returned
     without a file (gallery previews when saving is off, API images) carry no infotext
     either. The API's JSON response still contains the prompt you sent.
     File and folder names are not changed: they follow the web UI's naming settings, so the
     default image name holds the seed (e.g. `00012-1234567890.png`), and the names hold the
     prompt's words too with *Save images to a subdirectory* off (Forge Neo: *Save Images to
     Subdirectory*) and an empty file name pattern, with a prompt token such as `[prompt_words]`
     in a name pattern, or with an empty folder name pattern: rename such files before you
     share them.
     The gallery's **Save** and **Zip** buttons make new copies later: they are saved without
     metadata when the images come from one of the last 16 generations made with the checkbox
     on since the web UI was started (an image made by the hires-fix *Upscale* button is clean
     when the checkbox was on for that click or for the generation it upscaled, and so is every
     image of a script selected for that click, e.g. *X/Y/Z plot*: on Forge Neo its grid only
     when grids are saved automatically, the default). The
     `log.csv` file these buttons write next to their copies still holds the prompt: turn
     off its setting in *Settings → Saving images/grids* (on by default) if you share that
     folder.
     The web UI also writes the last generation's whole infotext (prompt, negative prompt,
     seed, model) to `params.txt` in its own folder, rewritten at every generation, for the
     button that reads the last prompt back; the extension does not touch it. Launch the web
     UI with `--no-prompt-history` if it should not create that file, and delete the
     `params.txt` already there: the option only stops the web UI from writing it.
     With a **Wan** video model (Forge Neo) the generated **video** is rewritten without its
     metadata too, by a lossless stream copy with the web UI's own `ffmpeg` (also a video
     written over an older one with the same name, when *Append an ascending number to the
     filename* is off), each one as soon as the next batch of the *Batch count* starts (the
     last one when the generation ends), so a generation that stops with an error (e.g. out
     of video memory) does not leave the videos of its earlier batches with the prompt; the
     `.txt` the web UI's *save_txt* option writes next to a video is
     not removed (with *Append an ascending number to the filename* on, the default, it is
     named without the video's number, for example `-1234.txt` next to `00005-1234.mp4`, and
     every later video with the same name after its number writes over it).
     If a file cannot be cleaned, a warning appears **below the image gallery** (see
     *Security and robustness* for the few cases where only the console lists it).

2. **Top "Metadata Removal" tab** (can be placed between **Extras** and **PNG Info**, see
   *Tab position*)
   Three *Extras*-style sub-tabs:
   - **Single Image** → clean an uploaded image and download it (with a preview; none for a
     TIFF, which web browsers cannot show); the message, the preview and the download go when
     another image is uploaded;
   - **Batch Process** → clean several uploaded images and download them (an upload it cannot
     clean, e.g. a HEIC photo from a phone, is named in the summary when the web UI lets it
     through: on AUTOMATIC1111, or with the file dialog set to "All files"; on Forge Neo a
     dropped one is refused at once by the upload box with its own "Invalid file type"
     message); the summary and the download go when other images are uploaded. In both, a
     click while a clean is still running does not start another one, and if another image
     was uploaded meanwhile, the result of that clean does not appear and a message asks to
     click *Clean metadata* again.
     Known limitation: after the progress bar ends, the web UI still needs a moment to prepare
     the download (a few seconds for a few hundred images), while the message says
     *Preparing the result… please wait.*; an upload made in that moment can still get the
     summary and the download of the previous clean below it, so wait for the summary before
     uploading other images;
   - **Batch from Directory** → clean every image in a folder on disk, also JPEG files named
     `.jfif` or `.jpe` (as web browsers on Windows often save them) and animated PNG files named
     `.apng` (with a progress bar; *Include subfolders* option, which also enters subfolders
     reached through a junction or a symlink, each folder once; a link to a folder above the
     scanned one is listed among the folders not scanned, never followed; both web UIs save into
     dated subfolders by default, e.g. `txt2img-images\2026-01-31`, so turn it on for such a
     folder: with it off, a folder without images of its own says its subfolders were not
     scanned). Images in a format it
     cannot clean (AVIF, JXL, HEIF), videos (only automatic cleaning cleans one, and only a
     Wan video on Forge Neo) and folders it cannot read are listed in the summary; an image it
     cannot open (e.g. on Windows with long paths off, its default, one whose path has 260
     characters or more, an emoji counting as two), or whose clean copy would have such a path,
     is listed among the errors; every file the summary names (e.g. an image that could not be
     cleaned or that still holds metadata) is named with its subfolder, and the console lists
     all of them. The summary, and every other final message of a run (e.g. "No supported
     images found"), names the folder it is about. One folder is cleaned at a time: a click while a folder is still being
     cleaned starts nothing and says so, also as a pop-up. The summary of a run appears only
     in the browser tab where it was started (not in another tab, nor after a reload of that
     page); the console logs "Batch from Directory: done" when it ends: click again after that.
     It is not available when the web UI is launched with `--hide-ui-dir-config`.

   On AUTOMATIC1111 launched with `--no-gradio-queue` the tab works without its progress bar,
   and the pop-ups (of the tab and of the Image Browser button) are not shown: the message
   below the button says the same.

3. **"Delete metadata" button in the Image Browser**
   Next to the *Delete* button of the
   [images-browser](https://github.com/AlUlkesh/stable-diffusion-webui-images-browser)
   extension: cleans the currently selected image while you browse your library. Its
   *Generation Info* box is emptied only when the selected file itself was overwritten clean,
   and then the *Additional Generation Info* box (shown with the Image Browser's setting of
   that name) says "Nothing found in the image." instead of the old prompt, until the image
   is selected again (the Image Browser then shows its own text for a clean image,
   "parameters" and "None"). If a `.txt` file with the same name is next to the image (e.g.
   written by *save_txt*), the Image Browser can then show its text in *Generation Info*,
   whatever it is, as when a clean image is selected: that text comes from the `.txt`,
   which is left as it is, not from the image.
   The message below the button names the image it refers to and goes when you select
   another one; an image in a format it cannot clean (e.g. AVIF), or refused for another
   reason (e.g. a 16-bit colour TIFF), is left as it is, and the message says why. One image
   is cleaned at a time: a click while another image is still
   being cleaned (e.g. a large PNG) starts nothing and says that the selected image was NOT
   cleaned, also as a pop-up; a click again on the image being cleaned says that it is still
   being cleaned. The message of the image being cleaned appears only in the browser tab where
   its cleaning was started (not in another tab, nor after the page was reloaded): click again
   when it appears there, or when the console logs `Image Browser: done`.
   When the web UI is launched with `--hide-ui-dir-config`, it cleans only images in the web
   UI's output folders (the images root and the output folders set in *Settings*). When
   *Output directory* is empty and the images root is a whole drive (the *txt2img* folder is at
   the top of it), only the folder named `Metadata Removal` there counts instead of the root.

4. **"Remove metadata" button in the PNG Info tab**
   Below the *Source* image: cleans the uploaded image and offers it as a **clean
   downloadable copy**. It always saves an 8-bit **PNG of the first frame** as the web UI
   decoded it (the web UI hands the image over already decoded, one frame): on AUTOMATIC1111
   without transparency, and a 16-bit image loses its bit depth (a 16-bit grayscale one, e.g.
   a depth map, comes out almost white). On AUTOMATIC1111 the copy of an uploaded image is
   named `cleaned.png` (`cleaned_1.png`, …), because that web UI does not pass the upload's
   name. Use *Single Image* to keep the original format, every frame of an animation, the
   transparency and the bit depth. The message and the download go when another image is
   loaded, also when that happens while the previous one is still being cleaned: a click on
   the button meanwhile does nothing (the web UI ignores it while the previous clean runs), and
   the message then says that the new image was not cleaned: click *Remove metadata* again.

## Where cleaned images are saved (a single setting)

For **on-disk** operations (*Batch from Directory* and the Image Browser *Delete metadata*
button) the behavior is chosen **once** in **Settings → Metadata Removal**, among **three
modes**:

- **Save to the «Metadata Removal» folder (in the images root)** → creates (if missing) a
  **dedicated folder** named after the extension **in the images root**, i.e. next to
  `txt2img-images`, `extras-images`, etc., and saves all cleaned images there; originals
  stay intact. *(default)*
  Example: `outputs\Metadata Removal\` in the web UI folder (`output\` on Forge Neo), or
  `Data\Images\Metadata Removal\` in the Stability Matrix folder. The path adapts
  automatically to wherever each user saves images (Stability Matrix *junctions* are
  resolved too). When *Batch from Directory* scans a folder that contains it (e.g. the
  images root), the dedicated folder itself is skipped, however the path is written
  (letter case, junction or symlink, the Windows long-path prefix `\\?\`, a network path to
  this PC such as `\\localhost\C$\...` or one of its shared folders). Pointed at the
  dedicated folder itself (or a folder inside it), *Batch from Directory* cleans nothing and
  says so: use the overwrite mode to clean the files there in place. The Image Browser
  button on an image already in the dedicated folder (e.g. shown in its *Others* tab) says
  so instead of copying it again (one that still holds metadata a cleaning would remove,
  e.g. put there by hand, gets a clean copy;
  see the note on this check below).
- **Save a clean copy in the same folder** → creates a clean copy in the same folder as
  the original, with a suffix in the name (default `_clean`); the original stays intact.
  The suffix is **reserved** for clean copies: if a file with that name already exists it
  is replaced (so re-cleaning updates the copy, without creating duplicates), unless it cannot
  be a clean copy made by the extension: an image there that holds metadata of its own (e.g.
  your retouched `photo_clean.jpg`) or is in a format the extension does not write (e.g. a
  Photoshop file named `photo_clean.png`), or on Windows one whose name differs only in letter case
  (`photo_CLEAN.jpg`), is left as it is and reported as an error, and no copy is made until it
  is renamed. Images whose name already ends with the suffix are skipped as clean copies: the
  summary counts them
  and names any that still holds metadata a new cleaning would remove, or that cannot be read
  (e.g. a damaged file), while its original is not next to it (a prompt hidden in the pixels,
  which cleaning cannot remove, is reported
  when the copy is made). The Image Browser button on such an image says it is already a
  clean copy instead of copying it again (one that still holds such metadata, or that cannot
  be read, gets a clean copy or an error message; the image itself stays intact).
  *The check for metadata a cleaning would remove* (here and for the dedicated folder) reads
  the file without decoding the picture (on Forge Neo, a JPEG XL image under another name, e.g.
  `.png`, is decoded by the image library's JPEG XL plugin as soon as it is opened): text
  fields, EXIF, XMP, IPTC, C2PA and ICC profiles,
  every PNG chunk and JPEG segment besides the image's own (and bytes after what a PNG's
  header, colour key, palette or animation chunks need), the comment and application blocks
  of a GIF, the text and metadata tags of each TIFF page (e.g. its description, document or page
  name), and data after the end of a PNG, JPEG, WEBP, GIF or BMP. A file in a format the
  extension does not write (e.g. a Photoshop or ICO file named `.png`) always counts as one to
  clean: it cannot be a copy made by the extension. Other TIFF tags and text
  hidden inside the compressed image data itself are not looked for: to have such a file
  cleaned, rename it (so that its name does not end with the suffix) or move it out of
  the dedicated folder.
  In this mode the dedicated folder, where *Single Image*, *Batch Process* and the PNG Info
  button always save, is a folder like any other (as in the overwrite mode, which rewrites
  the images there): *Batch from
  Directory* on a folder that contains it (e.g. the images root) or on that folder itself,
  and the Image Browser button on an image in it, make clean copies there too
  (`upload_clean.png` next to `upload.png`).
- **Overwrite the original image** → rewrites the file directly, no copies. What the cleaning
  removes besides the text (the colour profile, the print resolution, the layers of a
  Photoshop TIFF, the second image of a JPEG such as an Ultra HDR gain map, the video of a
  Motion Photo: see *What is removed*) is then lost for good. The file keeps
  its modification date (and on Windows its *Hidden* flag; the creation date cannot be kept).
  It keeps its permissions too: on Windows an image readable only by you stays so, also while it
  is being cleaned, and one whose permissions cannot be given to the clean file (e.g. on some
  network drives) is reported as an error and left as it is: use one of the other two modes for
  it. Their clean copies get the permissions of the folder they are saved in.
  Through a file symlink, the image it points to is rewritten and the link stays (a link to a
  file in a format the extension does not write, e.g. an AVIF, is reported as an error and
  that file is left as it is); an image that also has other names (hard links) is reported,
  because those names still lead to the old file with its metadata (*Batch from Directory*
  names it with its subfolder, and the console lists all of them). An image moved, renamed or
  deleted while it is being cleaned is reported as an error and nothing is written at its old
  path (moved or renamed, it still holds its metadata: clean it again); so is one changed or
  replaced meanwhile (e.g. saved again by a photo editor): its new version is left as it is,
  to be cleaned again. A `.txt` file
  with the same name that holds the prompt (written by the web UI's *save_txt* option) is
  left as it is: the summary and the Image Browser button warn about it (through a file
  symlink, also about the one next to the image it points to). When *Delete metadata* or
  *Batch from Directory* ends, the images selected in the tabs of the Image Browser are loaded
  again, so its *Send to* buttons send the clean image; the *Additional Generation Info* box of
  those that were overwritten, if shown, says "Nothing found in the image." in every tab. This
  happens only in the browser tab where the cleaning was started: in another one an image that
  was already selected must be selected again first (until then, as while the cleaning is still running, they can still send the copy made
  when it was selected, prompt included). On AUTOMATIC1111 a large image (e.g. 9 MB) may not reach
  the page again: they then send no image, until it is selected again. There, the
  *Generation Info* of a selected image that was overwritten can also stay empty, even with a
  `.txt` next to it, and *Send to img2img* and the like then send an empty prompt: select another
  image, then this one again (a click on the same one is not enough). The images selected that
  were not overwritten stay as they are. The Image Browser's
  own index (its *EXIF keyword search* and the sorting by parameters) forgets the old
  parameters of the rewritten images, and the text of the rows removed from its database is
  overwritten in the file, which is then compacted so that no older copy of that text stays
  in it either (if the database is busy, the console says so: older copies may stay until it
  is compacted). Only the rows under the image's current path are removed: when an image was
  moved, renamed or deleted after the Image Browser had listed it (its own buttons that move
  images included), the rows of its old path stay in that database (`wib.sqlite3` in the
  images-browser extension's folder), prompt included. Its *Rebuild exif cache* does not remove them:
  to be rid of them, delete that file with the web UI closed (the Image Browser's rankings and
  saved directories are lost with it), together with `exif_data.json` in the same folder if an
  early version of the Image Browser left one there: otherwise its prompts are read back into
  the new database.
  The copies of the images shown in the Image Browser's gallery that the web
  UI keeps in its temporary folder (`GRADIO_TEMP_DIR`, or e.g. `tmp\gradio` in the web UI
  folder, see the note below) are not touched.

The **dedicated folder name** is configurable in *Settings → Metadata Removal*
(default: `Metadata Removal`).

> **File names:** cleaned images keep the **same name** as the original (dedicated folder
> and overwrite; for an upload, the name the web UI gave it, see the note below). File and
> folder names are not changed, so a name that holds the seed or the prompt's words (see
> point 1) keeps them in every clean copy. If a file with that name
> already exists in the dedicated folder, a **numeric suffix** (`_1`, `_2`, …) is added so
> nothing is ever overwritten, also when several operations run at the same time (e.g. an
> Image Browser click during a *Batch from Directory* run). Cleaning the same image again does
> not add duplicates in the same place: an identical clean copy already there (same name,
> same subfolder) is kept as it is. Identical means the same bytes: another version of the
> web UI's image library can compress the same pixels in another way, so cleaning the same
> images again from a second web UI that saves into the same images folder (e.g. Forge Neo and
> AUTOMATIC1111 in Stability Matrix), or possibly after an update of that library, can add a
> numbered copy with the same pixels, once. The Image Browser button, the PNG Info button, *Single
> Image* and *Batch Process* save at the top of the dedicated folder, while *Batch from
> Directory* saves under the image's path relative to the folder it scans (with *Recreate
> the source subfolder structure*, on by default): one image cleaned both ways, or by *Batch
> from Directory* from two different folders, gets a clean copy in each place.
> Only the *«save a clean copy in the same folder»* mode uses the textual suffix (default `_clean`).
> The **PNG Info** button also saves with the name the web UI gave the upload, always with
> the `.png` extension (e.g. `photo.jpg` → `photo.png`; `cleaned.png` if the web UI does not
> provide the name, as for an upload on AUTOMATIC1111). Only an image extension is replaced:
> a long name the web UI cut short (see the note below) keeps everything up to the cut, also
> after a dot inside it (e.g. the `1.2` of a prompt weight).

> Note: automatic cleaning after generation (point 1) always cleans the freshly created
> file **in place**, regardless of this setting.
> Single Image, Batch Process and the PNG Info button work on *uploaded* files (temporary
> copies): they save the clean version into the **dedicated folder** and also offer it as
> a **downloadable copy** (they cannot overwrite files on your disk, because they don't
> know their origin). The web UI keeps each uploaded file, metadata included, in its own
> temporary upload folder: `GRADIO_TEMP_DIR` if it is set, otherwise the `gradio` folder
> inside Python's temporary folder, usually the system TEMP folder. With the Image Browser
> extension installed, Python's temporary folder is the web UI setting *Directory for
> temporary images* when that is not empty: on Forge Neo it is `tmp` in the web UI folder by
> default, so the upload folder is `tmp\gradio` there. The web UI does not remove these files,
> not even after a restart, with one exception: with *Clean up the temporary directory above
> when starting webui* on (Forge Neo's default; on AUTOMATIC1111 *Cleanup non-default
> temporary directory when starting webui*, off by default), it deletes at every start the
> files ending in `.png` (in lower case) inside the *Directory for temporary images*,
> `tmp\gradio` included, and keeps the JPEG, WEBP, GIF and other files. On Forge Neo all this
> also holds for the image given to PNG Info. It also copies there, metadata included, every
> image shown in the Image Browser's gallery and every image selected in it. With its *Use
> optimized images in the thumbnail interface* setting on (off by default) the gallery shows
> small JPEG thumbnails, which the Image Browser keeps in the `optimized` folder inside
> Python's temporary folder (`tmp\optimized` on Forge Neo by default), but the image selected
> with a click, the one *Delete metadata* cleans, is still copied. The thumbnail of a GIF or
> a JPEG can keep the file's comment, and the web UI writes the prompt of a GIF right there;
> being a `.jpg`, it is not deleted at a start either. *Delete metadata* touches neither those
> copies nor the thumbnails, not even in overwrite mode. Delete the content of the upload
> folder and of `optimized` (if unsure which ones, of the `gradio` and `optimized` folders
> both in the system TEMP folder and in `tmp` in the web UI folder) if the originals and
> their prompts must not stay on this PC, also after cleaning images from the Image Browser.
> The web UI removes from the name of an uploaded file
> every character that is not a letter, a digit, `.`, `_`, `-` or a space, so the clean copy of
> `photo (2).png` is `photo 2.png` and that of `a, (b).png` is `a b.png` (a name with nothing
> left before the extension, e.g. one made only of emoji, gives `cleaned.png`,
> `cleaned.jpg`, …). It also cuts that name to 200 bytes, so a long one (e.g. with a prompt
> in Chinese or Russian) arrives without its `.png` or `.jpg`: the format is then read from
> the file itself, and the clean copy gets the matching ending (only the formats it cleans
> are tried: a file in another format is refused without being decoded).

## What is removed

Everything that would appear in **PNG Info**, except a prompt hidden in the pixels (see
below):

- **PNG**: every text chunk (`parameters`, `prompt`, `workflow`, `Comment`,
  `Description`, `Software`, XMP and any key added by other nodes/extensions) and any
  embedded EXIF.
- **JPEG / WEBP**: EXIF (including `UserComment`), XMP and comments.
- **The colour profile**: the ICC profile of PNG, JPEG, WEBP and TIFF files and, for a PNG,
  its `gAMA`, `cHRM` and `sRGB` colour chunks. The pixel values do not change, but a photo
  with a wide-gamut profile (e.g. Display P3 or Adobe RGB, from a phone, a camera or a photo
  editor) can look different in colour (usually duller) in programs that use colour profiles,
  such as web browsers and photo editors; in overwrite mode the profile is lost. The `cICP`,
  `mDCV` and `cLLI` chunks of an **HDR PNG** (e.g. a frame taken from an HDR video) are
  removed too: in a program that reads them it then shows as an ordinary SDR image, with very
  different brightness and colours; in overwrite mode they are lost (to keep them, clean into
  the dedicated folder or into a copy). Automatic cleaning also keeps the profile of an img2img
  input image out of the AVIF and HEIF files it saves.
- **The print resolution** (dpi) of a rewritten image: a PNG's `pHYs` chunk, the density of
  a JPEG and the resolution tags of a TIFF are not written again, and a BMP gets the usual
  96 dpi. The pixels do not change, but a 300 dpi scan comes out without its stated
  resolution (a photo editor shows e.g. 72 dpi, a word processor may place it at another
  size); in overwrite mode the value is lost. A JPEG left as it is (see *What is kept*)
  keeps it.
- **What a file holds next to its image**: only the image itself is written again. The
  **layers** of a TIFF saved with them by Photoshop (or by another editor that stores them
  the same way) are dropped and the flattened image stays (a Photoshop PSD file is never
  rewritten: see *What is kept*); a JPEG that holds a second image
  (**MPF**, e.g. the HDR gain map of an *Ultra HDR* phone photo, the second view of a 3D
  photo, a large preview) keeps only its main image, so an Ultra HDR photo shows in SDR (less
  bright) on an HDR screen; the short video of a **Motion Photo** (stored after the end of the
  JPEG) is removed. They can hold text too. In overwrite mode they are lost: to keep them,
  use the dedicated-folder or copy mode, which leave the original as it is.
- **Videos** (automatic cleaning, Wan models on Forge Neo): the container metadata (the
  prompt is stored as its `description`).

Not removed: a prompt hidden **inside the pixels** themselves (the *stealth* infotext of
NovelAI images, of the *stealth-pnginfo* extension and of some Forge versions, stored in the
lowest bit of the colour or transparency values). The rewrite keeps the pixels exactly, so it
keeps this too; such files are reported as still holding metadata (in the summary, by the
Image Browser button and, for automatic cleaning, below the image gallery).

## What is kept

The **PNG Info** button is the exception to this whole list: it makes a simplified copy, an
8-bit PNG of the first frame only, on AUTOMATIC1111 also without transparency, and a 16-bit
image loses its bit depth (see point 4). Everything below holds for the other tools.

- The **transparency (alpha) channel**, when present, also when a PNG stores it as a
  colour key (common for optimized logos) or a 32-bit BMP has one (not in the PNG Info
  button's copy on AUTOMATIC1111, see point 4).
- The **pixels**: for PNG (16-bit colour PNG included), lossless WEBP and TIFF the rewrite
  is **lossless**. A 16-bit colour TIFF (e.g. a photo exported from a raw converter) and a
  16-bit animated PNG (e.g. exported by a video tool) are the exceptions: they cannot be
  rewritten without losing their bit depth, so they are listed as an error and left as they
  are. So are a TIFF with an extra channel that the web UI's image library does not read (e.g. a
  mask or an alpha channel added in a photo editor and saved as an "unspecified" one; on
  AUTOMATIC1111 the first one of an RGB image is read, and kept), which would be lost, a
  TIFF whose first image is only a thumbnail of the full photo, stored where that library does
  not read it (as in a raw photo file, e.g. NEF or DNG, renamed `.tif`), a
  grayscale TIFF whose values would change sign (scientific data: unsigned 32-bit values from
  2147483648 up, or negative 8-bit values), which that library cannot write, and a
  multi-page TIFF that mixes floating-point pages whose zero is white with pages of
  other kinds (not 1 to 8-bit grayscale ones), which cannot be written together. A 12-bit
  grayscale TIFF is rewritten with 16 bits per sample (every shade is kept). A palette image, such as a PNG made smaller with pngquant, an 8-bit BMP or a palette
  TIFF, is rewritten in full colour (RGB, or RGBA when it has transparency): its pixels stay
  the same (some RLE-compressed BMP files, a rare kind, are instead listed as an error and left as
  they are: on both web UIs one that the image library cannot read whole, e.g. with an empty row or
  an end before the last row, and on AUTOMATIC1111 also one that it reads with wrong pixels), but the
  file may grow (a PNG often about twice its size, much more for one with
  few colours or very varied pixels; an 8-bit BMP about three times), and in overwrite mode
  its smaller palette form is lost, so clean such files into the dedicated folder or as a
  copy to keep it. Every TIFF, palette or not, is rewritten with LZW compression: one saved
  with another compression (ZIP/Deflate, JPEG, CCITT Group 4, LZW with a predictor) may grow,
  more than ten times for a JPEG-compressed one, or get smaller if it was not compressed; in
  overwrite mode its smaller form is lost, so clean such files into the dedicated folder or
  as a copy to keep it. JPEG is re-encoded with its **original quality settings** (quantization tables and
  chroma subsampling), with coding tables made for the image and,
  if it was progressive, still progressive, so it keeps about its size (a chroma subsampling
  the encoder cannot write, 4:4:0 or 4:1:1, and a 4:2:2 photo turned upright by its
  orientation get full colour resolution, 4:4:4, so they may grow a little); lossy WEBP is
  re-encoded at quality 95 (an animated WEBP with lossless frames among lossy ones, as
  `gif2webp -mixed` makes, is rewritten lossless as a whole: its exact frames stay exact, the
  file may grow). A JPEG or WEBP that already holds nothing but the image is not
  re-encoded when it is cleaned in place, so cleaning it again (e.g. the overwrite mode run
  twice on a folder) adds no loss (except on a drive that reports no file ids, e.g. some
  network or cloud drives), and automatic cleaning leaves a JPEG or WEBP the web UI wrote
  without any metadata (the usual case with the checkbox on) exactly as saved. Such a file is
  checked for text placed where its image data ends (e.g. a prompt put just before the end of
  a JPEG): where 16 printable ASCII characters in a row end it, the picture is decoded with and
  without them, and text found so gets the file encoded again, as do a few progressive JPEGs
  (e.g. with fine stripes) whose image data looks like such text there, and a file with more
  than six such places (it is encoded again without decoding it more). Text there that does not
  end with 16 printable ASCII characters (e.g. one that ends with a line break or a NUL byte,
  has accented letters near its end, or is stored as UTF-16) is not found, and text hidden
  elsewhere inside the compressed image data (e.g. in a JPEG coding table the image never
  uses) is not looked for: both stay in a file left as it is. A GIF
  animation without transparency whose frames each show at most 256 colours (e.g. made with
  Pillow, as most Stable Diffusion tools make them) keeps its exact colours, and so does a GIF
  with transparency, still or animated, whose frames each show at most 255 colours; the GIF
  encoder reduces the colours of any other GIF again (e.g. one whose small update frames each
  carry their own palette, as gifski makes them), so it may shift in
  colour, and a smooth gradient may turn into a few visible bands. Any animated GIF may also grow, many times over (more than ten times): above all
  one with transparency, and on AUTOMATIC1111 also one without transparency that stores only
  the pixels that change between frames (e.g. made with a recent Pillow).
- The **orientation** of photos (e.g. from a phone, or the rotation of an AVIF image named
  `.jpg`): the EXIF orientation is removed with
  the rest of the metadata, so it is applied to the pixels and the image stays upright. The
  exception is a 16-bit colour PNG, which is kept bit for bit: its orientation tag is removed
  too, but its pixels are not turned, so it displays as it is stored. So does an animation
  (APNG, animated WEBP): its orientation tag is removed, but its frames are kept as they
  are stored, so it may display sideways. On AUTOMATIC1111 an
  AVIF image named `.jpg`, `.png` or `.webp` whose rotation is stored only as a rotation box
  (as Forge Neo writes it) is also cleaned as it is stored, so it may display sideways: the
  AVIF plugin there does not read that box (a rotation in the AVIF's EXIF is applied).
- **Animated images** (GIF/WEBP/APNG) keep **all frames**, timings and the loop (a GIF
  that plays once still plays once, an AVIF or HEIF animation under another name such as `.gif`
  loops forever, a GIF with transparency keeps its see-through and its
  opaque pixels apart also on AUTOMATIC1111, e.g. a black outline on a see-through
  background, blinking text or see-through frames after a fully opaque first frame, an
  APNG's still image for viewers without animation support stays out of the animation, and
  APNG frames, also those drawn over the frame before or that clear their area when they
  end, look as they do in a browser; on
  AUTOMATIC1111 an animation whose transparency changes where its colours do not, e.g. a
  fade, is listed as an error and left as it is, because the image library there would lose
  that change when writing it as an APNG);
  **multi-page TIFF** files keep every page and its
  bit depth (e.g. 16-bit grayscale), each page upright. Animations and multi-page TIFF
  files with more than 2000 frames or pages, or over about 268 megapixels summed over all
  their frames or pages, are refused (see *Security and robustness*). The PNG Info button
  is the exception: it saves an 8-bit PNG of the first frame, on AUTOMATIC1111 without
  transparency (see point 4).
- The **real format** of each file, also when its name says otherwise (e.g. a transparent
  PNG saved as `.jpg`): it is rewritten in its own format under the same name. A file in a
  format the extension does not write (e.g. an AVIF or ICO image saved as `.jpg`) is
  rewritten in the format of its name, or as a PNG under the same name when that format
  would lose its transparency or its frames (a JPEG name, a GIF name for half-transparent
  pixels such as a soft edge, or a BMP name for an animation). One that holds several pictures
  of different sizes (e.g. a HEIC file with two photos saved as `.jpg`) cannot become an
  animation without cropping some: it is listed as an error and left as it is (with a `.tif`
  name each picture becomes a page).
  A **Photoshop file** (PSD) with such a name (e.g. `.png`) is never rewritten: it would lose
  any layers, and the web UI's image library does not always read its picture faithfully. It is
  listed as an error and left as it is, metadata included: export it as a PNG or JPEG from a
  photo editor and clean that image (do not use the PNG Info button for it: that one gets the
  picture already read by the web UI, so its copy can look different).
  A HEIC or JXL image is opened only where the web UI has their plugin (Forge Neo): on
  AUTOMATIC1111 one saved as `.jpg` is listed as an error and left as it is.
- The **file permissions** of a file that is rewritten (on Windows, who can open or change it);
  new files get the usual ones, as when the web UI saves an image.

## Installation

**Method 1 — from URL (recommended).** In Forge/A1111: **Extensions → Install from URL**,
paste:
```
https://github.com/xXIlRizzoXx/sd-forge-metadata-removal
```
then **Install** and **fully restart Forge** ("Reload UI" is not enough for a new extension).

**Method 2 — manual.** Copy (or `git clone`) the whole extension folder into Forge's
`extensions`:
```
<forge-folder>\extensions\sd-forge-metadata-removal\
```
(it must contain `scripts\metadata_stripper.py`), then fully restart Forge.

After the restart you'll find the section in txt2img/img2img, the **Metadata Removal** tab
at the top (by default among the other extensions' tabs, before *Settings*; to place it
between Extras and PNG Info, set it once as described in *Tab position* below) and the
**Delete metadata** button in the Image Browser.

No extra dependencies are needed: it uses **Pillow**, already included in Forge (videos
are rewritten with the `ffmpeg` the web UI itself needs to create them).

## Settings → Metadata Removal

- **Save mode** for on-disk operations (dedicated folder / copy in the same folder /
  overwrite). *(default: dedicated folder)* An unknown value (e.g. `config.json` edited by
  hand, or set through the API) counts as the default.
- **Dedicated folder name** created in the images root (default `Metadata Removal`). A
  junction or a symlink you put in the images root under that name (e.g. to keep the copies
  on another disk) is followed, whatever the name. While it leads nowhere (e.g. that disk is
  disconnected), *Batch from Directory* and the Image Browser button clean nothing in
  dedicated-folder mode and say so (the copy and overwrite modes do not use this folder and
  clean as usual), and *Single Image*, *Batch Process* and the PNG Info button save into a
  temporary folder and say why. A value that is not text (e.g. a number
  in `config.json` edited by hand, or set through the API) counts as the default. On
  Windows, a name Windows cannot create (with a character such as `:` or `?`, or a device
  name such as `NUL`) falls back to the default, and trailing dots and spaces are dropped.
  On every system, so does a name longer than 255 characters (e.g. a prompt pasted into the
  box by mistake) or the name of a file already in the images root (e.g. `notes.txt`). A
  file named `Metadata Removal` there has the same effect as a link that leads nowhere, with a
  message that names that file.
- **Recreate the source subfolder structure** (default **on**): in dedicated-folder mode,
  *Batch from Directory* recreates inside «Metadata Removal» the same folder structure as
  the source (e.g. `2026-05-28/keep/photo.png`). If off, all cleaned images go "flat" into
  the dedicated folder.
- **Suffix** for clean copies (default `_clean`): a plain part of the file name; a value
  with a path separator (`\`, `/`) or another character file names cannot hold
  (`: * ? " < > |`) falls back to `_clean`, and so does one longer than 100 characters
  (e.g. a prompt pasted into the box by mistake). An image whose copy name would still be
  longer than a file name can be (255 characters) is not copied, and the message says so.
  On Linux and macOS these limits, like the one of the folder name above, count bytes: an
  accented letter is two, a Chinese or Japanese character three.
- Also delete the sidecar `.txt` parameters file during automatic cleaning: only the one
  the web UI writes for that image (*save_txt*), also when it was left by an earlier
  generation with the same file name (*Append an ascending number to the filename* off) and
  holds the same text, even if *save_txt* was turned off since. One with other generation
  parameters is not deleted, but reported below the image gallery and in the console. As long as
  an older image or video has the same name in another format (e.g. `123.png`, `123.tga` or
  `123.mp4`, when the new image is `123.jpg`; every image format Pillow knows counts), the `.txt`
  is not deleted, whatever its text: it can be the one of that file. Only the console says so when
  that file holds the same text in its metadata; otherwise the `.txt` is reported in both places. Any other
  `.txt` with the same name, such as a caption in a training dataset, is never deleted. If off, the `.txt` is still written
  as the web UI writes it, which replaces a file with that name (e.g. a caption `image1.txt`
  next to `image1.png`); for a copy made with the gallery's *Save* or *Zip* button it is
  written next to the copy, but the Zip and the list of files to download do not include it
  (the web UI builds them from the infotext the extension removed).

## Tab position (between Extras and PNG Info)

Forge orders the top tabs according to **Settings → UI Tab Order**. An extension tab can't
be inserted automatically among the native tabs, so it must be set **once** (then it stays
saved across restarts):

1. **Settings → UI Tab Order**
2. pick, in this order, **`txt2img`**, **`img2img`**, **`Extras`** and **`Metadata Removal`**
   (the tabs in the list come first, in its order, and all the others follow)
3. **Apply settings** → **Reload UI**

Result: `txt2img · img2img · Extras · Metadata Removal · PNG Info · …`

## Verification

After cleaning, drag the image into the **PNG Info** tab: no parameter should appear (on a
web UI whose PNG Info reads a prompt hidden in the pixels, such an image still shows it). The
extension also runs an automatic check and reports in the summary (and below the Image
Browser button) any files where metadata might have remained, including a prompt hidden in
the pixels. *Batch from Directory* also lists the images it cannot clean (AVIF, JXL, HEIF),
the videos (only automatic cleaning cleans one, and only a Wan video on Forge Neo) and any
folder it could not read; *Batch
Process* names the uploads it cannot clean that the web UI lets through (on AUTOMATIC1111,
or with the file dialog set to "All files"). In
overwrite mode, the summary and the Image Browser button also list the `.txt` files next to
the images that still hold the prompt, and the images whose other names (hard links) still
lead to the old file.

## Security and robustness

The extension went through two multi-agent security audits (one final audit before
publication) and includes several protections:

- **Malicious images**: refuses images with disproportionate dimensions (*decompression
  bomb*, over about 268 megapixels, whatever other extensions set), also one held inside a
  small file that declares a small size (e.g. an icon or a game texture named `.png`), and
  animations and multi-page TIFF files with more than 2000 frames or pages, or over about
  268 megapixels summed over all their frames or pages (e.g. a 1024x1024 animation of more
  than 256 frames, or a 17-page scan of 4000x4000 pixels), to avoid exhausting memory: they are listed as an
  error and left as they are. On Forge Neo, a JPEG XL image under another name (e.g. `.png`)
  is still decoded whole by the image library's JPEG XL plugin as soon as it is opened,
  before it can be refused. Below that limit, Pillow (the web UI's image library) may refuse
  an image first: it refuses images over about 179 megapixels unless the web UI or an
  extension has raised its limit (e.g. the *X/Y/Z plot* does when it runs); such an image is
  reported as not cleaned.
- **Animated GIFs**: if the encoder can't save the animation, it falls back to a single
  **still-cleaned** frame (the image never stays with its metadata); when the disk or the
  memory is full it is instead listed as an error and left as it is. An animated PNG or WEBP
  that can't be saved as an animation (e.g. on AUTOMATIC1111 an APNG frame, or identical
  frames in a row, shown for 65.5 seconds or more, or an APNG whose transparency changes where its colours do not, e.g. a
  fade) is instead listed as an error and left as it is.
- **Paths**: the dedicated folder name is reduced to a simple name, so a wrong value in
  Settings cannot write outside the images root, and a copy suffix that is not a plain name
  part is not used, so a copy is never written into another folder; with *Include
  subfolders* on, cleaning from a drive root (e.g. `C:\`, also typed as just `C:`, or the
  root of a network share, also typed as `\\?\UNC\server\share\`) is refused
  **in all modes**, also through a link, and a link to a whole drive inside the folder, or
  to a folder above the scanned one, is not followed. When the web UI is launched with
  `--hide-ui-dir-config`, *Batch from Directory* is disabled, like the web UI's own
  batch-from-directory features, and the Image Browser button cleans only images in the web
  UI's output folders, never on a whole drive unless it is set as one (the Image Browser's own
  *Others* tab can still show images of any folder: this flag does not limit it).
- **No accidental overwrites**: in the dedicated folder, names that already exist
  automatically get a numeric suffix, without deleting pre-existing files, also when
  several operations run at the same time; in the same-folder copy mode an image under the
  copy's name that holds metadata of its own, or whose name differs only in letter case, is
  not replaced (see the save modes above).
- **Safe writing**: each file is written to a temporary file first and then replaced
  atomically; an empty (0-byte) save is refused so the original is never ruined, and a clean
  copy that ends up empty or missing is reported as an error, never as cleaned. If the web
  UI is closed in the middle of a write, the unfinished temporary file keeps a name that says
  what it is (`.metadata-removal-….tmp`; on Windows, in a folder so deep that the path would
  reach 260 characters, a short one such as `.1a2b.tmp` or `a.tmp`) and is never taken for
  an image; it can be deleted.
- **Best-effort auto-clean**: if automatic cleaning fails for a file, a **visible
  warning** appears in the UI, in the text **below the image gallery** (AUTOMATIC1111 also
  shows it as a pop-up, unless it is launched with `--no-gradio-queue`), and the console
  lists the files, so you know they may still
  contain metadata. This also covers files saved after the generation itself or apart from
  it (e.g. the final image of the *SD upscale* script, also with *Save to Extras
  folder instead*, PiD results, the *X/Y/Z plot* and *Prompt matrix* grids) and scripts that
  run several generations (*Loopback*, *Prompts from file*, the img2img *Batch* tab). With
  the img2img *Batch* tab and a script that builds its own result (*Loopback*, *Prompts from
  file*, *SD upscale*, the outpainting scripts), the gallery shows the result of the first
  input image, made before the later input images run: a file of the later input images that
  could not be cleaned is listed only in the console (AUTOMATIC1111 also shows the pop-up,
  except when launched with `--no-gradio-queue`). The warning for the *X/Y/Z plot*'s images after the first cell (with the img2img *Batch* tab,
  also those of the later input images) reaches the gallery when its grid is saved: with
  *Always save all generated image grids* off (Forge Neo: *Automatically save every generated
  image grid*) they are listed only in the console (AUTOMATIC1111 also shows the pop-up,
  except when launched with `--no-gradio-queue`: then the console is the only place); if
  the generation stops with an error, only the console lists them.
- **Console log**: works on any console encoding (e.g. the web UI output redirected to a
  file on Windows): the log never makes a cleaning fail.

## License

[MIT](LICENSE) © xXIlRizzoXx
