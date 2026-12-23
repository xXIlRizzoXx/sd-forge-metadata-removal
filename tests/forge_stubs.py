# -*- coding: utf-8 -*-
"""Minimal stand-ins for Forge (`modules.*`) and `gradio`, so the extension can be
imported and exercised by the tests without starting the web UI.

Only what scripts/metadata_stripper.py touches is modelled: settings (`shared.opts`
+ `OptionInfo`), the job state (`shared.state`), the command-line flags
(`shared.cmd_opts`), the `Script` base class, callback
registration, the modules of the loaded extension scripts
(`script_loading.loaded_scripts`, empty: a test adds the ones it needs), the file name
patterns of the web UI's saves (`images.FilenameGenerator`), and the
Gradio components/events used to build the UI (recorded, never rendered).

The fake gradio emulates one Gradio version (`load_extension(..., gradio_version=...)`,
Gradio 4 by default, as Forge Neo; "3.41.2" as AUTOMATIC1111 1.10) where the two differ in
arguments the extension passes: the `type` values gr.File accepts, and the name of the
JavaScript argument of the event listeners (`_js` on Gradio 3, `js` on Gradio 4; plain
Gradio, without the alias some web UIs add).
"""
from __future__ import annotations

import importlib.util
import os
import string
import sys
import threading
import types

EXT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "scripts", "metadata_stripper.py")

WARNINGS: list = []    # messages passed to gr.Warning
REGISTERED: dict = {}  # callback name -> registered functions
COMPONENTS: list = []  # every UI component created, in creation order
LISTENERS: list = []   # the kwargs of every event listener and .then() step, in wiring order


# --------------------------------------------------------------------------- gradio
def _gradio_major() -> int:
    return int(gradio.__version__.split(".")[0])


def _check_listener(kw):
    """Gradio 3 event listeners take `_js` and no **kwargs; Gradio 4 ones take `js`."""
    wrong = "js" if _gradio_major() < 4 else "_js"
    if wrong in kw:
        raise TypeError(f"got an unexpected keyword argument '{wrong}'")


class _Event:
    """One event chain: the first listener plus every .then() step, as kwargs."""

    def __init__(self, kind: str, first_call: dict):
        self.kind = kind
        self.calls = [first_call]

    def then(self, **kw):
        _check_listener(kw)
        self.calls.append(kw)
        LISTENERS.append(kw)
        return self


class Component:
    def __init__(self, *args, **kw):
        self.args, self.kw = args, kw
        self.label = kw.get("label")
        self.elem_id = kw.get("elem_id")
        self.value = kw.get("value", args[0] if args else None)  # as Gradio: the first argument is the value
        self.events: list = []
        COMPONENTS.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def _listen(self, kind, kw):
        _check_listener(kw)
        ev = _Event(kind, kw)
        self.events.append(ev)
        LISTENERS.append(kw)
        return ev

    def click(self, **kw):
        return self._listen("click", kw)

    def change(self, **kw):
        return self._listen("change", kw)

    def upload(self, **kw):
        return self._listen("upload", kw)


class Progress:
    def __init__(self, *args, **kw):
        self.calls: list = []

    def __call__(self, *args, **kw):
        self.calls.append((args, kw))


class File(Component):
    def __init__(self, *args, **kw):
        valid = ("file", "binary", "bytes") if _gradio_major() < 4 else ("filepath", "binary")
        if "type" in kw and kw["type"] not in valid:
            raise ValueError(f"Invalid value for parameter `type`: {kw['type']}. Please choose from one of: {list(valid)}")
        super().__init__(*args, **kw)


gradio = types.ModuleType("gradio")
gradio.__version__ = "4.40.0"
for _name in ("Blocks", "Tabs", "TabItem", "Row", "Column", "Accordion", "Checkbox", "HTML",
              "Button", "Image", "Textbox", "Radio", "Gallery", "Number", "State",
              "Markdown", "Dropdown", "Slider"):
    setattr(gradio, _name, type(_name, (Component,), {}))
gradio.File = File
gradio.Progress = Progress
gradio.update = lambda **kw: dict(kw, __type__="update")
gradio.Warning = WARNINGS.append


def api_name(call: dict):
    """The API endpoint name the emulated Gradio gives a listener or .then() step (`call` is one
    of LISTENERS). Gradio 3.41 (blocks.py, set_event_trigger): only an explicit `api_name`; without
    one the endpoint is unnamed (None). Gradio 4.40 (blocks.py, set_event_trigger): without one, the
    name of its function without punctuation other than "-" and "_" ("js_fn" / "unnamed" without a
    function), with "_1", "_2", ... when an earlier step already has that name."""
    if _gradio_major() < 4:
        return call.get("api_name")
    taken: list = []
    for kw in LISTENERS:
        name = kw.get("api_name")
        if name is None or isinstance(name, str) and name.strip() == "":
            fn = kw.get("fn")
            if fn is not None:
                raw = getattr(fn, "__name__", type(fn).__name__)
                name = "".join(ch for ch in raw if ch not in set(string.punctuation) - {"-", "_"})
            else:
                name = "js_fn" if kw.get("js") is not None else "unnamed"
        if name is not False:
            base, n = name, 0
            while name in taken:
                n += 1
                name = f"{base}_{n}"
            taken.append(name)
        if kw is call:
            return name
    raise ValueError("not a wired listener")


# --------------------------------------------------------------------------- modules
class OptionInfo:
    def __init__(self, default=None, label="", component=None, component_args=None, section=None, **kw):
        self.default, self.label, self.component = default, label, component
        self.component_args, self.section = component_args, section


class Options(types.SimpleNamespace):
    def add_option(self, key, info):
        self._infos[key] = info
        if not hasattr(self, key):
            setattr(self, key, info.default)


class ImageSaveParams:
    """Same shape as modules.script_callbacks.ImageSaveParams."""

    def __init__(self, image, p, filename, pnginfo):
        self.image, self.p, self.filename, self.pnginfo = image, p, filename, pnginfo


class Script:
    pass


class FilenameGenerator:
    """modules.images.FilenameGenerator: fills in a file name pattern (here only the hosts'
    default ones, [seed] and [prompt_spaces], and [generation_number])."""

    def __init__(self, p, seed, prompt, image, zip=False, basename=""):
        self.p, self.seed, self.prompt, self.image, self.basename = p, seed, prompt, image, basename

    def apply(self, x):
        if "[generation_number]" in x:  # read from p as it is now
            x = x.replace("[generation_number]",
                          str(self.p.iteration * self.p.batch_size + self.p.batch_index + 1))
        return x.replace("[seed]", str(self.seed)).replace("[prompt_spaces]", str(self.prompt))


OPTS = Options(_infos={})
STATE = types.SimpleNamespace(job="", job_timestamp="0", job_count=0, time_start=None)
CMD_OPTS = types.SimpleNamespace(hide_ui_dir_config=False, no_gradio_queue=False)  # command-line flags (shared.cmd_opts)
modules = types.ModuleType("modules")
shared = types.ModuleType("modules.shared")
scripts = types.ModuleType("modules.scripts")
script_callbacks = types.ModuleType("modules.script_callbacks")
script_loading = types.ModuleType("modules.script_loading")
images = types.ModuleType("modules.images")
progress = types.ModuleType("modules.progress")
progress.current_task = None  # the id of the generation that is running (UI, API, Agent Scheduler)
call_queue = types.ModuleType("modules.call_queue")
# The lock held for a whole generation (the hosts' FIFOLock, of which only the inner lock is
# modelled); load_extension makes a new, free one.
call_queue.queue_lock = types.SimpleNamespace(_lock=threading.Lock())
images.FilenameGenerator = FilenameGenerator
script_loading.loaded_scripts = {}  # script path -> module of every script the web UI loaded
shared.opts, shared.OptionInfo, shared.state, shared.cmd_opts = OPTS, OptionInfo, STATE, CMD_OPTS
scripts.Script, scripts.AlwaysVisible = Script, object()
script_callbacks.ImageSaveParams = ImageSaveParams
for _cb in ("on_image_saved", "on_before_image_saved", "on_ui_tabs", "on_ui_settings",
            "on_after_component"):
    setattr(script_callbacks, _cb,
            (lambda name: lambda fn: REGISTERED.setdefault(name, []).append(fn))(_cb))
modules.shared, modules.scripts, modules.script_callbacks = shared, scripts, script_callbacks
modules.script_loading = script_loading
modules.images, modules.progress, modules.call_queue = images, progress, call_queue


def load_extension(images_root: str, gradio_version: str = "4.40.0"):
    """Import a fresh copy of the extension with default settings and the given
    images root, on the given (emulated) Gradio version. Returns the module."""
    sys.modules.update({
        "gradio": gradio,
        "modules": modules,
        "modules.shared": shared,
        "modules.scripts": scripts,
        "modules.script_callbacks": script_callbacks,
        "modules.script_loading": script_loading,
        "modules.images": images,
        "modules.progress": progress,
        "modules.call_queue": call_queue,
    })
    for key in list(vars(OPTS)):
        if key != "_infos":
            delattr(OPTS, key)
    OPTS._infos.clear()
    STATE.job, STATE.job_timestamp, STATE.job_count, STATE.time_start = "", "0", 0, None
    progress.current_task = None
    call_queue.queue_lock = types.SimpleNamespace(_lock=threading.Lock())
    shared.cmd_opts = CMD_OPTS
    CMD_OPTS.hide_ui_dir_config = CMD_OPTS.no_gradio_queue = False
    gradio.__version__ = gradio_version
    script_loading.loaded_scripts.clear()
    REGISTERED.clear()
    WARNINGS.clear()
    COMPONENTS.clear()
    LISTENERS.clear()
    OPTS.outdir_samples = images_root
    OPTS.save_txt = False
    OPTS.enable_pnginfo = True
    spec = importlib.util.spec_from_file_location("metadata_stripper", EXT_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for fn in REGISTERED.get("on_ui_settings", []):
        fn()
    return mod
