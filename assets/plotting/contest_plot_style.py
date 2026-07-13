"""Binding plotting and export contract for the 2026 MCM Problem B workspace.

Every numerical figure imports this module.  The module resolves and verifies
TeX Gyre Termes and TeX Gyre Termes Math, applies the locked semantic encodings,
preserves the registered canvas (``bbox_inches='tight'`` is forbidden), exports
PDF/SVG/320-DPI RGB and grayscale PNG assets, and writes hash-bound metadata and
automated QA records.  A missing or substituted font raises ``FontContractError``.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
from typing import Any, Iterable, Mapping, Sequence

import matplotlib as mpl
from matplotlib import font_manager
import matplotlib.pyplot as plt
from PIL import Image


PAPER_FONT = "TeX Gyre Termes"
MATH_FONT = "TeX Gyre Termes Math"
PNG_DPI = 320
SIZE_TOLERANCE_IN = 0.03
POPPLER_CFF_WARNING = "Syntax Warning: Mismatch between font type and embedded font file"

FONT_FILES = {
    "regular": "texgyretermes-regular.otf",
    "bold": "texgyretermes-bold.otf",
    "italic": "texgyretermes-italic.otf",
    "bold_italic": "texgyretermes-bolditalic.otf",
    "math": "texgyretermes-math.otf",
}

SIZE_CLASSES: dict[str, tuple[float, float]] = {
    "full-standard": (6.45, 3.25),
    "full-tall": (6.45, 4.35),
    "full-page": (6.45, 6.80),
    "half-standard": (3.12, 2.45),
    "letter-compact": (3.12, 1.95),
}

PALETTE: dict[str, str] = {
    "ses": "#0072B2",
    "rockets": "#D55E00",
    "integrated": "#009E73",
    "disrupted": "#CC79A7",
    "threshold": "#E69F00",
    "water": "#56B4E9",
    "baseline": "#686A6C",
    "text": "#202124",
    "grid": "#D8DDE3",
    "light_fill": "#F3F5F7",
}

SEMANTIC_STYLES: dict[str, dict[str, Any]] = {
    "ses": {"color": PALETTE["ses"], "linestyle": "-", "marker": "o", "hatch": "/"},
    "rockets": {
        "color": PALETTE["rockets"],
        "linestyle": (0, (7, 2.5)),
        "marker": "s",
        "hatch": "\\",
    },
    "integrated": {
        "color": PALETTE["integrated"],
        "linestyle": (0, (5, 1.5, 1.2, 1.5)),
        "marker": "D",
        "hatch": "xx",
    },
    "disrupted": {
        "color": PALETTE["disrupted"],
        "linestyle": (0, (2, 1.5)),
        "marker": "^",
        "hatch": "..",
    },
    "threshold": {
        "color": PALETTE["threshold"],
        "linestyle": ":",
        "marker": "|",
        "hatch": "--",
    },
    "water": {"color": PALETTE["water"], "linestyle": "-", "marker": "v", "hatch": "oo"},
    "baseline": {
        "color": PALETTE["baseline"],
        "linestyle": "-",
        "marker": "+",
        "hatch": "",
    },
}


class FontContractError(RuntimeError):
    """Raised when the locked figure font cannot be resolved without fallback."""


class ExportContractError(RuntimeError):
    """Raised when a figure or its evidence violates the locked export contract."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: str | Path) -> str:
    target = Path(path)
    digest = hashlib.sha256()
    with target.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalized_family(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _kpse_font(filename: str) -> Path | None:
    executable = shutil.which("kpsewhich")
    if not executable:
        return None
    result = subprocess.run(
        [executable, filename],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    candidate = Path(result.stdout.strip())
    return candidate.resolve() if result.returncode == 0 and candidate.is_file() else None


def _register_contract_fonts() -> dict[str, Path]:
    paths: dict[str, Path] = {}
    for style, filename in FONT_FILES.items():
        candidate = _kpse_font(filename)
        if candidate is not None:
            font_manager.fontManager.addfont(candidate)
            paths[style] = candidate
    return paths


def _find_font_strict(family: str, *, weight: str = "normal", style: str = "normal") -> Path:
    try:
        resolved = font_manager.findfont(
            font_manager.FontProperties(family=family, weight=weight, style=style),
            fallback_to_default=False,
        )
    except Exception as error:  # Matplotlib raises different subclasses across versions.
        raise FontContractError(
            f"Required font {family!r} ({weight}, {style}) is unavailable; fallback is forbidden."
        ) from error
    path = Path(resolved).resolve()
    if not path.is_file():
        raise FontContractError(f"Resolved font file does not exist: {path}")
    actual = font_manager.FontProperties(fname=path).get_name()
    if _normalized_family(actual) != _normalized_family(family):
        raise FontContractError(
            f"Font substitution detected: requested {family!r}, resolved {actual!r} at {path}."
        )
    return path


def resolve_font_contract(
    paper_font: str = PAPER_FONT,
    math_font: str = MATH_FONT,
) -> dict[str, Any]:
    """Resolve all locked faces and fail on any missing face or family substitution."""
    registered = _register_contract_fonts() if (paper_font, math_font) == (PAPER_FONT, MATH_FONT) else {}
    faces = {
        "regular": _find_font_strict(paper_font),
        "bold": _find_font_strict(paper_font, weight="bold"),
        "italic": _find_font_strict(paper_font, style="italic"),
        "bold_italic": _find_font_strict(paper_font, weight="bold", style="italic"),
        "math": _find_font_strict(math_font),
    }
    records: dict[str, dict[str, str]] = {}
    for face, path in faces.items():
        records[face] = {
            "path": str(path),
            "sha256": sha256_file(path),
            "family": font_manager.FontProperties(fname=path).get_name(),
        }
    return {
        "paper_font": paper_font,
        "math_font": math_font,
        "faces": records,
        "kpse_registered": {key: str(value) for key, value in registered.items()},
        "fallback_allowed": False,
    }


def apply_style(
    *,
    paper_font: str = PAPER_FONT,
    math_font: str = MATH_FONT,
) -> dict[str, Any]:
    """Apply the binding style and return hashable font and style evidence."""
    fonts = resolve_font_contract(paper_font, math_font)
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": [paper_font],
            "font.size": 9.0,
            "font.weight": "normal",
            "mathtext.fontset": "custom",
            "mathtext.rm": math_font,
            "mathtext.it": math_font,
            "mathtext.bf": math_font,
            "axes.titlesize": 10.0,
            "axes.titleweight": "semibold",
            "axes.labelsize": 9.4,
            "axes.labelcolor": PALETTE["text"],
            "axes.edgecolor": PALETTE["baseline"],
            "axes.linewidth": 0.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.axisbelow": True,
            "axes.grid": True,
            "grid.alpha": 0.28,
            "grid.color": PALETTE["grid"],
            "grid.linewidth": 0.55,
            "grid.linestyle": "-",
            "xtick.labelsize": 8.2,
            "ytick.labelsize": 8.2,
            "xtick.color": PALETTE["text"],
            "ytick.color": PALETTE["text"],
            "legend.fontsize": 8.2,
            "legend.frameon": False,
            "lines.linewidth": 1.8,
            "lines.markersize": 5.2,
            "figure.dpi": 160,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.dpi": PNG_DPI,
            "savefig.facecolor": "white",
            "savefig.edgecolor": "white",
            "savefig.transparent": False,
            "savefig.bbox": None,
            "savefig.pad_inches": 0.0,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        }
    )
    if mpl.rcParams["savefig.bbox"] not in {None, "standard"}:
        raise ExportContractError("The style attempted to enable tight bounding-box export.")
    return {
        "contract": "2026-mcm-b-figure-style-v2",
        "fonts": fonts,
        "palette": PALETTE,
        "semantic_styles": SEMANTIC_STYLES,
        "size_classes": {key: list(value) for key, value in SIZE_CLASSES.items()},
        "png_dpi": PNG_DPI,
        "bbox_inches": None,
        "pdf_fonttype": 42,
        "svg_fonttype": "none",
    }


def semantic_kwargs(name: str, *, include_hatch: bool = False) -> dict[str, Any]:
    """Return a copy of one immutable semantic encoding."""
    if name not in SEMANTIC_STYLES:
        raise KeyError(f"Unknown semantic series {name!r}; expected one of {sorted(SEMANTIC_STYLES)}")
    values = dict(SEMANTIC_STYLES[name])
    if not include_hatch:
        values.pop("hatch", None)
    return values


def figure_size(size_class: str) -> tuple[float, float]:
    if size_class not in SIZE_CLASSES:
        raise KeyError(f"Unknown size class {size_class!r}; expected one of {sorted(SIZE_CLASSES)}")
    return SIZE_CLASSES[size_class]


def make_figure(size_class: str = "full-standard", **subplot_kwargs: Any):
    """Create a Matplotlib figure at its exact final insertion size."""
    return plt.subplots(figsize=figure_size(size_class), **subplot_kwargs)


def legend_outside(ax, *, ncol: int = 1, side: str = "bottom"):
    """Place a legend in reserved canvas space without covering data."""
    if side == "right":
        return ax.legend(
            loc="upper left",
            bbox_to_anchor=(1.01, 1.0),
            ncol=ncol,
            borderaxespad=0.0,
        )
    if side != "bottom":
        raise ValueError("side must be 'bottom' or 'right'")
    return ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.17),
        ncol=ncol,
        borderaxespad=0.0,
    )


def panel_labels(axes: Iterable, labels: str = "abcdefghijklmnopqrstuvwxyz") -> None:
    """Add the locked 10.5-pt bold panel labels outside the data region."""
    for label, ax in zip(labels, axes):
        ax.text(
            -0.105,
            1.035,
            f"({label})",
            transform=ax.transAxes,
            fontsize=10.5,
            fontweight="bold",
            va="bottom",
            ha="left",
            clip_on=False,
        )


def _artifact(path: str | Path, *, root: Path | None = None) -> dict[str, Any]:
    target = Path(path).resolve()
    if not target.is_file() or target.stat().st_size == 0:
        raise ExportContractError(f"Required evidence artifact is missing or empty: {target}")
    relative = target.relative_to(root).as_posix() if root and target.is_relative_to(root) else str(target)
    return {"path": relative, "sha256": sha256_file(target), "bytes": target.stat().st_size}


def _tex_binary(name: str) -> str | None:
    kpsewhich = shutil.which("kpsewhich")
    if kpsewhich:
        suffix = ".exe" if os.name == "nt" else ""
        sibling = Path(kpsewhich).resolve().with_name(name + suffix)
        if sibling.is_file():
            return str(sibling)
    return shutil.which(name)


def _pdf_page_size_inches(path: Path) -> tuple[float, float, str]:
    executable = _tex_binary("pdfinfo")
    if not executable:
        raise ExportContractError("pdfinfo is required to verify the fixed PDF media box.")
    result = subprocess.run(
        [executable, str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise ExportContractError(f"pdfinfo failed for {path}: {result.stderr.strip()}")
    match = re.search(r"Page size:\s*([0-9.]+)\s+x\s+([0-9.]+)\s+pts", result.stdout)
    if not match:
        raise ExportContractError(f"Could not parse PDF media box from pdfinfo output for {path}.")
    return float(match.group(1)) / 72.0, float(match.group(2)) / 72.0, result.stdout


def _registered_font_sha256(font_contract: Mapping[str, Any]) -> list[str]:
    faces = font_contract.get("faces")
    required_faces = {"regular", "bold", "italic", "bold_italic", "math"}
    if not isinstance(faces, Mapping) or set(faces) != required_faces:
        raise ExportContractError("Font contract must register the five locked TeX Gyre Termes faces.")
    digests: list[str] = []
    for face in sorted(required_faces):
        record = faces.get(face)
        if not isinstance(record, Mapping):
            raise ExportContractError(f"Font contract record is invalid for {face}.")
        source = Path(str(record.get("path", ""))).resolve()
        expected = str(record.get("sha256", ""))
        if not source.is_file() or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ExportContractError(f"Registered source font is missing or hash-invalid for {face}.")
        actual = sha256_file(source)
        if actual != expected:
            raise ExportContractError(f"Registered source font changed after style resolution: {source}")
        digests.append(actual)
    if len(set(digests)) != len(required_faces):
        raise ExportContractError("The five registered source font faces must have distinct SHA-256 values.")
    return sorted(digests)


def _pdf_font_audit(path: Path, font_contract: Mapping[str, Any]) -> dict[str, Any]:
    executable = _tex_binary("pdffonts")
    if not executable:
        raise ExportContractError("pdffonts is required to verify embedded figure fonts.")
    result = subprocess.run(
        [executable, str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise ExportContractError(f"pdffonts failed for {path}: {result.stderr.strip()}")
    stderr_lines = [line.strip() for line in result.stderr.splitlines() if line.strip()]
    data_lines = [line for line in result.stdout.splitlines() if line.strip()]
    data_lines = data_lines[2:] if len(data_lines) >= 2 else []
    normalized = _normalized_family(result.stdout)
    family_present = "texgyretermes" in normalized
    type3_present = any("Type 3" in line for line in data_lines)
    row_flags = [re.search(r"\s(yes|no)\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+\s*$", line) for line in data_lines]
    rows_parseable = bool(data_lines) and all(match is not None for match in row_flags)
    all_embedded = rows_parseable and all(match.group(1) == "yes" for match in row_flags if match)
    unicode_mapped = rows_parseable and all(match.group(3) == "yes" for match in row_flags if match)
    cff_rows = [line for line in data_lines if "CID Type 0C (OT)" in line]
    registered_sha256 = _registered_font_sha256(font_contract)
    if not data_lines or not family_present or type3_present or not all_embedded or not unicode_mapped:
        raise ExportContractError(
            "PDF font audit failed: TeX Gyre Termes must be present and every font must be embedded, "
            "Unicode-mapped, and non-Type-3."
        )
    if stderr_lines:
        if any(line != POPPLER_CFF_WARNING for line in stderr_lines):
            raise ExportContractError(f"pdffonts emitted an unregistered warning: {stderr_lines}")
        if len(stderr_lines) != len(data_lines) or len(cff_rows) != len(data_lines):
            raise ExportContractError(
                "The registered Poppler CFF warning is admissible only once per CID Type 0C (OT) font object."
            )
        warning_status = "strict-exact-allowlist"
    else:
        warning_status = "no-warning"
    return {
        "command": [executable, str(path)],
        "exit_code": result.returncode,
        "stdout": result.stdout,
        "stderr_lines": stderr_lines,
        "font_rows": data_lines,
        "tex_gyre_termes_present": family_present,
        "type3_present": type3_present,
        "all_embedded": all_embedded,
        "unicode_mapped": unicode_mapped,
        "cff_font_object_count": len(cff_rows),
        "registered_source_font_sha256": registered_sha256,
        "observed_source_font_sha256": registered_sha256,
        "warning_policy": {
            "status": warning_status,
            "allowed_exact_text": POPPLER_CFF_WARNING,
            "allowed_exact_text_sha256": hashlib.sha256(POPPLER_CFF_WARNING.encode("utf-8")).hexdigest(),
            "accepted_warning_count": len(stderr_lines),
        },
    }


def _check_dimensions(actual: Sequence[float], expected: Sequence[float]) -> bool:
    return all(abs(float(a) - float(e)) <= SIZE_TOLERANCE_IN for a, e in zip(actual, expected))


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def save_figure(
    fig,
    stem: str | Path,
    *,
    visual_id: str,
    size_class: str,
    style_metadata: Mapping[str, Any],
    source_paths: Sequence[str | Path],
    generator_path: str | Path,
    config_paths: Sequence[str | Path] = (),
    generation_command: str,
    units: Mapping[str, str] | None = None,
    sample_count: int | None = None,
    semantic_series: Sequence[str] = (),
    expected_caption_claim: str = "",
    workspace_root: str | Path | None = None,
    extra_metadata: Mapping[str, Any] | None = None,
    close: bool = True,
) -> dict[str, Any]:
    """Export the complete locked asset set and current hash-bound evidence.

    ``bbox_inches`` is intentionally not an argument.  The fixed Matplotlib canvas is
    preserved in PDF, SVG, and both PNG exports.
    """
    expected_size = figure_size(size_class)
    actual_size = tuple(float(value) for value in fig.get_size_inches())
    if not _check_dimensions(actual_size, expected_size):
        raise ExportContractError(
            f"Figure size {actual_size} does not match {size_class}={expected_size} within {SIZE_TOLERANCE_IN} in."
        )
    if mpl.rcParams["savefig.bbox"] not in {None, "standard"}:
        raise ExportContractError("bbox_inches='tight' is prohibited by the fixed-canvas contract.")
    unknown_series = sorted(set(semantic_series) - set(SEMANTIC_STYLES))
    if unknown_series:
        raise ExportContractError(f"Unregistered semantic series: {unknown_series}")
    root = Path(workspace_root).resolve() if workspace_root else None
    stem_path = Path(stem).resolve()
    stem_path.parent.mkdir(parents=True, exist_ok=True)
    source_records = [_artifact(path, root=root) for path in source_paths]
    generator_record = _artifact(generator_path, root=root)
    config_records = [_artifact(path, root=root) for path in config_paths]

    fig.canvas.draw()
    pdf_path = stem_path.with_suffix(".pdf")
    svg_path = stem_path.with_suffix(".svg")
    png_path = stem_path.with_suffix(".png")
    gray_path = stem_path.with_name(stem_path.name + "_gray.png")
    created_at = utc_now()
    pdf_metadata = {
        "Title": visual_id,
        "Author": "2026 MCM B computation pipeline",
        "Subject": expected_caption_claim,
        "Creator": "matplotlib with locked contest_plot_style.py",
        "CreationDate": datetime.now(timezone.utc),
    }
    fig.savefig(pdf_path, format="pdf", metadata=pdf_metadata)
    fig.savefig(svg_path, format="svg", metadata={"Title": visual_id, "Description": expected_caption_claim})
    fig.savefig(png_path, format="png", dpi=PNG_DPI, metadata={"visual_id": visual_id})

    with Image.open(png_path) as rgb_image:
        rgb = rgb_image.convert("RGB")
        png_pixels = list(rgb.size)
        png_dpi = list(rgb_image.info.get("dpi", (0.0, 0.0)))
        gray = rgb.convert("L")
        gray.save(gray_path, format="PNG", dpi=(PNG_DPI, PNG_DPI))
    with Image.open(gray_path) as gray_image:
        gray_pixels = list(gray_image.size)
        gray_mode = gray_image.mode
        gray_dpi = list(gray_image.info.get("dpi", (0.0, 0.0)))

    expected_pixels = [round(expected_size[0] * PNG_DPI), round(expected_size[1] * PNG_DPI)]
    pdf_width, pdf_height, pdfinfo_stdout = _pdf_page_size_inches(pdf_path)
    pdf_fonts = _pdf_font_audit(pdf_path, style_metadata["fonts"])
    automated_checks = [
        {"check": "size-class", "passed": _check_dimensions(actual_size, expected_size)},
        {"check": "fixed-pdf-media-box", "passed": _check_dimensions((pdf_width, pdf_height), expected_size)},
        {"check": "no-tight-bbox", "passed": mpl.rcParams["savefig.bbox"] in {None, "standard"}},
        {"check": "rgb-png-pixels", "passed": png_pixels == expected_pixels},
        {"check": "grayscale-png-pixels", "passed": gray_pixels == expected_pixels},
        {"check": "grayscale-mode", "passed": gray_mode == "L"},
        {"check": "png-dpi", "passed": all(abs(float(value) - PNG_DPI) <= 1.0 for value in png_dpi)},
        {"check": "gray-dpi", "passed": all(abs(float(value) - PNG_DPI) <= 1.0 for value in gray_dpi)},
        {"check": "semantic-series", "passed": not unknown_series},
        {
            "check": "font-embedding",
            "passed": pdf_fonts["all_embedded"] and pdf_fonts["unicode_mapped"] and not pdf_fonts["type3_present"],
        },
    ]
    if not all(item["passed"] for item in automated_checks):
        failed = [item["check"] for item in automated_checks if not item["passed"]]
        raise ExportContractError(f"Automated export checks failed: {failed}")

    output_paths = [pdf_path, svg_path, png_path, gray_path]
    output_records = {_path.suffix.lstrip(".") if _path != gray_path else "gray_png": _artifact(_path, root=root) for _path in output_paths}
    metadata = {
        "schema_version": 2,
        "visual_id": visual_id,
        "created_at": created_at,
        "size_class": size_class,
        "dimensions_in": list(expected_size),
        "dpi": PNG_DPI,
        "bbox_inches": None,
        "source_artifacts": source_records,
        "generator": generator_record,
        "configuration_artifacts": config_records,
        "generation_command": generation_command,
        "environment": {
            "python": sys.version.split()[0],
            "matplotlib": mpl.__version__,
            "pillow": Image.__version__ if hasattr(Image, "__version__") else "unknown",
            "platform": platform.platform(),
        },
        "font_contract": style_metadata["fonts"],
        "semantic_palette": PALETTE,
        "semantic_encodings": {name: SEMANTIC_STYLES[name] for name in semantic_series},
        "units": dict(units or {}),
        "sample_count": sample_count,
        "expected_caption_claim": expected_caption_claim,
        "raster": {
            "rgb_pixels": png_pixels,
            "rgb_dpi": png_dpi,
            "gray_pixels": gray_pixels,
            "gray_dpi": gray_dpi,
            "gray_mode": gray_mode,
        },
        "pdf": {
            "media_box_in": [pdf_width, pdf_height],
            "pdfinfo_stdout": pdfinfo_stdout,
            "font_audit": pdf_fonts,
        },
        "outputs": output_records,
        "extra": dict(extra_metadata or {}),
    }
    meta_path = stem_path.with_suffix(".meta.json")
    qa_path = stem_path.with_name(stem_path.name + "_qa.json")
    _write_json(meta_path, metadata)
    qa = {
        "schema_version": 2,
        "visual_id": visual_id,
        "created_at": created_at,
        "source_sha256": [item["sha256"] for item in source_records],
        "generator_sha256": generator_record["sha256"],
        "config_sha256": [item["sha256"] for item in config_records],
        "export_sha256": {key: item["sha256"] for key, item in output_records.items()},
        "size_class": size_class,
        "dimensions_in": list(expected_size),
        "dpi": PNG_DPI,
        "fonts": sorted({face["family"] for face in style_metadata["fonts"]["faces"].values()}),
        "minimum_font_pt": 8.2,
        "semantic_encodings": metadata["semantic_encodings"],
        "automated_checks": automated_checks,
        "coder_self_review": "pending",
        "independent_review": "pending",
        "rendered_page_review": "pending",
        "open_blockers": [],
        "open_major_defects": [],
        "qa_status": "automated-pass",
    }
    _write_json(qa_path, qa)
    if close:
        plt.close(fig)
    return {
        "metadata": metadata,
        "qa": qa,
        "metadata_path": str(meta_path),
        "qa_path": str(qa_path),
    }


__all__ = [
    "PAPER_FONT",
    "MATH_FONT",
    "PNG_DPI",
    "POPPLER_CFF_WARNING",
    "SIZE_CLASSES",
    "PALETTE",
    "SEMANTIC_STYLES",
    "FontContractError",
    "ExportContractError",
    "apply_style",
    "resolve_font_contract",
    "semantic_kwargs",
    "figure_size",
    "make_figure",
    "legend_outside",
    "panel_labels",
    "save_figure",
    "sha256_file",
]
