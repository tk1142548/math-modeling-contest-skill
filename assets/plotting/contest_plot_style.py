"""Shared plotting style for contest papers.

Import this module from each figure script, call ``apply_style()``, and export
with ``save_figure``. The helper locates TeX Gyre Termes from TeX Live when it
is not installed as a system font so chart typography can match the paper.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
from typing import Iterable

import matplotlib as mpl
from matplotlib import font_manager
import matplotlib.pyplot as plt


PALETTE = {
    "navy": "#264653",
    "teal": "#2A9D8F",
    "gold": "#E9C46A",
    "orange": "#F4A261",
    "coral": "#E76F51",
    "blue": "#0072B2",
    "sky": "#56B4E9",
    "purple": "#8F63A8",
    "gray": "#7A7A7A",
    "light_gray": "#D9DEE3",
}

SERIES_COLORS = [
    PALETTE["navy"],
    PALETTE["teal"],
    PALETTE["orange"],
    PALETTE["coral"],
    PALETTE["blue"],
    PALETTE["purple"],
]

LINE_STYLES = ["-", "--", "-.", ":"]
MARKERS = ["o", "s", "^", "D", "P", "X"]

FIG_SINGLE = (3.25, 2.45)
FIG_FULL = (6.75, 3.35)
FIG_TALL = (6.75, 4.8)


def _register_tex_gyre_termes() -> list[str]:
    """Register TeX Gyre Termes font files and return registered paths."""
    registered: list[str] = []
    executable = shutil.which("kpsewhich")
    if not executable:
        return registered
    for filename in (
        "texgyretermes-regular.otf",
        "texgyretermes-bold.otf",
        "texgyretermes-italic.otf",
        "texgyretermes-bolditalic.otf",
    ):
        result = subprocess.run(
            [executable, filename],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        candidate = Path(result.stdout.strip())
        if result.returncode == 0 and candidate.is_file():
            font_manager.fontManager.addfont(candidate)
            registered.append(str(candidate))
    return registered


def apply_style() -> dict:
    """Apply the locked paper style and return auditable style metadata."""
    registered = _register_tex_gyre_termes()
    resolved = font_manager.findfont(
        font_manager.FontProperties(family="TeX Gyre Termes"),
        fallback_to_default=True,
    )
    resolved_name = font_manager.FontProperties(fname=resolved).get_name()
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["TeX Gyre Termes", "Times New Roman", "STIX Two Text", "DejaVu Serif"],
            "mathtext.fontset": "stix",
            "font.size": 9.2,
            "axes.titlesize": 10.2,
            "axes.titleweight": "semibold",
            "axes.labelsize": 9.2,
            "axes.labelcolor": "#263238",
            "axes.edgecolor": "#5F6B73",
            "axes.linewidth": 0.75,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.axisbelow": True,
            "axes.grid": True,
            "grid.alpha": 0.18,
            "grid.color": "#7A8790",
            "grid.linewidth": 0.55,
            "grid.linestyle": "-",
            "xtick.labelsize": 8.3,
            "ytick.labelsize": 8.3,
            "xtick.color": "#37474F",
            "ytick.color": "#37474F",
            "legend.fontsize": 8.0,
            "legend.frameon": False,
            "lines.linewidth": 1.8,
            "lines.markersize": 4.5,
            "figure.dpi": 150,
            "savefig.dpi": 320,
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.04,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        }
    )
    return {
        "requested_font": "TeX Gyre Termes",
        "resolved_font": resolved_name,
        "resolved_font_path": resolved,
        "registered_tex_fonts": registered,
        "palette": "Ocean Dusk plus colorblind-safe blue and purple",
        "pdf_fonttype": 42,
        "png_dpi": 320,
    }


def legend_outside(ax, *, ncol: int = 1, side: str = "right"):
    """Place a legend outside the data rectangle to prevent data occlusion."""
    if side == "top":
        return ax.legend(
            loc="lower center",
            bbox_to_anchor=(0.5, 1.01),
            ncol=ncol,
            borderaxespad=0.0,
        )
    return ax.legend(
        loc="upper left",
        bbox_to_anchor=(1.01, 1.0),
        ncol=ncol,
        borderaxespad=0.0,
    )


def panel_labels(axes: Iterable, labels: str = "abcdefghijklmnopqrstuvwxyz") -> None:
    """Add consistent panel labels to a sequence of axes."""
    for label, ax in zip(labels, axes):
        ax.text(
            -0.12,
            1.04,
            f"({label})",
            transform=ax.transAxes,
            fontsize=10,
            fontweight="bold",
            va="bottom",
            ha="left",
        )


def save_figure(
    fig,
    stem: str | Path,
    *,
    style_metadata: dict,
    qa_metadata: dict | None = None,
    close: bool = True,
) -> dict:
    """Export vector/raster copies and write a reproducibility QA sidecar."""
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    fig.canvas.draw()
    pdf_path = stem.with_suffix(".pdf")
    png_path = stem.with_suffix(".png")
    fig.savefig(pdf_path)
    fig.savefig(png_path, dpi=320)
    payload = {
        "pdf": pdf_path.name,
        "png": png_path.name,
        "figure_size_inches": [round(value, 4) for value in fig.get_size_inches()],
        "style": style_metadata,
        "qa": qa_metadata or {},
    }
    sidecar = stem.with_name(stem.name + "-qa.json")
    sidecar.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if close:
        plt.close(fig)
    return payload
