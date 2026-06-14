from __future__ import annotations

import jellyfish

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


def _normalized_levenshtein(s1: str, s2: str) -> float:
    dist = jellyfish.levenshtein_distance(s1, s2)
    max_len = max(len(s1), len(s2))
    return 1.0 - (dist / max_len) if max_len > 0 else 1.0


def _assign_tier(effective_score: float) -> str:
    if effective_score >= TIER_AUTO_BLOCK:
        return "AUTO_BLOCK"
    elif effective_score >= TIER_MANUAL_REVIEW:
        return "MANUAL_REVIEW"
    else:
        return "CLEAR"


def _token_set_bonus(
    input_tokens: list[str],
    reference_tokens: list[str],
) -> tuple[float, str | None]:
    inp_set = set(input_tokens)
    ref_set = set(reference_tokens)
    if inp_set.issubset(ref_set) or ref_set.issubset(inp_set):
        return TOKEN_COMPLETE_BONUS, "TOKEN_SUPERSET"
    return 0.0, None


def compute_composite_score(
    input_norm: dict,
    reference_norm: dict,
    input_context: dict,
    reference_entry: dict,
    list_id: str,
) -> dict:
    best_jw: float = 0.0
    best_lev: float = 0.0
    best_perm: tuple[str, str] | None = None

    for inp_perm in input_norm["permutations"]:
        for ref_perm in reference_norm["permutations"]:
            jw = jellyfish.jaro_winkler_similarity(inp_perm, ref_perm)
            lev = _normalized_levenshtein(inp_perm, ref_perm)
            combined = jw * WEIGHTS["jaro_winkler"] + lev * WEIGHTS["levenshtein"]
            if combined > (best_jw * WEIGHTS["jaro_winkler"] + best_lev * WEIGHTS["levenshtein"]):
                best_jw = jw
                best_lev = lev
                best_perm = (inp_perm, ref_perm)

    inp_phonetic_set = set(input_norm["phonetic_keys"])
    ref_phonetic_set = set(reference_norm["phonetic_keys"])
    phonetic_keys_matched = list(inp_phonetic_set & ref_phonetic_set)
    phonetic_match = 1.0 if phonetic_keys_matched else 0.0
    phonetic_score = phonetic_match * 100.0

    raw_score = (
        (best_jw * 100 * WEIGHTS["jaro_winkler"])
        + (best_lev * 100 * WEIGHTS["levenshtein"])
        + (phonetic_score * WEIGHTS["phonetic"])
    )

    if phonetic_match == 1.0:
        raw_score = max(raw_score, PHONETIC_FLOOR)

    bonuses: list[dict] = []
    if input_context.get("dob") and reference_entry.get("date_of_birth"):
        if input_context["dob"] == reference_entry["date_of_birth"]:
            raw_score += DOB_MATCH_BONUS
            bonuses.append({"rule": "DOB_MATCH", "delta": DOB_MATCH_BONUS})

    if input_context.get("nationality"):
        ref_nationalities = reference_entry.get("nationality") or []
        if isinstance(ref_nationalities, str):
            ref_nationalities = [ref_nationalities]
        if input_context["nationality"] in ref_nationalities:
            raw_score += NATIONALITY_MATCH_BONUS
            bonuses.append({"rule": "NATIONALITY_MATCH", "delta": NATIONALITY_MATCH_BONUS})

    token_bonus, token_rule = _token_set_bonus(
        input_norm["tokens"],
        reference_norm["tokens"],
    )
    if token_bonus > 0:
        raw_score += token_bonus
        bonuses.append({"rule": token_rule, "delta": token_bonus})

    list_adjustment = OFAC_THRESHOLD_ADJUSTMENT if list_id == "OFAC_SDN" else 0.0

    final_score = min(round(raw_score, 2), 100.0)
    effective_score = max(final_score + abs(list_adjustment), 0.0)

    return {
        "final_score": final_score,
        "effective_score": round(effective_score, 2),
        "tier": _assign_tier(effective_score),
        "component_scores": {
            "jaro_winkler": round(best_jw * 100, 4),
            "levenshtein": round(best_lev * 100, 4),
            "phonetic": phonetic_score,
            "phonetic_keys_matched": phonetic_keys_matched,
        },
        "best_permutation_pair": best_perm,
        "bonuses": bonuses,
        "list_threshold_adjustment": list_adjustment,
    }
