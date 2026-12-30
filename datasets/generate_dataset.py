"""Build the synthetic evaluation dataset from remarks_pool.tsv.

Run from the repository root:  python -m datasets.generate_dataset

Every payment is made up. The remarks were written by hand from published
fraud types. The numbers (account age, amount, history) are drawn at random
from the assumptions below, which are explained in docs/evaluation/dataset.md.
"""

import csv
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POOL_PATH = ROOT / "remarks_pool.tsv"
SEED = 20261230

OUTPUTS = {
    "development": ROOT / "development" / "payments.csv",
    "evaluation": ROOT / "evaluation" / "payments.csv",
}

# (probability, youngest age in days, oldest age in days)
# Scam: FIU-Nepal 2024, section 3.3. Of 145 suspicious accounts, 49% were
# reported within 90 days of opening and 25% within the next 90-270 days.
SCAM_AGE = ((0.49, 0, 90), (0.25, 91, 270), (0.26, 271, 1500))
# Genuine: an assumption, because no public figure was found.
GENUINE_AGE = ((0.05, 0, 30), (0.10, 31, 90), (0.85, 91, 2000))

# Assumptions: (scam, genuine)
FIRST_TIME = {"scam": 0.85, "genuine": 0.35}
LARGE_AMOUNT = {"scam": 0.40, "genuine": 0.08}
BUSY_HOUR = {"scam": 0.15, "genuine": 0.08}
NO_HISTORY = 0.10


def load_pool():
    with POOL_PATH.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file, delimiter="\t"))


def pick_age(rng, bands):
    weights = [band[0] for band in bands]
    _, low, high = rng.choices(bands, weights=weights)[0]
    return rng.randint(low, high)


def add_metadata(row, rng):
    label = row["label"]
    is_scam = label == "scam"

    count_30d = 0 if rng.random() < NO_HISTORY else rng.randint(1, 25)
    average_npr = min(20000, max(100, round(rng.lognormvariate(7.0, 0.7))))
    count_60m = 0

    if rng.random() < BUSY_HOUR[label]:
        count_30d = max(count_30d, 2)
        count_60m = rng.randint(2, min(4, count_30d))
    elif count_30d and rng.random() < 0.15:
        count_60m = 1

    large = rng.random() < LARGE_AMOUNT[label]
    multiple = rng.uniform(3.2, 10) if large else rng.uniform(0.2, 2.5)

    return {
        **row,
        "amount_npr": max(10, round(average_npr * multiple / 10) * 10),
        "recipient_age_days": pick_age(
            rng, SCAM_AGE if is_scam else GENUINE_AGE
        ),
        "first_time_recipient": int(rng.random() < FIRST_TIME[label]),
        "outgoing_count_60m": count_60m,
        "outgoing_count_30d": count_30d,
        "outgoing_total_30d_npr": average_npr * count_30d,
    }


def build(seed=SEED):
    """Return {split name: rows}. The same seed gives the same dataset."""
    # The split never changes, only the drawn numbers depend on the seed.
    split_rng = random.Random(SEED)
    rng = random.Random(seed)

    groups = defaultdict(list)
    for row in load_pool():
        groups[row["label"], row["category"], row["style"]].append(row)

    splits = {"development": [], "evaluation": []}
    next_split = {"scam": 0, "genuine": 0}
    names = list(splits)

    for key in sorted(groups):
        rows = groups[key]
        split_rng.shuffle(rows)
        for row in rows:
            # Alternate, so both halves get the same mix of categories.
            splits[names[next_split[key[0]] % 2]].append(row)
            next_split[key[0]] += 1

    return {
        name: [
            {"case_id": f"{name[:3]}-{number:03d}", **add_metadata(row, rng)}
            for number, row in enumerate(rows, start=1)
        ]
        for name, rows in splits.items()
    }


def main():
    for name, rows in build().items():
        path = OUTPUTS[name]
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(
                file, fieldnames=list(rows[0]), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
        print(f"{name}: {len(rows)} payments -> {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
