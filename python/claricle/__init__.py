"""claricle — Python bindings for the claricle conversion and conformance hub.

The compiled extension module lives in ``claricle.claricle``; this package
re-exports its public API (``formats``, ``supports``, ``matrix``, ``convert``,
``convert_page``, ``conform``, ``repair``, ``Conversion``, ``LossEntry``,
``Repair``, ``RepairFix`` and the exception hierarchy rooted at
``ClaricleError``).
"""

from .claricle import *  # noqa: F403
from . import claricle

__doc__ = claricle.__doc__
if hasattr(claricle, "__all__"):
    __all__ = claricle.__all__
