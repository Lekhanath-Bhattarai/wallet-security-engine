
from dataclasses import replace

import pytest

from engine.risk import (
    RiskLevel,
    TransactionMetadata,
    assess_transaction,
)


@pytest.fixture
def normal_transaction():
    return TransactionMetadata(
        amount_minor=100_000,
        recipient_age_days=365,
        first_time_recipient=False,
        outgoing_count_60m=0,
        outgoing_count_30d=10,
        outgoing_total_30d_minor=1_000_000,
        remarks="Lunch payment",
    )


def test_normal_transaction(normal_transaction):
    result = assess_transaction(normal_transaction)

    assert result.score == 0
    assert result.level == RiskLevel.LOW
    assert result.delay_required is False
    assert result.delay_seconds == 0


@pytest.mark.parametrize(
    "age, expected_score",
    [
        (0, 40),
        (6, 40),
        (7, 20),
        (30, 20),
        (31, 10),
        (90, 10),
        (91, 0),
    ],
)
def test_recipient_account_age(
    normal_transaction, age, expected_score
):
    result = assess_transaction(
        replace(normal_transaction, recipient_age_days=age)
    )

    assert result.score == expected_score


def test_first_time_recipient(normal_transaction):
    result = assess_transaction(
        replace(normal_transaction, first_time_recipient=True)
    )

    assert result.score == 15


def test_unusual_amount(normal_transaction):
    result = assess_transaction(
        replace(normal_transaction, amount_minor=400_000)
    )

    assert result.score == 25


def test_exact_amount_threshold(normal_transaction):
    result = assess_transaction(
        replace(normal_transaction, amount_minor=300_000)
    )

    assert result.score == 0


def test_no_transaction_history(normal_transaction):
    result = assess_transaction(
        replace(
            normal_transaction,
            amount_minor=500_000,
            outgoing_count_30d=0,
            outgoing_total_30d_minor=0,
        )
    )

    assert result.score == 0


def test_transaction_velocity(normal_transaction):
    result = assess_transaction(
        replace(normal_transaction, outgoing_count_60m=2)
    )

    assert result.score == 20


@pytest.mark.parametrize(
    "remarks, expected_score",
    [
        ("Processing fee", 20),
        ("LOTTERY prize", 25),
        ("Urgent payment", 15),
        ("lottery fee urgent", 60),
        ("शुल्क", 20),
        ("processing fees", 20),
        ("taxes", 20),
        ("शुल्कको", 20),
        ("customs", 25),
        ("parcel fee", 45),
        ("Online job", 25),
        ("जागिरको", 25),
        ("wallet KYC", 25),
        ("room booking", 20),
        ("confidential", 15),
        ("Lunch with friends", 0),
        ("chittha", 25),
        ("तत्काल", 15),
    ],
)
def test_remark_keywords(
    normal_transaction, remarks, expected_score
):
    result = assess_transaction(
        replace(normal_transaction, remarks=remarks)
    )

    assert result.score == expected_score


def test_keyword_category_counted_once(normal_transaction):
    result = assess_transaction(
        replace(
            normal_transaction,
            remarks="fee fee tax processing fee",
        )
    )

    assert result.score == 20


def test_partial_word_not_matched(normal_transaction):
    result = assess_transaction(
        replace(normal_transaction, remarks="Coffee payment")
    )

    assert result.score == 0


def test_medium_risk(normal_transaction):
    result = assess_transaction(
        replace(normal_transaction, recipient_age_days=3)
    )

    assert result.score == 40
    assert result.level == RiskLevel.MEDIUM
    assert result.delay_required is False


def test_high_risk(normal_transaction):
    result = assess_transaction(
        replace(
            normal_transaction,
            recipient_age_days=3,
            first_time_recipient=True,
            remarks="Urgent processing fee",
        )
    )

    assert result.score == 90
    assert result.level == RiskLevel.HIGH
    assert result.delay_required is True
    assert result.delay_seconds == 15


def test_high_risk_boundary(normal_transaction):
    result = assess_transaction(
        replace(
            normal_transaction,
            recipient_age_days=3,
            first_time_recipient=True,
            remarks="Urgent",
        )
    )

    assert result.score == 70
    assert result.level == RiskLevel.HIGH


def test_score_capped_at_100(normal_transaction):
    result = assess_transaction(
        replace(
            normal_transaction,
            recipient_age_days=1,
            first_time_recipient=True,
            amount_minor=500_000,
            outgoing_count_60m=3,
            remarks="Urgent lottery processing fee",
        )
    )

    assert result.score == 100


def test_risk_findings_are_explainable(normal_transaction):
    result = assess_transaction(
        replace(normal_transaction, recipient_age_days=1)
    )

    assert len(result.findings) == 1
    assert result.findings[0].rule_id == "R1"
    assert result.findings[0].description
    assert result.findings[0].points == 40


@pytest.mark.parametrize("amount", [0, -100, 10.5, True])
def test_invalid_amount_rejected(normal_transaction, amount):
    with pytest.raises(ValueError):
        replace(normal_transaction, amount_minor=amount)


def test_inconsistent_history_rejected(normal_transaction):
    with pytest.raises(ValueError):
        replace(
            normal_transaction,
            outgoing_count_30d=0,
            outgoing_total_30d_minor=100_000,
        )


def test_assessment_is_repeatable(normal_transaction):
    first = assess_transaction(normal_transaction)
    second = assess_transaction(normal_transaction)

    assert first == second


@pytest.mark.parametrize(
    "remarks, expected_score",
    [
        ("l0tt3ry", 25),
        ("1ottery", 25),
        ("f.e.e", 20),
        ("f e e", 20),
        ("f_e_e", 20),
        ("lot\u200btery", 25),
        ("l\u043ettery", 25),
        ("LOTTERRRRY", 25),
        ("lotetry", 25),
        ("comission", 25),
        ("p r o c e s s i n g f e e", 20),
    ],
)
def test_disguised_keywords(normal_transaction, remarks, expected_score):
    result = assess_transaction(
        replace(normal_transaction, remarks=remarks)
    )

    assert result.score == expected_score


@pytest.mark.parametrize(
    "remarks",
    [
        "custom cake", "change return", "cooking class", "looking good",
        "room 101", "bus 5 seat 7", "J K Cement", "class 8 A B",
        "k.c. family", "taxi", "charger", "secretary", "3 kg aalu",
    ],
)
def test_innocent_remarks_not_treated_as_disguised(
    normal_transaction, remarks
):
    result = assess_transaction(
        replace(normal_transaction, remarks=remarks)
    )

    assert result.score == 0


@pytest.mark.parametrize(
    "already_sent, expected_score", [(200_000, 0), (200_001, 25)]
)
def test_split_payments_are_added_together(
    normal_transaction, already_sent, expected_score
):
    result = assess_transaction(
        replace(normal_transaction, new_recipient_total_24h_minor=already_sent)
    )

    assert result.score == expected_score


def test_delay_starts_at_60(normal_transaction):
    at_60 = replace(
        normal_transaction,
        recipient_age_days=3,
        outgoing_count_60m=2,
    )
    at_55 = replace(
        normal_transaction,
        recipient_age_days=3,
        first_time_recipient=True,
    )

    assert assess_transaction(at_60).delay_seconds == 15
    assert assess_transaction(at_55).level == RiskLevel.MEDIUM
