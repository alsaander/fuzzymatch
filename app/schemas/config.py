from app.config import settings
from app.engine.weights import (
    WEIGHTS,
    PHONETIC_FLOOR,
    DOB_MATCH_BONUS,
    NATIONALITY_MATCH_BONUS,
    TOKEN_COMPLETE_BONUS,
    TIER_AUTO_BLOCK,
    TIER_MANUAL_REVIEW,
    OFAC_THRESHOLD_ADJUSTMENT,
)


def build_algorithm_config() -> dict:
    return {
        "engine_version": settings.engine_version,
        "weights": WEIGHTS,
        "phonetic_floor": PHONETIC_FLOOR,
        "bonuses": {
            "dob_match": DOB_MATCH_BONUS,
            "nationality_match": NATIONALITY_MATCH_BONUS,
            "token_complete": TOKEN_COMPLETE_BONUS,
        },
        "tiers": {
            "auto_block_from": TIER_AUTO_BLOCK,
            "manual_review_from": TIER_MANUAL_REVIEW,
        },
        "list_adjustments": {
            "OFAC_SDN": OFAC_THRESHOLD_ADJUSTMENT,
        },
    }
