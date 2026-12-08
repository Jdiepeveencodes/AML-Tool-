"""Exploratory analysis on a generated test book."""

from __future__ import annotations

import json
from pathlib import Path

from tests.conftest import settings_for

from sentinel.analysis.explore import run_exploration
from sentinel.data.generate import generate_book


def test_generated_book_has_imbalance_typologies_and_charts(
    project_root: Path, tmp_path: Path
) -> None:
    settings = settings_for(project_root, tmp_path)
    generate_book(settings, write_csv=False)
    output = tmp_path / "eda"
    report = run_exploration(settings, output)

    assert report.transaction_count == 500
    assert report.legitimate == 460
    assert report.confirmed_fraud == 24
    assert report.suspected_activity == 16
    assert report.binary_population == 484
    assert report.confirmed_share_of_binary_percent == "4.96"
    assert all(item.passed for item in report.quality)
    assert {item.typology for item in report.typologies if item.count > 0} == {
        item.typology for item in report.typologies
    }
    assert all(item.count > 0 for item in report.typologies)

    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    assert "full_name" not in json.dumps(summary)
    html = (output / "eda.html").read_text(encoding="utf-8")
    assert "Confirmed fraud 24" in html
    assert "4.96%" in html
    assert "555-010-" not in html
    assert "@sentinel-community.test" not in html
    assert "Example Avenue" not in html
