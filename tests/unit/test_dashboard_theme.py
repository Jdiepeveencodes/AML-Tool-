"""Console theme tokens stay aligned with the Streamlit config."""

from __future__ import annotations

from pathlib import Path

from sentinel.dashboard.theme import (
    AA_NORMAL_TEXT,
    PAGE_TITLES,
    PLACEHOLDER_PAGES,
    TOKENS,
    asset_path,
    contrast_ratio,
    plotly_layout,
)


def test_theme_tokens_match_the_approved_palette() -> None:
    assert TOKENS["background"] == "#0B1120"
    assert TOKENS["accent"] == "#38BDF8"
    assert TOKENS["primary"] == "#0369A1"
    assert TOKENS["text"] == "#F1F5F9"
    layout = plotly_layout("Daily activity")
    assert layout["paper_bgcolor"] == TOKENS["background"]
    assert layout["title"]["text"] == "Daily activity"


def test_console_keeps_five_pages_and_no_placeholders() -> None:
    source = Path("dashboard/app.py").read_text(encoding="utf-8")
    config = Path(".streamlit/config.toml").read_text(encoding="utf-8")
    for title in PAGE_TITLES:
        assert title in source
    assert "st.navigation" in source
    assert 'st.switch_page("investigations")' not in source
    assert "st.switch_page(investigation)" in source
    assert "_pending_alert_id" in source
    assert "Workspace" in source
    assert "Intelligence" in source
    assert "toolbarMode" in config
    assert 'toolbarMode = "minimal"' in config
    assert TOKENS["accent"] in config
    assert TOKENS["primary"] in config
    assert contrast_ratio(TOKENS["text"], TOKENS["background"]) >= AA_NORMAL_TEXT
    assert contrast_ratio(TOKENS["text_muted"], TOKENS["background"]) >= AA_NORMAL_TEXT
    assert contrast_ratio(TOKENS["accent"], TOKENS["background"]) >= AA_NORMAL_TEXT
    assert contrast_ratio(TOKENS["text"], TOKENS["surface"]) >= AA_NORMAL_TEXT
    assert contrast_ratio(TOKENS["text"], TOKENS["sidebar"]) >= AA_NORMAL_TEXT
    assert contrast_ratio(TOKENS["on_primary"], TOKENS["primary"]) >= AA_NORMAL_TEXT
    for name in PLACEHOLDER_PAGES:
        assert f'title="{name}"' not in source
        assert f'title="{name.lower()}"' not in source
    mark = asset_path("sentinel_icon.png")
    assert mark.name == "sentinel_icon.png"
    assert "docs" in mark.parts
    assert "assets" in mark.parts
