"""Typed usage sample for the claricle stubs; checked with mypy --strict in CI.

Not collected by pytest (the file name does not match the test pattern).
"""

from __future__ import annotations

import claricle

names: list[str] = claricle.formats()
supported: bool = claricle.supports("svg", "png")
grid: dict[str, list[str]] = claricle.matrix()

conversion: claricle.Conversion = claricle.convert(b"<svg/>", "svg", "png")
raw: bytes = conversion.bytes
entries: list[claricle.LossEntry] = conversion.loss
faithful: bool = conversion.faithful
as_dict: dict[str, object] = conversion.to_dict()
if entries:
    code: str = entries[0].code
    detail: str = entries[0].detail
    entry_dict: dict[str, str] = entries[0].to_dict()

page: claricle.Conversion = claricle.convert_page(
    bytearray(b"%PDF-1.4"), "pdf", "svg", page=0
)
default_page: claricle.Conversion = claricle.convert_page(
    memoryview(b"%PDF-1.4"), "pdf", "svg"
)

report: dict[str, object] = claricle.conform(b"<svg/>", "svg")
report_with_profile: dict[str, object] = claricle.conform(
    b"<svg/>", "svg", profile="svg_2_secure_static"
)

repaired: claricle.Repair = claricle.repair(b"<svg/>", "svg")
fixed_bytes: bytes = repaired.bytes
fixes: list[claricle.RepairFix] = repaired.fixes
changed: bool = repaired.changed
repair_dict: dict[str, object] = repaired.to_dict()
if fixes:
    fix_code: str = fixes[0].code
    fix_message: str = fixes[0].message
    fix_details: dict[str, object] = fixes[0].details
    fix_dict: dict[str, object] = fixes[0].to_dict()

limit: int = claricle.REPAIR_MAX_BYTES
version: str = claricle.__version__
error_base: type[claricle.ClaricleError] = claricle.ClaricleError
error_alias: type[claricle.ClaricleError] = claricle.Error

try:
    claricle.convert(b"x", "svg", "png")
except claricle.InvalidArgumentError as exc:
    invalid_message: str = str(exc)
except claricle.ProjectionError as exc:
    projection_message: str = str(exc)
    projection_loss: list[claricle.LossEntry] = exc.loss
except claricle.DecodeError as exc:
    decode_message: str = str(exc)
    decode_format: str = exc.format
except claricle.UnsupportedConversionError as exc:
    unsupported_from: str = exc.from_format
    unsupported_to: str = exc.to_format
except claricle.ClaricleError as exc:
    message: str = str(exc)
