
WARNING_THRESHOLD = 40
DELAY_THRESHOLD = 70
WARNING_DELAY_SECONDS = 15

MAX_RISK_SCORE = 100

NEW_ACCOUNT_DAYS = 7
RECENT_ACCOUNT_DAYS = 30
AMOUNT_MULTIPLIER = 3
VELOCITY_THRESHOLD = 2

NEW_ACCOUNT_POINTS = 40
RECENT_ACCOUNT_POINTS = 20
FIRST_RECIPIENT_POINTS = 15
UNUSUAL_AMOUNT_POINTS = 25
VELOCITY_POINTS = 20

KEYWORD_RULES = {
    "fee": {
        "points": 25,
        "description": "Payment remarks contain fee-related terms.",
        "keywords": (
            "fee",
            "tax",
            "processing fee",
            "registration fee",
            "customs fee",
            "advance fee",
            "charge",
            "शुल्क",
            "कर",
            " दस्तुर",
            "sulka",
            "shulka",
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
            "chittha",
            "puraskar",
            "चिठ्ठा",
            "पुरस्कार",
            "लटरी",
        ),
    },
    "urgency": {
        "points": 15,
        "description": "Payment remarks contain urgency-related terms.",
        "keywords": (
            "urgent",
            "immediately",
            "asap",
            "tatkal",
            "turuntai",
            "chadai",
            "तत्काल",
            "तुरुन्तै",
            "छिटो",
        ),
    },
}

# Frozen copy of engine/config.py at commit 837c872, used for comparison.
# The two values below did not exist then. They keep the later
# 31-90 day account rule switched off when the baseline is measured.
ESTABLISHING_ACCOUNT_DAYS = RECENT_ACCOUNT_DAYS
ESTABLISHING_ACCOUNT_POINTS = 0
