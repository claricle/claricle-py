"""repair(): deterministic SVG repair, its fix records and its errors."""

from __future__ import annotations

import pytest

import claricle

CONFORMANT_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" '
    b'viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'
)


def codes(result):
    return [fix.code for fix in result.fixes]


def test_conformant_svg_is_a_noop_and_returns_the_input_verbatim():
    result = claricle.repair(CONFORMANT_SVG, "svg")
    assert isinstance(result, claricle.Repair)
    assert result.changed is False
    assert result.fixes == []
    assert result.bytes == CONFORMANT_SVG
    assert "Repair(" in repr(result)


def test_missing_viewbox_is_generated(simple_svg):
    result = claricle.repair(simple_svg, "svg")
    assert result.changed is True
    assert codes(result) == ["viewbox_generation"]
    assert b'viewBox="0 0 10 10"' in result.bytes
    fix = result.fixes[0]
    assert isinstance(fix, claricle.RepairFix)
    assert isinstance(fix.code, str) and fix.code
    assert isinstance(fix.message, str) and fix.message
    assert isinstance(fix.details, dict)
    assert fix.details["remediation"] == "ViewboxRemediation"
    assert fix.details["targets"] == ["viewbox_required"]
    assert isinstance(fix.details["changes"], list)
    assert fix.to_dict() == {
        "code": fix.code,
        "message": fix.message,
        "details": fix.details,
    }
    # The repaired output is valid SVG the hub can convert.
    assert claricle.convert(result.bytes, "svg", "png").faithful is True


def test_illegal_xml_characters_are_removed_and_reported():
    data = (
        b"<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"10\" height=\"20\" "
        b"viewBox=\"0 0 10 20\"><text>a\x01b\x02c\x01d</text></svg>"
    )
    result = claricle.repair(data, "svg")
    assert result.changed is True
    assert codes(result) == ["svg.illegal_character_removed"]
    fix = result.fixes[0]
    assert fix.message == "Removed 3 character(s) not permitted by XML 1.0"
    assert fix.details["count"] == 3
    assert fix.details["codepoints"] == ["U+0001", "U+0002"]
    assert b"<text>abcd</text>" in result.bytes


def test_missing_svg_namespace_is_added():
    data = (
        b'<svg width="10" height="10" viewBox="0 0 10 10">'
        b'<rect width="10" height="10"/></svg>'
    )
    result = claricle.repair(data, "svg")
    assert result.changed is True
    assert codes(result) == ["svg.namespace_declaration_added"]
    assert b'xmlns="http://www.w3.org/2000/svg"' in result.bytes
    fix = result.fixes[0]
    assert fix.details["attribute"] == "xmlns"
    assert fix.details["value"] == "http://www.w3.org/2000/svg"


def test_enable_background_is_removed():
    data = (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" '
        b'viewBox="0 0 10 10"><rect width="10" height="10" '
        b'enable-background="new 0 0 10 10"/></svg>'
    )
    result = claricle.repair(data, "svg")
    assert result.changed is True
    assert codes(result) == ["enable_background_removal"]
    assert b"enable-background" not in result.bytes
    assert result.fixes[0].details["remediation"] == "DisallowedAttributeRemediation"


def test_style_attributes_are_promoted_to_attributes():
    data = (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" '
        b'viewBox="0 0 10 10"><rect width="10" height="10" '
        b'style="fill:#ff0000;stroke:none"/></svg>'
    )
    result = claricle.repair(data, "svg")
    assert result.changed is True
    assert codes(result) == ["style_promotion"]
    assert b'fill="#ff0000"' in result.bytes
    assert b'stroke="none"' in result.bytes


def test_external_css_references_are_removed():
    data = (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" '
        b'viewBox="0 0 10 10"><link rel="stylesheet" '
        b'href="https://example.com/x.css"/><rect width="10" height="10"/></svg>'
    )
    result = claricle.repair(data, "svg")
    assert result.changed is True
    assert codes(result) == ["remove_external_css"]
    assert b"x.css" not in result.bytes


def test_leading_whitespace_before_xml_declaration_is_removed():
    data = (
        b'  \n\t<?xml version="1.0" encoding="UTF-8"?>\n'
        b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" '
        b'viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'
    )
    result = claricle.repair(data, "svg")
    assert result.changed is True
    assert codes(result) == ["svg.xml_declaration_position"]
    assert result.bytes.startswith(b"<?xml")


def test_repair_accepts_bytes_like_input(simple_svg):
    expected = claricle.repair(simple_svg, "svg")
    assert claricle.repair(bytearray(simple_svg), "svg").bytes == expected.bytes
    assert claricle.repair(memoryview(simple_svg), "svg").bytes == expected.bytes


def test_repair_to_dict(simple_svg):
    result = claricle.repair(simple_svg, "svg")
    payload = result.to_dict()
    assert payload["bytes"] == result.bytes
    assert payload["changed"] is True
    assert payload["fixes"] == [fix.to_dict() for fix in result.fixes]
    assert set(payload) == {"bytes", "fixes", "changed"}
    assert set(payload["fixes"][0]) == {"code", "message", "details"}


@pytest.mark.parametrize("fmt", ["png", "dib", "pdf", "jpeg", "qr", "wmf"])
def test_non_svg_format_raises_no_repair_error(tiny_png, fmt):
    with pytest.raises(claricle.NoRepairError) as excinfo:
        claricle.repair(tiny_png, fmt)
    exc = excinfo.value
    assert exc.format == fmt
    assert f"format {fmt} is not supported for repair" in str(exc)


@pytest.mark.parametrize(
    "data",
    [
        b'<svg xmlns="http://www.w3.org/2000/svg"><rect></svg>',
        b"<html/>",
        b"\xff\xfe",
    ],
)
def test_malformed_svg_raises_decode_error(data):
    with pytest.raises(claricle.DecodeError) as excinfo:
        claricle.repair(data, "svg")
    exc = excinfo.value
    assert exc.format == "svg"
    assert isinstance(exc.detail, str) and exc.detail
    assert str(exc).startswith("cannot decode svg input:")


def test_repair_max_bytes_constant():
    assert claricle.REPAIR_MAX_BYTES == 16 * 1024 * 1024
    assert isinstance(claricle.REPAIR_MAX_BYTES, int)


def test_input_above_repair_max_bytes_raises_decode_error():
    oversized = b" " * (claricle.REPAIR_MAX_BYTES + 1)
    with pytest.raises(claricle.DecodeError) as excinfo:
        claricle.repair(oversized, "svg")
    exc = excinfo.value
    assert exc.format == "svg"
    assert "repair limit" in str(exc)


def test_repair_unknown_format_raises_invalid_argument_error():
    with pytest.raises(claricle.InvalidArgumentError):
        claricle.repair(b"<svg/>", "nope")


def test_repair_rejects_non_bytes_like_data():
    with pytest.raises(claricle.InvalidArgumentError):
        claricle.repair("<svg/>", "svg")
