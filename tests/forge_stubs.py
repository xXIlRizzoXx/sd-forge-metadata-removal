# -*- coding: utf-8 -*-
"""Minimal stand-ins for Forge (`modules.*`) and `gradio`, so the extension can be
imported and exercised by the tests without starting the web UI.

Only what scripts/metadata_stripper.py touches is modelled: settings (`shared.opts`
+ `OptionInfo`), the job state (`shared.state`), the command-line flags
(`shared.cmd_opts`), the `Script` base class, callback
registration, and the Gradio components/events used to build the UI (recorded,
never rendered).
"""
from __future__ import annotations

import importlib.util
import os
import sys
import types

EXT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "scripts", "metadata_stripper.py")

WARNINGS: list = []    # messages passed to gr.Warning
REGISTERED: dict = {}  # callback name -> registered functions
COMPONENTS: list = []  # every UI component created, in creation order


# --------------------------------------------------------------------------- gradio
class _Event:
    """One event chain: the first listener plus every .then() step, as kwargs."""

    def __init__(self, kind: str, first_call: dict):
        self.kind = kind
        self.calls = [first_call]

    def then(self, **kw):
        self.calls.append(kw)
        return self


class Component:
    def __init__(self, *args, **kw):
        self.args, self.kw = args, kw
        self.label = kw.get("label")
        self.elem_id = kw.get("elem_id")
        self.value = kw.get("value")
        self.events: list = []
        COMPONENTS.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def _listen(self, kind, kw):
        ev = _Event(kind, kw)
        self.events.append(ev)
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


gradio = types.ModuleType("gradio")
for _name in ("Blocks", "Tabs", "TabItem", "Row", "Column", "Accordion", "Checkbox", "HTML",
              "File", "Button", "Image", "Textbox", "Radio", "Gallery", "Number", "State",
              "Markdown", "Dropdown", "Slider"):
    setattr(gradio, _name, type(_name, (Component,), {}))
gradio.Progress = Progress
gradio.update = lambda **kw: dict(kw, __type__="update")
gradio.Warning = WARNINGS.append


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


OPTS = Options(_infos={})
STATE = types.SimpleNamespace(job="", job_timestamp="0", job_count=0, time_start=None)
CMD_OPTS = types.SimpleNamespace(hide_ui_dir_config=False)  # command-line flags (shared.cmd_opts)
modules = types.ModuleType("modules")
shared = types.ModuleType("modules.shared")
scripts = types.ModuleType("modules.scripts")
script_callbacks = types.ModuleType("modules.script_callbacks")
shared.opts, shared.OptionInfo, shared.state, shared.cmd_opts = OPTS, OptionInfo, STATE, CMD_OPTS
scripts.Script, scripts.AlwaysVisible = Script, object()
script_callbacks.ImageSaveParams = ImageSaveParams
for _cb in ("on_image_saved", "on_before_image_saved", "on_ui_tabs", "on_ui_settings",
            "on_after_component"):
    setattr(script_callbacks, _cb,
            (lambda name: lambda fn: REGISTERED.setdefault(name, []).append(fn))(_cb))
modules.shared, modules.scripts, modules.script_callbacks = shared, scripts, script_callbacks


def load_extension(images_root: str):
    """Import a fresh copy of the extension with default settings and the given
    images root. Returns the module."""
    sys.modules.update({
        "gradio": gradio,
        "modules": modules,
        "modules.shared": shared,
        "modules.scripts": scripts,
        "modules.script_callbacks": script_callbacks,
    })
    for key in list(vars(OPTS)):
        if key != "_infos":
            delattr(OPTS, key)
    OPTS._infos.clear()
    STATE.job, STATE.job_timestamp, STATE.job_count, STATE.time_start = "", "0", 0, None
    shared.cmd_opts = CMD_OPTS
    CMD_OPTS.hide_ui_dir_config = False
    REGISTERED.clear()
    WARNINGS.clear()
    COMPONENTS.clear()
    OPTS.outdir_samples = images_root
    OPTS.save_txt = False
    OPTS.enable_pnginfo = True
    spec = importlib.util.spec_from_file_location("metadata_stripper", EXT_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for fn in REGISTERED.get("on_ui_settings", []):
        fn()
    return mod
