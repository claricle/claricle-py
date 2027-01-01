"""convert_page(): multi-page PDF selection and its errors."""

from __future__ import annotations

import pytest

import claricle


def test_pdf_page_zero_equals_convert(two_page_pdf):
    default = claricle.convert(two_page_pdf, "pdf", "svg")
    page0 = claricle.convert_page(two_page_pdf, "pdf", "svg", 0)
    assert page0.bytes == default.bytes
    assert page0.loss == default.loss
    assert page0.faithful is True


def test_pdf_page_zero_is_the_default(two_page_pdf):
    default = claricle.convert(two_page_pdf, "pdf", "svg")
    omitted = claricle.convert_page(two_page_pdf, "pdf", "svg")
    assert omitted.bytes == default.bytes


def test_pdf_pages_render_their_own_content(two_page_pdf):
    page0 = claricle.convert_page(two_page_pdf, "pdf", "svg", 0)
    page1 = claricle.convert_page(two_page_pdf, "pdf", "svg", 1)
    assert page0.faithful is True
    assert page1.faithful is True
    assert page0.bytes != page1.bytes
    text0 = page0.bytes.decode("utf-8")
    text1 = page1.bytes.decode("utf-8")
    assert "#FF0000" in text0
    assert "#0000FF" not in text0
    assert "#0000FF" in text1
    assert "#FF0000" not in text1


def test_pdf_pages_are_deterministic(two_page_pdf):
    first = claricle.convert_page(two_page_pdf, "pdf", "svg", 1)
    second = claricle.convert_page(two_page_pdf, "pdf", "svg", 1)
    assert first.bytes == second.bytes
    assert first.loss == second.loss


def test_pdf_pages_convert_to_png(two_page_pdf):
    page0 = claricle.convert_page(two_page_pdf, "pdf", "png", 0)
    page1 = claricle.convert_page(two_page_pdf, "pdf", "png", 1)
    assert page0.faithful is True
    assert page1.faithful is True
    assert page0.bytes[:8] == b"\x89PNG\r\n\x1a\n"
    assert page1.bytes[:8] == b"\x89PNG\r\n\x1a\n"
    assert page0.bytes != page1.bytes


def test_pdf_page_out_of_range_raises_projection_error(two_page_pdf):
    with pytest.raises(claricle.ProjectionError) as excinfo:
        claricle.convert_page(two_page_pdf, "pdf", "svg", 2)
    exc = excinfo.value
    assert isinstance(exc, claricle.ClaricleError)
    codes = [entry.code for entry in exc.loss]
    assert "page-out-of-range" in codes
    assert "page 2 is out of range" in str(exc)
    assert "2 page(s)" in str(exc)


def test_non_pdf_page_zero_delegates_to_convert(simple_svg):
    expected = claricle.convert(simple_svg, "svg", "png")
    page0 = claricle.convert_page(simple_svg, "svg", "png", 0)
    assert page0.bytes == expected.bytes
    assert page0.faithful is True


def test_non_pdf_page_above_zero_raises_page_selection_unsupported(simple_svg):
    with pytest.raises(claricle.ProjectionError) as excinfo:
        claricle.convert_page(simple_svg, "svg", "png", 1)
    exc = excinfo.value
    codes = [entry.code for entry in exc.loss]
    assert "page-selection-unsupported" in codes
    assert "page selection is only supported for pdf sources" in str(exc)


@pytest.mark.parametrize("page", [-1, -100])
def test_negative_page_raises_invalid_argument_error(two_page_pdf, page):
    with pytest.raises(claricle.InvalidArgumentError) as excinfo:
        claricle.convert_page(two_page_pdf, "pdf", "svg", page)
    exc = excinfo.value
    assert isinstance(exc, ValueError)
    assert isinstance(exc, claricle.ClaricleError)
    assert "non-negative" in str(exc)


def test_convert_page_keyword_arguments(two_page_pdf):
    page1 = claricle.convert_page(
        data=two_page_pdf, from_format="pdf", to_format="svg", page=1
    )
    assert page1.faithful is True
    assert "#0000FF" in page1.bytes.decode("utf-8")


def test_convert_page_unsupported_pair_raises_unsupported_conversion(two_page_pdf):
    with pytest.raises(claricle.UnsupportedConversionError):
        claricle.convert_page(two_page_pdf, "pdf", "pdf", 0)


def test_convert_page_decode_error_for_invalid_pdf():
    with pytest.raises(claricle.DecodeError) as excinfo:
        claricle.convert_page(b"%PDF-2.0\nnot an object at all", "pdf", "svg", 0)
    assert excinfo.value.format == "pdf"


def test_convert_page_unknown_format_raises_invalid_argument_error(two_page_pdf):
    with pytest.raises(claricle.InvalidArgumentError):
        claricle.convert_page(two_page_pdf, "pdf", "nope", 0)
    with pytest.raises(claricle.InvalidArgumentError):
        claricle.convert_page(two_page_pdf, "nope", "svg", 0)
