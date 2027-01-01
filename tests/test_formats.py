"""The format surface: formats(), supports() and matrix()."""

from __future__ import annotations

import pytest

import claricle

FORMATS = [
    "svg",
    "emf",
    "cgm",
    "pdf",
    "ps",
    "wmf",
    "png",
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


def test_formats_returns_the_17_hub_formats_in_canonical_order():
    names = claricle.formats()
    assert names == FORMATS
    assert len(names) == 17
    assert all(isinstance(name, str) for name in names)


def test_formats_returns_a_fresh_list():
    names = claricle.formats()
    names.append("bmp-extra")
    assert claricle.formats() == FORMATS


def test_matrix_covers_every_format_and_agrees_with_supports():
    grid = claricle.matrix()
    assert list(grid.keys()) == FORMATS
    assert all(isinstance(targets, list) for targets in grid.values())
    for source in FORMATS:
        for target in FORMATS:
            listed = target in grid[source]
            assert listed is claricle.supports(source, target), (source, target)
        assert grid[source] == [
            target for target in FORMATS if claricle.supports(source, target)
        ]


def test_matrix_shape_wmf_is_source_only():
    grid = claricle.matrix()
    # WMF is source-only: it converts to every other format, no pair targets it.
    assert grid["wmf"] == [name for name in FORMATS if name != "wmf"]
    assert len(grid["wmf"]) == 16
    for source in FORMATS:
        assert "wmf" not in grid[source], source
    # Same-format pairs are never conversions.
    for source in FORMATS:
        assert source not in grid[source], source
    # 16 rows of 15 targets plus the WMF row of 16.
    assert sum(len(targets) for targets in grid.values()) == 16 * 15 + 16


def test_matrix_specific_rows():
    grid = claricle.matrix()
    assert grid["svg"] == [
        "emf",
        "cgm",
        "pdf",
        "ps",
        "png",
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
    assert grid["png"] == [
        "svg",
        "emf",
        "cgm",
        "pdf",
        "ps",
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


def test_matrix_returns_fresh_structures():
    grid = claricle.matrix()
    grid["svg"].append("not-a-format")
    grid["not-a-format"] = []
    fresh = claricle.matrix()
    assert fresh["svg"] == [
        name
        for name in FORMATS
        if name not in ("svg", "wmf")
    ]
    assert "not-a-format" not in fresh


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("svg", "emf"),
        ("svg", "png"),
        ("png", "dib"),
        ("png", "svg"),
        ("dib", "pdf"),
        ("wmf", "svg"),
        ("wmf", "png"),
        ("wmf", "qr"),
        ("qr", "svg"),
        ("gif", "qr"),
        ("qr", "jpeg"),
        ("jpeg", "svg"),
        ("svg", "heic"),
        ("pdf", "jxl"),
        ("webp", "tiff"),
        ("ps", "bmp"),
        ("cgm", "avif"),
        ("emf", "pdf"),
    ],
)
def test_supports_reports_supported_pairs(source, target):
    assert claricle.supports(source, target) is True


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("svg", "svg"),
        ("png", "png"),
        ("jpeg", "jpeg"),
        ("qr", "qr"),
        ("wmf", "wmf"),
        ("svg", "wmf"),
        ("png", "wmf"),
        ("qr", "wmf"),
        ("jpeg", "wmf"),
    ],
)
def test_supports_reports_unsupported_pairs(source, target):
    assert claricle.supports(source, target) is False


def test_supports_ignores_case_and_surrounding_whitespace():
    assert claricle.supports(" SVG ", "PNG") is True
    assert claricle.supports("Png", "Dib") is True
    assert claricle.supports("SVG", "WMF") is False


def test_supports_keyword_arguments():
    assert claricle.supports(from_format="svg", to_format="emf") is True
    assert claricle.supports(from_format="svg", to_format="wmf") is False


@pytest.mark.parametrize(("source", "target"), [("svg", "bogus"), ("bogus", "svg")])
def test_supports_unknown_format_raises_invalid_argument_error(source, target):
    with pytest.raises(claricle.InvalidArgumentError) as excinfo:
        claricle.supports(source, target)
    exc = excinfo.value
    assert isinstance(exc, ValueError)
    assert isinstance(exc, claricle.ClaricleError)
    message = str(exc)
    assert "unknown format" in message
    assert "svg, emf, cgm, pdf, ps, wmf, png, dib, jpeg, webp, tiff, gif, bmp, avif, jxl, heic, qr" in message
