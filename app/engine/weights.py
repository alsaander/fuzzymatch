from typing import Final

WEIGHTS: Final[dict[str, float]] = {
    "jaro_winkler": 0.40,
    "levenshtein": 0.30,
    "phonetic": 0.30,
}

PHONETIC_FLOOR: Final[float] = 70.0

DOB_MATCH_BONUS: Final[float] = 8.0
NATIONALITY_MATCH_BONUS: Final[float] = 3.0
TOKEN_COMPLETE_BONUS: Final[float] = 5.0

TIER_AUTO_BLOCK: Final[float] = 95.0
TIER_MANUAL_REVIEW: Final[float] = 80.0

OFAC_THRESHOLD_ADJUSTMENT: Final[float] = -3.0
