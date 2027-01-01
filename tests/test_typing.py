"""PEP 561 type information: the stub and py.typed marker ship with the package."""

from __future__ import annotations

import importlib.metadata
import importlib.resources
import re

import claricle


def test_version_is_the_package_version():
    assert claricle.__version__ == "0.1.0"
    assert importlib.metadata.version("claricle") == claricle.__version__


def test_package_ships_pep561_type_information():
    package = importlib.resources.files("claricle")
    assert (package / "py.typed").is_file()
    stub = (package / "__init__.pyi").read_text(encoding="utf-8")
    assert "__version__: str" in stub
    assert "REPAIR_MAX_BYTES: int" in stub


def test_every_exported_name_is_declared_in_the_stub():
    stub = importlib.resources.files("claricle").joinpath("__init__.pyi").read_text(
        encoding="utf-8"
    )
    for name in claricle.__all__:
        assert hasattr(claricle, name), f"{name} is in __all__ but not on the package"
        if name == "__version__":
            continue
        if name == "REPAIR_MAX_BYTES":
            assert re.search(r"^REPAIR_MAX_BYTES: int", stub, re.M), name
        elif name == "Error":
            assert re.search(r"^Error = ClaricleError$", stub, re.M), name
        elif name[0].isupper():
            assert re.search(rf"^class {name}\b", stub, re.M), (
                f"{name} missing from the stub"
            )
        else:
            assert re.search(rf"^def {name}\b", stub, re.M), (
                f"{name} missing from the stub"
            )


def test_error_and_invalid_argument_exception_bases_are_declared():
    stub = importlib.resources.files("claricle").joinpath("__init__.pyi").read_text(
        encoding="utf-8"
    )
    assert "class ClaricleError(Exception):" in stub
    assert "class InvalidArgumentError(ClaricleError, ValueError):" in stub
    for name in [
        "UnsupportedConversionError",
        "DecodeError",
        "ProjectionError",
        "SerializeError",
        "NoConformLensError",
        "UnknownProfileError",
        "NoRepairError",
    ]:
        assert f"class {name}(ClaricleError):" in stub, name
