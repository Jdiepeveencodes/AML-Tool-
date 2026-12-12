"""Phase 6 portfolio notebook and demonstration artifacts."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK = ROOT / "notebooks" / "sentinel_coursera_portfolio.ipynb"
REPORT = ROOT / "docs" / "investigation_model_evaluation_report.md"
SCREEN_DIR = ROOT / "docs" / "screenshots"


def test_coursera_notebook_is_executed_with_required_sections() -> None:
    assert NOTEBOOK.is_file()
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    sources = [
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
    ]
    joined = "\n".join(sources)
    assert "Exploratory analysis" in joined
    assert "2,000" in joined or "2000" in joined
    assert "Anomaly detection and classification" in joined
    assert "Visualization" in joined
    assert "Findings" in joined
    code_cells = [cell for cell in notebook["cells"] if cell.get("cell_type") == "code"]
    outputs = [cell.get("outputs", []) for cell in code_cells]
    assert any(block for block in outputs)
    blob = NOTEBOOK.read_text(encoding="utf-8")
    assert "100000" in blob or "100,000" in blob
    assert "93" in blob
    assert not re.search(r"@sentinel-community\.test", blob)
    assert "555-010" not in blob


def test_phase_6d_portfolio_docs_use_measured_figures_and_omit_contacts() -> None:
    identity = (ROOT / "docs" / "portfolio" / "repository_identity.md").read_text(encoding="utf-8")
    studies = (ROOT / "docs" / "portfolio" / "case_studies.md").read_text(encoding="utf-8")
    script = (ROOT / "docs" / "portfolio" / "demo_script.md").read_text(encoding="utf-8")
    notes = (ROOT / "docs" / "release" / "release_notes.md").read_text(encoding="utf-8")
    assert "sentinel-financial-crime-intelligence" in identity
    assert "not renamed" in identity.lower() or "was not renamed" in identity.lower()
    assert "93" in studies
    assert "19,200" in studies
    assert "760,000" in studies
    assert "0.4394" in script
    assert "100,000" in script
    assert "no github release was created" in notes.lower()
    assert "555-010" not in studies
    assert "555-010" not in script
    for text in (studies, script):
        assert "@sentinel-community.test" not in text
        assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)


def test_phase_6d1_launch_package_stays_unposted() -> None:
    folder = ROOT / "docs" / "portfolio"
    fact = (folder / "fact_sheet.md").read_text(encoding="utf-8")
    posts = (folder / "linkedin_announcements.md").read_text(encoding="utf-8")
    featured = (folder / "linkedin_featured.md").read_text(encoding="utf-8")
    resume = (folder / "resume_entries.md").read_text(encoding="utf-8")
    site = (folder / "website_content.md").read_text(encoding="utf-8")
    interview = (folder / "interview_guide.md").read_text(encoding="utf-8")
    package = (folder / "launch_package.md").read_text(encoding="utf-8")
    assert "100,000" in fact
    assert "0.94" in fact
    assert "93" in fact
    assert "not a production" in fact.lower()
    assert "do not post" in posts.lower()
    assert "do not post" in package.lower()
    assert "trycloudflare" not in posts.lower()
    assert "leave blank" in featured.lower()
    for text in (fact, posts, featured, resume, site, interview, package):
        assert "555-010" not in text
        assert "@sentinel-community.test" not in text
        assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)


def test_phase_6e_notebook_is_executed_and_not_submitted() -> None:
    package = (ROOT / "docs" / "portfolio" / "coursera_submission.md").read_text(encoding="utf-8")
    launch = (ROOT / "docs" / "portfolio" / "launch_package.md").read_text(encoding="utf-8")
    notebook_path = ROOT / "notebooks" / "coursera_fraud_detection_workflow.ipynb"
    notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
    sources = ["".join(cell.get("source", [])) for cell in notebook["cells"]]
    joined = "\n".join(sources)
    assert "Exploratory analysis" in joined
    assert "2,000" in joined or "2000" in joined
    assert "Anomaly detection and classification" in joined
    assert "Visualization" in joined
    assert "Findings" in joined
    assert "was not submitted" in joined.lower() or "not submitted" in package.lower()
    code_cells = [cell for cell in notebook["cells"] if cell.get("cell_type") == "code"]
    assert code_cells
    assert all(cell.get("outputs") for cell in code_cells)
    blob = json.dumps(notebook)
    assert "93" in blob
    assert "100,000" in blob or "100000" in blob
    assert "do not submit" in package.lower()
    assert "1,750" in package or "1750" in package
    assert "canceled" in launch.lower()
    for text in (package, launch, joined):
        assert "@sentinel-community.test" not in text
        assert "555-010" not in text


def test_evaluation_report_and_screenshots_avoid_pii() -> None:
    assert REPORT.is_file()
    report = REPORT.read_text(encoding="utf-8")
    assert "100,000" in report
    assert "2,000" in report
    assert "93" in report
    assert "random forest" in report.lower()
    assert "logistic regression" in report.lower()
    assert "disposition" in report.lower()
    assert "@sentinel-community.test" not in report
    screens = sorted(SCREEN_DIR.glob("*.png"))
    assert len(screens) >= 5
    for path in screens:
        assert path.stat().st_size > 1_000
