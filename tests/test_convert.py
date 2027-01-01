"""convert(): real conversions, loss reports and bytes-like input."""

from __future__ import annotations

import pytest

import claricle


def test_svg_to_emf_returns_emf_bytes_and_a_faithful_report(simple_svg):
    result = claricle.convert(simple_svg, "svg", "emf")
    assert isinstance(result, claricle.Conversion)
    assert isinstance(result.bytes, bytes)
    assert not result.bytes.startswith(b"<svg")
    # EMF envelope: record type 1 (EMR_HEADER) and the " EMF" signature at
    # byte offset 40.
    assert result.bytes[:4] == b"\x01\x00\x00\x00"
    assert result.bytes[40:44] == b" EMF"
    assert result.faithful is True
    assert result.loss == []
    assert result.to_dict() == {
        "bytes": result.bytes,
        "loss": [],
        "faithful": True,
    }


def test_emf_round_trips_to_svg(simple_svg):
    emf = claricle.convert(simple_svg, "svg", "emf")
    svg = claricle.convert(emf.bytes, "emf", "svg")
    assert svg.faithful is True
    text = svg.bytes.decode("utf-8")
    assert text.startswith("<?xml")
    assert "<svg" in text


def test_svg_to_png_returns_png_bytes_with_a_faithful_report(simple_svg):
    result = claricle.convert(simple_svg, "svg", "png")
    assert result.bytes[:8] == b"\x89PNG\r\n\x1a\n"
    assert result.faithful is True
    assert result.loss == []


def test_svg_to_dib_returns_dib_bytes_with_the_source_dimensions(simple_svg):
    result = claricle.convert(simple_svg, "svg", "dib")
    assert result.faithful is True
    # DIB BITMAPINFOHEADER: biSize = 40, biWidth, biHeight.
    assert int.from_bytes(result.bytes[:4], "little") == 40
    assert int.from_bytes(result.bytes[4:8], "little") == 10
    assert abs(int.from_bytes(result.bytes[8:12], "little", signed=True)) == 10


def test_png_to_dib_and_back(tiny_png):
    # The 2x2 stdlib-built PNG decodes and re-encodes as a 2x2 DIB.
    dib = claricle.convert(tiny_png, "png", "dib")
    assert dib.faithful is True
    assert int.from_bytes(dib.bytes[:4], "little") == 40
    assert int.from_bytes(dib.bytes[4:8], "little") == 2
    assert abs(int.from_bytes(dib.bytes[8:12], "little", signed=True)) == 2

    png = claricle.convert(dib.bytes, "dib", "png")
    assert png.faithful is True
    assert png.bytes[:8] == b"\x89PNG\r\n\x1a\n"


def test_svg_to_pdf_is_loud_about_device_paint(simple_svg):
    result = claricle.convert(simple_svg, "svg", "pdf")
    assert result.bytes.startswith(b"%PDF-")
    assert result.bytes.endswith(b"%%EOF\n")
    assert result.faithful is False
    assert len(result.loss) >= 1
    assert all(isinstance(entry, claricle.LossEntry) for entry in result.loss)
    codes = [entry.code for entry in result.loss]
    assert "run-device-paint" in codes
    entry = result.loss[codes.index("run-device-paint")]
    assert isinstance(entry.code, str) and entry.code
    assert isinstance(entry.detail, str) and entry.detail
    assert entry.to_dict() == {"code": entry.code, "detail": entry.detail}
    payload = result.to_dict()
    assert payload["faithful"] is False
    assert payload["bytes"] == result.bytes
    assert payload["loss"] == [item.to_dict() for item in result.loss]


def test_lossy_postscript_to_svg_reports_operator_unsupported(lossy_ps):
    result = claricle.convert(lossy_ps, "ps", "svg")
    assert result.faithful is False
    assert result.bytes.startswith(b"<?xml")
    matching = [
        entry for entry in result.loss if entry.code == "operator-unsupported"
    ]
    assert matching, [(entry.code, entry.detail) for entry in result.loss]
    assert "shfill" in matching[0].detail
    assert "operator-unsupported" in repr(matching[0])


def test_postscript_page_converts_faithfully_to_png(simple_ps):
    png = claricle.convert(simple_ps, "ps", "png")
    assert png.faithful is True
    assert png.bytes[:8] == b"\x89PNG\r\n\x1a\n"


def test_convert_accepts_bytearray_and_memoryview(simple_svg):
    expected = claricle.convert(simple_svg, "svg", "png").bytes
    assert claricle.convert(bytearray(simple_svg), "svg", "png").bytes == expected
    assert claricle.convert(memoryview(simple_svg), "svg", "png").bytes == expected
    sliced = memoryview(b"junk" + simple_svg)[4:]
    assert claricle.convert(sliced, "svg", "png").bytes == expected


def test_convert_keyword_arguments(simple_svg):
    result = claricle.convert(
        data=simple_svg, from_format="svg", to_format="png"
    )
    assert result.bytes[:8] == b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize("data", ["<svg/>", 42, None, [1, 2, 3], 1.5])
def test_convert_rejects_non_bytes_like_data(data):
    with pytest.raises(claricle.InvalidArgumentError) as excinfo:
        claricle.convert(data, "svg", "png")
    exc = excinfo.value
    assert isinstance(exc, ValueError)
    assert isinstance(exc, claricle.ClaricleError)
    assert "bytes-like" in str(exc)


def test_convert_accepts_format_names_ignoring_case(simple_svg):
    assert claricle.convert(simple_svg, "SVG", "Png").bytes[:8] == (
        b"\x89PNG\r\n\x1a\n"
    )
