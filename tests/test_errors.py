"""The exception hierarchy and every hub error mapped across the boundary."""

from __future__ import annotations

import pytest

import claricle

SUBCLASSES = [
    claricle.UnsupportedConversionError,
    claricle.DecodeError,
    claricle.ProjectionError,
    claricle.SerializeError,
    claricle.NoConformLensError,
    claricle.UnknownProfileError,
    claricle.NoRepairError,
    claricle.InvalidArgumentError,
]


def test_error_is_the_claricle_error_base():
    assert claricle.Error is claricle.ClaricleError
    assert issubclass(claricle.ClaricleError, Exception)


@pytest.mark.parametrize("exception", SUBCLASSES)
def test_every_exception_subclasses_claricle_error(exception):
    assert issubclass(exception, claricle.ClaricleError)


def test_invalid_argument_error_is_also_a_value_error():
    assert issubclass(claricle.InvalidArgumentError, ValueError)
    assert issubclass(claricle.InvalidArgumentError, claricle.ClaricleError)
    assert claricle.InvalidArgumentError.__module__ == "claricle"


def test_unsupported_conversion_error_for_same_format(simple_svg):
    with pytest.raises(claricle.UnsupportedConversionError) as excinfo:
        claricle.convert(simple_svg, "svg", "svg")
    exc = excinfo.value
    assert exc.from_format == "svg"
    assert exc.to_format == "svg"
    assert "svg -> svg" in str(exc)
    assert "same format" in str(exc)


def test_unsupported_conversion_error_for_wmf_target(simple_svg):
    with pytest.raises(claricle.UnsupportedConversionError) as excinfo:
        claricle.convert(simple_svg, "svg", "wmf")
    exc = excinfo.value
    assert exc.from_format == "svg"
    assert exc.to_format == "wmf"
    assert "svg -> wmf" in str(exc)


def test_decode_error_for_png_input():
    with pytest.raises(claricle.DecodeError) as excinfo:
        claricle.convert(b"not a png", "png", "dib")
    exc = excinfo.value
    assert exc.format == "png"
    assert isinstance(exc.detail, str) and exc.detail
    assert str(exc).startswith("cannot decode png input:")


def test_decode_error_for_non_utf8_svg_input():
    with pytest.raises(claricle.DecodeError) as excinfo:
        claricle.convert(b"\xff\xfe", "svg", "png")
    exc = excinfo.value
    assert exc.format == "svg"
    assert "not UTF-8" in str(exc)


def test_projection_error_carries_the_loss_entries(simple_svg):
    with pytest.raises(claricle.ProjectionError) as excinfo:
        claricle.convert(simple_svg, "svg", "ps")
    exc = excinfo.value
    assert isinstance(exc.loss, list)
    assert all(isinstance(entry, claricle.LossEntry) for entry in exc.loss)
    codes = [entry.code for entry in exc.loss]
    assert "run-device-paint" in codes
    assert "shape-approximated" in codes
    assert "empty-paint" in codes
    assert str(exc).startswith("projection failed:")
    assert "run-device-paint" in str(exc)


def test_no_conform_lens_error_attributes():
    with pytest.raises(claricle.NoConformLensError) as excinfo:
        claricle.conform(b"", "dib")
    exc = excinfo.value
    assert exc.format == "dib"
    assert str(exc) == "no Rust conform lens for dib"


def test_unknown_profile_error_attributes(clean_svg):
    with pytest.raises(claricle.UnknownProfileError) as excinfo:
        claricle.conform(clean_svg, "svg", "nope")
    exc = excinfo.value
    assert exc.format == "svg"
    assert exc.profile == "nope"
    assert "unknown profile `nope` for svg" in str(exc)


def test_no_repair_error_attributes(tiny_png):
    with pytest.raises(claricle.NoRepairError) as excinfo:
        claricle.repair(tiny_png, "png")
    exc = excinfo.value
    assert exc.format == "png"
    assert str(exc) == "format png is not supported for repair"


def test_serialize_error_class_is_part_of_the_hierarchy():
    assert issubclass(claricle.SerializeError, claricle.ClaricleError)
    exc = claricle.SerializeError("cannot serialize xyz output: refused")
    assert isinstance(exc, claricle.ClaricleError)
    assert "refused" in str(exc)


@pytest.mark.parametrize(
    "call",
    [
        lambda data: claricle.convert(data, "bogus", "png"),
        lambda data: claricle.convert(data, "svg", "bogus"),
        lambda data: claricle.convert_page(data, "bogus", "png", 0),
        lambda data: claricle.convert_page(data, "svg", "bogus", 0),
        lambda data: claricle.conform(data, "bogus"),
        lambda data: claricle.repair(data, "bogus"),
    ],
)
def test_unknown_format_raises_invalid_argument_error_everywhere(call, simple_svg):
    with pytest.raises(claricle.InvalidArgumentError) as excinfo:
        call(simple_svg)
    exc = excinfo.value
    assert isinstance(exc, ValueError)
    assert isinstance(exc, claricle.ClaricleError)
    message = str(exc)
    assert "unknown format `bogus`" in message
    assert "known formats:" in message
    for name in claricle.formats():
        assert name in message


def test_invalid_argument_error_for_negative_page(two_page_pdf):
    with pytest.raises(claricle.InvalidArgumentError) as excinfo:
        claricle.convert_page(two_page_pdf, "pdf", "svg", -1)
    exc = excinfo.value
    assert isinstance(exc, ValueError)
    assert isinstance(exc, claricle.ClaricleError)
    assert "page must be a non-negative integer, got -1" in str(exc)


@pytest.mark.parametrize("data", ["<svg/>", 42, None])
def test_invalid_argument_error_for_non_bytes_like_data(data):
    with pytest.raises(claricle.InvalidArgumentError) as excinfo:
        claricle.convert(data, "svg", "png")
    assert isinstance(excinfo.value, ValueError)
    assert "bytes-like" in str(excinfo.value)
