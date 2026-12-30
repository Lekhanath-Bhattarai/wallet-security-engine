
import unicodedata
from dataclasses import dataclass
from enum import StrEnum

from engine import config


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True)
class TransactionMetadata:
    amount_minor: int
    recipient_age_days: int
    first_time_recipient: bool
    outgoing_count_60m: int
    outgoing_count_30d: int = 0
    outgoing_total_30d_minor: int = 0
    remarks: str = ""

    def __post_init__(self):
        numeric_fields = {
            "amount_minor": self.amount_minor,
            "recipient_age_days": self.recipient_age_days,
            "outgoing_count_60m": self.outgoing_count_60m,
            "outgoing_count_30d": self.outgoing_count_30d,
            "outgoing_total_30d_minor": self.outgoing_total_30d_minor,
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
    rule_id: str
    description: str
    points: int


@dataclass(frozen=True)
class RiskAssessment:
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


def contains_keyword(text: str, keyword: str) -> bool:
    normalised_keyword = normalise_text(keyword)

    if not normalised_keyword:
        return False

    return f" {normalised_keyword} " in f" {text} "


def assess_transaction(
    metadata: TransactionMetadata,
) -> RiskAssessment:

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

        # Integer comparison avoids floating-point rounding.
        if (
            metadata.amount_minor * metadata.outgoing_count_30d
            > config.AMOUNT_MULTIPLIER
            * metadata.outgoing_total_30d_minor
        ):
            findings.append(
                RiskFinding(
                    rule_id="R3",
                    description=(
                        "Payment amount exceeds three times "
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
    normalised_remarks = normalise_text(metadata.remarks)

    for category, rule in config.KEYWORD_RULES.items():
        if any(
            contains_keyword(normalised_remarks, keyword)
            for keyword in rule["keywords"]
        ):
            findings.append(
                RiskFinding(
                    rule_id=f"R5_{category.upper()}",
                    description=rule["description"],
                    points=rule["points"],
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
