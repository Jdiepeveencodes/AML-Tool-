"""Overview charts omit ground-truth labels; analytics charts keep them."""

from __future__ import annotations

import pandas as pd

from sentinel.dashboard.charts import (
    daily_confirmed_figure,
    daily_volume_figure,
    model_metric_figure,
)


def test_daily_volume_figure_has_no_confirmed_series() -> None:
    daily = pd.DataFrame({"day": ["2026-01-01", "2026-01-02"], "transactions": [10, 12]})
    figure = daily_volume_figure(daily)
    names = [trace.name for trace in figure.data]
    assert names == ["Transactions"]
    assert "confirmed" not in figure.layout.title.text.lower()


def test_daily_confirmed_figure_keeps_the_simulated_series() -> None:
    daily = pd.DataFrame(
        {
            "day": ["2026-01-01", "2026-01-02"],
            "transactions": [10, 12],
            "confirmed_fraud": [1, 0],
        }
    )
    figure = daily_confirmed_figure(daily)
    names = [trace.name for trace in figure.data]
    assert "Transactions" in names
    assert "Simulated confirmed fraud" in names
    assert "simulated" in figure.layout.title.text.lower()


def test_model_metric_figure_does_not_invent_zero_for_a_missing_stage() -> None:
    comparison = pd.DataFrame(
        {
            "stage": ["before_augmentation"],
            "model": ["logistic_regression"],
            "test_f1": [0.41],
        }
    )
    figure = model_metric_figure(comparison, "test_f1", "Stratified test F1")
    assert figure.layout.yaxis.title.text == "Test F1"
    after = next(trace for trace in figure.data if trace.name == "After augmentation")
    assert len(after.y) == 1
    assert after.y[0] != 0
    assert pd.isna(after.y[0])


def test_model_metric_figure_keeps_a_measured_zero() -> None:
    comparison = pd.DataFrame(
        {
            "stage": ["before_augmentation", "after_augmentation"],
            "model": ["majority_class", "majority_class"],
            "test_f1": [0.0, 0.0],
        }
    )
    figure = model_metric_figure(comparison, "test_f1", "Stratified test F1")
    before = next(trace for trace in figure.data if trace.name == "Before augmentation")
    assert before.y[0] == 0.0
    assert not pd.isna(before.y[0])
