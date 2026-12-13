"""Presentation tokens for the operations console.

Keep these aligned with ``.streamlit/config.toml``. Plotly does not read the
Streamlit theme file, so charts import this map instead of hardcoding navy.
"""

from __future__ import annotations

from pathlib import Path

from sentinel.config import find_project_root

TOKENS: dict[str, str] = {
    "background": "#0B1120",
    "sidebar": "#111827",
    "surface": "#1E293B",
    "accent": "#38BDF8",
    "accent_muted": "#7DD3FC",
    "primary": "#0369A1",
    "secondary": "#64748B",
    "text": "#F1F5F9",
    "text_muted": "#94A3B8",
    "border": "#334155",
    "grid": "#273041",
    "critical": "#EF4444",
    "high": "#F97316",
    "medium": "#EAB308",
    "low": "#22C55E",
    "on_primary": "#FFFFFF",
}

WEEKDAYS = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")

AA_NORMAL_TEXT = 4.5

PAGE_TITLES = (
    "Executive overview",
    "Alert queue",
    "Investigation workspace",
    "Fraud analytics",
    "Model performance",
    "Synthetic Data Laboratory",
    "Dataset Registry",
    "Training Experiments",
)

PLACEHOLDER_PAGES = (
    "Transactions",
    "Customer intelligence",
    "Risk assessment",
    "Audit log",
    "Reports",
    "Settings",
)


def _srgb_channel(value: int) -> float:
    channel = value / 255.0
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    """WCAG relative luminance for a ``#RRGGBB`` color."""
    color = hex_color.strip().lstrip("#")
    red = int(color[0:2], 16)
    green = int(color[2:4], 16)
    blue = int(color[4:6], 16)
    return (
        0.2126 * _srgb_channel(red)
        + 0.7152 * _srgb_channel(green)
        + 0.0722 * _srgb_channel(blue)
    )


def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG contrast ratio between two ``#RRGGBB`` colors."""
    lighter = max(relative_luminance(foreground), relative_luminance(background))
    darker = min(relative_luminance(foreground), relative_luminance(background))
    return (lighter + 0.05) / (darker + 0.05)


def asset_path(filename: str) -> Path:
    """Return a repo-relative asset under ``docs/assets``."""
    return find_project_root() / "docs" / "assets" / filename


def plotly_layout(title: str) -> dict[str, object]:
    """Shared Plotly chrome that matches the console theme."""
    return {
        "title": {"text": title, "font": {"size": 14, "color": TOKENS["text"]}},
        "paper_bgcolor": TOKENS["background"],
        "plot_bgcolor": TOKENS["background"],
        "font": {"color": TOKENS["text"], "size": 12, "family": "Inter, Segoe UI, sans-serif"},
        "margin": {"l": 60, "r": 40, "t": 48, "b": 40},
        "height": 320,
        "colorway": [
            TOKENS["accent"],
            TOKENS["low"],
            TOKENS["high"],
            TOKENS["critical"],
            TOKENS["text_muted"],
        ],
    }
