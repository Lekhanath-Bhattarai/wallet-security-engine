
WARNING_THRESHOLD = 40
DELAY_THRESHOLD = 70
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
