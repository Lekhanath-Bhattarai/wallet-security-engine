"""Points, limits and scam words used by the security engine.

Keeping every number here means a rule can be reviewed or changed without
touching the scoring code in engine/risk.py.
"""

WARNING_THRESHOLD = 40
# Lowered from 70 using the development half of the dataset only: 34 of 60
# scams were delayed instead of 22, for 1 of 60 genuine payments.
DELAY_THRESHOLD = 60
WARNING_DELAY_SECONDS = 15

MAX_RISK_SCORE = 100

NEW_ACCOUNT_DAYS = 7
RECENT_ACCOUNT_DAYS = 30
# FIU-Nepal (2024): 49% of 145 suspicious accounts were reported
# within 90 days of opening.
ESTABLISHING_ACCOUNT_DAYS = 90
AMOUNT_MULTIPLIER = 3
VELOCITY_THRESHOLD = 2

NEW_ACCOUNT_POINTS = 40
RECENT_ACCOUNT_POINTS = 20
ESTABLISHING_ACCOUNT_POINTS = 10
FIRST_RECIPIENT_POINTS = 15
UNUSUAL_AMOUNT_POINTS = 25
VELOCITY_POINTS = 20
# One report warns about a first payment (25 + 15 = 40) but is not enough on
# its own, which limits the harm one false report can do.
# Reports from two people delay a first payment (45 + 15 = 60).
ONE_REPORT_POINTS = 25
SEVERAL_REPORTS_POINTS = 45

# Nepali joins endings such as "को" (of) to the word before it.
NEPALI_ENDINGS = ("", "को", "का", "की", "लाई")


def with_endings(*words):
    return tuple(
        word + ending for word in words for ending in NEPALI_ENDINGS
    )


# The categories follow fraud types reported by FIU-Nepal and by police in
# the Kathmandu Valley. Sources: docs/evaluation/dataset.md.
KEYWORD_RULES = {
    # "Fee" is also common in honest payments, so it scores below the
    # more specific scam categories.
    "fee": {
        "points": 20,
        "description": "Payment remarks contain fee-related terms.",
        "keywords": (
            "fee",
            "fees",
            "tax",
            "taxes",
            "charge",
            "charges",
            "duty",
            "penalty",
            "sulka",
            "shulka",
            "dastur",
            "jariwana",
            *with_endings("शुल्क", "कर", "दस्तुर", "जरिवाना"),
        ),
    },
    "prize": {
        "points": 25,
        "description": "Payment remarks contain prize-related terms.",
        "keywords": (
            "lottery",
            "prize",
            "jackpot",
            "reward",
            "lucky draw",
            "chittha",
            "puraskar",
            *with_endings("चिठ्ठा", "पुरस्कार", "लटरी", "लक्की ड्र"),
        ),
    },
    "job": {
        "points": 25,
        "description": "Payment remarks contain job-offer terms.",
        "keywords": (
            "job",
            "jobs",
            "employment",
            "interview",
            "commission",
            "work from home",
            "online earning",
            "task",
            "jagir",
            "rojgari",
            "online kaam",
            "ghar bata kaam",
            *with_endings(
                "जागिर", "रोजगार", "रोजगारी", "अनलाइन काम"
            ),
        ),
    },
    "parcel": {
        "points": 25,
        "description": "Payment remarks contain parcel or customs terms.",
        "keywords": (
            "parcel",
            "courier",
            "customs",
            "airport",
            "gift box",
            "bhansar",
            *with_endings("पार्सल", "भन्सार", "कुरियर"),
        ),
    },
    "account": {
        "points": 25,
        "description": "Payment remarks contain account-verification terms.",
        "keywords": (
            "kyc",
            "account verification",
            "account activation",
            "account unblock",
            "unblock account",
            "खाता खुलाउन",
        ),
    },
    # Honest purchases also use these words, so they score lower.
    "advance": {
        "points": 20,
        "description": "Payment remarks contain advance-payment terms.",
        "keywords": (
            "advance",
            "prepayment",
            "deposit",
            "booking",
            "token money",
            "dharauti",
            "baina",
            *with_endings("अग्रिम", "धरौटी", "बुकिङ", "बैना"),
        ),
    },
    "urgency": {
        "points": 15,
        "description": (
            "Payment remarks contain urgency or secrecy terms."
        ),
        "keywords": (
            "urgent",
            "immediately",
            "asap",
            "emergency",
            "confidential",
            "secret",
            "tatkal",
            "turuntai",
            "chadai",
            "chito",
            "तत्काल",
            "तुरुन्तै",
            "छिटो",
            "गोप्य",
        ),
    },
}
