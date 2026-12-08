"""End-to-end checks for the small synthetic profile."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from tests.conftest import settings_for

from sentinel.data.generate import generate_book


def test_small_profile_is_reproducible_and_exports_csv(project_root: Path, tmp_path: Path) -> None:
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    first = generate_book(settings_for(project_root, first_dir))
    second = generate_book(settings_for(project_root, second_dir))

    assert first.report.ok
    assert second.report.ok
    assert (first_dir / "csv" / "transactions.csv").is_file()
    assert (first_dir / "csv" / "fraud_labels.csv").is_file()
    assert (first_dir / "csv" / "cases.csv").is_file()

    left_tx = pd.read_csv(first_dir / "csv" / "transactions.csv")
    right_tx = pd.read_csv(second_dir / "csv" / "transactions.csv")
    left_labels = pd.read_csv(first_dir / "csv" / "fraud_labels.csv")
    right_labels = pd.read_csv(second_dir / "csv" / "fraud_labels.csv")
    pd.testing.assert_frame_equal(left_tx, right_tx)
    pd.testing.assert_frame_equal(left_labels, right_labels)

    assert len(left_tx) == 500
    assert int(left_labels["is_confirmed_fraud"].sum()) == 24
    assert int((left_labels["label_role"] == "legitimate").sum()) == 460
    assert int((left_labels["label_role"] == "suspected_activity").sum()) == 16
    assert "label_role" not in left_tx.columns
    assert "is_confirmed_fraud" not in left_tx.columns
    assert set(left_tx["currency"]) == {"USD"}
    assert left_tx["transaction_id"].is_unique
    assert left_labels["transaction_id"].is_unique

    cases = pd.read_csv(first_dir / "csv" / "cases.csv")
    alerts = pd.read_csv(first_dir / "csv" / "alerts.csv")
    training = pd.read_csv(first_dir / "csv" / "synthetic_training_records.csv")
    assert cases.empty
    assert alerts.empty
    assert training.empty

    merged = left_tx.merge(left_labels[["transaction_id", "label_role"]], on="transaction_id")
    fraud_times = pd.to_datetime(merged.loc[merged["label_role"] == "confirmed_fraud", "timestamp"])
    legit_times = pd.to_datetime(merged.loc[merged["label_role"] == "legitimate", "timestamp"])
    assert fraud_times.nunique() > 1
    assert fraud_times.min() < legit_times.max()
    assert fraud_times.max() > legit_times.min()
    payroll = left_tx[left_tx["transaction_type"] == "ach_credit"]
    assert int(payroll.groupby("account_id").size().min()) >= 2
    missing_device = merged[merged["device_id"].isna()]
    assert {"legitimate", "confirmed_fraud"} <= set(missing_device["label_role"])
