"""Type stubs for the ``claricle`` extension module.

claricle is the Python binding for the claricle conversion and conformance
hub: 17 formats (svg, emf, cgm, pdf, ps, wmf, png, dib, jpeg, webp, tiff,
gif, bmp, avif, jxl, heic, qr) with loss-reporting conversion, multi-page PDF
selection, diagnostics-v1 conformance reports and deterministic SVG repair.

Exported names are also available as attributes of ``claricle``.
"""

from typing import Any

__version__: str
__all__: list[str]

REPAIR_MAX_BYTES: int
"""The largest input (in bytes) ``repair()`` accepts (16 MiB)."""

class ClaricleError(Exception):
    """Base exception for errors raised by the claricle package."""

Error = ClaricleError
"""Alias of ``ClaricleError``; every claricle failure subclasses it."""

class InvalidArgumentError(ClaricleError, ValueError):
    """An invalid argument: an unknown format name, a negative page index or
    a non-bytes-like data argument. Subclasses both ``ClaricleError`` and
    ``ValueError``."""

class UnsupportedConversionError(ClaricleError):
    """The hub implements no conversion for this format pair (including
    same-format pairs and targets with no writer)."""

    from_format: str
    """The source format name."""
    to_format: str
    """The target format name."""

class DecodeError(ClaricleError):
    """The input bytes could not be decoded as the source format."""

    format: str
    """The format the input was decoded as."""
    detail: str
    """The decoder's failure detail."""

class ProjectionError(ClaricleError):
    """A super-model projection failed or answered losses."""

    loss: list[LossEntry]
    """The recorded losses, in order."""

class SerializeError(ClaricleError):
    """The target format serializer refused the projected drawing."""

    format: str
    """The target format name."""
    detail: str
    """The serializer's failure detail."""

class NoConformLensError(ClaricleError):
    """The format has no Rust conformance lens in the hub."""

    format: str
    """The format name."""

class UnknownProfileError(ClaricleError):
    """The named profile is not defined by the format's conformance lens."""

    format: str
    """The format name."""
    profile: str
    """The requested profile name."""

class NoRepairError(ClaricleError):
    """The format has no deterministic repair in the hub (repair is SVG-only)."""

    format: str
    """The format name."""

class LossEntry:
    """One recorded conversion loss: a stable machine-readable code and a
    human-readable detail."""

    @property
    def code(self) -> str:
        """The stable machine-readable loss code."""

    @property
    def detail(self) -> str:
        """The human-readable loss detail."""

    def to_dict(self) -> dict[str, str]:
        """The entry as ``{"code": ..., "detail": ...}``."""

class Conversion:
    """The result of a hub conversion: the converted bytes and the loss
    report."""

    @property
    def bytes(self) -> bytes:
        """The converted bytes."""

    @property
    def loss(self) -> list[LossEntry]:
        """The recorded projection losses, in order (empty when faithful)."""

    @property
    def faithful(self) -> bool:
        """Whether the conversion lost nothing."""

    def to_dict(self) -> dict[str, Any]:
        """The conversion as ``{"bytes": ..., "loss": [...], "faithful": ...}``."""

class RepairFix:
    """One deterministic change an SVG repair applied."""

    @property
    def code(self) -> str:
        """The stable machine-readable fix code."""

    @property
    def message(self) -> str:
        """A concise human-readable description of the change."""

    @property
    def details(self) -> dict[str, Any]:
        """The machine-readable change record."""

    def to_dict(self) -> dict[str, Any]:
        """The fix as ``{"code": ..., "message": ..., "details": {...}}``."""

class Repair:
    """The result of a deterministic SVG repair: the bytes to keep, the fixes
    applied in application order, and whether the input changed."""

    @property
    def bytes(self) -> bytes:
        """The repaired bytes when ``changed`` is true, otherwise the input
        bytes verbatim."""

    @property
    def fixes(self) -> list[RepairFix]:
        """The fixes applied, in application order."""

    @property
    def changed(self) -> bool:
        """Whether any fix was applied."""

    def to_dict(self) -> dict[str, Any]:
        """The repair as ``{"bytes": ..., "fixes": [...], "changed": ...}``."""

def formats() -> list[str]:
    """The hub format names in canonical order:
    ``["svg", "emf", "cgm", "pdf", "ps", "wmf", "png", "dib", "jpeg", "webp",
    "tiff", "gif", "bmp", "avif", "jxl", "heic", "qr"]``."""

def supports(from_format: str, to_format: str) -> bool:
    """Whether the hub converts ``from_format`` to ``to_format``.

    Format names ignore surrounding whitespace and case. Same-format pairs and
    pairs targeting ``wmf`` (a source-only format) answer ``False``.

    Raises ``InvalidArgumentError`` for an unknown format name."""

def matrix() -> dict[str, list[str]]:
    """The conversion matrix: every hub format name mapped to the list of
    target format names ``convert`` supports, in canonical order."""

def convert(
    data: bytes | bytearray | memoryview, from_format: str, to_format: str
) -> Conversion:
    """Convert ``data`` from ``from_format`` to ``to_format`` through the
    super-models.

    Returns a ``Conversion`` carrying ``.bytes``, ``.loss`` and ``.faithful``.

    Raises ``InvalidArgumentError`` for an unknown format name or
    non-bytes-like data, ``UnsupportedConversionError`` for an unsupported
    pair, ``DecodeError`` when the source bytes are invalid,
    ``ProjectionError`` when a projection fails, and ``SerializeError`` when
    the target serializer refuses the drawing."""

def convert_page(
    data: bytes | bytearray | memoryview,
    from_format: str,
    to_format: str,
    page: int = 0,
) -> Conversion:
    """Convert the selected page of a multi-page source.

    ``page`` is a zero-based page index (default 0). Page 0 delegates to
    ``convert`` for every source format; a PDF source selects ``page`` from
    the document's page tree; a non-PDF source with ``page > 0`` raises
    ``ProjectionError`` carrying a ``page-selection-unsupported`` loss entry,
    and a PDF source without that page raises ``ProjectionError`` carrying a
    ``page-out-of-range`` entry.

    Raises ``InvalidArgumentError`` for a negative page index, an unknown
    format name or non-bytes-like data, and the same exceptions as
    ``convert`` otherwise."""

def conform(
    data: bytes | bytearray | memoryview, format: str, profile: str | None = None
) -> dict[str, Any]:
    """Check ``data`` as ``format`` against the format's Rust conformance lens
    and return the diagnostics-v1 report as a dict.

    ``profile`` names the profile to check; ``None`` runs the lens's default
    profile. The returned dict matches the diagnostics-v1 wire JSON
    (``schema_version``, ``producer``, ``profile``, ``valid``, ``summary``,
    ``diagnostics``, and the optional ``timestamp``, ``conversion`` and
    ``coverage`` members).

    Raises ``InvalidArgumentError`` for an unknown format name or
    non-bytes-like data, ``NoConformLensError`` for a format with no Rust
    lens, ``UnknownProfileError`` for an undefined profile, and ``DecodeError``
    when the bytes cannot be parsed as ``format``."""

def repair(data: bytes | bytearray | memoryview, format: str) -> Repair:
    """Deterministically repair ``data`` as ``format`` (SVG only).

    Returns a ``Repair`` carrying ``.bytes``, ``.fixes`` and ``.changed``. A
    no-op repair returns the input bytes verbatim.

    Raises ``InvalidArgumentError`` for an unknown format name or
    non-bytes-like data, ``NoRepairError`` for a non-SVG format, and
    ``DecodeError`` for input that is not valid UTF-8, exceeds
    ``REPAIR_MAX_BYTES``, or is not a well-formed SVG document."""
