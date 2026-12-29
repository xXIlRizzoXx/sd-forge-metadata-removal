# Changelog

All notable changes to this project are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning follows [SemVer](https://semver.org/).

## [Unreleased]

## [1.1.0] — 2026-12-29

### Fixed

- **Automatic cleaning** now also covers the **X/Y/Z plot grid**, PiD results and SD
  Upscale's *Save to Extras folder* image of a generation with the checkbox on (they kept
  the full prompt), and the images of such a generation saved later with the gallery's
  *Save* or *Zip* button while the web UI keeps running (for the last 16 such generations
  since the web UI was started). The text below the checkbox, the README and the description
  at the top of the source file now say so (the 1.0.0 note said every generated image is
  saved without metadata), and that the `log.csv` these buttons write still holds the prompt.
  The text below the checkbox says it in a few short sentences, the details being in the
  README; its sentence on the `.txt` next to a Wan video shows only on Forge Neo.
  The *Save* copy of an image made by the hires-fix *Upscale* button is clean when the
  checkbox was on for that click or for the generation it upscaled, and so is the copy of
  every image of a script selected for that click (each cell and the grid of *X/Y/Z plot*,
  each line of *Prompts from file*; on Forge Neo the grid only when grids are saved
  automatically, the default). These copies are clean also when AUTOMATIC1111's *Interrogate
  CLIP* button is clicked while the generation runs, which changes the number that links them
  to it. The PiD results, SD Upscale's *Save to Extras folder* image and the copy of the init
  image are clean also when a button that makes the web UI forget the running job is clicked
  meanwhile (e.g. *Save* in Agent Scheduler's history, or the one that loads the list of
  available extensions). An unrelated image saved once the generation is over is left alone,
  also after a generation made through the API that stopped with an error (e.g. one of your
  images that the images browser writes again with its ranking).
- **Automatic cleaning**: the **JPG copy of large images** (*Save copies of large images
  as JPG*, on by default) no longer keeps the prompt in its EXIF: the web UI is now told
  to write no infotext at all when the checkbox is on. The JPG copy of a large img2img input
  image saved by *Save a copy of the init image before img2img* no longer keeps that image's
  own comment either (a JPEG or GIF comment, which may hold a prompt and which PNG Info reads
  as one), and that copy saved as HEIF (Forge Neo) or AVIF (AUTOMATIC1111) no longer keeps
  the input image's own XMP, which those writers copied into the file.
- **Automatic cleaning** of **AVIF** and **HEIF** outputs: the file no longer keeps the colour
  profile (ICC) of an img2img input image that comes back as it is (e.g. ADetailer's *Skip
  img2img* with nothing detected). PNG, JPEG and WEBP outputs were already saved without it.
  Nor does a HEIF output keep the other metadata blocks of a HEIF input image, which its writer
  copied into the file too.
- **Automatic cleaning** of **AVIF/JXL** outputs: they are saved without the prompt, also
  the gallery's *Save* copy in JXL of an image whose gallery file still holds the prompt in
  its EXIF (the JXL writer copies the EXIF of the image it is given, and rebuilds a JPEG
  gallery file from that file's bytes, EXIF included: such a copy is now encoded from its
  pixels); a file in a format the
  extension cannot rewrite that may still hold metadata (also EXIF or XMP the web UI did not
  write) is now reported instead of skipped silently.
- **Automatic cleaning** with the *number suffix* replace action: the new `-1`, `-2`, …
  file is cleaned, and an older file with the same name is no longer rewritten.
- The sidecar `.txt` is deleted only when the web UI wrote it for that image: other `.txt`
  files with the same name (e.g. training captions) are no longer deleted. One left by an
  earlier generation whose image is written over (*Append an ascending number to the filename*
  off) is deleted when it holds the same text as the new image's; with other generation
  parameters it stays, and a warning below the image gallery says so (both also when *save_txt*
  was turned off since). It also stays while an older image or video has the same name in another
  format, e.g. `123.png`, `123.tga` or `123.mp4` when the new image is `123.jpg` (every image
  format Pillow knows counts): the console says so and, when that file does not hold the same
  text in its metadata, the warning too. With the setting
  that deletes it turned off, the `.txt` is written as the web UI writes it, which replaces a
  file with that name (e.g. a caption `image1.txt` next to `image1.png`); next to a copy made
  with the gallery's *Save* or *Zip* button too, but the Zip and the list of files to
  download do not include that `.txt`.
- Images handed back without a file (gallery previews when saving is off, API images)
  no longer carry the prompt when the checkbox is on, nor the comment of a JPEG or GIF input
  image that img2img hands back as it is (e.g. ADetailer's *Skip img2img* with nothing
  detected), which the API copied into a JPEG answer.
- The warning for a file **automatic cleaning could not clean** now reaches the UI on
  Forge Neo too: it is shown below the image gallery, once, also with ADetailer enabled, with
  its *Apply only selected scripts* setting on or off (the pop-up never appeared there). It covers the files saved after the generation itself or apart
  from it (the final image of the *SD upscale* script, also with *Save to Extras folder
  instead*, PiD results, the *X/Y/Z plot* and *Prompt matrix* grids) and the scripts that
  build their own result (*Loopback*, *Prompts from file*, the img2img *Batch* tab). With the
  img2img *Batch* tab and a script that builds its own result (*Loopback*, *Prompts from
  file*, *SD upscale*, the outpainting scripts), the result shown is the first input image's,
  made before the later input images run: their files that could not be cleaned are listed
  only in the console (AUTOMATIC1111 also shows the pop-up). The *X/Y/Z plot*'s warning for its images after the first cell comes with its grid save (with
  the img2img *Batch* tab, also for the later input images): with *Always save all generated
  image grids* (Forge Neo: *Automatically save every generated image grid*, on by default)
  turned off, they are listed only in the console (AUTOMATIC1111 also shows the pop-up,
  except when launched with `--no-gradio-queue`, since its pop-ups need the Gradio queue).
- **Lossless WEBP** files (e.g. Forge's *Lossless WebP* setting) stay lossless, with the
  same pixels, instead of being re-encoded as lossy WEBP; an animated WEBP with lossless
  frames among lossy ones (as `gif2webp -mixed` makes) is rewritten lossless as a whole, so
  its exact frames stay exact (the file may grow). **JPEG** files keep their original
  quality settings (quantization tables and chroma subsampling), with coding tables made for
  the image and, if they were progressive, still progressive, instead of being re-encoded at
  quality 95 (they grew and lost more detail). So does a JPEG that numbers its quantization
  tables in an unusual way (not 0, 1, …). A photo turned a quarter upright by its EXIF
  orientation (e.g. taken upright with a phone) gets its quantization tables turned with its
  pixels, so it loses no more detail than one stored upright. A chroma subsampling the
  encoder cannot write (4:4:0, 4:1:1) and a 4:2:2 photo turned upright by its EXIF
  orientation get every colour sample (4:4:4), so they may grow a little. The 1.0.0 note
  "without altering the pixels" held only for lossless formats such as PNG.
- A **JPEG** or **WEBP** that already holds nothing but the image is no longer encoded again
  when it is cleaned in place: automatic cleaning (which has the web UI write no infotext)
  leaves the file the web UI wrote as it is, and the overwrite mode (*Batch from Directory*,
  the Image Browser button) leaves one cleaned by an earlier run as it is. Both encoded it
  again, losing a little more detail (a lossy WEBP also grew by about a third), the overwrite
  mode on every run or click. On a drive that reports no file ids (some network, cloud or
  virtual drives) the overwrite mode still encodes it again (only file ids are trusted to
  tell that it is cleaned in place), and a clean copy that ends up empty or missing is always
  reported as an error. A file with text placed where its image data ends (e.g. a prompt put
  just before the end of a JPEG or of a WEBP image chunk) that ends with 16 printable ASCII
  characters is still encoded again, and so are a few progressive JPEGs (e.g. with fine
  stripes) whose image data looks like such text there and a file with more than six such
  places (each is checked by decoding the picture, so these are not decoded further). Text
  there that does not end so (e.g. with a line break or a NUL byte, with accented letters near
  its end, or stored as UTF-16) and text hidden elsewhere inside the compressed image data
  (e.g. in a JPEG coding table the image never uses) stay in a file left as it is.
- On a console that is not UTF-8 (e.g. the web UI output redirected to a file on
  Windows), *Single Image* and *Batch Process* no longer fail, and *PNG Info*, the Image
  Browser button and automatic cleaning no longer report false errors.
- **Multi-page TIFF** files keep every page with its own mode (e.g. 16-bit grayscale), each
  page upright also when its EXIF orientation turns it sideways (e.g. a rotated scan): only
  the first page was kept, converted to RGBA, and 16-bit pages turned white.
- **Photos with an EXIF orientation** (e.g. from a phone, also JPEGs with a second MPF
  image, and an AVIF image with a rotation, or a JPEG XL image made losslessly from such a
  JPEG, named `.jpg`, `.png` or `.webp`) stay upright:
  the orientation tag is removed with the rest of the metadata, so
  it is now applied to the pixels (the cleaned image displayed sideways or upside down). A
  16-bit colour PNG is kept bit for bit instead: its tag is removed but its pixels are not
  turned, so it displays as it is stored, and so does an animation (APNG, animated WEBP),
  whose frames are kept as stored: it may display sideways. On AUTOMATIC1111 an AVIF whose
  rotation is stored only as a rotation box (as Forge Neo writes it) is cleaned as it is
  stored too, so it may display sideways: the AVIF plugin there does not read that box.
- A **Photoshop file (PSD)** with an image's name (e.g. `.jpg` or `.png`) is now always left as
  it is and listed as an error that says what to do: export it as a PNG or JPEG from a photo
  editor and clean that image. One with two or more layers already failed, with "attempt to seek
  outside sequence". Most others were rewritten and reported as cleaned, but the web UI's image
  library does not always read their picture faithfully: a saved selection became transparency,
  the transparency of a grayscale file was lost, soft edges turned whitish, a black and white
  file (*Bitmap* mode) came out as its negative, and one saved without its merged image
  (*Maximize Compatibility* off) as a blank image. In overwrite mode the picture was then lost.
- A file with several pictures of **different sizes** under another name (on Forge Neo e.g. a
  HEIC file with two photos saved as `.jpg` or `.png`) is left as it is and listed as an error: it
  was reported as cleaned, but named `.jpg`, `.webp`, `.bmp` or `.tif` only its first photo was
  kept, and named `.png` or `.gif` it became an animation (as a PNG, with the photos larger than
  the first one cropped). With a `.tif` name each picture now becomes a page. (AUTOMATIC1111 has
  no HEIC plugin: such a file is an error there, as before.)
- A file in a format the extension does not write (e.g. a **Photoshop or ICO file named
  `.png`**) is never taken for a clean copy made by the extension: with the copy suffix in its
  name, or put into the dedicated folder, *Batch from Directory* did not name it, and in copy mode
  a `photo_clean.png` of this kind was replaced by the clean copy of `photo.png`.
- An error without a text of its own now says what happened: when the PC ran out of memory on
  a large image, the summary listed `big.png — ` without a reason and *Single Image* showed only
  "Error: ". It now says that there is not enough free memory and what to do; the Image Browser
  button says it too.
- An **uncompressed TIFF** (grayscale, palette, RGBA, CMYK or 16-bit grayscale) that its
  EXIF orientation turns sideways keeps its picture on Forge Neo: a single-page one was
  rewritten with scrambled pixels (the Pillow version of Forge Neo misreads such a file when
  it maps it into memory, which the extension no longer lets it do).
- A **16-bit colour TIFF** (e.g. a photo exported from a raw converter) is left as it is and
  listed as an error: it was rewritten with 8 bits per sample (only the high byte of each)
  and reported as cleaned, so in overwrite mode the 16-bit original was lost. 16-bit
  grayscale TIFF pages still keep their depth.
- A **TIFF with an extra channel** that the web UI's image library does not read (e.g. a mask or
  an alpha channel added in a photo editor and saved as an "unspecified" one) is left as it is
  and listed as an error: it was rewritten without that channel and reported as cleaned, so in
  overwrite mode the channel was lost. On AUTOMATIC1111 the first such channel of an RGB image
  is read, and kept.
- A **TIFF whose first image is a thumbnail of the full photo**, stored where the web UI's image
  library does not read it (as in a raw photo file, e.g. NEF or DNG, renamed `.tif`), is left as
  it is and listed as an error: only the thumbnail was written, reported as cleaned, so in
  overwrite mode the photo was lost. The text at the top of the tab names it too.
- A **grayscale TIFF whose values would change sign** (scientific data: unsigned 32-bit values
  from 2147483648 up or, on Forge Neo, negative 8-bit values) is left as it is and listed as an
  error: its brightest values came out negative (the negative ones positive), reported as
  cleaned. One with lower values, or with signed 32-bit values, is cleaned as before.
- A 16-bit or floating-point **grayscale TIFF whose zero is white** (as some scanners and
  scientific programs write it) keeps its look: it came out as a negative, reported as cleaned.
  A multi-page TIFF that mixes such floating-point pages with pages of other kinds (not 1 to
  8-bit grayscale ones) is left as it is and listed as an error.
- A **12-bit grayscale TIFF** keeps its brightness: it came out almost black, reported as
  cleaned. It is rewritten with 16 bits per sample, every shade kept apart.
- A single-page **palette TIFF with an alpha channel** keeps its colours: it was rewritten
  without its palette, so its colours were lost (its pixels turned black on Forge Neo, and
  on AUTOMATIC1111 they took the grey of their palette index), and it was reported as
  cleaned (in overwrite mode the original was lost). It is now stored as RGBA, with the
  same colours and transparency, as is each such page of a multi-page TIFF.
- A **palette TIFF whose colour table holds 8-bit values** (0 to 255 instead of 0 to 65535, as
  some old programs write it) keeps its colours: it came out all black, reported as cleaned (in
  overwrite mode the image was lost).
- On AUTOMATIC1111, an **RLE-compressed BMP** that the image library there misreads (one that skips
  pixels, or has 4 bits per pixel and a run of an odd number of single pixels) is left as it is and
  listed as an error: it was rewritten with wrong pixels, at times almost blank, and reported as
  cleaned, so in overwrite mode the image was lost. On both web UIs, one that the image library
  cannot read whole (e.g. with an empty row or an end before the last row) is still listed as an
  error and left as it is.
- A **16-bit animated PNG** (e.g. exported by a video tool) is left as it is and listed as an
  error too: its frames were rewritten with 8 bits per sample (and an alpha channel) and
  reported as cleaned. A 16-bit PNG with a single frame keeps its 16 bits. The text at the
  top of the tab names it next to the 16-bit colour TIFF.
- **Transparency** stored as a PNG colour key (common for optimized logos and icons, also
  in 1-, 2- and 4-bit greyscale files) and the alpha channel of 32-bit BMP files are kept
  (the transparent areas became opaque).
- **16-bit colour PNG** files (RGB, RGBA, grey + alpha) keep their 16 bits per sample:
  they were reduced to 8 bits, although the PNG rewrite is lossless. Only the image size and
  depth, a transparent colour and the pixels are written again, so text placed after the
  header or the transparent colour of such a file (e.g. a prompt) does not stay either.
- An animated **GIF that plays once** no longer becomes an endless loop. One that loops
  forever still does, also when its loop block comes after the first frame or is the
  `ANIMEXTS1.0` variant, which Pillow does not read. (An AVIF or HEIF animation named `.gif`
  still loops forever: Pillow does not tell how often it repeats.)
- **Animated GIF** files without transparency whose frames each show at most 256 colours
  (e.g. made with Pillow, as most Stable Diffusion tools make them) keep their exact colours:
  every frame shifted in colour. So do **GIF** files with transparency, still or animated,
  whose frames each show at most 255 colours: the encoder reduced them with a lossy method,
  and a gradient of 200 shades came out as 13 visible bands. The GIF encoder still reduces the
  colours of any other GIF again: one whose small update frames each carry their own palette (e.g. made
  with gifski) may shift in colour, and a smooth gradient may turn into a few visible bands.
  Any animated GIF may also still
  grow when it is cleaned, many times over (more than ten times): above all one with
  transparency, and on AUTOMATIC1111 also one without transparency that stores only the
  pixels that change between frames (e.g. made with a recent Pillow).
- **Animated GIF** files with transparency keep every opaque pixel and every frame on
  AUTOMATIC1111: the image library there (Pillow 9.5) took an opaque pixel of the colour the
  see-through ones have for an unchanged one, so a sticker on a see-through background lost
  the black outline at the edges of its frames from the second frame on and blinking text of
  that colour became one still frame, under a report saying the file was cleaned (in
  overwrite mode for good). On both web UIs, an animated GIF whose first frame is fully
  opaque and whose later frames have see-through areas was written so that viewers which
  clear a frame to the background colour (e.g. tools built on Pillow, not web browsers)
  showed those areas as opaque, and cleaning the clean file again (e.g. in overwrite mode)
  made them opaque for good; so was, on AUTOMATIC1111, one whose visible part is a full
  rectangle in some frames (e.g. a box sliding over a see-through background). They now stay
  see-through (except around a fully opaque later frame that uses all 256 colours).
- **APNG** files whose still image is meant only for viewers without animation support
  keep it out of the animation (it became a visible first frame on every loop).
- **APNG** frames look as they do in a browser (on AUTOMATIC1111 an APNG whose transparency
  changes where its colours do not is listed as an error instead: see the next bullet).
  Frames drawn over the frame before (as optimized APNG stickers and some encoders store
  them): their half-transparent pixels came
  out darker and more see-through, opaque areas under them let the background show through,
  in a greyscale APNG with a colour key the pixels meant to show the frame below became holes
  or patches of the key colour, and the first frame of an APNG with a still image for viewers
  without animation support was drawn over that still image. In any APNG, an area a frame
  clears when it ends (*background* disposal) became opaque, in the first palette colour or
  black, in palette, greyscale and RGB files instead of transparent, and that still image
  showed through where the first frame of the animation does not reach.
- An **animated PNG or WebP** that cannot be written back as an animation (e.g. on
  AUTOMATIC1111 an APNG frame, or identical frames in a row, shown for 65.5 seconds or more)
  is listed as an error and left
  as it is: it was saved as its first frame alone and reported as cleaned, so in overwrite
  mode the animation was lost. Only a GIF still falls back to one clean still frame. On
  AUTOMATIC1111 the same now holds for an animation written as an APNG whose transparency
  changes where its colours do not (e.g. a fade, or an outline that disappears): the image
  library there (Pillow 9.5) compares frames by their colours only, so such a fade came out as
  one still frame, and a change of transparency next to a change of colour was lost, under a
  report saying the file was cleaned. The text at the top of the tab names these AUTOMATIC1111
  cases next to the 16-bit files that are left as they are. For a frame of 65.5 seconds or
  more (also identical frames in a row that add up to that, which the image library there
  merges into one) the report and the console give that reason in plain words.
- An **animated GIF** is left as it is and listed as an error when the disk or the memory is full
  while it is written: it was saved as its first frame alone and reported as cleaned, so in
  overwrite mode the animation was lost. It still falls back to one clean frame when the GIF
  encoder cannot write the animation.
- An **animated WEBP** whose first frame is an opaque rectangle on a transparent background
  (e.g. a banner or a clip with transparent margins) keeps its transparency: the WebP encoder
  wrote it without its alpha flag, so the web UI and other programs showed the transparent
  part as opaque black.
- Cleaning **in place** on Windows (the overwrite mode, automatic cleaning) works for 8-bit
  BMP files and uncompressed TIFF files (grey, palette, RGBA, CMYK, 16-bit, also
  multi-page): they failed with *Access is denied* and kept their metadata.
- PNG files with a **large compressed text chunk** (e.g. a big workflow or XMP saved
  compressed) or a **large colour profile** (e.g. a calibrated monitor's ICC profile in a
  screenshot), over 1 MiB once expanded, can be cleaned: they failed with *Decompressed data
  too large* and kept their prompt.
- The extension's own **size limit** against decompression bombs no longer follows a global
  value of the image library (Pillow) that the X/Y/Z plot script resets (grids and upscales
  over about 89 megapixels then failed to clean) and that another extension can raise to 1
  gigapixel (a crafted file of a few MB then passed). The extension now always refuses images
  over about 268 megapixels itself, whatever other extensions set, and does not decode one
  itself (also not to look for a prompt hidden in its pixels); on Forge Neo, a JPEG XL image
  under another name (e.g. `.png`) is still decoded whole by the JPEG XL plugin of the image
  library as soon as it is opened, before it can be refused. Pillow itself still refuses
  images over about 179 megapixels unless the web UI or an extension has raised that value.
- A crafted **GIF** of a few bytes that declares a frame over that limit (e.g. 44000x44000
  pixels on a 1x1 screen) is refused before the image library reads the frame: with its
  global limit raised or turned off by another extension, the image library first filled a
  buffer as big as the frame (about 2 to 8 GB) when it opened the file or moved to that
  frame, also just to check the file for metadata. The same goes for a small file that
  declares a small size but holds an image over that limit, also under another name such as
  `.png` or `.jpg` (e.g. an **ICO** or Mac **ICNS** icon, a **BLP** game texture, an IPTC file):
  it was decoded whole (up to several GB) before the refusal, or even cleaned as the small image
  it declares. And for a **WebP** that declares such a canvas. The extension's limit now also
  counts inside the image library's own size check, only while the extension reads a file: the
  rest of the web UI keeps the library's limit.
- On **Linux/macOS**, cleaned images (also the originals rewritten by automatic cleaning or
  the overwrite mode) keep normal file permissions: they became readable only by their owner,
  so e.g. a web server or another user could no longer open them.
- A file whose **extension does not match its content** (e.g. a transparent PNG or an
  animated WebP saved as `.jpg`) keeps its real format: it was converted by its name,
  losing its transparency, its frames or colours. One in a format the extension does not
  write (e.g. a transparent or animated AVIF, ICO or TGA image saved as `.jpg`) is
  rewritten as a PNG under the same name when the format of its name would lose its
  transparency or its frames (also a GIF name, which keeps only fully see-through or fully
  opaque pixels, for an image with half-transparent ones, such as a soft edge, that became
  opaque); an opaque one still follows its name, also when it is stored
  with an alpha channel that is fully opaque (e.g. a 32-bit TGA or ICO image). A HEIC or JXL
  image is opened only where the web UI has their plugin (Forge Neo): on AUTOMATIC1111 one
  saved as `.jpg` is listed as an error and left as it is.
- The **temporary file** left behind when the web UI is closed while an image is being written
  is now named `.metadata-removal-….tmp`: it was an anonymous `tmpXXXXXXXX.png` that the Image
  Browser listed and that every later *Batch from Directory* run reported as an error. On
  Windows, in a folder so deep that the path would reach 260 characters, it gets a short name
  (e.g. `.1a2b.tmp` or `a.tmp`): with long paths off, an image that can be opened there can be
  cleaned too, as long as the path of its clean file also stays under 260 characters, an emoji
  counting as two (the suffix of a copy, or its folder inside the dedicated one, can make it
  longer): if not, *Batch from Directory* and the Image Browser button now say so (they gave the
  bare system error, or only "see console"), and the original is left as it is. *Single Image*,
  *Batch Process* and the *PNG Info* button say so too when the clean file of an upload would have
  such a path in the dedicated folder.
- Two operations running **at the same time** (e.g. an Image Browser click during a *Batch
  from Directory* run, or a *PNG Info* click and an upload) no longer pick the same free name
  in the dedicated folder: one clean copy replaced the other, and a message could name a file
  holding the other picture.
- Cleaning the **same image again** into the same place of the dedicated folder (re-running
  *Batch from Directory* on the same folder, the Image Browser button, *Single Image*, *Batch
  Process*, the PNG Info button) keeps the identical clean copy already there instead of
  adding a `_1`, `_2`, … duplicate on every run or click. A different file with the same name
  still gets a numeric suffix and is never replaced. Identical means the same bytes: another
  version of the image library can compress the same pixels in another way, so a second web UI
  that saves into the same images folder (e.g. Forge Neo and AUTOMATIC1111 in Stability Matrix)
  can add a numbered copy with the same pixels, once.
- The Image Browser **Delete metadata** button in the default dedicated-folder mode, on an
  image already in the dedicated folder (e.g. shown in the Image Browser's *Others* tab) that
  holds no metadata a cleaning would remove, says so and makes no new copy: it made one more
  copy there on every click (`x_1.png`, `x_2.png`, …). One that still holds such metadata
  (text, EXIF, XMP, IPTC, C2PA, an ICC profile, any PNG chunk or JPEG segment besides the
  image's own, bytes after what a PNG's header, colour key, palette or animation chunks
  need, a GIF comment or application block, the text and metadata tags of each TIFF
  page, data after the end of a PNG, JPEG, WEBP, GIF or BMP) still gets a clean copy; other
  TIFF tags and text hidden inside the compressed image data itself are not looked for.
- In the default dedicated-folder mode, **Batch from Directory** on a folder that contains
  the dedicated folder (e.g. the images root) skips it also when the path is typed another
  way (a lowercase drive letter, through a junction or a symlink, with the Windows long-path
  prefix `\\?\`, as a network path to this PC such as `\\localhost\C$\...` or one of its
  shared folders, and on **macOS**, whose usual volume ignores letter case, another letter
  case for the images root, the scanned folder or the folder name in Settings): every run
  cleaned the earlier copies again. Pointed at the dedicated folder itself (or a folder
  inside it), it now explains why nothing is cleaned there. In the copy and overwrite modes
  the dedicated folder (where *Single Image*, *Batch Process* and the PNG Info button always
  save) is cleaned as any other folder.
- **Batch from Directory** lists, with a warning, the images in a format it cannot clean
  (AVIF and JXL, which Forge Neo can save with the prompt inside, and HEIF) and the
  **videos** it finds (`.mp4`, `.mkv`, `.webm`, `.mov`, `.avi` and the other usual formats:
  Forge Neo's Wan videos, `.mp4` or `.mkv`, keep the prompt in their
  metadata, and only automatic cleaning cleans them): they were skipped without a word and
  the summary looked complete. On AUTOMATIC1111, whose automatic cleaning cleans no video, the
  summary says videos are not cleaned there instead of pointing to automatic cleaning.
- **Batch from Directory** and the upload boxes clean JPEG files named `.jfif` or `.jpe` (as
  web browsers on Windows often save them) and animated PNG files named `.apng`: *Batch from
  Directory* skipped them without a word ("No supported images found" when they were alone)
  and they kept the prompt. (The Image Browser does not list such files, so its button never
  reaches them.)
- **Batch from Directory** with *Include subfolders*: a folder reached through a junction or
  a symlink is scanned once (the same images were cleaned twice, up to 64 times with a link
  to a parent folder), subfolders that are directory symlinks (usual on Linux/macOS) are
  scanned too (their images kept the prompt), and a drive root is refused also through a
  link (a link to a whole drive inside the folder is not followed). A link to a folder above
  the scanned one (e.g. a junction inside a day folder that leads to `txt2img-images`) is
  listed among the folders not scanned instead of followed: the images of the other folders
  in it, outside the chosen folder, were cleaned too (in overwrite mode rewritten).
- **Batch from Directory**: subfolders that cannot be read (no permission, a broken link or a
  directory symlink whose target is missing, a disconnected drive) are listed with a warning
  (the summary said "errors: 0"), and an input folder that cannot be read gives the same error
  with or without *Include subfolders*.
- **Batch from Directory** with *Include subfolders* off says that the subfolders of a folder
  without images of its own were not scanned and to turn the option on: on a folder such as
  `txt2img-images`, whose images both web UIs save into dated subfolders by default, it said
  only "No supported images found in this directory." and the prompts stayed. For the root of
  a drive, which is refused with the option on, it says to choose one of its subfolders.
- **Batch from Directory** lists as an error, with its name, an image its folder shows but that
  cannot be opened (e.g. on Windows with long paths off, its default, one whose path has 260
  characters or more, an emoji counting as two, as after a parent folder was renamed): it was
  skipped without a word, the summary said "errors: 0" and the image kept its prompt. The Image
  Browser button names a too long path among the reasons why such a file was not cleaned.
- **Batch from Directory** on Forge Neo shows its summary also when it names a file whose
  name holds half an emoji (Windows) or bytes that are not UTF-8 (Linux): such characters are
  shown as `\udXXX` codes. Gradio 4 could not send that summary and showed a generic error
  instead, so nobody saw which files were cleaned and which were not.
- **Batch from Directory**: a bare drive letter (e.g. `F:`) with *Include subfolders* is now
  refused like `F:\`. It named the web UI's current folder on that drive, so typed with the
  web UI's own drive it scanned (and in overwrite mode rewrote) the whole install folder and
  its linked output folders. A drive letter without a backslash (`F:photos`) is now read from
  the drive root. The root of a network share typed with the Windows long-path prefix (e.g.
  `\\?\UNC\server\share\`) is refused too, whatever the Python version. A folder
  whose real path cannot be resolved (e.g. typed as `\\?\GLOBALROOT\Device\...` on Forge Neo)
  gives "Cannot read the directory" instead of a generic error.
- **Batch from Directory** names with its subfolder each image that could not be cleaned or
  that still holds metadata, and each file of its other warnings (the `.txt` files with the
  prompt, the images in a format it cannot clean, the copies that still hold metadata), and
  the console lists every one of them: the summary named the first 20 by file name alone (the
  same name repeats in every date folder) and the console gave at most a count, so the files
  that keep their prompt could not be found. *Batch Process* failures are logged too.
- **Batch from Directory** clicked again while a folder is still being cleaned (e.g. another
  folder typed meanwhile) now says that this click did not start a new cleaning, naming the
  folder still being cleaned, also as a pop-up (the box below the button stays faded under the
  progress bar of that run until its summary appears; AUTOMATIC1111 shows pop-ups only with
  its Gradio queue, not when launched with `--no-gradio-queue`), and every final message of a
  run (also "No supported images found in this directory.", "No images to clean here: …", a
  refused drive root, a folder that cannot be read) names the folder it is about. Such a
  click showed "Cleaning metadata… please wait." again but cleaned nothing, and the
  summary of the first folder ("Done. Images found: … — cleaned: …", with no folder named) then
  read as the summary of the second one, whose images all kept the prompt. One folder is now
  cleaned at a time (also from another browser tab, or when several
  people use the same web UI). The message of a click made meanwhile says that the summary of
  the run going on appears only in the browser tab where it was started (also after a reload
  of that page, the new page never gets it) and that the console logs
  "Batch from Directory: done" when it ends (every run, also one that cleans nothing): click
  again after that.
- **Batch from Directory** in the dedicated-folder mode: the summary names the folder the
  run saved in and whether it kept the subfolder structure, as read when the run started. The
  folder name changed in Settings (or *Recreate the source subfolder structure* turned off)
  during a long run made the summary name the new folder, where nothing had been saved, and
  the Image Browser button did the same for a click made meanwhile. The run also saves in
  that folder when the name is changed while the folder is still being scanned: it saved in
  the new one, and when that was an older dedicated folder inside the chosen folder, it
  copied that folder's clean copies again, into itself.
- **Overwrite mode** (*Batch from Directory* and the Image Browser button): a `.txt` file
  next to an image that still holds the prompt (written by the web UI's *save_txt* option) is
  now listed with a warning; the summary said the job was done while the prompt stayed in
  that file (and the Image Browser showed it again as the image's info). It is not deleted:
  the extension did not create it. Through a file symlink, the `.txt` next to the image it
  points to is listed too.
- **Overwrite mode** (*Batch from Directory*, the Image Browser button) keeps each image's
  modification date and, on Windows, its *Hidden* flag: every cleaned image got the time of
  the cleaning as its date (a gallery sorted by date put them all on top) and hidden images
  became visible.
- **Overwrite mode** (*Batch from Directory*, the Image Browser button): an image moved, renamed
  or deleted while it is being cleaned (e.g. a large PNG, with the Image Browser's own *Delete* or
  *Move* button) is reported as not cleaned, and nothing is written at its old path: a deleted
  image came back, and a moved one kept its prompt under a message saying it had been cleaned.
  So is one changed or replaced meanwhile (e.g. saved again by a photo editor, or by a generation
  that reuses its file name): its new version, now left as it is, was lost under the clean copy of
  the old one.
- **Overwrite mode** on a **file symlink** rewrites the image it points to and keeps the link:
  the link was replaced by a clean copy while the real image kept its prompt, under a report
  saying the originals were overwritten. A link to a file in a format the extension does not
  write (e.g. an AVIF, HEIC, JXL or TGA file behind a `.png` link) is reported as an error and
  that file is left as it is.
- **Overwrite mode** (the Image Browser button, *Batch from Directory*): the Image Browser's own
  index forgets the old parameters of the rewritten images. Its *EXIF keyword search* still
  found them by their old prompt, its sorting used their old parameters, and its database kept
  the prompt, also after a restart. The text of the rows removed from that database is
  overwritten in the file too (SQLite otherwise leaves it in the free space of the file, where
  a text editor still finds it), and the file is then compacted (`VACUUM`), which also removes
  the older copies of that text SQLite had already left there (pages it reorganised while the
  Image Browser wrote its rows, rows it deleted and wrote again on *Rebuild exif cache*). A
  busy database is left as it is and the console says so. The rows of an image moved, renamed or
  deleted after the Image Browser had listed it stay there under its old path, prompt included
  (the README says how to be rid of them).
- **Copy mode**: images whose name ends with the copy suffix, skipped as clean copies, are
  now counted in the summary, and one that still holds metadata a new cleaning would remove
  while its original is not next to it is named (it was never mentioned); a folder holding
  only such images no longer says "No supported images found".
- **Copy mode**: the Image Browser **Delete metadata** button on a clean copy (the Image
  Browser lists it next to its original) says it is already a clean copy: it wrote a copy of
  the copy, `a_clean_clean.png` (and `a_clean_clean_clean.png` when that one was clicked in
  turn, and so on). A copy-named image that still holds metadata (the same check as in the
  dedicated folder: text hidden inside the compressed image data itself is not looked for), or
  that cannot be read (e.g. a damaged file, or a PNG whose compressed text is over 1 MiB once
  unpacked), still gets a clean copy or an error message, not "already a clean copy"; *Batch
  from Directory* names it among the copies that still hold metadata, one that cannot be read
  with a note that says so.
- A **copy suffix** with a path separator or another character file names cannot hold (e.g.
  `\..\x`, `/x`, `:x`) now falls back to `_clean`: the copies were written into another
  folder, even outside the images root, all onto the same file. So does a copy suffix longer
  than 100 characters (e.g. a prompt pasted into the box by mistake): every copy failed with
  the system's own error (on Windows "[WinError 123] ..."). An image whose copy name would
  still be longer than a file name can be (255 characters) is not copied, with a message
  that says so. (On Linux and macOS both limits count bytes, as the messages say there: an
  accented letter is two, a Chinese character three.)
- A **dedicated folder name** Windows cannot create (e.g. `AI:clean`, `clean?`, `NUL`), or that
  no system can create (longer than 255 characters, e.g. a prompt pasted into the box by
  mistake, or the name of a file already in the images root, e.g. one you put there), now
  falls back to `Metadata Removal`, and a space left before a trailing `/` is dropped: every
  *Batch from Directory* file and Image Browser click failed, and each upload went to a new
  temporary folder outside the images root. When the dedicated folder really cannot be
  created, uploads now share one temporary folder instead of a new one on every click.
- A **dedicated folder name** of your own whose folder in the images root is a junction or a
  symlink (e.g. the copies moved to another disk) is now used, as the default name already
  was: it was ignored without a word, the copies went to a new `Metadata Removal` folder, and
  *Batch from Directory* on the images root cleaned the old copies again into it.
- A **dedicated folder name** that is not text in the settings (e.g. a number in
  `config.json` edited by hand, or set through the API) now counts as `Metadata Removal`:
  every upload, the PNG Info button and every *Batch from Directory* run, in any save mode,
  failed.
- An **unknown save mode** in the settings (e.g. `config.json` edited by hand or set through
  the API) now counts as the default dedicated folder: it worked as copy mode without its
  suffix check, so every run copied the copies again (`a_clean_clean.png`, …).
- The Image Browser **Delete metadata** button no longer empties the *Generation Info* box when
  the selected file was not rewritten (dedicated-folder or copy mode, an error, an unsupported
  image): a JPEG, WEBP or GIF original that still held its prompt looked clean, and the box is
  what the Image Browser's *Send to* buttons paste.
- The Image Browser **Delete metadata** button and **Batch from Directory** in overwrite mode now
  also refresh the *Additional Generation Info* box (shown with the Image Browser's *Show Additional
  Generation Info* setting) of the selected images they overwrote, in every tab of the Image Browser:
  it kept showing the whole old prompt after "Done. Metadata removed … (original overwritten)."
  until the image was selected again. It now says "Nothing found in the image."
  until then (the Image Browser then shows "parameters" and "None" for the clean image).
- The Image Browser **Delete metadata** button now says why an image was refused and left as it
  is, as *Batch from Directory* does (e.g. an image over the size limits; also for the images now
  refused, such as a 16-bit colour TIFF, one changed while it was being cleaned or, on Windows, one
  whose permissions cannot be given to the clean file): it said only "Error while cleaning (see
  console)".
- The Image Browser's **Send to** buttons (*Send to extras*, *Send to img2img*, …) send the clean
  image after **Delete metadata** and **Batch from Directory** in overwrite mode, in every tab of
  the Image Browser (e.g. also in *All*): until the image was selected again they sent the copy made
  when it was selected, and *Extras* wrote its prompt into the new file. In another browser tab than
  the one where the cleaning was started, the image must still be selected again first; so must a
  large image on AUTOMATIC1111 that does not reach the page again (no image is sent until then). The
  Image Browser also reads the image's information again after the cleaning: with a
  `.txt` of the same name next to the image, *Generation Info* can show the text of that file (on
  AUTOMATIC1111 it can also stay empty, and the prompt sent is then empty too, until another image
  is selected and then this one again). An image that was not overwritten keeps its *Generation
  Info*.
- The Image Browser **Delete metadata** button on an image in a format it does not clean (e.g.
  AVIF, SVG, a video) now says the image was NOT cleaned: it answered "Select a supported image
  first.", as if nothing were selected. So does a click on an image the Image Browser still
  shows that is not there any more (moved or deleted outside it, on a disconnected drive),
  naming it. Its message now names the image in every case and goes
  when another image is selected: "Metadata removed (original overwritten)." and "Error while
  cleaning (see console)." named none and stayed under every image selected afterwards, so
  they read as the result of an image that had not been cleaned. A result that arrives after
  another image was selected no longer replaces that image's *Generation Info*. One image is
  cleaned at a time: a click while another image is still being cleaned (e.g. a large PNG)
  now says that the selected image was NOT cleaned, naming the one still being cleaned, also
  as a pop-up (a click again on the image being cleaned says that it is still being cleaned;
  AUTOMATIC1111 shows pop-ups only with its Gradio queue, not when launched with
  `--no-gradio-queue`). The message of the image being cleaned appears only in the browser
  tab where its cleaning was started, as the message of such a click says; the console logs
  "Image Browser: done" at the end of every cleaning. Such a click showed "Cleaning metadata…" but cleaned nothing, and the
  earlier image's "Done." then stood under the one selected meanwhile, which kept its prompt.
  The **PNG Info** button's message and download go when another image is loaded, also while
  the previous one is still being cleaned: a click on the button meanwhile does nothing (both
  Gradio versions drop it), so the message then says that the new image was not cleaned and
  to click *Remove metadata* again.
- **Dedicated folder** that is a link (e.g. a junction to another disk) to a location that is
  not available, such as a disconnected drive: *Batch from Directory* listed the same
  "file already exists" error for every image and the Image Browser button said only "Error
  while cleaning (see console)"; in dedicated-folder mode both now stop with one message that
  names the folder and the cause. *Single Image*, *Batch Process* and the PNG Info button,
  which then save into a temporary folder, now say why. The same happens, with a message that
  names the file, when a file named `Metadata Removal` is in the images root.
- **AUTOMATIC1111** (Gradio 3): the **Metadata Removal** tab was missing (an error at startup)
  and the PNG Info **Remove metadata** button did nothing; both work now, also when
  AUTOMATIC1111 is launched with `--no-gradio-queue` (the tab then has no progress bar).
- The PNG Info **Remove metadata** button writes its clean copy through a temporary file and
  refuses an empty save, like every other save: it wrote straight to the final name, so a web
  UI closed (or a disk that filled up) during the save left a broken `<name>.png` in the
  dedicated folder that looked like a clean copy, and an empty save was reported as done.
- **Single Image** and **Batch Process** on Forge Neo (Gradio 4) accept dropped images with
  an upper-case extension (e.g. a camera or phone photo `IMG_1234.JPG`, `Logo.PNG`) or one
  with only its first letter upper-case (e.g. `Photo.Jpg`): they were refused as "Invalid
  file type" (choosing them with a click worked). Other mixes (e.g. `Photo.jPG`) can still
  be chosen with a click only.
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
- **Single Image**, **Batch Process** and the **PNG Info** button save the clean copy of an
  upload whose name the web UI reduced to its extension (e.g. a name made only of emoji,
  which arrives as `.png`) as `cleaned.png` (`cleaned.jpg`, …): *Single Image* refused it as
  "Unsupported image format.", *Batch Process* left it out, and the PNG Info button saved it
  as `.png.png`, a hidden file on Linux and macOS.
- The **PNG Info** button on Forge Neo keeps the whole name of an upload the web UI cut to 200
  bytes: everything after its last dot was taken for an extension and dropped, so with a
  prompt weight in the name (`00012-1234-girl 1.2 red flowers …`) the copy was named
  `00012-1234-girl 1.png`, and many different uploads ended up under one short name with
  `_1`, `_2`. Only an image extension (`.jpg`, `.webp`, `.avif`, …) is replaced by `.png` now.
- **Single Image** no longer shows a broken preview of a cleaned **TIFF** (web browsers other
  than Safari cannot show one): the preview is left out and the message says why; the
  download is unchanged.
- **Single Image** and **Batch Process**: the message, the preview and the download of the
  last clean go as soon as another image is uploaded (or the upload is removed). A click
  while a clean is still running (e.g. a long *Batch Process*) does not start another one,
  and if another image was uploaded meanwhile, the result of that clean does not appear when
  it ends: a message asks to click *Clean metadata* again. They stayed below the new upload
  until the next click, so a new image that was not cleaned yet looked cleaned and saved,
  and the download offered the file of the previous one. Known limitation: after the progress
  bar ends, the web UI still needs a moment to prepare the download (a few seconds for a few
  hundred images), while the message says *Preparing the result… please wait.*; an upload
  made in that moment can still get the summary and the download of the previous clean below
  it.
- **Batch Process** and **Batch from Directory** no longer say "Saved to … — also
  downloadable below" (or "Saved in …", "Saved as clean copies …", "Saved overwriting the
  originals") when no image was cleaned, e.g. when every image is damaged: the summary says
  "Nothing was saved." next to the errors.
- Documentation: the PNG Info **Remove metadata** button saves an 8-bit PNG of the first frame
  as the web UI decoded it (e.g. `photo.jpg` becomes `photo.png`, an animation becomes a still
  image, a 16-bit image loses its depth, and on AUTOMATIC1111 the copy has no transparency),
  not the original format with every frame "like Single Image"; the 1.0.0 note "keeping its
  original name" holds for the name without its extension, and on AUTOMATIC1111, which does
  not pass the upload's name, the copy is named `cleaned.png`.
- Documentation: the description at the top of the source file now lists the three save
  modes (with the dedicated folder as the default) and the PNG Info button.
- Documentation: the text below the **automatic cleaning** checkbox, the README and the
  description at the top of the source file now say that file and folder names are not
  changed: they follow the web UI's naming settings, so the default image name holds the
  seed, and with *Save images to a subdirectory* off (and an empty file name pattern), a
  prompt token such as `[prompt_words]` in a name pattern or an empty folder name pattern,
  the prompt's words too.
- Documentation: the top tab does not appear between «Extras» and «PNG Info» by itself, as the
  1.0.0 notes and the installation steps said: it comes before *Settings*, among the other
  extensions' tabs, until it is added once in *Settings → UI Tab Order* (see *Tab position*
  in the README).
- Documentation: the *Tab position* steps in the README now say to pick, in *Settings → UI
  Tab Order*, txt2img, img2img, Extras and Metadata Removal, in this order. The 1.0.0 steps
  said to add Metadata Removal right after Extras, but that list is empty on a new install,
  and a tab added to it alone became the first tab, before txt2img.
- Documentation: the example paths are generic: the dedicated folder in the README, and the
  *Batch from Directory* example folder, which now names the images folder of both web UIs
  (`<web UI folder>\output\txt2img-images`, with `outputs\` on AUTOMATIC1111) instead of an
  `outputs` folder on a given drive, which Forge Neo does not have.
- Documentation: the README and the description at the top of the source file now say that
  the web UI removes from the name of an uploaded file every character that is not a letter,
  a digit, `.`, `_`, `-` or a space, so the clean copy of `photo (2).png` is `photo 2.png`.
- Documentation: the README and the description at the top of the source file now say (the
  text below the **automatic cleaning** checkbox in short) that the web UI writes the last
  generation's whole infotext (prompt, negative prompt, seed, model) to `params.txt` in its
  own folder at every generation, for its button that reads the last prompt back, and that
  the extension does not touch it: launching the web UI with `--no-prompt-history` stops it
  from writing that file, but does not delete a `params.txt` already there, which keeps the
  last prompt until it is deleted by hand.
- Documentation: the README and the description at the top of the source file now say that
  the web UI keeps each file uploaded to *Single Image* or *Batch Process* (on Forge Neo also
  the image given to PNG Info), metadata included, in its own temporary upload folder:
  `GRADIO_TEMP_DIR` if it is set, otherwise the `gradio` folder inside Python's temporary
  folder, usually the system TEMP folder. With the **Image Browser** extension installed,
  Python's temporary folder is the web UI setting *Directory for temporary images* when that
  is not empty: on Forge Neo it is `tmp` in the web UI folder by default, so the upload folder
  is `tmp\gradio` there. The web UI does not remove these files, not even after a restart,
  with one exception: with *Clean up the temporary directory above when starting webui* on
  (Forge Neo's default; on AUTOMATIC1111 *Cleanup non-default temporary directory when
  starting webui*, off by default), it deletes at every start the files ending in `.png` (in
  lower case) inside the *Directory for temporary images*, `tmp\gradio` included, and keeps
  the JPEG, WEBP, GIF and other files. The content of that folder (if unsure which one, of
  both) has to be deleted by hand if the originals must not stay on the PC.
- Documentation: the README and the description at the top of the source file now say that
  the web UI also copies into that folder (`GRADIO_TEMP_DIR`), metadata included, every image
  shown in the **Image Browser**'s gallery and every image selected in it. With its *Use
  optimized images in the thumbnail interface* setting on (off by default) the gallery shows
  small JPEG thumbnails, which the Image Browser keeps in the `optimized` folder inside
  Python's temporary folder (`tmp\optimized` on Forge Neo by default), but the image selected
  with a click, the one *Delete metadata* cleans, is still copied. The thumbnail of a GIF or a
  JPEG can keep the file's comment, where the web UI writes the prompt of a GIF. *Delete
  metadata* touches neither those copies nor the thumbnails, not even in overwrite mode: both
  folders have to be emptied by hand also after cleaning images from the Image Browser.
- Documentation: the README, the description at the top of the source file and the text at
  the top of the tab now say that the **colour profile** is removed too: the ICC profile of
  PNG, JPEG, WEBP and TIFF files and, for a PNG, its `gAMA`, `cHRM` and `sRGB` colour chunks. The pixel values do not change,
  but a photo with a wide-gamut profile (e.g. Display P3 or Adobe RGB, from a phone, a camera
  or a photo editor) can look different in colour in programs that use colour profiles (web
  browsers, photo editors); in overwrite mode the profile is lost. The `cICP`, `mDCV` and
  `cLLI` chunks of an HDR PNG are removed too, so in a program that reads them it shows as an
  ordinary SDR image, with very different brightness and colours.
- Documentation: the README and the description at the top of the source file now say that
  the **print resolution** (dpi) of a rewritten image is not kept: a PNG's `pHYs` chunk, the
  density of a JPEG and the resolution tags of a TIFF are not written again, and a BMP gets
  the usual 96 dpi. The pixels do not change, but a 300 dpi scan comes out without its stated
  resolution (a photo editor shows e.g. 72 dpi, a word processor may place it at another
  size); in overwrite mode the value is lost.
- Documentation: the README and the description at the top of the source file now say that
  only the image itself is written again, so the cleaning also removes what a file holds next
  to it: the **layers** of a TIFF saved with them by Photoshop (the flattened image stays),
  the second image of a JPEG (**MPF**, e.g. the HDR gain map of an *Ultra HDR* phone photo,
  which then shows in SDR on an HDR screen, or the second view of a 3D photo) and the video of
  a **Motion Photo**; in overwrite mode they are lost for good, as the description of that
  mode now says too.
- On **Windows**, an image with **permissions** of its own (e.g. readable only by you) that is
  rewritten (overwrite mode, automatic cleaning) keeps them: it got those of its folder, so
  others with access to the folder could then open it. The temporary file it is written to is
  open only to its owner. An image whose permissions cannot be given to the clean file (e.g. on
  some network drives) is reported as an error and left as it is.
- Documentation: the README and the description at the top of the source file now give the
  limits of animations and multi-page TIFF files: more than 2000 frames or pages, or over
  about 268 million pixels summed over all their frames or pages (e.g. a 1024x1024 GIF of
  more than 256 frames, or a 17-page scan of 4000x4000 pixels), are refused and left as they
  are. The refusal now says "frames or pages" instead of "Animated image", also for a TIFF.
- Documentation: the README and the description at the top of the source file now say that
  a **palette** image, such as a PNG made smaller with pngquant, an 8-bit BMP or a palette
  TIFF, is rewritten in full colour (RGB, or RGBA with transparency): its pixels stay the
  same, but the file may grow (a PNG often about twice its size, much more for one with few
  colours or very varied pixels; an 8-bit BMP about three times), and in overwrite mode its
  smaller palette form is lost.
- Documentation: the README and the description at the top of the source file now say that
  **every TIFF**, palette or not, is rewritten with LZW compression: one saved with another
  compression (ZIP/Deflate, JPEG, CCITT Group 4, LZW with a predictor) may grow, more than ten
  times for a JPEG-compressed one, or get smaller if it was not compressed, and in overwrite
  mode its smaller form is lost, so such files are better cleaned into the dedicated folder
  or as a copy.
- Documentation: the README and the description at the top of the source file now say that
  **Batch Process** names an upload it cannot clean (e.g. a HEIC photo from a phone) only when
  the web UI lets it through, on AUTOMATIC1111 or with the file dialog set to "All files": on
  Forge Neo the upload box refuses a dropped one at once with its own "Invalid file type"
  message, so the summary does not name it.

### Changed

- **Single Image** and **Batch Process** on Forge Neo: the API endpoints `/clean_single` and
  `/clean_batch` (Gradio names an event after its function) no longer return the result
  (message, preview, download): they return only the message *Preparing the result… please
  wait.*, and the result goes to the next step of the button, which shows it. The images are
  still cleaned and saved as before. On AUTOMATIC1111 (where the tab now loads, see Fixed)
  these steps are unnamed endpoints and likewise return only that message.
- The **Image Browser** button on Forge Neo: the API endpoint `/ib_delete_metadata` no longer
  exists, because the button now cleans in a step that belongs to the page. `/clean_directory`
  (*Batch from Directory*) stays, with the same two values, and
  still returns the summary.
- **Batch from Directory** is disabled when the web UI is launched with
  `--hide-ui-dir-config`, like the web UI's own batch-from-directory features: it could copy
  or rewrite the images of any folder the server can reach. Under this flag the **Image
  Browser** button likewise cleans only images in the web UI's output folders (the images
  root and the output folders set in Settings): it took any path the browser sent as the
  selected image. An images root that is a whole drive (the *txt2img* folder at the top of
  a drive and *Output directory* empty) does not count as one: only the folder named
  `Metadata Removal` there does.
- **Copy mode** no longer replaces an image under the copy's name that holds metadata of its
  own, or whose name differs only in letter case, although the 1.0.0 README said a file under
  the copy's name is always replaced: the clean copy of `photo.jpg` replaced the user's own
  `photo_clean.jpg` (e.g. a retouched version) and, on Windows, `photo_CLEAN.jpg`, which the
  same run had just cleaned as an original, so the user's picture was lost under a report
  without errors. Such an image is now left as it is and reported as an error, and so is a
  file under that name that cannot be read (e.g. an empty one left by an interrupted copy),
  with an error that says so. A clean copy
  made earlier is still replaced as before: an image with no metadata under the exact copy
  name is taken for such a copy and still replaced, without an error (e.g. your own picture
  without metadata, saved by a paint program as `photo_clean.jpg`).

### Added

- **Automatic cleaning** of **Wan videos** (Forge Neo): the video that a generation with the
  checkbox on writes keeps the prompt in its container metadata (as its `description`); it is
  now rewritten without it by a lossless stream copy with the web UI's own `ffmpeg`, also when
  it is written over an older video with the same name (*Append an ascending number to the
  filename* off); with a *Batch count* of 2 or more each video is rewritten as soon as the
  next batch starts (the last one when the generation ends), so a generation that stops with
  an error (e.g. out of video memory) does not leave the videos of its earlier batches with
  the prompt. A video that cannot be cleaned is reported (the notice now counts
  *files*, not images: `1 file(s) could NOT be cleaned`). The rewritten video keeps its
  file permissions, and a temporary file left behind when the web UI is closed
  during the copy is named `.metadata-removal-….mp4.tmp` (or `.mkv.tmp`), so the Image Browser
  does not list it. The `.txt` the web UI's *save_txt* option writes next to a video is not
  removed: it still holds the whole infotext, as the text below the checkbox (on Forge Neo)
  and the description at the top of the source file say (with *Append an ascending number to the
  filename* on, the default, it is named without the video's number, for example `-1234.txt`
  next to `00005-1234.mp4`, and every later video with the same name after its number writes
  over it).
- A prompt hidden **inside the pixels** (the *stealth* infotext of NovelAI images, of the
  stealth-pnginfo extension and of some Forge versions) is now reported as metadata still
  present (in the summary, by the Image Browser button and, for automatic cleaning, below
  the image gallery) instead of the file passing the check. It is not removed: the rewrite
  keeps the pixels exactly. The README headline, the text below the automatic cleaning
  checkbox and the top tab now say so: like the 1.0.0 notes, they promised that nothing the
  *PNG Info* tab can read is left, while a web UI whose *PNG Info* reads such a prompt still
  shows it.
- **Overwrite mode**: an image that also has other names (**hard links**) is reported, since
  those names still lead to the old file with its metadata: in the summary (*Batch from
  Directory* names it with its subfolder, and the console lists every one) and by the Image
  Browser button. An image whose other names were all cleaned in the same *Batch from
  Directory* run is not reported.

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

[1.1.0]: https://github.com/xXIlRizzoXx/sd-forge-metadata-removal/releases/tag/v1.1.0
[1.0.0]: https://github.com/xXIlRizzoXx/sd-forge-metadata-removal/releases/tag/v1.0.0
