"""Label-role rules that keep suspicion out of the binary dataset."""

from __future__ import annotations

import pandas as pd

from sentinel.data.labels import binary_classification_labels


def test_suspected_activity_is_excluded_from_binary_labels() -> None:
    labels = pd.DataFrame(
        [
            {"label_role": "legitimate", "suspicion_type": "none", "is_confirmed_fraud": 0},
            {"label_role": "confirmed_fraud", "suspicion_type": "none", "is_confirmed_fraud": 1},
            {
                "label_role": "suspected_activity",
                "suspicion_type": "suspected_money_mule",
                "is_confirmed_fraud": 0,
            },
        ]
    )
    binary = binary_classification_labels(labels)
    assert set(binary["label_role"]) == {"legitimate", "confirmed_fraud"}
    assert "suspected_money_mule" not in set(binary["suspicion_type"])
    assert int(binary["is_confirmed_fraud"].sum()) == 1
