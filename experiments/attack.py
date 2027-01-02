"""Attack the security engine the way a scammer might, and count what gets through.

Run from the repository root:  python -m experiments.attack

Part 1 disguises the remarks of scams that the plain keyword check can read.
Part 2 splits one large payment into several smaller ones.
Part 3 shows what reports do, both true ones and false ones.

For parts 1 and 2, "before" is the original matching, which only understands plainly written
words. "After" is the current engine. Every number comes from the evaluation
half of the synthetic dataset.
"""

import json
import random
import re
from contextlib import contextmanager
from dataclasses import replace

from engine import config, risk
from experiments.evaluate import RESULTS, interval, load, to_metadata

SEED = 20270102

LEET = str.maketrans({"a": "4", "e": "3", "i": "1", "o": "0", "s": "5"})
CYRILLIC = str.maketrans({
    "a": "а", "c": "с", "e": "е", "i": "і", "o": "о", "p": "р",
    "x": "х", "y": "у",
})


def each_word(change):
    """Apply a change to every word of three or more Latin letters."""
    def attack(text, rng):
        return re.sub(
            r"[A-Za-z]{3,}", lambda match: change(match[0], rng), text
        )
    return attack


def repeat_letter(word, rng):
    place = rng.randrange(len(word))
    return word[:place] + word[place] * 3 + word[place:]


def swap_letters(word, rng):
    if len(word) < 5:
        return word
    place = rng.randrange(1, len(word) - 2)
    return (
        word[:place] + word[place + 1] + word[place] + word[place + 2:]
    )


def drop_vowels(word, rng):
    return word[0] + re.sub("[aeiou]", "", word[1:])


def sound_alike(word, rng):
    for old, new in (("ee", "ea"), ("x", "ks"), ("c", "k"), ("y", "ie")):
        word = word.replace(old, new)
    return word


# The engine was improved with these tricks in mind.
KNOWN_ATTACKS = {
    "number for letter (l0tt3ry)": each_word(
        lambda word, rng: word.lower().translate(LEET)
    ),
    "dots inside words (f.e.e)": each_word(
        lambda word, rng: ".".join(word)
    ),
    "spaces inside words (f e e)": each_word(
        lambda word, rng: " ".join(word)
    ),
    "invisible characters": each_word(
        lambda word, rng: "\u200b".join(word)
    ),
    "foreign look-alike letters": each_word(
        lambda word, rng: word.lower().translate(CYRILLIC)
    ),
    "repeated letters (feeeee)": each_word(repeat_letter),
    "swapped letters (lotetry)": each_word(swap_letters),
}

# These were chosen before the fix and deliberately not handled by it, so
# they show what a scammer could still do.
UNSEEN_ATTACKS = {
    "missing vowels (lttry)": each_word(drop_vowels),
    "sound-alike spelling (fea)": each_word(sound_alike),
    "harmless remark (personal)": lambda text, rng: "personal",
    "empty remark": lambda text, rng: "",
}


@contextmanager
def plain_matching():
    """Switch the engine back to the original keyword matching."""
    original = risk.matching_categories

    def plain(remarks):
        text = risk.normalise_text(remarks)
        return [
            category
            for category, rule in config.KEYWORD_RULES.items()
            if any(risk.contains_keyword(text, k) for k in rule["keywords"])
        ]

    risk.matching_categories = plain
    try:
        yield
    finally:
        risk.matching_categories = original


def attack_remarks(rows, attack):
    """Count targeted scams that still receive a warning."""
    rng = random.Random(SEED)
    warned = delayed = 0

    for row in rows:
        metadata = replace(
            to_metadata(row), remarks=attack(row["remarks"], rng)
        )
        score = risk.assess_transaction(metadata).score
        warned += score >= config.WARNING_THRESHOLD
        delayed += score >= config.DELAY_THRESHOLD

    return {
        "payments": len(rows),
        "warned": warned,
        "warned_95ci": interval(warned, len(rows)),
        "delayed": delayed,
    }


def split_payment(row, parts, linked):
    """Send one payment in equal parts, a few minutes apart.

    Returns True if any part receives a warning. Parts sent before the first
    warning have already left the wallet. "linked" says whether the engine
    adds up the recent payments to the same new recipient.
    """
    metadata = to_metadata(row)
    part = metadata.amount_minor // parts

    for sent in range(parts):
        assessment = risk.assess_transaction(replace(
            metadata,
            amount_minor=part,
            first_time_recipient=metadata.first_time_recipient and sent == 0,
            outgoing_count_60m=metadata.outgoing_count_60m + sent,
            outgoing_count_30d=metadata.outgoing_count_30d + sent,
            outgoing_total_30d_minor=(
                metadata.outgoing_total_30d_minor + part * sent
            ),
            new_recipient_total_24h_minor=(
                part * sent
                if linked and metadata.first_time_recipient
                else 0
            ),
        ))
        if assessment.score >= config.WARNING_THRESHOLD:
            return True, sent / parts

    return False, 1.0


def attack_by_splitting(rows, parts, linked):
    results = [split_payment(row, parts, linked) for row in rows]
    return {
        "payments": len(rows),
        "warned": sum(warned for warned, _ in results),
        "average_share_sent_before_warning": round(
            sum(share for _, share in results) / len(rows), 3
        ),
    }


def main():
    scams = [row for row in load("evaluation") if row["label"] == "scam"]

    # Only Latin-letter remarks with a readable scam word can be disguised.
    with plain_matching():
        targets = [
            row for row in scams
            if re.search("[A-Za-z]", row["remarks"])
            and any(
                finding.rule_id.startswith("R5")
                for finding in risk.assess_transaction(
                    to_metadata(row)
                ).findings
            )
        ]

    attacks = {
        "no disguise": ("reference", lambda text, rng: text),
        **{name: ("known", run) for name, run in KNOWN_ATTACKS.items()},
        **{name: ("unseen", run) for name, run in UNSEEN_ATTACKS.items()},
    }
    report = {"seed": SEED, "disguised_remarks": {}, "split_payments": {}}

    print(f"Disguised remarks: {len(targets)} scams, warned before -> after")
    for name, (kind, attack) in attacks.items():
        with plain_matching():
            before = attack_remarks(targets, attack)
        after = attack_remarks(targets, attack)
        report["disguised_remarks"][name] = {
            "kind": kind, "before": before, "after": after,
        }
        print(f"  {kind:10}{name:32}{before['warned']:3} -> "
              f"{after['warned']:3}   delayed {before['delayed']:3} -> "
              f"{after['delayed']:3}")

    # Splitting is an attempt to hide an unusually large amount.
    large = [
        row for row in scams
        if any(
            finding.rule_id == "R3"
            for finding in risk.assess_transaction(to_metadata(row)).findings
        )
    ]
    print(f"Split payments: {len(large)} large scams")
    for parts in (1, 2, 3, 5):
        before = attack_by_splitting(large, parts, linked=False)
        after = attack_by_splitting(large, parts, linked=True)
        report["split_payments"][str(parts)] = {
            "before": before, "after": after,
        }
        print(f"  {parts} part(s): warned {before['warned']} -> "
              f"{after['warned']}, share already sent "
              f"{before['average_share_sent_before_warning']:.0%} -> "
              f"{after['average_share_sent_before_warning']:.0%}")

    # A true report helps the next victim. A false one harms honest users.
    genuine = [r for r in load("evaluation") if r["label"] == "genuine"]
    report["reports"] = {}
    print("Recipient reported by other users")
    for name, rows in (("scam", scams), ("genuine", genuine)):
        for count in (0, 1, 2):
            scores = [
                risk.assess_transaction(
                    replace(to_metadata(row), recipient_reports=count)
                ).score
                for row in rows
            ]
            result = {
                "payments": len(rows),
                "warned": sum(s >= config.WARNING_THRESHOLD for s in scores),
                "delayed": sum(s >= config.DELAY_THRESHOLD for s in scores),
            }
            report["reports"][f"{name}, {count} report(s)"] = result
            print(f"  {name:8} {count} report(s): warned "
                  f"{result['warned']}/{len(rows)}, delayed "
                  f"{result['delayed']}/{len(rows)}")

    (RESULTS / "attack_metrics.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
