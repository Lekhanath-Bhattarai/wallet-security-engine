"""Rule-based risk engine.

The engine is given facts about one payment and returns a score from 0 to
100 with the reason for every point. It never reads the database or changes
a payment, so the same input always gives the same answer.
"""

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache

from engine import config


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# Ways of hiding a scam word from a simple word check. Cyrillic and Greek
# letters can look identical to Latin ones, and digits are used as letters.
LOOKALIKE_LETTERS = str.maketrans(
    "авеіјкмнорсѕтухαεικνορτυχ",
    "abeijkmhopcstyxaeikvoptux",
)
DIGIT_LETTERS = {
    "0": "o", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b",
    "@": "a", "$": "s",
}
# Short words are too easily mistaken for other words to allow typing errors.
MIN_TYPO_LENGTH = 6


@dataclass(frozen=True)
class TransactionMetadata:
    """The facts about a payment that the rules are allowed to use.

    Amounts are in paisa. The checks below reject impossible input, so a
    mistake elsewhere cannot silently produce a low score.
    """

    amount_minor: int
    recipient_age_days: int
    first_time_recipient: bool
    outgoing_count_60m: int
    outgoing_count_30d: int = 0
    outgoing_total_30d_minor: int = 0
    remarks: str = ""
    # Already sent to this recipient, if first paid within the last 24 hours.
    new_recipient_total_24h_minor: int = 0
    # Different users who recently reported this recipient as a scam.
    recipient_reports: int = 0

    def __post_init__(self):
        numeric_fields = {
            "amount_minor": self.amount_minor,
            "recipient_age_days": self.recipient_age_days,
            "outgoing_count_60m": self.outgoing_count_60m,
            "outgoing_count_30d": self.outgoing_count_30d,
            "outgoing_total_30d_minor": self.outgoing_total_30d_minor,
            "new_recipient_total_24h_minor": (
                self.new_recipient_total_24h_minor
            ),
            "recipient_reports": self.recipient_reports,
        }

        for name, value in numeric_fields.items():
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")

        if self.amount_minor == 0:
            raise ValueError("Transaction amount must be positive")

        if type(self.first_time_recipient) is not bool:
            raise ValueError("first_time_recipient must be a boolean")

        if not isinstance(self.remarks, str):
            raise ValueError("Remarks must be a string")

        if self.outgoing_count_60m > self.outgoing_count_30d:
            raise ValueError("Recent transaction counts are inconsistent")

        if self.outgoing_count_30d == 0:
            if self.outgoing_total_30d_minor != 0:
                raise ValueError("Transaction history is inconsistent")

        if self.outgoing_count_30d > 0:
            if self.outgoing_total_30d_minor < self.outgoing_count_30d:
                raise ValueError("Historical transaction total is invalid")


@dataclass(frozen=True)
class RiskFinding:
    """One rule that matched, with the points it added."""

    rule_id: str
    description: str
    points: int


@dataclass(frozen=True)
class RiskAssessment:
    """The final score, its level and the reasons behind it."""

    score: int
    level: RiskLevel
    findings: tuple[RiskFinding, ...]

    @property
    def delay_required(self) -> bool:
        return self.level == RiskLevel.HIGH

    @property
    def delay_seconds(self) -> int:
        if self.delay_required:
            return config.WARNING_DELAY_SECONDS
        return 0


def normalise_text(text: str) -> str:
    """Lower the case and turn punctuation into single spaces.

    Combining marks (category M) are kept because Nepali vowel signs are
    marks, and removing them would change the word.
    """
    text = unicodedata.normalize("NFKC", text).casefold()

    cleaned = "".join(
        character
        if (
            character.isalnum()
            or unicodedata.category(character).startswith("M")
        )
        else " "
        for character in text
    )

    return " ".join(cleaned.split())


def remark_variants(text: str) -> tuple[str, ...]:
    """Return the remarks as written, then with common disguises undone.

    The original is always checked first, so undoing a disguise can only
    add a match and never lose one.
    """
    folded = unicodedata.normalize("NFKC", text).casefold()
    # Category Cf holds invisible characters such as zero-width spaces.
    folded = "".join(
        character for character in folded
        if unicodedata.category(character) != "Cf"
    ).translate(LOOKALIKE_LETTERS)

    variants = [normalise_text(text)]

    # "1" can stand for either "i" or "l", so both are tried.
    for one in "il":
        letters = str.maketrans({**DIGIT_LETTERS, "1": one})
        # Only change words that already contain a Latin letter, so that
        # ordinary numbers such as "500" are left alone.
        undone = " ".join(
            word.translate(letters) if re.search("[a-z]", word) else word
            for word in folded.split()
        )
        # f.e.e -> fee
        undone = re.sub(r"(?<=[a-z])[^\w\s]+(?=[a-z])", "", undone)
        undone = re.sub(r"(?<=[a-z])_+(?=[a-z])", "", undone)
        undone = normalise_text(undone)

        # feeeee -> fee, urgennnt -> urgent
        for kept in (r"\1\1", r"\1"):
            variants.append(re.sub(r"([a-z])\1{2,}", kept, undone))

    return tuple(dict.fromkeys(variants))


def spelled_out_text(text: str) -> str:
    """Join runs of three or more single letters: "f e e" -> "fee"."""
    runs = re.findall(r"(?<!\S)[a-z](?: [a-z]){2,}(?!\S)", text)
    return " ".join(run.replace(" ", "") for run in runs)


def is_typing_error(word: str, keyword: str) -> bool:
    """Accept one missing, extra or swapped letter inside a long word.

    A replaced letter is not accepted: "change" must not match "charge".
    The first and last letters must agree: "custom" must not match "customs".
    """
    if (
        len(keyword) < MIN_TYPO_LENGTH
        or not keyword.isascii()
        or abs(len(word) - len(keyword)) > 1
        or word[:1] != keyword[0]
        or word[-1:] != keyword[-1]
    ):
        return False

    if len(word) == len(keyword):
        wrong = [i for i in range(len(word)) if word[i] != keyword[i]]
        return (
            len(wrong) == 2
            and wrong[1] == wrong[0] + 1
            and word[wrong[0]] == keyword[wrong[1]]
            and word[wrong[1]] == keyword[wrong[0]]
        )

    longer, shorter = sorted((word, keyword), key=len, reverse=True)
    return any(
        longer[:i] + longer[i + 1:] == shorter for i in range(len(longer))
    )


# The keyword list is fixed, so each keyword only needs preparing once.
normalised_keyword = lru_cache(maxsize=None)(normalise_text)


def contains_keyword(text: str, keyword: str) -> bool:
    """Match whole words only, so "coffee" does not match "fee"."""
    keyword = normalised_keyword(keyword)

    if not keyword:
        return False

    return f" {keyword} " in f" {text} "


def matching_categories(remarks: str) -> list[str]:
    """Return the scam categories whose words appear in the remarks."""
    variants = remark_variants(remarks)
    words = {word for text in variants for word in text.split()}
    spelled_out = spelled_out_text(variants[-1])

    def found(keyword):
        keyword = normalised_keyword(keyword)
        return (
            any(contains_keyword(text, keyword) for text in variants)
            or any(is_typing_error(word, keyword) for word in words)
            or keyword.replace(" ", "") in spelled_out
        )

    return [
        category
        for category, rule in config.KEYWORD_RULES.items()
        if any(found(keyword) for keyword in rule["keywords"])
    ]


def assess_transaction(
    metadata: TransactionMetadata,
) -> RiskAssessment:
    """Apply every rule, add the points and choose the risk level."""

    findings: list[RiskFinding] = []

    # R1: Recipient account age
    if metadata.recipient_age_days < config.NEW_ACCOUNT_DAYS:
        findings.append(
            RiskFinding(
                rule_id="R1",
                description="Recipient account is less than 7 days old.",
                points=config.NEW_ACCOUNT_POINTS,
            )
        )
    elif metadata.recipient_age_days <= config.RECENT_ACCOUNT_DAYS:
        findings.append(
            RiskFinding(
                rule_id="R1",
                description="Recipient account was recently created.",
                points=config.RECENT_ACCOUNT_POINTS,
            )
        )
    elif metadata.recipient_age_days <= config.ESTABLISHING_ACCOUNT_DAYS:
        findings.append(
            RiskFinding(
                rule_id="R1",
                description="Recipient account is less than 91 days old.",
                points=config.ESTABLISHING_ACCOUNT_POINTS,
            )
        )

    # R2: First-time recipient
    if metadata.first_time_recipient:
        findings.append(
            RiskFinding(
                rule_id="R2",
                description="This is the first payment to this recipient.",
                points=config.FIRST_RECIPIENT_POINTS,
            )
        )

    # R3: Amount compared with the sender's 30-day average
    if metadata.outgoing_count_30d > 0:

        # Recent payments to the same new recipient are added, so splitting one
        # large payment into small ones does not hide it.
        combined_amount = (
            metadata.amount_minor + metadata.new_recipient_total_24h_minor
        )

        # Integer comparison avoids floating-point rounding.
        if (
            combined_amount * metadata.outgoing_count_30d
            > config.AMOUNT_MULTIPLIER
            * metadata.outgoing_total_30d_minor
        ):
            findings.append(
                RiskFinding(
                    rule_id="R3",
                    description=(
                        "Total sent to this new recipient exceeds three "
                        "times the sender's recent average."
                        if metadata.new_recipient_total_24h_minor
                        else "Payment amount exceeds three times "
                        "the sender's recent average."
                    ),
                    points=config.UNUSUAL_AMOUNT_POINTS,
                )
            )

    # R4: Transaction velocity
    if metadata.outgoing_count_60m >= config.VELOCITY_THRESHOLD:
        findings.append(
            RiskFinding(
                rule_id="R4",
                description="Multiple outgoing payments within 60 minutes.",
                points=config.VELOCITY_POINTS,
            )
        )

    # R5: Payment remarks
    for category in matching_categories(metadata.remarks):
        rule = config.KEYWORD_RULES[category]
        findings.append(
            RiskFinding(
                rule_id=f"R5_{category.upper()}",
                description=rule["description"],
                points=rule["points"],
            )
        )

    # R6: Reports from other users
    if metadata.recipient_reports:
        several = metadata.recipient_reports > 1
        findings.append(
            RiskFinding(
                rule_id="R6",
                description=(
                    "Several users reported this recipient as a scam."
                    if several
                    else "A user reported this recipient as a scam."
                ),
                points=(
                    config.SEVERAL_REPORTS_POINTS
                    if several
                    else config.ONE_REPORT_POINTS
                ),
            )
        )

    score = min(
        sum(finding.points for finding in findings),
        config.MAX_RISK_SCORE,
    )

    if score >= config.DELAY_THRESHOLD:
        level = RiskLevel.HIGH
    elif score >= config.WARNING_THRESHOLD:
        level = RiskLevel.MEDIUM
    else:
        level = RiskLevel.LOW

    return RiskAssessment(
        score=score,
        level=level,
        findings=tuple(findings),
    )
