from datasets.generate_dataset import OUTPUTS, build
from experiments import baseline_config
from experiments.evaluate import interval, load, measure, use_config
from engine import config, risk


def test_dataset_files_match_generator():
    for split, rows in build().items():
        expected = [
            {key: str(value) for key, value in row.items()}
            for row in rows
        ]

        assert load(split) == expected


def test_splits_are_balanced_and_separate():
    splits = {name: load(name) for name in OUTPUTS}

    for rows in splits.values():
        labels = [row["label"] for row in rows]
        assert labels.count("scam") == labels.count("genuine") == 60

    shared = {r["remarks"] for r in splits["development"]} & {
        r["remarks"] for r in splits["evaluation"]
    }

    # "payment" appears once as a scam and once as a genuine remark.
    assert shared <= {"payment"}


def test_measure_counts():
    rows = [{"label": "scam"}] * 4 + [{"label": "genuine"}] * 5
    result = measure(
        rows, [True, True, True, False] + [True] + [False] * 4
    )

    assert result["recall"] == 0.75
    assert result["false_alarm_rate"] == 0.2


def test_wilson_interval_known_value():
    assert interval(50, 100) == [0.404, 0.596]


def test_config_is_restored():
    with use_config(baseline_config):
        assert risk.config is baseline_config

    assert risk.config is config


def test_plain_matching_is_switched_back():
    from experiments.attack import plain_matching

    with plain_matching():
        assert risk.matching_categories("l0ttery") == []
        assert risk.matching_categories("lottery") == ["prize"]

    assert risk.matching_categories("l0ttery") == ["prize"]
