"""conform(): diagnostics-v1 reports and their errors."""

from __future__ import annotations

import pytest

import claricle

NO_LENS_FORMATS = [
    "wmf",
    "dib",
    "jpeg",
    "webp",
    "tiff",
    "gif",
    "bmp",
    "avif",
    "jxl",
    "heic",
    "qr",
]


def assert_json_value(value):
    """The report must be plain JSON-shaped Python data."""
    assert isinstance(value, (dict, list, str, int, float, bool)) or value is None
    if isinstance(value, dict):
        assert all(isinstance(key, str) for key in value)
        for item in value.values():
            assert_json_value(item)
    elif isinstance(value, list):
        for item in value:
            assert_json_value(item)


def test_pdf_conform_returns_a_diagnostics_v1_report(two_page_pdf):
    report = claricle.conform(two_page_pdf, "pdf")
    assert isinstance(report, dict)
    assert_json_value(report)
    assert set(report) == {
        "schema_version",
        "producer",
        "profile",
        "valid",
        "summary",
        "diagnostics",
    }
    assert report["schema_version"] == 1
    assert report["producer"]["name"] == "eikogram-pdf"
    assert isinstance(report["producer"]["version"], str)
    assert report["producer"]["version"]
    assert report["profile"]["id"] == "structural"
    assert report["valid"] is True
    assert report["summary"] == {"errors": 0, "warnings": 0, "infos": 0}
    assert report["diagnostics"] == []


def test_pdf_conform_pdfa4_profile_flags_nonconformance(two_page_pdf):
    report = claricle.conform(two_page_pdf, "pdf", "pdfa4")
    assert report["schema_version"] == 1
    assert report["valid"] is False
    assert report["profile"]["id"] == "pdf-a-4"
    assert report["profile"]["citations"]
    diagnostics = report["diagnostics"]
    assert len(diagnostics) >= 1
    assert report["summary"]["errors"] == len(diagnostics)
    kinds = [diagnostic["kind"] for diagnostic in diagnostics]
    assert "PDFA4-001" in kinds
    for diagnostic in diagnostics:
        assert diagnostic["severity"] == "error"
        assert isinstance(diagnostic["requirement_id"], str) and diagnostic["requirement_id"]
        assert isinstance(diagnostic["message"], str) and diagnostic["message"]


def test_pdf_conform_profile_alias_matches_the_name(two_page_pdf):
    by_name = claricle.conform(two_page_pdf, "pdf", "pdfa4")
    by_id = claricle.conform(two_page_pdf, "pdf", "pdf-a-4")
    assert by_name == by_id


def test_pdf_conform_accepts_profile_as_keyword(two_page_pdf):
    positional = claricle.conform(two_page_pdf, "pdf", "pdfa4")
    keyword = claricle.conform(two_page_pdf, "pdf", profile="pdfa4")
    assert keyword == positional


def test_svg_conform_clean_svg_is_valid(clean_svg):
    report = claricle.conform(clean_svg, "svg")
    assert report["schema_version"] == 1
    assert report["valid"] is True
    assert report["producer"]["name"] == "eikogram-svg"
    assert report["profile"]["id"] == "svg_2_secure_static"
    assert report["summary"] == {"errors": 0, "warnings": 0, "infos": 0}
    assert report["diagnostics"] == []


def test_svg_conform_profiles_default_and_alias(clean_svg):
    default = claricle.conform(clean_svg, "svg", None)
    primary = claricle.conform(clean_svg, "svg", "svg_2_secure_static")
    alias = claricle.conform(clean_svg, "svg", "svg-secure-static")
    assert default == primary == alias


def test_svg_conform_flags_script_elements(script_svg):
    report = claricle.conform(script_svg, "svg")
    assert report["valid"] is False
    assert report["summary"]["errors"] == 1
    diagnostics = report["diagnostics"]
    assert len(diagnostics) == 1
    diagnostic = diagnostics[0]
    assert diagnostic["severity"] == "error"
    assert diagnostic["kind"] == "validation"
    assert diagnostic["requirement_id"] == "svg2.secure_static.script"
    assert "script" in diagnostic["message"]


def test_png_conform_returns_a_report(tiny_png):
    report = claricle.conform(tiny_png, "png")
    assert report["schema_version"] == 1
    assert report["valid"] is True
    assert report["producer"]["name"] == "claricle"
    assert report["profile"]["id"] == "png-1.2"
    assert report["summary"] == {"errors": 0, "warnings": 0, "infos": 0}
    assert report["diagnostics"] == []


def test_conform_accepts_bytearray_and_memoryview(clean_svg):
    expected = claricle.conform(clean_svg, "svg")
    assert claricle.conform(bytearray(clean_svg), "svg") == expected
    assert claricle.conform(memoryview(clean_svg), "svg") == expected


@pytest.mark.parametrize(
    ("data", "fmt"),
    [
        (b'<svg xmlns="http://www.w3.org/2000/svg"><rect></svg>', "svg"),
        (b"<html/>", "svg"),
        (b"\xff\xfe", "svg"),
        (b"%PDF-2.0\nnot an object at all", "pdf"),
    ],
)
def test_conform_decode_errors(data, fmt):
    with pytest.raises(claricle.DecodeError) as excinfo:
        claricle.conform(data, fmt)
    exc = excinfo.value
    assert exc.format == fmt
    assert isinstance(exc.detail, str) and exc.detail
    assert str(exc).startswith(f"cannot decode {fmt} input:")


@pytest.mark.parametrize("fmt", NO_LENS_FORMATS)
def test_conform_format_without_a_lens_raises_no_conform_lens(fmt):
    with pytest.raises(claricle.NoConformLensError) as excinfo:
        claricle.conform(b"", fmt)
    assert excinfo.value.format == fmt
    assert f"no Rust conform lens for {fmt}" in str(excinfo.value)


@pytest.mark.parametrize("profile", ["nope", "svg3-secure"])
def test_svg_conform_unknown_profile_raises_unknown_profile_error(clean_svg, profile):
    with pytest.raises(claricle.UnknownProfileError) as excinfo:
        claricle.conform(clean_svg, "svg", profile)
    exc = excinfo.value
    assert exc.format == "svg"
    assert exc.profile == profile
    assert "unknown profile" in str(exc)
    assert "svg_2_secure_static" in str(exc)


def test_pdf_conform_unknown_profile_raises_unknown_profile_error(two_page_pdf):
    with pytest.raises(claricle.UnknownProfileError) as excinfo:
        claricle.conform(two_page_pdf, "pdf", "pdfx")
    exc = excinfo.value
    assert exc.format == "pdf"
    assert exc.profile == "pdfx"
    assert "unknown profile" in str(exc)


def test_conform_unknown_format_raises_invalid_argument_error(clean_svg):
    with pytest.raises(claricle.InvalidArgumentError):
        claricle.conform(clean_svg, "nope")


def test_conform_rejects_non_bytes_like_data():
    with pytest.raises(claricle.InvalidArgumentError):
        claricle.conform("not bytes", "svg")
