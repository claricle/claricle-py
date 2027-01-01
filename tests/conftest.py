"""Shared fixtures for the claricle test suite.

Everything here is built with the standard library only: no network, no
external tools, no doubles. The conversions, conformance lenses and repairs
exercised by the tests run in the compiled ``claricle`` extension.
"""

from __future__ import annotations

import struct
import zlib

import pytest

# A faithful 10x10 SVG: one filled red rectangle at (1, 1).
SIMPLE_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
    b'<rect x="1" y="1" width="4" height="4" fill="#ff0000"/></svg>'
)

# A clean static SVG in the SVG 2 secure-static conformance profile.
CLEAN_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" '
    b'viewBox="0 0 10 10"><rect width="10" height="10" fill="#ff0000"/></svg>'
)

# An SVG carrying a script element (a conformance finding, not an error).
SCRIPT_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
    b"<script>alert(1)</script></svg>"
)

# A faithful PostScript page: a red-filled rectangle on a 100 x 100 page.
SIMPLE_PS = (
    b"%!PS-Adobe-3.0\n"
    b"%%BoundingBox: 0 0 100 100\n"
    b"0.8 0 0 setrgbcolor\n"
    b"newpath 10 20 moveto 40 20 lineto 40 50 lineto 10 50 lineto closepath fill\n"
    b"showpage\n"
)

# A lossy PostScript page: the shading operator is not carried by the
# drawing model, so conversion reports an `operator-unsupported` loss.
LOSSY_PS = (
    b"%!PS-Adobe-3.0\n"
    b"%%BoundingBox: 0 0 100 100\n"
    b"0 0 100 100 shfill\n"
    b"showpage\n"
)


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)


def make_png(width: int = 2, height: int = 2) -> bytes:
    """Build a real RGBA-8 PNG with stdlib zlib/struct."""
    colors = [
        (255, 0, 0, 255),
        (0, 255, 0, 255),
        (0, 0, 255, 255),
        (255, 255, 255, 255),
    ]
    rows = []
    for y in range(height):
        row = bytearray(b"\x00")  # filter type 0 (None)
        for x in range(width):
            row += bytes(colors[(y * width + x) % len(colors)])
        rows.append(bytes(row))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(b"".join(rows)))
        + _png_chunk(b"IEND", b"")
    )


def classic_two_page_pdf() -> bytes:
    """Build a two-page PDF with a classic xref table.

    Page 0 draws a red 30x30 rectangle at the lower left of a 100x100 page;
    page 1 draws a blue 30x30 rectangle at the upper right.
    """
    page0 = "1 0 0 rg\n10 10 m 40 10 l 40 40 l 10 40 l h f\n"
    page1 = "0 0 1 rg\n60 60 m 90 60 l 90 90 l 60 90 l h f\n"
    bodies = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] "
        "/Resources << >> /Contents 5 0 R >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] "
        "/Resources << >> /Contents 6 0 R >>",
        f"<< /Length {len(page0)} >>\nstream\n{page0}\nendstream",
        f"<< /Length {len(page1)} >>\nstream\n{page1}\nendstream",
    ]
    text = "%PDF-1.4\n"
    offsets = []
    for index, body in enumerate(bodies):
        offsets.append(len(text))
        text += f"{index + 1} 0 obj\n{body}\nendobj\n"
    xref_offset = len(text)
    text += "xref\n0 7\n0000000000 65535 f \n"
    for offset in offsets:
        text += f"{offset:010d} 00000 n \n"
    text += (
        f"trailer\n<< /Size 7 /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    )
    return text.encode("ascii")


@pytest.fixture
def simple_svg() -> bytes:
    return SIMPLE_SVG


@pytest.fixture
def clean_svg() -> bytes:
    return CLEAN_SVG


@pytest.fixture
def script_svg() -> bytes:
    return SCRIPT_SVG


@pytest.fixture
def simple_ps() -> bytes:
    return SIMPLE_PS


@pytest.fixture
def lossy_ps() -> bytes:
    return LOSSY_PS


@pytest.fixture
def tiny_png() -> bytes:
    return make_png()


@pytest.fixture
def two_page_pdf() -> bytes:
    return classic_two_page_pdf()
