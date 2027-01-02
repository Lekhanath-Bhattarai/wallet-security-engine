"""Measure the risk engine on the synthetic dataset.

Run from the repository root:
    python -m experiments.evaluate development
    python -m experiments.evaluate evaluation
"""

import csv
import hashlib
import json
import statistics
import sys
from contextlib import contextmanager
from math import sqrt
from pathlib import Path

from datasets.generate_dataset import OUTPUTS, build
from engine import config as current_config
from engine import risk
from experiments import baseline_config

RESULTS = Path(__file__).resolve().parents[1] / "results"
REDRAWS = 200

# Kathmandu Valley complaints by type (Annapurna Express, Valley Crime
# Investigation Office). "impersonation" uses the hacked-account count.
POLICE_MIX = {
    "job": 346,
    "advert": 215,
    "parcel": 111,
    "lottery": 26,
    "impersonation": 25,
}


@contextmanager
def use_config(config):
    original = risk.config
    risk.config = config
    try:
        yield
    finally:
        risk.config = original


def load(split):
    with OUTPUTS[split].open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def dataset_hash(split):
    text = OUTPUTS[split].read_text(encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def to_metadata(row):
    return risk.TransactionMetadata(
        amount_minor=int(row["amount_npr"]) * 100,
        recipient_age_days=int(row["recipient_age_days"]),
        first_time_recipient=bool(int(row["first_time_recipient"])),
        outgoing_count_60m=int(row["outgoing_count_60m"]),
        outgoing_count_30d=int(row["outgoing_count_30d"]),
        outgoing_total_30d_minor=int(row["outgoing_total_30d_npr"]) * 100,
        remarks=row["remarks"],
    )


def assess(row):
    return risk.assess_transaction(to_metadata(row))


def points(assessment, keep=lambda rule_id: True):
    total = sum(f.points for f in assessment.findings if keep(f.rule_id))
    return min(total, 100)


def interval(hits, total):
    """95% Wilson interval, suitable for small samples."""
    z, p = 1.96, hits / total
    centre = p + z * z / (2 * total)
    margin = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return [
        round(max(0, (centre - margin) / scale), 3),
        round(min(1, (centre + margin) / scale), 3),
    ]


def measure(rows, flagged):
    scam = [f for r, f in zip(rows, flagged) if r["label"] == "scam"]
    good = [f for r, f in zip(rows, flagged) if r["label"] == "genuine"]
    caught, false_alarms = sum(scam), sum(good)
    return {
        "scams_caught": caught,
        "scams": len(scam),
        "recall": round(caught / len(scam), 3),
        "recall_95ci": interval(caught, len(scam)),
        "false_alarms": false_alarms,
        "genuine": len(good),
        "false_alarm_rate": round(false_alarms / len(good), 3),
        "false_alarm_95ci": interval(false_alarms, len(good)),
    }


def group_rates(rows, flagged, field):
    result = {}
    for label in ("scam", "genuine"):
        for value in sorted({r[field] for r in rows if r["label"] == label}):
            hits = [
                f for r, f in zip(rows, flagged)
                if r["label"] == label and r[field] == value
            ]
            result[f"{label}/{value}"] = [sum(hits), len(hits)]
    return result


def evaluate(rows, config):
    warn, delay = config.WARNING_THRESHOLD, config.DELAY_THRESHOLD

    with use_config(config):
        assessed = [assess(row) for row in rows]

    def variant(keep, threshold=warn):
        return measure(rows, [points(a, keep) >= threshold for a in assessed])

    warned = [a.score >= warn for a in assessed]
    by_type = group_rates(rows, warned, "category")

    return {
        "warning_or_higher": measure(rows, warned),
        "mandatory_delay": measure(rows, [a.score >= delay for a in assessed]),
        "warning_recall_weighted_by_police_mix": round(
            sum(
                weight * by_type[f"scam/{name}"][0] / by_type[f"scam/{name}"][1]
                for name, weight in POLICE_MIX.items()
            ) / sum(POLICE_MIX.values()),
            3,
        ),
        "comparisons_at_warning": {
            "keywords only (any match)": measure(
                rows,
                [
                    any(f.rule_id.startswith("R5") for f in a.findings)
                    for a in assessed
                ],
            ),
            "no keywords": variant(lambda r: not r.startswith("R5")),
            "without R1 account age": variant(lambda r: r != "R1"),
            "without R2 first payment": variant(lambda r: r != "R2"),
            "without R3 unusual amount": variant(lambda r: r != "R3"),
            "without R4 velocity": variant(lambda r: r != "R4"),
        },
        "thresholds": {
            str(t): measure(rows, [a.score >= t for a in assessed])
            for t in range(20, 95, 5)
        },
        "by_category": by_type,
        "by_language": group_rates(rows, warned, "language"),
        "by_style": group_rates(rows, warned, "style"),
    }, assessed


def redraw(split, config):
    """Repeat with new random numbers, to see how much depends on luck."""
    recall, alarms = [], []
    with use_config(config):
        for seed in range(REDRAWS):
            rows = build(seed)[split]
            flagged = [
                assess(r).score >= config.WARNING_THRESHOLD for r in rows
            ]
            result = measure(rows, flagged)
            recall.append(result["recall"])
            alarms.append(result["false_alarm_rate"])

    def summary(values):
        cuts = statistics.quantiles(values, n=40)
        return {
            "mean": round(statistics.mean(values), 3),
            "middle_95_percent": [round(cuts[0], 3), round(cuts[-1], 3)],
        }

    return {"recall": summary(recall), "false_alarm_rate": summary(alarms)}


def main(split):
    rows = load(split)
    configs = {"baseline": baseline_config, "current": current_config}
    report = {"split": split, "dataset_sha256": dataset_hash(split)}
    scored = {}

    for name, config in configs.items():
        report[name], scored[name] = evaluate(rows, config)
        report[name]["redraws_at_warning"] = redraw(split, config)

    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{split}_metrics.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    with (RESULTS / f"{split}_cases.csv").open(
        "w", encoding="utf-8", newline=""
    ) as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow([
            "case_id", "label", "category", "style", "language", "remarks",
            "baseline_score", "current_score", "current_rules",
        ])
        for row, old, new in zip(rows, scored["baseline"], scored["current"]):
            writer.writerow([
                row["case_id"], row["label"], row["category"], row["style"],
                row["language"], row["remarks"], old.score, new.score,
                " ".join(f.rule_id for f in new.findings),
            ])

    print(f"{split}: {len(rows)} payments")
    for name in configs:
        for level in ("warning_or_higher", "mandatory_delay"):
            m = report[name][level]
            print(
                f"  {name:9}{level:19}"
                f"caught {m['scams_caught']}/{m['scams']} ({m['recall']:.1%})"
                f"  false alarms {m['false_alarms']}/{m['genuine']}"
                f" ({m['false_alarm_rate']:.1%})"
            )


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in OUTPUTS:
        raise SystemExit("Usage: python -m experiments.evaluate "
                         "development|evaluation")
    main(sys.argv[1])
