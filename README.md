# claricle (Python)

Python bindings for the [claricle](https://github.com/claricle/claricle-rs)
conversion and conformance hub: convert, select pages, run conformance lenses
and repair SVGs over the 17-format vector, raster and matrix hub, built
with [PyO3](https://github.com/PyO3/pyo3) + [maturin](https://github.com/PyO3/maturin).

The hub engine lives in [`claricle/claricle-rs`](https://github.com/claricle/claricle-rs)
(crate `claricle`, published on crates.io) and lands here as a Cargo
dependency; this repository owns only the Python surface and the packaging.

## Install

```sh
pip install claricle
```

## Usage

```python
import claricle

claricle.formats()
# ['svg', 'emf', 'cgm', 'pdf', 'ps', 'wmf', 'png', 'dib', 'jpeg',
#  'webp', 'tiff', 'gif', 'bmp', 'avif', 'jxl', 'heic', 'qr']

claricle.supports("svg", "png")     # True
claricle.supports("svg", "wmf")     # False (wmf is source-only)
claricle.matrix()["svg"]            # every supported target, in canonical order
```

### Conversion

```python
svg = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
    b'<rect x="1" y="1" width="4" height="4" fill="#ff0000"/></svg>'
)

result = claricle.convert(svg, "svg", "emf")
result.bytes       # bytes: the converted EMF
result.loss        # list[LossEntry]: empty here
result.faithful    # True

png = claricle.convert(svg, "svg", "png")
dib = claricle.convert(png.bytes, "png", "dib")
```

`convert(data, from_format, to_format)` accepts `bytes`, `bytearray` or
`memoryview` and returns a `Conversion` with:

| Member | Description |
|---|---|
| `.bytes` | The converted bytes |
| `.loss` | `list[LossEntry]` with `.code` and `.detail`, in projection order |
| `.faithful` | `True` when nothing was lost (`.loss` is empty) |
| `.to_dict()` | `{"bytes": ..., "loss": [{"code": ..., "detail": ...}], "faithful": ...}` |

A lossy conversion succeeds and reports its losses:

```python
ps = (
    b"%!PS-Adobe-3.0\n%%BoundingBox: 0 0 100 100\n"
    b"0 0 100 100 shfill\nshowpage\n"
)
result = claricle.convert(ps, "ps", "svg")
result.faithful    # False
result.loss[0].code    # "operator-unsupported"
result.loss[0].detail  # "PostScript operator `shfill` is not carried ..."
```

Format names ignore surrounding whitespace and case. Same-format pairs and
every pair targeting `wmf` are unsupported. `svg -> emf`, `svg -> png`,
`svg -> pdf`, `emf -> svg`, `ps -> svg`, `png -> dib`, `dib -> png`,
`qr -> svg`, the raster codecs and the tracing lane (`png -> svg`) are all
implemented; see `matrix()` for the complete table.

### Multi-page PDF selection

```python
first = claricle.convert_page(pdf_bytes, "pdf", "svg")        # page 0 (default)
second = claricle.convert_page(pdf_bytes, "pdf", "svg", page=1)  # zero-based page index
```

`page` is a zero-based page index. Page 0 delegates to `convert` for every
source format; a PDF source selects that page from the document's page tree.
A non-PDF source with `page > 0` raises `ProjectionError` carrying a
`page-selection-unsupported` loss entry, and a PDF source without that page
raises `ProjectionError` carrying a `page-out-of-range` entry. A negative
page raises `InvalidArgumentError`.

### Conformance

```python
report = claricle.conform(svg, "svg")              # default profile
report["valid"]          # True
report["profile"]["id"]  # "svg_2_secure_static"

pdfa4 = claricle.conform(pdf_bytes, "pdf", "pdfa4")
pdfa4["valid"]           # False
pdfa4["profile"]["id"]   # "pdf-a-4"
for diagnostic in pdfa4["diagnostics"]:
    print(diagnostic["severity"], diagnostic["kind"], diagnostic["message"])
```

`conform(data, format, profile=None)` runs the format's Rust conformance lens
and returns the diagnostics-v1 report as a plain Python dict parsed from the
wire JSON (`schema_version`, `producer`, `profile`, `valid`, `summary`,
`diagnostics`, and the optional `timestamp`, `conversion` and `coverage`).

| Format | Rust lens | Profiles (default) |
|---|---|---|
| `pdf` | `eikogram-pdf` | `pdfa4`, `pdfua2`, `wtpdf` (`structural`) |
| `cgm` | `eikogram-cgm` | `webcgm21` (`webcgm21`) |
| `ps` | `eikogram-ps` | `postscript-level-1`, `postscript-level-2`, `postscript-level-3` (the source's `%%LanguageLevel`, Level 3 when absent) |
| `svg` | `eikogram-svg` | `svg_2_secure_static`, alias `svg-secure-static` (`svg_2_secure_static`) |
| `png` | `claricle` | `png`, aliases `png-1.2` and `png1` (`png`; report profile id `png-1.2`) |
| `emf` | `claricle` | `emf` (default, structural), `emf-strict`, `emf-tolerant` |

Formats with no Rust lens (`wmf`, `dib`, `jpeg`, `webp`, `tiff`, `gif`,
`bmp`, `avif`, `jxl`, `heic`, `qr`) raise `NoConformLensError`, never a fake
pass; an undefined profile raises `UnknownProfileError`, and bytes that
cannot be parsed raise `DecodeError`.

### SVG repair

```python
svg_without_viewbox = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
    b'<rect width="10" height="10"/></svg>'
)
repaired = claricle.repair(svg_without_viewbox, "svg")
repaired.changed     # True
repaired.bytes       # b'<svg ... viewBox="0 0 10 10"><rect ... /></svg>'
repaired.fixes[0].code      # "viewbox_generation"
repaired.fixes[0].message   # human-readable description
repaired.fixes[0].details   # machine-readable change record (dict)
```

`repair(data, format)` applies the hub's deterministic SVG repair: the
well-formedness pre-pass (XML 1.0 illegal characters removed, leading
whitespace before an XML declaration removed, a missing root SVG namespace
added) and the safe remediation allowlist (namespace cleanup, external CSS
removal, style promotion, `enable-background` removal, Inkscape attribute
removal and viewBox generation). A no-op returns the input bytes verbatim
with `changed == False` and an empty `fixes`. Repair is SVG-only: any other
format raises `NoRepairError`, and malformed input raises `DecodeError`
(inputs above `REPAIR_MAX_BYTES` answer `DecodeError` without scanning).

A `Repair` carries `.bytes`, `.fixes` (`list[RepairFix]` with `.code`,
`.message`, `.details`), `.changed` and `.to_dict()`.

### Errors

Every failure raises a subclass of `claricle.ClaricleError` (also exported as
`claricle.Error`):

| Exception | Raised for | Attributes |
|---|---|---|
| `UnsupportedConversionError` | A pair the hub does not implement (same format, target `wmf`, ...) | `.from_format`, `.to_format` |
| `DecodeError` | Input bytes that cannot be decoded as the source format | `.format`, `.detail` |
| `ProjectionError` | A projection that fails or answers losses | `.loss` (`list[LossEntry]`) |
| `SerializeError` | The target serializer refuses the projected drawing | `.format`, `.detail` |
| `NoConformLensError` | A format with no Rust conformance lens | `.format` |
| `UnknownProfileError` | A profile the format's lens does not define | `.format`, `.profile` |
| `NoRepairError` | A non-SVG format passed to `repair()` | `.format` |
| `InvalidArgumentError` | An unknown format name, a negative page index or non-bytes-like data; subclasses both `ClaricleError` and `ValueError` | — |

```python
try:
    claricle.convert(svg, "svg", "svg")
except claricle.UnsupportedConversionError as exc:
    print(exc.from_format, exc.to_format)

try:
    claricle.convert(svg, "svg", "ps")
except claricle.ProjectionError as exc:
    print([entry.code for entry in exc.loss])
    # ['run-device-paint', 'shape-approximated', 'empty-paint']
```

## Python API

| Member | Description |
|---|---|
| `formats() -> list[str]` | The 17 hub format names in canonical order |
| `supports(from_format, to_format) -> bool` | Whether `convert` implements the pair |
| `matrix() -> dict[str, list[str]]` | Every format mapped to its supported targets |
| `convert(data, from_format, to_format) -> Conversion` | Convert bytes through the super-models |
| `convert_page(data, from_format, to_format, page=0) -> Conversion` | Convert the selected page of a multi-page source |
| `conform(data, format, profile=None) -> dict` | Run the format's conformance lens; diagnostics-v1 report as a dict |
| `repair(data, format) -> Repair` | Deterministic SVG repair |
| `Conversion.bytes`, `.loss`, `.faithful`, `.to_dict()` | Conversion result |
| `LossEntry.code`, `.detail`, `.to_dict()` | One recorded loss |
| `Repair.bytes`, `.fixes`, `.changed`, `.to_dict()` | Repair result |
| `RepairFix.code`, `.message`, `.details`, `.to_dict()` | One applied repair fix |
| `ClaricleError`, `Error`, and its subclasses | Exception hierarchy |
| `REPAIR_MAX_BYTES` | Largest input (in bytes) `repair()` accepts: 16 MiB |
| `__version__` | The Python package version (`"0.1.0"`) |

`Conversion`, `LossEntry`, `Repair` and `RepairFix` are immutable.

## Versioning

The Python package has its own version line, currently **0.1.0**, reported as
`claricle.__version__` and declared in `pyproject.toml` / `Cargo.toml`. It is
independent of the Rust `claricle` crate version, which is pinned separately
in `Cargo.toml` (**0.4.13**, locked in `Cargo.lock`). To pick up a newer hub
release, bump the `claricle` dependency in `Cargo.toml` (and refresh
`Cargo.lock`); the binding version changes only when the Python package
itself is released.

## Typing

The package ships PEP 561 type information (`python/claricle/py.typed` and
`__init__.pyi`), so mypy and pyright see the full API, including the
exception attributes and the conversion/repair result classes.

```sh
mypy --strict your_script.py
```

## Development

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install maturin pytest mypy
maturin develop            # builds the extension into the venv
python -m pytest -q
mypy --strict tests/typecheck_usage.py   # checks the shipped stub

cargo fmt --check
cargo clippy --all-targets -- -D warnings
```

Layout: the Rust extension crate is `src/lib.rs`; `python/claricle/` holds the
package `__init__.py`, the type stub `__init__.pyi` and the `py.typed` marker
(maturin's mixed source layout, `python-source = "python"`), and the compiled
extension is placed inside the package at build time. `REPAIR_MAX_BYTES` is
the hub's 16 MiB repair-input bound.

## License

BSD-2-Clause. Same as the engine.
