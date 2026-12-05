#!/usr/bin/env python3
"""Build the type stubs that ty (and ruff) use for code running on the badge.

  uv run tools/stubs.py typeshed   build .typeshed/ from the installed MicroPython
                                   stubs (run after every `uv sync`; offline)
  uv run tools/stubs.py firmware   regenerate typings/firmware/ from the Badgeware
                                   firmware release pinned below (needs git + network)

Why a merged typeshed: MicroPython's `time`, `os`, `sys`, `random`... differ from
CPython's, and the stub package ships them at its top level next to a CPython-style
stdlib/. ty only resolves stdlib module names from the typeshed's stdlib/, so they
are moved in there, and every MicroPython-only module gets a VERSIONS entry.

typings/firmware/ is generated, never hand-edited:
  * picovector.pyi: generated from picovector-micropython's api/*.py, the typed
    declarations its C bindings are themselves generated from. They are parsed
    with `ast`, never imported or run.
  * the firmware's frozen pure-Python modules (wifi, fetch, easing...), copied
    as-is so ty can infer their types from source.
The hand-written stubs for the globals the firmware injects (badge, screen,
run...) live in typings/__builtins__.pyi and typings/badgeware/.
"""

from __future__ import annotations

import argparse
import ast
import itertools
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The firmware release the stubs describe. The PicoVector version is read from
# that release's CI script, so the two can't drift apart.
TUFTY_REPO = "https://github.com/pimoroni/tufty2350"
TUFTY_TAG = "v3.1.1"
PICOVECTOR_REPO = "https://github.com/pimoroni/picovector-micropython"

# Frozen pure-Python modules worth exposing to apps (boot/main/secrets/test
# scripts are left out: system/ provides its own main.py and secrets.py).
FROZEN_MODULES = [
    "modules/common/board.py",
    "modules/common/easing.py",
    "modules/common/fetch.py",
    "modules/common/lsm6ds3.py",
    "modules/common/pimoroni.py",
    "modules/common/qwstpad.py",
    "modules/common/screenshot.py",
    "modules/common/wifi.py",
    "modules/python/_msc.py",
]

# micropython-lib's datetime (frozen into the firmware) follows CPython's API,
# so its stub is typeshed's, with the few names MicroPython's typeshed lacks
# defined in place.
TYPESHED_COMMIT = "c6c88177512a73cd223ab79a531aac83f8dfa76f"
DATETIME_URL = f"https://raw.githubusercontent.com/python/typeshed/{TYPESHED_COMMIT}/stdlib/datetime.pyi"
DATETIME_PATCHES = [
    ("from _typeshed import FloatInt\n", ""),
    ("from time import struct_time\n", ""),
    ("CapsuleType, Never, Self, deprecated, disjoint_base",
     "CapsuleType, Never, Self, deprecated\n\n"
     "FloatInt: TypeAlias = float\n"
     "struct_time: TypeAlias = tuple[int, int, int, int, int, int, int, int, int]\n"
     "_C = TypeVar(\"_C\")\n"
     "def disjoint_base(cls: _C) -> _C: ...\n"),
]

TYPESHED_DIR = ROOT / ".typeshed"
FIRMWARE_DIR = ROOT / "typings" / "firmware"


# ── typeshed ─────────────────────────────────────────────────────────────────
def site_packages() -> Path:
    venv = ROOT / ".venv"
    candidates = sorted(venv.glob("lib/python3*/site-packages")) + [venv / "Lib" / "site-packages"]
    for path in candidates:
        if path.is_dir():
            return path
    # running inside the project venv (uv run) without the usual layout
    return Path(sysconfig.get_paths()["purelib"])


def build_typeshed() -> None:
    sp = site_packages()
    stdlib = sp / "stdlib"
    if not (stdlib / "VERSIONS").is_file():
        sys.exit(f"no MicroPython stdlib stubs in {sp}: run `uv sync` first")

    dist = next(sp.glob("micropython_rp2_*_stubs-*.dist-info"), None)
    if dist is None:
        sys.exit(f"no micropython-rp2-*-stubs package in {sp}: run `uv sync` first")
    # Only what the MicroPython stub packages installed at the top level, so
    # that other packages in the venv (ruff, ty, pimoroni-pico-stubs) stay out.
    files = set()
    for d in [dist, *sp.glob("micropython_stdlib_stubs-*.dist-info")]:
        files |= {
            line.split(",", 1)[0]
            for line in (d / "RECORD").read_text().splitlines()
            if line and not line.startswith(("stdlib/", "../", d.name))
        }
    top_level = sorted({f.split("/", 1)[0] for f in files if f.endswith(".pyi")})

    out = TYPESHED_DIR / "stdlib"
    shutil.rmtree(TYPESHED_DIR, ignore_errors=True)
    shutil.copytree(stdlib, out)

    versions = (out / "VERSIONS").read_text()
    known = set(re.findall(r"^([\w.]+):", versions, re.M))
    added = []
    for name in top_level:
        src = sp / name
        if src.is_dir():
            shutil.copytree(src, out / name, dirs_exist_ok=True)
        else:
            shutil.copy2(src, out / name)
        module = name.removesuffix(".pyi")
        if module not in known:
            added.append(f"{module}: 3.0-")
    (out / "VERSIONS").write_text(versions.rstrip("\n") + "\n" + "\n".join(added) + "\n")

    # Upstream bug: the protocol's __getitem__ takes `index` by keyword too, so
    # list (positional-only) never matches it and random.choice(a_list) fails.
    sub_file(out / "_mpy_shed" / "subscriptable.pyi",
             "def __getitem__(self, index: int) -> _T_Co:",
             "def __getitem__(self, index: int, /) -> _T_Co:")
    (TYPESHED_DIR / ".gitignore").write_text("*\n")
    print(f"built {TYPESHED_DIR.relative_to(ROOT)}/ from {dist.name.removesuffix('.dist-info')}"
          f" ({len(top_level)} board modules)")


def sub_file(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    if old not in text:
        print(f"warning: {path.name} has changed upstream; patch for {old!r} not applied")
        return
    path.write_text(text.replace(old, new))


# ── firmware ─────────────────────────────────────────────────────────────────
def clone(repo: str, tag: str, dest: Path) -> Path:
    subprocess.run(
        ["git", "-c", "advice.detachedHead=false", "clone", "--quiet", "--depth", "1",
         "--branch", tag, repo, str(dest)],
        check=True,
    )
    return dest


def build_firmware() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tufty = clone(TUFTY_REPO, TUFTY_TAG, Path(tmp) / "tufty")
        ci = (tufty / "ci" / "micropython.sh").read_text()
        pv_tag = re.search(r'^PIMORONI_PICOVECTOR_VERSION="([^"]+)"', ci, re.M).group(1)
        mp_ver = re.search(r'^MICROPYTHON_VERSION="([^"]+)"', ci, re.M).group(1)
        picovector = clone(PICOVECTOR_REPO, pv_tag, Path(tmp) / "picovector")
        roms = sorted(p.stem for p in (tufty / "romfs" / "fonts").glob("*.ppf"))

        shutil.rmtree(FIRMWARE_DIR, ignore_errors=True)
        FIRMWARE_DIR.mkdir(parents=True)
        for rel in FROZEN_MODULES:
            shutil.copy2(tufty / rel, FIRMWARE_DIR / Path(rel).name)

        datetime = subprocess.run(["curl", "-fsSL", DATETIME_URL], check=True,
                                  capture_output=True, text=True).stdout
        for old, new in DATETIME_PATCHES:
            if old not in datetime:
                sys.exit(f"typeshed's datetime.pyi changed: {old!r} not found")
            datetime = datetime.replace(old, new)
        (FIRMWARE_DIR / "datetime.pyi").write_text(
            f"# From typeshed {TYPESHED_COMMIT[:12]} (Apache-2.0), adapted by tools/stubs.py. Do not edit.\n"
            + datetime)

        header = (f"# Generated by tools/stubs.py from picovector-micropython {pv_tag}\n"
                  f"# (Badgeware {TUFTY_TAG}, MicroPython {mp_ver}). Do not edit.\n")
        pyi = PicoVectorStubs(picovector / "api", roms).render()
        (FIRMWARE_DIR / "picovector.pyi").write_text(header + pyi)
        (FIRMWARE_DIR / "README.md").write_text(
            f"Generated by `uv run tools/stubs.py firmware` from Badgeware {TUFTY_TAG}"
            f" (MicroPython {mp_ver}, PicoVector {pv_tag}). Do not edit by hand.\n\n"
            f"- `picovector.pyi`: generated from {PICOVECTOR_REPO}/tree/{pv_tag}/api\n"
            f"- `*.py`: the firmware's frozen modules, copied from {TUFTY_REPO}/tree/{TUFTY_TAG}"
            " (MIT licence, Pimoroni Ltd)\n"
            f"- `datetime.pyi`: typeshed's ({TYPESHED_COMMIT[:12]}, Apache-2.0); micropython-lib's"
            " datetime follows CPython's API\n"
        )
    print(f"wrote {FIRMWARE_DIR.relative_to(ROOT)}/ (Badgeware {TUFTY_TAG},"
          f" PicoVector {pv_tag}, MicroPython {mp_ver})")


# ── picovector.pyi generation ────────────────────────────────────────────────
# Order of the api/*.py modules (their own __init__ imports them in this order).
PV_MODULES = ["mat3", "vec2", "rect", "color", "vector_font", "pixel_font", "brush",
              "shape", "palette", "image", "spritesheet", "algorithm", "tween"]

# pv pseudo-types -> real annotations (XY and XYWH are expanded into overloads)
PSEUDO = {
    "ColorStops": "Sequence[tuple[float, color]]",
    "Pattern8": "tuple[int, int, int, int, int, int, int, int]",
    "PathList": "_Path | Sequence[_Path]",
    "ShapeOrList": "shape | Sequence[shape]",
    "ShapeList": "Sequence[shape | Sequence[shape]]",
    "Filter": "int",
    "Buffer": "_Buffer",
    "SourceImage": "image",
    "list": "Sequence[color]",
}

# Annotations the declarations leave as None or bare containers because the
# binding builds the value by hand: (class, member) -> annotation.
RETURNS = {
    ("color", "ramp"): "list[color]",
    ("color", "harmony"): "tuple[color, ...]",
    ("color", "tones"): "tuple[color, ...]",
    ("image", "raw"): "bytearray",
    ("image", "palette"): "palette | None",
    ("palette", "raw"): "bytearray",
    ("palette", "image"): "image | None",
    ("spritesheet", "timings"): "list[int] | None",
    ("spritesheet", "source"): "image",
    ("tween", "from_"): "_T",
    ("tween", "to"): "_T",
    ("tween", "now"): "_T",
    ("tween", "at"): "_T",
    ("tween", "duration"): "float",
    ("tween", "elapsed"): "float",
    ("tween", "done"): "bool",
    ("tween", "running"): "bool",
    ("tween", "start"): "Self",
    ("tween", "stop"): "None",
    ("algorithm", "dda"): "list[tuple[Any, ...]]",
    ("algorithm", "raycast"): "tuple[list[tuple[Any, ...]], ...]",
    ("image", "measure_text"): "tuple[float, float]",
    # reading pen always gives a brush (a color assigned to it comes back wrapped)
    ("image", "pen"): "brush",
}
PARAMS = {
    ("image", "load", "path_or_bytes"): "str | bytes | bytearray",
    ("image", "load_into", "path_or_bytes"): "str | bytes | bytearray",
    ("spritesheet", "load", "path_or_bytes"): "str | bytes | bytearray",
    ("image", "shapes", "entries"): "Sequence[shape | tuple[shape, brush | color]]",
    ("image", "batch", "commands"): "Sequence[tuple[Any, ...]]",
    ("image", "add_glyph", "fn"): "Callable[[image, list[str], bool], int | None] | None",
    ("image", "_set_glyph_registry", "registry"): "dict[str, Any]",
    ("palette", "__init__", "colors"): "Sequence[color]",
    ("color", "ramp", "stops"): "Sequence[tuple[float, color]]",
    ("palette", "__getitem__", "index"): "int",
    ("tween", "__init__", "start"): "_T",
    ("tween", "__init__", "end"): "_T",
    ("tween", "start", "t"): "float | None",
}
# Property setters whose accepted type differs from what the getter returns.
SETTERS = {
    ("image", "pen"): "brush | color",
    ("image", "font"): "vector_font | pixel_font",
    ("image", "palette"): "palette | Sequence[color]",
}
# Members written by hand below instead of generated.
MANUAL = {("shape", "custom"), ("image", "text"), ("image", "measure_text"), ("spritesheet", "sprite"),
          ("palette", "__getitem__")}
MANUAL_SOURCE = {
    "image": '''
    @overload
    def text(self, text: str, /, *, font_size: float = 0, transform: mat3 | None = None) -> rect:
        """Draw text at the caret (print-style: each call ends with a newline)."""
    @overload
    def text(self, text: str, at: vec2, /, font_size: float = 0, *, transform: mat3 | None = None) -> rect:
        """Draw a single run of text from a point, resetting the caret."""
    @overload
    def text(self, text: str, x: float, y: float, /, font_size: float = 0, *, transform: mat3 | None = None) -> rect:
        """Draw a single run of text from (x, y), resetting the caret."""
    @overload
    def text(self, text: str, at: rect, /, font_size: float = 0, *, align: int | tuple[int, int] | None = None,
             overflow: int | None = None, line_height: float = 1, word_spacing: float = 1,
             transform: mat3 | None = None) -> rect:
        """Lay text out word-wrapped inside a rect. align is a (horizontal, vertical) pair from
        LEFT/CENTER/RIGHT and TOP/MIDDLE/BOTTOM (default (LEFT, TOP)); overflow is CLIP or ELLIPSES."""
    @overload
    def measure_text(self, text: str, /, font_size: float = 0) -> tuple[float, float]:
        """Measure text unwrapped in the current font. Returns (width, height)."""
    @overload
    def measure_text(self, text: str, at: rect, /, font_size: float = 0, *, line_height: float = 1,
                     word_spacing: float = 1) -> tuple[float, float]:
        """Measure text word-wrapped inside a rect, matching text(). Returns (width, height)."""
''',
    "shape": '''
    @staticmethod
    def custom(*paths: _Path | Sequence[_Path]) -> shape:
        """Custom shape from one or more contours (extra contours are holes), each a list of vec2 or an array('f') of flat x, y pairs."""
''',
    "spritesheet": '''
    @overload
    def sprite(self, n: int, /) -> image:
        """A cell by number (negative counts from the end; out of range clamps)."""
    @overload
    def sprite(self, x: int, y: int, /) -> image:
        """A cell by column and row (out of range clamps)."""
''',
    "palette": '''
    @overload
    def __getitem__(self, index: int, /) -> color: ...
    @overload
    def __getitem__(self, index: slice, /) -> list[color]: ...
    def __setitem__(self, index: int | slice, value: color | Sequence[color], /) -> None: ...
    def __iter__(self) -> Iterator[color]: ...
''',
}

PREAMBLE = '''\
"""PicoVector: the Badgeware graphics library.

The firmware copies everything here into builtins, so apps use these names
without importing them.
"""

from array import array
from typing import Any, Callable, ClassVar, Final, Generic, Iterator, Sequence, TypeVar, overload

from typing_extensions import Self, TypeAlias

_Buffer: TypeAlias = bytes | bytearray | memoryview | array[Any]
_Path: TypeAlias = Sequence[vec2] | array[float]
_T = TypeVar("_T", float, vec2, rect, mat3)
'''

# A class member named like a class (image.shape(), brush.image()...) hides that
# class inside the class body, so annotations there use these aliases instead.
ALIASES = "\n".join(f"_{n}: TypeAlias = {n}" for n in PV_MODULES)


class PicoVectorStubs:
    def __init__(self, api_dir: Path, rom_fonts: list[str]):
        self.api_dir = api_dir
        self.rom_fonts = rom_fonts

    def render(self) -> str:
        parts = [PREAMBLE]
        for name in PV_MODULES:
            tree = ast.parse((self.api_dir / f"{name}.py").read_text())
            palette = self.palette_entries(tree)
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    parts.append(self.render_class(node, palette))
        parts.append(self.render_font_namespace())
        parts.append(ALIASES)
        return "\n\n".join(p.rstrip() + "\n" for p in parts)

    # module-level PALETTE = [Palette("black", ...), ...] (color only)
    @staticmethod
    def palette_entries(tree: ast.Module) -> list[tuple[str, str]]:
        for node in tree.body:
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "PALETTE":
                entries = []
                for call in node.value.elts:
                    name = call.args[0].value
                    doc = next((k.value.value for k in call.keywords if k.arg == "doc"), "")
                    entries.append((name, doc))
                return entries
        return []

    def render_class(self, cls: ast.ClassDef, palette: list[tuple[str, str]]) -> str:
        name = cls.name
        members = {n.name for n in cls.body if isinstance(n, ast.FunctionDef)}
        members |= {t.id for n in cls.body if isinstance(n, ast.Assign) for t in n.targets}
        self.shadowed = members & set(PV_MODULES)
        base = "(Generic[_T])" if name == "tween" else ""
        out = [f"class {name}{base}:"]
        doc = ast.get_docstring(cls)
        if doc:
            out.append(indent(docstring(doc)))
        for alias, field in api_aliases(cls).items():
            out.append(indent(f"{alias}: float"))
            out.append(indent(docstring(f"Alias of {field}.")))
        for entry, entry_doc in palette:
            out.append(indent(f"{entry}: ClassVar[color]"))
            out.append(indent(docstring(entry_doc)))

        # group overloads with their implementation so the impl can be dropped
        funcs: dict[str, list[ast.FunctionDef]] = {}
        for node in cls.body:
            if isinstance(node, ast.FunctionDef):
                funcs.setdefault(node.name, []).append(node)

        emitted = set()
        for node in cls.body:
            if isinstance(node, ast.AnnAssign):  # field: type  #: doc
                out.append(indent(f"{node.target.id}: {self.annotation(node.annotation, name)}"))
            elif isinstance(node, ast.Assign) and is_call(node.value, "const"):
                target = node.targets[0].id
                out.append(indent(f"{target}: Final[int]"))
                if len(node.value.args) > 1:
                    out.append(indent(docstring(node.value.args[1].value)))
            elif isinstance(node, ast.FunctionDef) and node.name not in emitted:
                emitted.add(node.name)
                if (name, node.name) in MANUAL:
                    continue
                out.extend(indent(line) for line in self.render_function(name, funcs[node.name]))
        if api_kwarg(cls, "buffer"):
            out.append(indent("def __buffer__(self, flags: int, /) -> memoryview: ..."))
        if name in MANUAL_SOURCE:
            out.append(textwrap.dedent(MANUAL_SOURCE[name]).strip("\n").replace("\n", "\n    ").join(["    ", ""]))
        return "\n".join(out)

    def render_function(self, cls: str, defs: list[ast.FunctionDef]) -> list[str]:
        overloads = [d for d in defs if has_decorator(d, "overload")]
        impl = next((d for d in defs if not has_decorator(d, "overload")), defs[-1])
        static = has_decorator(impl, "staticmethod")
        if not overloads:
            overloads = [impl]

        if has_decorator(impl, "property"):
            return self.render_property(cls, impl)

        # Generated bindings take positional arguments only; hand-written native
        # ones (and kw=True ones) may accept keywords too.
        cpp = decorator_kwargs(impl, "cpp")
        positional = not (has_decorator(impl, "native") or cpp.get("native") or cpp.get("kw")
                          or cpp.get("emit") == "native")
        variants = []
        for d in overloads:
            variants.extend(self.expand(cls, d, static, positional, len(overloads) > 1))
        lines = []
        many = len(variants) > 1
        for sig, ret, doc in variants:
            if many:
                lines.append("@overload")
            if static:
                lines.append("@staticmethod")
            if impl.name == "__init__":
                ret = "None"
            if impl.name in ("__eq__", "__ne__"):
                sig = re.sub(r"other: [^,/]+", "other: object", sig)
            lines.append(f"def {impl.name}({sig}) -> {ret}:")
            lines.append(indent(docstring(doc or ast.get_docstring(impl) or "")))
        return lines

    def render_property(self, cls: str, fn: ast.FunctionDef) -> list[str]:
        ret = self.unshadow(RETURNS.get((cls, fn.name)) or self.raw_annotation(fn.returns, cls))
        cpp = decorator_kwargs(fn, "cpp")
        lines = ["@property", f"def {fn.name}(self) -> {ret}:",
                 indent(docstring(ast.get_docstring(fn) or ""))]
        if "set" in cpp or cpp.get("emit") in ("pen", "font") or (cls, fn.name) in SETTERS:
            value = self.unshadow(SETTERS.get((cls, fn.name), ret))
            lines += [f"@{fn.name}.setter", f"def {fn.name}(self, value: {value}) -> None: ..."]
        return lines

    def expand(self, cls: str, fn: ast.FunctionDef, static: bool, positional: bool,
               overloaded: bool = False):
        """Yield (signature, return, doc) per concrete overload: every XY param
        becomes either `vec2` or two floats, every XYWH either `rect` or four."""
        args = fn.args.args
        defaults = [None] * (len(args) - len(fn.args.defaults)) + list(fn.args.defaults)
        params = list(zip(args, defaults))
        if params and params[0][0].arg == "self":
            params = params[1:]

        compound = [i for i, (a, _) in enumerate(params) if ann_name(a.annotation) in ("XY", "XYWH")]
        ret = self.unshadow(RETURNS.get((cls, fn.name)) or self.raw_annotation(fn.returns, cls))
        doc = ast.get_docstring(fn) or ""
        for choice in itertools.product((False, True), repeat=len(compound)):
            split = dict(zip(compound, choice))
            pieces = []
            for i, (arg, default) in enumerate(params):
                kind = ann_name(arg.annotation)
                if split.get(i):
                    names = ("x", "y") if kind == "XY" else ("x", "y", "w", "h")
                    if len(compound) > 1:
                        names = tuple(f"{arg.arg}_{n}" for n in names)
                    pieces += [f"{n}: float" for n in names]
                    continue
                if kind == "XY":
                    ann = self.unshadow("vec2")
                elif kind == "XYWH":
                    ann = self.unshadow("rect")
                else:
                    ann = self.unshadow(PARAMS.get((cls, fn.name, arg.arg))
                                        or self.raw_annotation(arg.annotation, cls))
                    # The generated bindings read an int argument as a float and
                    # truncate it (model.py, INT), except when picking an overload.
                    if positional and not overloaded and ann == "int":
                        ann = "float"
                piece = f"{arg.arg}: {ann}"
                if default is not None:
                    if is_none(default) and "None" not in ann:
                        piece = f"{arg.arg}: {ann} | None"
                    piece += " = None" if is_none(default) else " = ..."
                pieces.append(piece)
            if fn.args.vararg:
                pieces.append(f"*{fn.args.vararg.arg}: Any")
            if pieces and positional and not fn.args.vararg:
                pieces.append("/")
            if not static:
                pieces.insert(0, "self")
            yield ", ".join(pieces), ret, doc

    def annotation(self, node: ast.expr | None, cls: str) -> str:
        return self.unshadow(self.raw_annotation(node, cls))

    def unshadow(self, ann: str) -> str:
        for name in getattr(self, "shadowed", ()):
            ann = re.sub(rf"(?<![\w.]){name}\b", f"_{name}", ann)
        return ann

    def raw_annotation(self, node: ast.expr | None, cls: str) -> str:
        if node is None:
            return "Any"
        if isinstance(node, ast.Constant) and node.value is None:
            return "None"
        if isinstance(node, ast.Name):
            return PSEUDO.get(node.id, node.id)
        if isinstance(node, ast.Subscript) and ann_name(node.value) == "Annotated":
            return self.raw_annotation(node.slice.elts[0], cls)
        if isinstance(node, ast.BinOp):
            return f"{self.raw_annotation(node.left, cls)} | {self.raw_annotation(node.right, cls)}"
        if isinstance(node, ast.Subscript):
            return ast.unparse(node)
        return ast.unparse(node)

    def render_font_namespace(self) -> str:
        lines = [
            "class _font_namespace:",
            indent(docstring("The `font` namespace: font.load(name) and the ROM pixel fonts by name.")),
            "    def load(self, name: str, /) -> vector_font | pixel_font:",
            indent(indent(docstring(
                "Load a .af (vector) or .ppf (pixel) font by path or short name; the file's "
                "marker picks the type."))),
        ]
        for rom in self.rom_fonts:
            lines.append(f"    {rom}: pixel_font")
        lines.append("    def __getattr__(self, name: str) -> pixel_font: ...")
        lines.append("")
        lines.append("font: _font_namespace")
        return "\n".join(lines)


def api_kwarg(cls: ast.ClassDef, name: str):
    for d in cls.decorator_list:
        if isinstance(d, ast.Call) and ann_name(d.func) == "api":
            for k in d.keywords:
                if k.arg == name:
                    return k.value
    return None


def api_aliases(cls: ast.ClassDef) -> dict:
    for d in cls.decorator_list:
        if isinstance(d, ast.Call) and ann_name(d.func) == "api":
            for k in d.keywords:
                if k.arg == "aliases":
                    return ast.literal_eval(k.value)
    return {}


def ann_name(node: ast.expr | None) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def is_call(node: ast.expr, name: str) -> bool:
    return isinstance(node, ast.Call) and ann_name(node.func) == name


def is_none(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def has_decorator(fn: ast.FunctionDef, name: str) -> bool:
    return any(ann_name(d.func if isinstance(d, ast.Call) else d) == name for d in fn.decorator_list)


def decorator_kwargs(fn: ast.FunctionDef, name: str) -> dict:
    for d in fn.decorator_list:
        if isinstance(d, ast.Call) and ann_name(d.func) == name:
            return {k.arg: (k.value.value if isinstance(k.value, ast.Constant) else True)
                    for k in d.keywords}
    return {}


def docstring(text: str) -> str:
    text = " ".join(text.split()) if "\n" not in text.strip() else textwrap.dedent(text).strip()
    if not text:
        return "..."
    text = text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    return f'"""{text}"""'


def indent(text: str) -> str:
    return textwrap.indent(text, "    ")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["typeshed", "firmware"])
    args = parser.parse_args()
    {"typeshed": build_typeshed, "firmware": build_firmware}[args.command]()


if __name__ == "__main__":
    main()
