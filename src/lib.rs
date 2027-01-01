//! Python bindings for the `claricle` hub.
//!
//! The extension module is a thin PyO3 shell over the published `claricle`
//! crate: conversion, conformance and repair behavior comes from the Rust
//! hub; this crate only maps between Python objects and the hub's data model.
//!
//! ```python
//! import claricle
//!
//! claricle.formats()                         # the 17 hub formats, in canonical order
//! result = claricle.convert(svg, "svg", "png")
//! result.bytes, result.loss, result.faithful
//! report = claricle.conform(pdf, "pdf", "pdfa4")
//! repaired = claricle.repair(svg, "svg")
//! ```

use pyo3::create_exception;
use pyo3::exceptions::{PyException, PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::sync::PyOnceLock;
use pyo3::types::{PyByteArray, PyBytes, PyDict, PyList, PyMemoryView, PyTuple, PyType};
use serde_json::Value;

use ::claricle::{Format, LossReport};

/// The hub formats in canonical order (the order `formats()` answers in).
const FORMATS: [Format; 17] = [
    Format::Svg,
    Format::Emf,
    Format::Cgm,
    Format::Pdf,
    Format::Ps,
    Format::Wmf,
    Format::Png,
    Format::Dib,
    Format::Jpeg,
    Format::Webp,
    Format::Tiff,
    Format::Gif,
    Format::Bmp,
    Format::Avif,
    Format::Jxl,
    Format::Heic,
    Format::Qr,
];

create_exception!(
    claricle,
    ClaricleError,
    PyException,
    "Base exception for errors raised by the claricle package."
);
create_exception!(
    claricle,
    UnsupportedConversionError,
    ClaricleError,
    "The hub implements no conversion for this format pair (including same-format pairs and targets with no writer). `from_format` and `to_format` name the pair."
);
create_exception!(
    claricle,
    DecodeError,
    ClaricleError,
    "The input bytes could not be decoded as the source format. `format` and `detail` describe the failure."
);
create_exception!(
    claricle,
    ProjectionError,
    ClaricleError,
    "A super-model projection failed or answered losses. `loss` is the list of `LossEntry` records."
);
create_exception!(
    claricle,
    SerializeError,
    ClaricleError,
    "The target format serializer refused the projected drawing. `format` and `detail` describe the failure."
);
create_exception!(
    claricle,
    NoConformLensError,
    ClaricleError,
    "The format has no Rust conformance lens in the hub. `format` names the format."
);
create_exception!(
    claricle,
    UnknownProfileError,
    ClaricleError,
    "The named profile is not defined by the format's conformance lens. `format` and `profile` name the request."
);
create_exception!(
    claricle,
    NoRepairError,
    ClaricleError,
    "The format has no deterministic repair in the hub (repair is SVG-only). `format` names the format."
);

/// The dynamic `InvalidArgumentError` type: it subclasses both `ClaricleError`
/// (so every claricle failure is caught by the package base) and `ValueError`
/// (so callers validating arguments can catch the usual Python error).
static INVALID_ARGUMENT_ERROR: PyOnceLock<Py<PyType>> = PyOnceLock::new();

fn invalid_argument_type<'py>(py: Python<'py>) -> PyResult<Bound<'py, PyType>> {
    let ty = INVALID_ARGUMENT_ERROR.get_or_try_init(py, || -> PyResult<Py<PyType>> {
        let bases = PyTuple::new(
            py,
            [
                py.get_type::<ClaricleError>().into_any(),
                py.get_type::<PyValueError>().into_any(),
            ],
        )?;
        let namespace = PyDict::new(py);
        namespace.set_item("__module__", "claricle")?;
        namespace.set_item(
            "__doc__",
            "An invalid argument: an unknown format name, a negative page index or a \
             non-bytes-like data argument. Subclasses ClaricleError and ValueError.",
        )?;
        let ty = py
            .get_type::<PyType>()
            .call1(("InvalidArgumentError", bases, namespace))?;
        Ok(ty.cast_into::<PyType>()?.unbind())
    })?;
    Ok(ty.bind(py).clone())
}

fn invalid_argument(py: Python<'_>, message: impl Into<String>) -> PyErr {
    match invalid_argument_type(py) {
        Ok(ty) => PyErr::from_type(ty, message.into()),
        Err(err) => err,
    }
}

fn format_names() -> Vec<&'static str> {
    FORMATS.iter().map(|format| format.name()).collect()
}

/// Resolves a format name to the hub [`Format`], ignoring surrounding
/// whitespace and case.
fn parse_format(py: Python<'_>, name: &str) -> PyResult<Format> {
    let normalized = name.trim().to_ascii_lowercase();
    FORMATS
        .iter()
        .copied()
        .find(|format| format.name() == normalized)
        .ok_or_else(|| {
            invalid_argument(
                py,
                format!(
                    "unknown format `{name}`; known formats: {}",
                    format_names().join(", ")
                ),
            )
        })
}

fn type_name(value: &Bound<'_, PyAny>) -> String {
    value
        .get_type()
        .name()
        .map(|name| name.to_string_lossy().into_owned())
        .unwrap_or_else(|_| "object".to_string())
}

/// Extracts a bytes-like argument (`bytes`, `bytearray` or `memoryview`).
///
/// The abi3-py310 build cannot use PyO3's buffer module (`Py_buffer` is not
/// part of the limited API before 3.11), so bytearray and memoryview content
/// is copied through the Python `bytes()` constructor.
fn extract_bytes(py: Python<'_>, data: &Bound<'_, PyAny>) -> PyResult<Vec<u8>> {
    if let Ok(bytes) = data.cast::<PyBytes>() {
        return Ok(bytes.as_bytes().to_vec());
    }
    if data.is_instance_of::<PyByteArray>() || data.is_instance_of::<PyMemoryView>() {
        let builtins = py.import("builtins")?;
        let converted = builtins.call_method1("bytes", (data,))?;
        let bytes = converted.cast::<PyBytes>()?;
        return Ok(bytes.as_bytes().to_vec());
    }
    Err(invalid_argument(
        py,
        format!(
            "data must be a bytes-like object (bytes, bytearray or memoryview), got {}",
            type_name(data)
        ),
    ))
}

/// Parses serde_json text into Python objects through the standard library
/// `json` module.
fn json_to_py(py: Python<'_>, text: &str) -> PyResult<Py<PyAny>> {
    let json = py.import("json")?;
    Ok(json.call_method1("loads", (text,))?.unbind())
}

fn loss_entries(report: &LossReport) -> Vec<LossEntry> {
    report
        .entries()
        .iter()
        .map(|entry| LossEntry {
            code: entry.code.clone(),
            detail: entry.detail.clone(),
        })
        .collect()
}

/// Maps a hub error to its Python exception, attaching the variant's fields
/// as attributes on the exception instance.
fn to_py_err(py: Python<'_>, error: ::claricle::Error) -> PyErr {
    let message = error.to_string();
    match error {
        ::claricle::Error::Unsupported { from, to } => {
            let err = UnsupportedConversionError::new_err(message);
            let _ = err.value(py).setattr("from_format", from.name());
            let _ = err.value(py).setattr("to_format", to.name());
            err
        }
        ::claricle::Error::Decode { format, detail } => {
            let err = DecodeError::new_err(message);
            let _ = err.value(py).setattr("format", format.name());
            let _ = err.value(py).setattr("detail", detail);
            err
        }
        ::claricle::Error::Projection { loss } => {
            let err = ProjectionError::new_err(message);
            let _ = err.value(py).setattr("loss", loss_entries(&loss));
            err
        }
        ::claricle::Error::Serialize { format, detail } => {
            let err = SerializeError::new_err(message);
            let _ = err.value(py).setattr("format", format.name());
            let _ = err.value(py).setattr("detail", detail);
            err
        }
        ::claricle::Error::NoConformLens { format } => {
            let err = NoConformLensError::new_err(message);
            let _ = err.value(py).setattr("format", format.name());
            err
        }
        ::claricle::Error::UnknownProfile { format, profile } => {
            let err = UnknownProfileError::new_err(message);
            let _ = err.value(py).setattr("format", format.name());
            let _ = err.value(py).setattr("profile", profile);
            err
        }
        ::claricle::Error::NoRepair { format } => {
            let err = NoRepairError::new_err(message);
            let _ = err.value(py).setattr("format", format.name());
            err
        }
    }
}

/// One recorded conversion loss: a stable machine-readable code and a
/// human-readable detail.
#[pyclass(name = "LossEntry", module = "claricle", frozen)]
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct LossEntry {
    /// The stable machine-readable loss code.
    #[pyo3(get)]
    code: String,
    /// The human-readable loss detail.
    #[pyo3(get)]
    detail: String,
}

#[pymethods]
impl LossEntry {
    /// The entry as a plain dict: `{"code": ..., "detail": ...}`.
    fn to_dict<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
        let dict = PyDict::new(py);
        dict.set_item("code", &self.code)?;
        dict.set_item("detail", &self.detail)?;
        Ok(dict)
    }

    fn __repr__(&self) -> String {
        format!("LossEntry(code={:?}, detail={:?})", self.code, self.detail)
    }
}

/// The result of a hub conversion: the converted bytes and the loss report.
#[pyclass(name = "Conversion", module = "claricle", frozen)]
#[derive(Clone, Debug)]
pub struct Conversion {
    bytes: Vec<u8>,
    loss: Vec<LossEntry>,
}

impl Conversion {
    fn new(bytes: Vec<u8>, report: &LossReport) -> Self {
        Self {
            bytes,
            loss: loss_entries(report),
        }
    }
}

#[pymethods]
impl Conversion {
    /// The converted bytes.
    #[getter]
    fn bytes<'py>(&self, py: Python<'py>) -> Bound<'py, PyBytes> {
        PyBytes::new(py, &self.bytes)
    }

    /// The recorded projection losses, in order (empty when faithful).
    #[getter]
    fn loss(&self) -> Vec<LossEntry> {
        self.loss.clone()
    }

    /// Whether the conversion lost nothing.
    #[getter]
    fn faithful(&self) -> bool {
        self.loss.is_empty()
    }

    /// The conversion as a plain dict:
    /// `{"bytes": ..., "loss": [{"code": ..., "detail": ...}], "faithful": ...}`.
    fn to_dict<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
        let dict = PyDict::new(py);
        dict.set_item("bytes", PyBytes::new(py, &self.bytes))?;
        let loss = PyList::empty(py);
        for entry in &self.loss {
            loss.append(entry.to_dict(py)?)?;
        }
        dict.set_item("loss", loss)?;
        dict.set_item("faithful", self.faithful())?;
        Ok(dict)
    }

    fn __repr__(&self) -> String {
        format!(
            "Conversion(bytes={}, loss={}, faithful={})",
            self.bytes.len(),
            self.loss.len(),
            self.faithful()
        )
    }
}

/// One deterministic change an SVG repair applied.
#[pyclass(name = "RepairFix", module = "claricle", frozen)]
#[derive(Clone, Debug)]
pub struct RepairFix {
    /// The stable machine-readable fix code.
    #[pyo3(get)]
    code: String,
    /// A concise human-readable description of the change.
    #[pyo3(get)]
    message: String,
    details: Value,
}

#[pymethods]
impl RepairFix {
    /// The machine-readable change record as a Python dict.
    #[getter]
    fn details(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        let text = serde_json::to_string(&self.details).map_err(|err| {
            PyRuntimeError::new_err(format!("cannot serialize repair fix details: {err}"))
        })?;
        json_to_py(py, &text)
    }

    /// The fix as a plain dict:
    /// `{"code": ..., "message": ..., "details": {...}}`.
    fn to_dict<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
        let dict = PyDict::new(py);
        dict.set_item("code", &self.code)?;
        dict.set_item("message", &self.message)?;
        dict.set_item("details", self.details(py)?)?;
        Ok(dict)
    }

    fn __repr__(&self) -> String {
        format!(
            "RepairFix(code={:?}, message={:?})",
            self.code, self.message
        )
    }
}

/// The result of a deterministic SVG repair: the bytes to keep, the fixes
/// applied in application order, and whether the input changed.
#[pyclass(name = "Repair", module = "claricle", frozen)]
#[derive(Clone, Debug)]
pub struct Repair {
    bytes: Vec<u8>,
    fixes: Vec<RepairFix>,
    changed: bool,
}

impl Repair {
    fn new(outcome: ::claricle::RepairOutcome) -> Self {
        Self {
            bytes: outcome.bytes,
            fixes: outcome
                .fixes
                .into_iter()
                .map(|fix| RepairFix {
                    code: fix.code,
                    message: fix.message,
                    details: fix.details,
                })
                .collect(),
            changed: outcome.changed,
        }
    }
}

#[pymethods]
impl Repair {
    /// The repaired bytes when `changed` is true, otherwise the input bytes
    /// verbatim.
    #[getter]
    fn bytes<'py>(&self, py: Python<'py>) -> Bound<'py, PyBytes> {
        PyBytes::new(py, &self.bytes)
    }

    /// The fixes applied, in application order.
    #[getter]
    fn fixes(&self) -> Vec<RepairFix> {
        self.fixes.clone()
    }

    /// Whether any fix was applied.
    #[getter]
    fn changed(&self) -> bool {
        self.changed
    }

    /// The repair as a plain dict:
    /// `{"bytes": ..., "fixes": [{"code": ..., "message": ..., "details": {...}}], "changed": ...}`.
    fn to_dict<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
        let dict = PyDict::new(py);
        dict.set_item("bytes", PyBytes::new(py, &self.bytes))?;
        let fixes = PyList::empty(py);
        for fix in &self.fixes {
            fixes.append(fix.to_dict(py)?)?;
        }
        dict.set_item("fixes", fixes)?;
        dict.set_item("changed", self.changed)?;
        Ok(dict)
    }

    fn __repr__(&self) -> String {
        format!(
            "Repair(bytes={}, fixes={}, changed={})",
            self.bytes.len(),
            self.fixes.len(),
            self.changed
        )
    }
}

/// The hub format names in canonical order:
/// `["svg", "emf", "cgm", "pdf", "ps", "wmf", "png", "dib", "jpeg", "webp",
/// "tiff", "gif", "bmp", "avif", "jxl", "heic", "qr"]`.
#[pyfunction]
fn formats() -> Vec<&'static str> {
    format_names()
}

/// Whether the hub converts `from_format` to `to_format`.
///
/// Format names ignore surrounding whitespace and case. Same-format pairs and
/// pairs targeting `wmf` (a source-only format) answer `False`.
///
/// Raises `InvalidArgumentError` for an unknown format name.
#[pyfunction]
fn supports(py: Python<'_>, from_format: &str, to_format: &str) -> PyResult<bool> {
    let from = parse_format(py, from_format)?;
    let to = parse_format(py, to_format)?;
    Ok(::claricle::supports(from, to))
}

/// The conversion matrix: every hub format name mapped to the list of target
/// format names `convert` supports, in canonical order.
#[pyfunction]
fn matrix(py: Python<'_>) -> PyResult<Py<PyDict>> {
    let dict = PyDict::new(py);
    for &from in &FORMATS {
        let targets: Vec<&str> = FORMATS
            .iter()
            .filter(|&&to| ::claricle::supports(from, to))
            .map(|to| to.name())
            .collect();
        dict.set_item(from.name(), targets)?;
    }
    Ok(dict.unbind())
}

/// Converts `data` from `from_format` to `to_format` through the super-models.
///
/// `data` is bytes, a bytearray, a memoryview or any bytes-like buffer.
/// Returns a `Conversion` carrying `.bytes`, `.loss` (a list of `LossEntry`)
/// and `.faithful`.
///
/// Raises `InvalidArgumentError` for an unknown format name or non-bytes-like
/// data, `UnsupportedConversionError` for an unsupported pair, `DecodeError`
/// when the source bytes are invalid, `ProjectionError` when a projection
/// fails, and `SerializeError` when the target serializer refuses the drawing.
#[pyfunction]
fn convert(
    py: Python<'_>,
    data: &Bound<'_, PyAny>,
    from_format: &str,
    to_format: &str,
) -> PyResult<Conversion> {
    let from = parse_format(py, from_format)?;
    let to = parse_format(py, to_format)?;
    let bytes = extract_bytes(py, data)?;
    let (output, report) = ::claricle::convert(&bytes, from, to).map_err(|e| to_py_err(py, e))?;
    Ok(Conversion::new(output, &report))
}

/// Converts the selected page of a multi-page source from `from_format` to
/// `to_format`.
///
/// `page` is a zero-based page index (default 0). Page 0 delegates to
/// `convert` for every source format; a PDF source selects `page` from the
/// document's page tree; a non-PDF source with `page > 0` raises
/// `ProjectionError` carrying a `page-selection-unsupported` loss entry, and a
/// PDF source without that page raises `ProjectionError` carrying a
/// `page-out-of-range` entry.
///
/// Raises `InvalidArgumentError` for a negative page index, an unknown format
/// name or non-bytes-like data, and the same exceptions as `convert`
/// otherwise.
#[pyfunction]
#[pyo3(signature = (data, from_format, to_format, page = 0))]
fn convert_page(
    py: Python<'_>,
    data: &Bound<'_, PyAny>,
    from_format: &str,
    to_format: &str,
    page: i64,
) -> PyResult<Conversion> {
    if page < 0 {
        return Err(invalid_argument(
            py,
            format!("page must be a non-negative integer, got {page}"),
        ));
    }
    let page = usize::try_from(page)
        .map_err(|_| invalid_argument(py, format!("page {page} is too large")))?;
    let from = parse_format(py, from_format)?;
    let to = parse_format(py, to_format)?;
    let bytes = extract_bytes(py, data)?;
    let (output, report) =
        ::claricle::convert_page(&bytes, from, to, page).map_err(|e| to_py_err(py, e))?;
    Ok(Conversion::new(output, &report))
}

/// Checks `data` as `format` against the format's Rust conformance lens and
/// returns the diagnostics-v1 report as a Python dict.
///
/// `profile` names the profile to check; `None` runs the lens's default
/// profile. The returned dict matches the diagnostics-v1 wire JSON
/// (`schema_version`, `producer`, `profile`, `valid`, `summary`,
/// `diagnostics`, and the optional `timestamp`, `conversion` and `coverage`
/// members).
///
/// Raises `InvalidArgumentError` for an unknown format name or non-bytes-like
/// data, `NoConformLensError` for a format with no Rust lens,
/// `UnknownProfileError` for an undefined profile, and `DecodeError` when the
/// bytes cannot be parsed as `format`.
#[pyfunction]
#[pyo3(signature = (data, format, profile = None))]
fn conform(
    py: Python<'_>,
    data: &Bound<'_, PyAny>,
    format: &str,
    profile: Option<&str>,
) -> PyResult<Py<PyAny>> {
    let format = parse_format(py, format)?;
    let bytes = extract_bytes(py, data)?;
    let report = ::claricle::conform(&bytes, format, profile).map_err(|e| to_py_err(py, e))?;
    let text = serde_json::to_string(&report).map_err(|err| {
        PyRuntimeError::new_err(format!("cannot serialize conform report: {err}"))
    })?;
    json_to_py(py, &text)
}

/// Deterministically repairs `data` as `format` (SVG only).
///
/// Returns a `Repair` carrying `.bytes`, `.fixes` (a list of `RepairFix`
/// with `.code`, `.message` and `.details`) and `.changed`. A no-op repair
/// returns the input bytes verbatim.
///
/// Raises `InvalidArgumentError` for an unknown format name or non-bytes-like
/// data, `NoRepairError` for a non-SVG format, and `DecodeError` for input
/// that is not valid UTF-8, exceeds `REPAIR_MAX_BYTES`, or is not a
/// well-formed SVG document.
#[pyfunction]
fn repair(py: Python<'_>, data: &Bound<'_, PyAny>, format: &str) -> PyResult<Repair> {
    let format = parse_format(py, format)?;
    let bytes = extract_bytes(py, data)?;
    let outcome = ::claricle::repair(&bytes, format).map_err(|e| to_py_err(py, e))?;
    Ok(Repair::new(outcome))
}

/// Python bindings for the claricle conversion and conformance hub.
#[pymodule]
fn claricle(module: &Bound<'_, PyModule>) -> PyResult<()> {
    let py = module.py();
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add("REPAIR_MAX_BYTES", ::claricle::REPAIR_MAX_BYTES)?;
    module.add("ClaricleError", py.get_type::<ClaricleError>())?;
    module.add("Error", py.get_type::<ClaricleError>())?;
    module.add(
        "UnsupportedConversionError",
        py.get_type::<UnsupportedConversionError>(),
    )?;
    module.add("DecodeError", py.get_type::<DecodeError>())?;
    module.add("ProjectionError", py.get_type::<ProjectionError>())?;
    module.add("SerializeError", py.get_type::<SerializeError>())?;
    module.add("NoConformLensError", py.get_type::<NoConformLensError>())?;
    module.add("UnknownProfileError", py.get_type::<UnknownProfileError>())?;
    module.add("NoRepairError", py.get_type::<NoRepairError>())?;
    module.add("InvalidArgumentError", invalid_argument_type(py)?)?;
    module.add_class::<Conversion>()?;
    module.add_class::<LossEntry>()?;
    module.add_class::<Repair>()?;
    module.add_class::<RepairFix>()?;
    module.add_function(wrap_pyfunction!(formats, module)?)?;
    module.add_function(wrap_pyfunction!(supports, module)?)?;
    module.add_function(wrap_pyfunction!(matrix, module)?)?;
    module.add_function(wrap_pyfunction!(convert, module)?)?;
    module.add_function(wrap_pyfunction!(convert_page, module)?)?;
    module.add_function(wrap_pyfunction!(conform, module)?)?;
    module.add_function(wrap_pyfunction!(repair, module)?)?;
    // maturin's generated package wrapper re-exports through `import *`,
    // which follows `__all__` — keep `__version__` in it so
    // `claricle.__version__` is visible. Set it last: PyO3 appends every
    // name added through `PyModule::add` to an existing list-valued `__all__`.
    module.add(
        "__all__",
        vec![
            "ClaricleError",
            "Conversion",
            "DecodeError",
            "Error",
            "InvalidArgumentError",
            "LossEntry",
            "NoConformLensError",
            "NoRepairError",
            "ProjectionError",
            "REPAIR_MAX_BYTES",
            "Repair",
            "RepairFix",
            "SerializeError",
            "UnsupportedConversionError",
            "UnknownProfileError",
            "conform",
            "convert",
            "convert_page",
            "formats",
            "matrix",
            "repair",
            "supports",
            "__version__",
        ],
    )?;
    Ok(())
}
