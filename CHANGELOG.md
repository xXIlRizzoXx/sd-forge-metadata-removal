# Changelog

All notable changes to this project are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning follows [SemVer](https://semver.org/).

## [Unreleased]

### Fixed

- **Automatic cleaning** now also covers the **X/Y/Z plot grid**, PiD results and SD
  Upscale's *Save to Extras folder* image of a generation with the checkbox on (they kept
  the full prompt), and the images of such a generation saved with the gallery's *Save*
  button while the web UI keeps running (for the last 16 such generations).
- **Automatic cleaning**: the **JPG copy of large images** (*Save copies of large images
  as JPG*, on by default) no longer keeps the prompt in its EXIF: the web UI is now told
  to write no infotext at all when the checkbox is on.
- **Automatic cleaning** of **AVIF/JXL** outputs: they are saved without the prompt; a
  file in a format the extension cannot rewrite that may still hold metadata is now
  reported instead of skipped silently.
- **Automatic cleaning** with the *number suffix* replace action: the new `-1`, `-2`, …
  file is cleaned, and an older file with the same name is no longer rewritten.
- The sidecar `.txt` is deleted only when the web UI wrote it for that image: other `.txt`
  files with the same name (e.g. training captions) are no longer deleted. With the setting
  that deletes it turned off, the `.txt` is written as the web UI writes it, which replaces a
  file with that name (e.g. a caption `image1.txt` next to `image1.png`).
- Images handed back without a file (gallery previews when saving is off, API images)
  no longer carry the prompt when the checkbox is on.
- The warning for a file **automatic cleaning could not clean** now reaches the UI on
  Forge Neo too: it is shown below the image gallery (the pop-up never appeared there).
  Files saved after the generation itself (the final image of the *SD upscale* script,
  the X/Y/Z plot grid) are now reported as well, not only in the console.
- **Lossless WEBP** files (e.g. Forge's *Lossless WebP* setting) stay lossless, with the
  same pixels, instead of being re-encoded as lossy WEBP. **JPEG** files keep their
  original quality settings instead of being re-encoded at quality 95 (they grew and lost
  more detail). The 1.0.0 note "without altering the pixels" held only for lossless formats
  such as PNG.
- **Wan videos** (Forge Neo) of a generation with the checkbox on no longer keep the
  prompt in their metadata: they are rewritten by a lossless stream copy with the web UI's
  own `ffmpeg`, and a video that cannot be cleaned is reported.
- On a console that is not UTF-8 (e.g. the web UI output redirected to a file on
  Windows), *Single Image* and *Batch Process* no longer fail, and *PNG Info*, the Image
  Browser button and automatic cleaning no longer report false errors.
- **Multi-page TIFF** files keep every page with its own mode (e.g. 16-bit grayscale), each
  page upright also when its EXIF orientation turns it sideways (e.g. a rotated scan): only
  the first page was kept, converted to RGBA, and 16-bit pages turned white.
- **Photos with an EXIF orientation** (e.g. from a phone, also JPEGs with a second MPF
  image) stay upright: the orientation tag is removed with the rest of the metadata, so
  it is now applied to the pixels (the cleaned image displayed sideways or upside down). A
  16-bit colour PNG is kept bit for bit instead: its tag is removed but its pixels are not
  turned, so it displays as it is stored.
- **Transparency** stored as a PNG colour key (common for optimized logos and icons) and
  the alpha channel of 32-bit BMP files are kept (the transparent areas became opaque).
- **16-bit colour PNG** files (RGB, RGBA, grey + alpha) keep their 16 bits per sample:
  they were reduced to 8 bits, although the PNG rewrite is lossless.
- An animated **GIF that plays once** no longer becomes an endless loop.
- **Animated GIF** files without transparency whose frames each show at most 256 colours
  (e.g. made with Pillow, as most Stable Diffusion tools make them) keep their exact colours
  and about their size: every frame shifted in colour and an optimized GIF could grow about
  ten times. The GIF encoder still reduces the colours of any other GIF again: one whose
  small update frames each carry their own palette (e.g. made with gifski), or one with
  transparency, may shift slightly in colour and grow, up to several times its size.
- **APNG** files whose still image is meant only for viewers without animation support
  keep it out of the animation (it became a visible first frame on every loop).
- Cleaning **in place** on Windows (the overwrite mode, automatic cleaning) works for 8-bit
  BMP files and uncompressed TIFF files (grey, palette, RGBA, CMYK, 16-bit, also
  multi-page): they failed with *Access is denied* and kept their metadata.
- PNG files with a **large compressed text chunk** (e.g. a big workflow or XMP saved
  compressed, over 1 MiB once expanded) can be cleaned: they failed with *Decompressed data
  too large*, although they are the files with the most metadata.
- A prompt hidden **inside the pixels** (the *stealth* infotext of NovelAI images, of the
  stealth-pnginfo extension and of some Forge versions) is now reported as metadata still
  present (in the summary, by the Image Browser button and, for automatic cleaning, below
  the image gallery) instead of the file passing the check. It is not removed: the rewrite
  keeps the pixels exactly.
- The extension's own **size limit** against decompression bombs no longer follows a global
  value of the image library (Pillow) that the X/Y/Z plot script resets (grids and upscales
  over about 89 megapixels then failed to clean) and that another extension can raise to 1
  gigapixel (a crafted file of a few MB then passed). The extension now always refuses images
  over about 268 megapixels itself, whatever other extensions set. Pillow itself still refuses
  images over about 179 megapixels unless the web UI or an extension has raised that value.
- On **Linux/macOS**, cleaned images (also the originals rewritten by automatic cleaning or
  the overwrite mode), sidecar `.txt` files and videos keep normal file permissions: they
  became readable only by their owner, so e.g. a web server or another user could no longer
  open them.
- A file whose **extension does not match its content** (e.g. a transparent PNG or an
  animated WebP saved as `.jpg`) keeps its real format: it was converted by its name,
  losing its transparency, its frames or colours.
- **Batch from Directory** on a folder that contains the dedicated folder (e.g. the images
  root) skips it also when the path is typed another way (a lowercase drive letter, through
  a junction or a symlink): every run cleaned the earlier copies again, doubling them.
- Cleaning the **same image again** into the same place of the dedicated folder (re-running
  *Batch from Directory* on the same folder, the Image Browser button, *Single Image*, *Batch
  Process*) keeps the identical clean copy already there instead of adding a `_1`, `_2`, …
  duplicate on every run. A different file with the same name still gets a numeric suffix and
  is never replaced.
- **Batch from Directory** lists the images in a format it cannot clean (AVIF and JXL, which
  Forge Neo can save with the prompt inside, and HEIF) with a warning: they were skipped
  without a word and the summary looked complete.
- **Batch from Directory** with *Include subfolders*: a folder reached through a junction or
  a symlink is scanned once (the same images were cleaned twice, up to 64 times with a link
  to a parent folder), subfolders that are directory symlinks (usual on Linux/macOS) are
  scanned too (their images kept the prompt), and a drive root is refused also through a
  link (a link to a whole drive inside the folder is not followed).
- **Batch from Directory**: subfolders that cannot be read (no permission, broken link,
  disconnected drive) are listed with a warning (the summary said "errors: 0"), and an input
  folder that cannot be read gives the same error with or without *Include subfolders*.
- **Batch from Directory** is disabled when the web UI is launched with
  `--hide-ui-dir-config`, like the web UI's own batch-from-directory features: it could copy
  or rewrite the images of any folder the server can reach.
- **Overwrite mode** (*Batch from Directory* and the Image Browser button): a `.txt` file
  next to an image that still holds the prompt (written by the web UI's *save_txt* option) is
  now listed with a warning; the summary said the job was done while the prompt stayed in
  that file (and the Image Browser showed it again as the image's info). It is not deleted:
  the extension did not create it.
- Two operations running **at the same time** (e.g. an Image Browser click during a *Batch
  from Directory* run, or a *PNG Info* click and an upload) no longer pick the same free name
  in the dedicated folder: one clean copy replaced the other, and a message could name a file
  holding the other picture.
- A **copy suffix** with a path separator or another character file names cannot hold (e.g.
  `\..\x`, `/x`, `:x`) now falls back to `_clean`: the copies were written into another
  folder, even outside the images root, all onto the same file.
- **Copy mode**: images whose name ends with the copy suffix, skipped as clean copies, are
  now counted in the summary, and one that still holds metadata a new cleaning would remove
  while its original is not next to it is named (it was never mentioned); a folder holding
  only such images no longer says "No supported images found". Pointing *Batch from
  Directory* at the dedicated folder (or a folder inside it) now explains why nothing is
  cleaned there.
- A **dedicated folder name** Windows cannot create (e.g. `AI:clean`, `clean?`, `NUL`) now
  falls back to `Metadata Removal`, and a space left before a trailing `/` is dropped: every
  *Batch from Directory* file and Image Browser click failed, and each upload went to a new
  temporary folder outside the images root. When the dedicated folder really cannot be created, uploads
  now share one temporary folder instead of a new one on every click.
- An **unknown save mode** in the settings (e.g. `config.json` edited by hand or set through
  the API) now counts as the default dedicated folder: it worked as copy mode without its
  suffix check, so every run copied the copies again (`a_clean_clean.png`, …).
- **Batch from Directory**: a bare drive letter (e.g. `F:`) with *Include subfolders* is now
  refused like `F:\`. It named the web UI's current folder on that drive, so typed with the
  web UI's own drive it scanned (and in overwrite mode rewrote) the whole install folder and
  its linked output folders. A drive letter without a backslash (`F:photos`) is now read from
  the drive root.
- **Overwrite mode** (*Batch from Directory*, the Image Browser button) keeps each image's
  modification date and, on Windows, its *Hidden* flag: every cleaned image got the time of
  the cleaning as its date (a gallery sorted by date put them all on top) and hidden images
  became visible.
- **Overwrite mode** on a **file symlink** rewrites the image it points to and keeps the link:
  the link was replaced by a clean copy while the real image kept its prompt, under a report
  saying the originals were overwritten. An image that also has other names (**hard links**)
  is now reported: those names still lead to the old file with its metadata.
- The **temporary file** left behind when the web UI is closed while an image is being written
  is now named `.metadata-removal-….tmp`: it was an anonymous `tmpXXXXXXXX.png` that the Image
  Browser listed and that every later *Batch from Directory* run reported as an error.
- **Batch from Directory** names with its subfolder each image that could not be cleaned or
  that still holds metadata, and each file of its other warnings (the `.txt` files with the
  prompt, the images in a format it cannot clean, the copies that still hold metadata), and
  the console lists every one of them: the summary named the first 20 by file name alone (the
  same name repeats in every date folder) and the console gave at most a count, so the files
  that keep their prompt could not be found. *Batch Process* failures are logged too.
- The Image Browser **Delete metadata** button no longer empties the *Generation Info* box when
  the selected file was not rewritten (dedicated-folder or copy mode, an error, an unsupported
  image): a JPEG, WEBP or GIF original that still held its prompt looked clean, and the box is
  what the Image Browser's *Send to* buttons paste.
- **AUTOMATIC1111** (Gradio 3): the **Metadata Removal** tab was missing (an error at startup)
  and the PNG Info **Remove metadata** button did nothing; both work now. When AUTOMATIC1111 is
  launched with `--no-gradio-queue` the tab works without its progress bar (with one, Gradio 3
  would refuse to start the web UI).
- The Image Browser **Delete metadata** button on an image in a format it does not clean (e.g.
  AVIF, SVG, a video) now says the image was NOT cleaned: it answered "Select a supported image
  first.", as if nothing were selected.
- The Image Browser **Delete metadata** message now names the image in overwrite mode too and
  goes when another image is selected: "Metadata removed (original overwritten)." stayed under
  every image selected afterwards, which had not been cleaned. A result that arrives after
  another image was selected no longer replaces that image's *Generation Info*. The **PNG
  Info** button's message and download go when another image is loaded.
- **Overwrite mode** (the Image Browser button, *Batch from Directory*): the Image Browser's own
  index forgets the old parameters of the rewritten images. Its *EXIF keyword search* still
  found them by their old prompt, its sorting used their old parameters, and its database kept
  the prompt, also after a restart.
- Documentation: the PNG Info **Remove metadata** button saves an 8-bit PNG of the first frame
  as the web UI decoded it (e.g. `photo.jpg` becomes `photo.png`, an animation becomes a still
  image, a 16-bit image loses its depth, and on AUTOMATIC1111 the copy has no transparency),
  not the original format with every frame "like Single Image"; the 1.0.0 note "keeping its
  original name" holds for the name without its extension, and on AUTOMATIC1111, which does
  not pass the upload's name, the copy is named `cleaned.png`.
- The description at the top of the source file now lists the three save modes (with the
  dedicated folder as the default) and the PNG Info button.
- Documentation: the automatic cleaning checkbox (the 1.0.0 note "every generated image is
  saved without metadata") now says what it leaves with the prompt: the gallery's *Save* and
  *Zip* buttons make clean copies only of the last 16 generations made with the checkbox on
  since the web UI was started, and the `log.csv` these buttons write still holds the
  prompt.
- Documentation: the top tab does not appear between «Extras» and «PNG Info» by itself, as the
  1.0.0 notes and the installation steps said: it comes before *Settings*, among the other
  extensions' tabs, until it is added once in *Settings → UI Tab Order* (see *Tab position*
  in the README).
- Documentation: the example paths (the dedicated folder in the README, the *Batch from
  Directory* placeholder) are generic.
- **Automatic cleaning** with the setting that deletes the sidecar `.txt` turned off: the
  `.txt` of SD Upscale's *Save to Extras folder* image (Forge Neo) is written again. There
  was none, while the image itself was saved without its parameters, so they were lost.
- **Automatic cleaning**: the gallery's *Save* copy of an image made by the hires-fix
  *Upscale* button is clean when the checkbox was on for that click, and so is the copy of
  every image of a script selected for that click (each cell and the grid of *X/Y/Z plot*, each
  line of *Prompts from file*; on Forge Neo the grid only when grids are saved automatically,
  the default). It followed only the generation that was upscaled, so with the checkbox turned
  on just for the Upscale the copy kept the prompt.
- The warning for a file **automatic cleaning could not clean** is also shown below the
  image gallery with scripts that build their own result (*Loopback*, *Prompts from file*,
  the img2img *Batch* tab after its first image, the *Prompt matrix* grid, the *X/Y/Z plot*'s
  images after the first cell): on Forge Neo it was lost and only the console listed the
  files. The *X/Y/Z plot*'s warning comes with its grid save (with the img2img *Batch* tab,
  also for the later input images): with *Always save all generated image grids* (Forge Neo:
  *Automatically save every generated image grid*, on by default) turned off, its images after
  the first cell, and those of the later input images, are still listed only in the console
  (AUTOMATIC1111 also shows the pop-up).
- The same warning is shown for SD Upscale's *Save to Extras folder instead* image and for
  PiD results (Forge Neo): only the console listed them.
- **Automatic cleaning** no longer encodes again a **JPEG** or **WEBP** that the web UI
  already wrote without any metadata (the checkbox has it write no infotext): a lossy WEBP
  grew by about a third and both lost a little more detail, for nothing. PNG files are still
  rewritten (losslessly), and a JPEG or WEBP that holds any metadata is cleaned as before.
- **PNG Info** button on **AUTOMATIC1111**: in a palette GIF or PNG with a transparent colour,
  opaque pixels of that same colour (e.g. a black outline) no longer become transparent in
  the cleaned copy. AUTOMATIC1111 hands the image over without its transparency, so that copy
  has an opaque background.
- **Transparency** of 1-, 2- and 4-bit greyscale PNG files with a colour key (optimized
  icons), still or animated (APNG), is kept: the key was copied unscaled into the rewritten
  8-bit file (and used unscaled on the frames of an animation), so it matched no pixel and the
  transparent areas became opaque, and on Forge Neo a 1-bit file got a key out of its range.
- A crafted or damaged **PNG whose text chunk claims to be huge** (e.g. 4 GiB in a file of
  about 100 bytes) no longer makes the extension reserve that much memory before failing
  (or fail with an empty error message on a machine short of memory): it is refused as an
  unreadable file, as before the check for large compressed text.
- A file in a **format the extension does not write** under the name of one it does (e.g. a
  transparent or animated AVIF, HEIC, ICO or TGA image saved as `.jpg`) is rewritten as a
  PNG under the same name when the format of its name would lose its transparency or its
  frames: it became an opaque JPEG with only the first frame. An opaque one still follows
  its name, also when it is stored with an alpha channel that is fully opaque (e.g. a 32-bit
  TGA or ICO image).
- **Batch from Directory** with *Include subfolders*: a link that cannot be listed (e.g. the
  *Application Data* junction of a Windows user profile, which points to `AppData\Roaming`)
  no longer hides the folder it points to. That folder was skipped without a word and its
  images kept the prompt, while the summary blamed only the link; now it is scanned, and
  such a link is not listed as unreadable.
- **Batch from Directory** with *Include subfolders*: a directory symlink whose target is
  missing (a removed folder, a drive that is not connected) is listed with the folders that
  could not be scanned: it was dropped without a word under an "errors: 0" summary.
- **Batch from Directory** on **macOS** (whose usual volume ignores letter case): the dedicated
  folder is skipped also when the images root, the scanned folder or the folder name in
  Settings is typed in another letter case than on disk. Every run copied the earlier copies
  again, one folder level deeper each time, and the dedicated folder itself was cleaned instead
  of being refused.
- **Batch from Directory** also lists the **videos** it finds (`.mp4`, `.mkv`: Forge Neo's Wan
  videos keep the prompt in their metadata), with a warning: it does not clean them (automatic
  cleaning does) and skipped them without a word, under a summary that looked complete.
- **Copy mode**: the clean copies whose original is no longer next to them are checked without
  decoding their pixels. Each one was decoded twice on every *Batch from Directory* run before
  its progress bar started (about 30 ms for a 1024 × 1024 PNG: minutes of waiting for a folder
  of thousands).
- **Copy mode**: such a copy whose only leftover is a prompt hidden in its pixels is no longer
  listed with the advice to rename it to clean it: a new cleaning keeps the pixels, so the
  advice could never work (the prompt is reported when the copy is made).
- **Overwrite mode** (*Batch from Directory*, the Image Browser button): a **JPEG** or **WEBP**
  that already holds nothing but the image (e.g. cleaned by an earlier run) is left as it is:
  it was encoded again on every run or click, losing a little more detail each time with
  nothing left to remove. On a drive that reports no file ids (some network, cloud or virtual
  drives) it is still encoded again (only file ids are trusted to tell that it is cleaned in
  place), and a clean copy that ends up empty or missing is always reported as an error.
  Automatic cleaning now also leaves as it is a CMYK JPEG, a WEBP with transparency and an
  animated WEBP written without any metadata.
- **Overwrite mode** through a **file symlink** to a file in a format the extension does not
  write (e.g. an AVIF, HEIC, JXL or TGA file behind a `.png` link): that file is reported as an
  error and left as it is. It was rewritten as a PNG under its own name (an AVIF holding PNG
  data), under a report saying all was done.
- **Overwrite mode** (*Batch from Directory*): an image whose other names (**hard links**) still
  lead to the old file is named with its subfolder, and the console lists every one of them:
  the summary named the first 20 by file name alone (the same name repeats in every date
  folder) and the console none, so the images whose other names keep the prompt could not be
  found.
- **Automatic cleaning** of **Wan videos** (Forge Neo): the temporary file left behind when the
  web UI is closed while a video is being cleaned is named `.metadata-removal-….mp4.tmp` (or
  `.mkv.tmp`), like the images' ones: it ended in `.mp4` / `.mkv`, so the Image Browser listed
  it as a broken video. ffmpeg is now given the container explicitly.
- The Image Browser **Delete metadata** messages for an error and for an image in a format it
  does not clean now name the image too: "Error while cleaning (see console)." named none, so
  arriving after another image was selected it read as that image's failure, while the image
  clicked kept its prompt.
- The text below the **automatic cleaning** checkbox now says that the gallery's *Save* and
  *Zip* buttons make clean copies only of the last 16 generations made with it on: it named
  only their `log.csv`, so every copy those buttons make looked clean.
- The *Batch from Directory* example folder names the images folder of both web UIs
  (`<web UI folder>\output\txt2img-images`, with `outputs\` on AUTOMATIC1111): it named only
  AUTOMATIC1111's `outputs` folder, which Forge Neo does not have.
- The PNG Info **Remove metadata** button writes its clean copy through a temporary file and
  refuses an empty save, like every other save: it wrote straight to the final name, so a web
  UI closed (or a disk that filled up) during the save left a broken `<name>.png` in the
  dedicated folder that looked like a clean copy, and an empty save was reported as done.
- A **16-bit colour TIFF** (e.g. a photo exported from a raw converter) is left as it is and
  listed as an error: it was rewritten with 8 bits per sample (only the high byte of each)
  and reported as cleaned, so in overwrite mode the 16-bit original was lost. 16-bit
  grayscale TIFF pages still keep their depth.
- An **uncompressed TIFF** (grayscale, palette, RGBA, CMYK or 16-bit grayscale) that its
  EXIF orientation turns sideways keeps its picture on Forge Neo: a single-page one was
  rewritten with scrambled pixels (the Pillow version of Forge Neo misreads such a file when
  it maps it into memory, which the extension no longer lets it do).
- **Copy mode**: the Image Browser **Delete metadata** button on a clean copy (the Image
  Browser lists it next to its original) says it is already a clean copy: it wrote a copy of
  the copy, `a_clean_clean.png` (and `a_clean_clean_clean.png` when that one was clicked in
  turn, and so on). A copy-named image that still holds metadata, or that cannot be read
  (e.g. a damaged file, or a PNG whose compressed text is over 1 MiB once unpacked), still
  gets a clean copy or an error message, never "already a clean copy"; *Batch from Directory*
  names such a PNG among the copies that still hold metadata.
- A **dedicated folder name** that is not text in the settings (e.g. a number in
  `config.json` edited by hand, or set through the API) now counts as `Metadata Removal`:
  every upload, the PNG Info button and every *Batch from Directory* run, in any save mode,
  failed.
- **Single Image** and **Batch Process** on Forge Neo (Gradio 4) accept dropped images with
  an upper-case extension (e.g. a camera or phone photo `IMG_1234.JPG`, `Logo.PNG`): they
  were refused as "Invalid file type" (choosing them with a click worked).
- **Batch Process** names the uploads it cannot clean (e.g. a HEIC photo from a phone, which
  AUTOMATIC1111, or a file dialog set to "All files", lets through), counts them in the
  summary, lists them in the console and uses the warning colour: they were left out without
  a word, and the summary counted only the other files ("Images received: 1" for three), as
  if all had gone well.
- **Single Image** and **Batch Process** clean an image whose name is longer than 200 bytes
  (e.g. with a prompt in Chinese or Russian in it): the web UI cuts such a name and it loses
  its `.png` or `.jpg`, so the image was refused as "Unsupported image format." (and left out
  of *Batch Process* without a word). Its format is now read from the file, and the clean copy
  gets the matching ending. Only the formats it cleans are tried, so an upload in another
  format (e.g. a JPEG XL image on Forge Neo, whose image library decodes it whole just to open
  it) is refused without being decoded first.
- **Single Image** no longer shows a broken preview of a cleaned **TIFF** (web browsers other
  than Safari cannot show one): the preview is left out and the message says why; the
  download is unchanged.
- **JPEG** files with coding tables made for the image or saved as progressive (most photos
  from a camera, a phone, the web or an image editor) no longer grow when cleaned (up to about
  10 % bigger) and a progressive JPEG stays progressive; the cleaned pixels are the same as
  until now. Like any JPEG without metadata, a clean progressive one is not encoded again when
  it is cleaned in place once more.
- Documentation: the README headline, the text below the automatic cleaning checkbox and the
  top tab now say that a prompt hidden **inside the pixels** (a *stealth* infotext) is kept
  and reported, not removed. Like the 1.0.0 notes, they promised that nothing the *PNG Info*
  tab can read is left, while a web UI whose *PNG Info* reads such a prompt still shows it.
- Documentation: the *Tab position* steps in the README now say to pick, in *Settings → UI
  Tab Order*, txt2img, img2img, Extras and Metadata Removal, in this order. They said to add
  Metadata Removal right after Extras, but that list is empty on a new install, and a tab
  added to it alone became the first tab, before txt2img.
- **Automatic cleaning** with **ADetailer** enabled: the warning below the gallery about a
  file that could not be cleaned appears once. ADetailer runs the steps of the other
  extensions again on copies of the generation, so the warning appeared twice (Batch count 2
  or more), or not at all for the *SD upscale* *Save to Extras folder* image and for PiD
  results after the first batch.
- **Wan videos** (Forge Neo) with *Append an ascending number to the filename* off: a video
  the generation writes over an older one with the same name (the same seed generated again)
  is cleaned too. With Batch count 2 or more, every video but the last one kept the prompt,
  and nothing was reported.
- An **animated PNG or WebP** that cannot be written back as an animation (e.g. on
  AUTOMATIC1111 an APNG frame shown for 65.5 seconds or more) is listed as an error and left
  as it is: it was saved as its first frame alone and reported as cleaned, so in overwrite
  mode the animation was lost. Only a GIF still falls back to one clean still frame.
- **JPEG** photos with 4:2:2 colour (as many cameras write them) that their EXIF orientation
  turns sideways (e.g. a portrait shot), and JPEGs with a 4:4:0 or 4:1:1 colour layout (e.g. a
  4:2:2 file turned losslessly), keep their colour detail: they are written with every colour
  sample (4:4:4) and may grow a little. The turned photos were written 4:2:2 again, which
  halved the colour detail along the side the source kept whole, and the others got the
  encoder's default 4:2:0: colours bled at coloured edges.
- An **animated WEBP** whose first frame is an opaque rectangle on a transparent background
  (e.g. a banner or a clip with transparent margins) keeps its transparency: the WebP encoder
  wrote it without its alpha flag, so the web UI and other programs showed the transparent
  part as opaque black.
- **Copy mode**: a copy-named JPEG whose only metadata is an IPTC caption, a C2PA (content
  credentials) segment or, on AUTOMATIC1111, XMP is no longer taken for a clean copy: *Batch
  from Directory* names it among the copies that still hold metadata, and the Image Browser
  button makes a clean copy of it instead of saying it is already one.
- **Single Image** and **Batch Process** clean a PNG whose compressed text is over 1 MiB once
  unpacked (e.g. a big workflow) also when the web UI cut its name before the `.png`: it was
  refused as "Unsupported image format.".
- **Copy mode** no longer replaces an image the extension did not make: the clean copy of
  `photo.jpg` replaced the user's own `photo_clean.jpg` (e.g. a retouched version) and, on
  Windows, `photo_CLEAN.jpg`, which the same run had just cleaned as an original, so the
  user's picture was lost under a report without errors. An image under the copy's name that
  holds metadata of its own, or whose name differs only in letter case, is now left as it is
  and reported as an error; a clean copy made earlier is still replaced as before.
- **Overwrite mode**: *Batch from Directory* no longer reports an image whose other names
  (hard links) were all cleaned in the same run (e.g. a "best" folder of hard links inside the
  scanned folder) as having names that still lead to the old file: the summary and the console
  sent the user looking for a file that was already clean.
- **Overwrite mode**: a `.txt` file shared by an image and its JPG copy (*Save copies of large
  images as JPG*) is named once in the *Batch from Directory* summary and in the console: it
  was named twice and counted as two files that still hold the prompt.
- The Image Browser **Delete metadata** button in the default dedicated-folder mode, on an
  image already in the dedicated folder (e.g. shown in the Image Browser's *Others* tab) that
  holds no metadata a cleaning would remove, says so and makes no new copy: it encoded a JPEG
  or WEBP copy there once more as `x_1.webp`, then `x_1_1.webp`, …, one more file and a little
  more lost detail on every click. One that still holds such metadata still gets a clean copy.
- The **PNG Info** **Remove metadata** button keeps the identical clean copy already in the
  dedicated folder: every click, or the image loaded again later, added a byte-identical
  `photo_1.png`, `photo_2.png`, … (`cleaned_1.png`, … on AUTOMATIC1111). A different picture
  under the same name still gets a numeric suffix and never replaces the other one.
- Documentation: the text below the **automatic cleaning** checkbox, the README and the
  description at the top of the source file now say that file and folder names are not
  changed: they follow the web UI's naming settings, so the default image name holds the
  seed, and with *Save images to a subdirectory* off (and an empty file name pattern), a
  prompt token such as `[prompt_words]` in a name pattern or an empty folder name pattern,
  the prompt's words too. They said only that every image is saved without prompt.
- **Single Image**, **Batch Process** and the **PNG Info** button save the clean copy of an
  upload whose name the web UI reduced to its extension (e.g. a name made only of emoji,
  which arrives as `.png`) as `cleaned.png` (`cleaned.jpg`, …): it was saved as `.png.png`, a
  hidden file on Linux and macOS.
- Documentation: the README and the description at the top of the source file now say that
  the web UI removes from the name of an uploaded file every character that is not a letter,
  a digit, `.`, `_`, `-` or a space, so the clean copy of `photo (2).png` is `photo 2.png`.
  They said the clean copy keeps the upload's name, and named only the cut to 200 bytes.

## [1.0.0] — 2026-06-25

First public release of **Metadata Removal**, an extension for **Stable Diffusion WebUI
Forge (Neo)** (also compatible with AUTOMATIC1111-derived web UIs).

Removes **all** metadata readable by the «PNG Info» tab (prompt, parameters, model, seed,
EXIF, XMP, comments) **without altering the pixels**.

### Features

- **Automatic cleaning after generation** — a checkbox in the «Metadata Removal» section of
  txt2img/img2img (off by default): when enabled, every generated image is saved without
  metadata. It runs **after ADetailer** (cleaning is always the last step).
- **«Metadata Removal» top tab** (between «Extras» and «PNG Info»), Extras-style, with three
  sub-tabs:
  - **Single Image** — clean an uploaded image (preview + download);
  - **Batch Process** — clean several uploaded images (multi-file download);
  - **Batch from Directory** — clean every image in a folder on disk, with an
    «Include subfolders» option.
- **«Remove metadata» button in the PNG Info tab** — cleans the uploaded image and offers it
  as a downloadable copy, keeping its original name.
- **«Delete metadata» button in the Image Browser** (the *images-browser* extension) — next
  to «Delete», with a confirmation message.
- **Three on-disk save modes** (Settings → Metadata Removal): dedicated «Metadata Removal»
  folder in the images root *(default)* · copy with `_clean` suffix · overwrite the original.
- **Original file names** preserved (numeric suffix `_1`, `_2`… only on collision, so nothing
  is ever overwritten in the dedicated folder).
- **Recreate the subfolder structure**: in dedicated-folder mode, mirrors the source folder
  tree (setting, on by default).
- **Console logging** with progress bars (`tqdm`) for every operation.
- **Settings**: save mode, dedicated folder name, recreate structure, copy suffix, delete the
  sidecar `.txt` parameters file during automatic cleaning.

### Formats and quality

- **PNG**: **lossless** rewrite (all text chunks and EXIF removed).
- **JPEG / WEBP**: EXIF/XMP/comments removed (re-encoded at high quality, 95).
- **Animated GIF / WEBP / APNG**: all frames, timings and the loop are kept.
- **Alpha (transparency) channel**: always kept.

### Security and robustness

- Decompression-bomb protection (pixel cap) and a frame cap for animated images.
- Dedicated-folder name sanitization; refusal to scan a drive root (e.g. `C:\`) with
  subfolders enabled, in all modes.
- **Atomic** writes (temporary file + replace) with 0-byte saves refused.
- A **visible warning** in the UI if automatic cleaning fails on a file.
- Passed **two multi-agent security audits** (one final audit before publication).

### Dependencies

- Only **Pillow** (already included in Forge). No extra install.

[1.0.0]: https://github.com/xXIlRizzoXx/sd-forge-metadata-removal/releases/tag/v1.0.0
