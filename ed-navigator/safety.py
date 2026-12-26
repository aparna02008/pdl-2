"""
Safety layer. Two protections:
1. VETO: red-flag diagnoses are never flagged as avoidable (veto always wins).
2. ALLOWLIST: only explicitly listed low-acuity diagnoses can ever count.
   Anything unknown is ABSTAINED (no action).
Codes are ICD-9 (DE-SynPUF uses ICD-9), stored without dots.
"""

def _rng(a, b):
    return tuple(str(i) for i in range(a, b + 1))

RED_FLAG_PREFIXES = (
    ("7865", "7860", "7802", "7855", "7803", "345", "415", "427", "578", "590",
     "036", "038", "99591", "99592", "2501", "2502", "2503", "V6284", "E95")
    + _rng(410, 414)    # heart attack / ischemia / chest pain related
    + _rng(430, 436)    # stroke / TIA
    + _rng(630, 679)    # pregnancy complications
    + _rng(800, 839)    # fractures / dislocations
    + _rng(850, 869)    # head and internal injuries
    + _rng(940, 949)    # burns
    + _rng(960, 989)    # poisoning / overdose / toxic
    + _rng(290, 319)    # mental health crises (conservative)
)

LOW_ACUITY_PREFIXES = (
    "462",   # sore throat
    "460",   # common cold
    "4659",  # upper respiratory infection
    "3829",  # ear infection
    "5990",  # urinary tract infection (uncomplicated)
    "6929",  # dermatitis
    "7821",  # rash
    "7242",  # low back pain
    "8450",  # ankle sprain
    "372",   # conjunctivitis
    "4779",  # allergic rhinitis
    "V681",  # prescription refill
)

# Chronic conditions: can only trigger CARE MANAGEMENT, never an "avoidable" label
ACSC_PREFIXES = ("493", "250", "428", "496", "401", "681", "682")

EMERGENCY_LINE = ("If you think this is an emergency, call 911 or go to the "
                  "nearest emergency department right away.")

BANNED_PHRASES = ("avoid the er", "avoid the emergency", "shouldn't have gone",
                  "should not have gone", "unnecessary visit", "stop going")


def norm(code) -> str:
    return str(code).replace(".", "").upper().strip()


def _starts(code, prefixes):
    return any(code.startswith(p) for p in prefixes)


def classify_visit(dx) -> str:
    """RED_FLAG > LOW_ACUITY > ACSC > UNCLASSIFIED. Veto is checked first."""
    c = norm(dx)
    if _starts(c, RED_FLAG_PREFIXES):
        return "RED_FLAG"
    if _starts(c, LOW_ACUITY_PREFIXES):
        return "LOW_ACUITY"
    if _starts(c, ACSC_PREFIXES):
        return "ACSC"
    return "UNCLASSIFIED"   # abstain


def message_is_safe(text: str) -> bool:
    t = text.lower()
    return EMERGENCY_LINE.lower() in t and not any(b in t for b in BANNED_PHRASES)