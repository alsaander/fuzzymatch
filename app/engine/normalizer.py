from __future__ import annotations

import re
import unicodedata
from itertools import permutations
from typing import Literal

from metaphone import doublemetaphone
from transliterate import translit

STOP_WORDS: frozenset[str] = frozenset({
    "mr", "mrs", "ms", "dr", "prof", "sheikh", "haji",
    "ltd", "llc", "co", "corp", "inc", "gmbh", "sa", "bv",
    "nv", "plc", "ag", "kg", "oy", "spa", "sarl", "pty",
    "group", "holdings", "trust", "foundation", "international",
    "limited", "company", "corporation", "incorporated",
})

HONORIFICS: frozenset[str] = frozenset({
    "mr", "mrs", "ms", "dr", "prof", "sheikh", "haji", "sir",
    "lord", "lady", "fr", "st", "rev", "hon",
})

PARTICLES: frozenset[str] = frozenset({
    "bin", "bint", "ibn", "al", "el", "binti",
})

CONTEXTUAL_PARTICLES: frozenset[str] = frozenset({
    "bin", "bint", "ibn", "binti",
})

PHONEME_SYNONYMS: dict[str, str] = {
    "kh": "h", "gh": "g", "ou": "u", "ee": "i",
    "ei": "ay", "ph": "f", "ck": "k", "qu": "k",
    "sh": "s", "ch": "c",
}

# ISO 9:1995 Cyrillic → Latin transliteration table (extended)
CYRILLIC_TO_LATIN: dict[str, str] = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d",
    "е": "e", "ё": "yo", "ж": "zh", "з": "z", "и": "i",
    "й": "j", "к": "k", "л": "l", "м": "m", "н": "n",
    "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
    "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch",
    "ш": "sh", "щ": "shh", "ъ": "", "ы": "y", "ь": "",
    "э": "e", "ю": "yu", "я": "ya",
}

# BGN/PCGN Arabic → Latin transliteration (simplified)
ARABIC_TO_LATIN: dict[str, str] = {
    "ا": "a", "ب": "b", "ت": "t", "ث": "th", "ج": "j",
    "ح": "h", "خ": "kh", "د": "d", "ذ": "dh", "ر": "r",
    "ز": "z", "س": "s", "ش": "sh", "ص": "s", "ض": "d",
    "ط": "t", "ظ": "z", "ع": "", "غ": "gh", "ف": "f",
    "ق": "q", "ك": "k", "ل": "l", "م": "m", "ن": "n",
    "ه": "h", "و": "w", "ي": "y", "ة": "h", "ى": "a",
    "پ": "p", "چ": "ch", "ژ": "zh", "گ": "g",
}

ARABIC_DIACRITICS: str = (
    "\u064b\u064c\u064d\u064e\u064f\u0650\u0651\u0652"
    "\u0670\u0671"
)

CYRILLIC_RANGES: list[tuple[int, int]] = [
    (0x0400, 0x04FF), (0x0500, 0x052F), (0x2DE0, 0x2DFF),
    (0xA640, 0xA69F),
]

ARABIC_RANGES: list[tuple[int, int]] = [
    (0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF),
    (0xFB50, 0xFDFF), (0xFE70, 0xFEFF),
]


def _in_any_range(char: str, ranges: list[tuple[int, int]]) -> bool:
    cp = ord(char)
    return any(lo <= cp <= hi for lo, hi in ranges)


def _is_cyrillic(text: str) -> bool:
    return any(_in_any_range(c, CYRILLIC_RANGES) for c in text)


def _is_arabic(text: str) -> bool:
    return any(_in_any_range(c, ARABIC_RANGES) for c in text)


def _strip_arabic_diacritics(text: str) -> str:
    return re.sub(f"[{ARABIC_DIACRITICS}]", "", text)


def _arabic_to_latin(text: str) -> str:
    text = _strip_arabic_diacritics(text)
    result: list[str] = []
    for char in text:
        result.append(ARABIC_TO_LATIN.get(char, char))
    return "".join(result)


def _cyrillic_to_latin(text: str) -> str:
    result: list[str] = []
    for char in text.lower():
        result.append(CYRILLIC_TO_LATIN.get(char, char))
    return "".join(result)


def _is_stop_word(token: str) -> bool:
    return token in STOP_WORDS


def _is_honorific(token: str) -> bool:
    return token in HONORIFICS


def _is_particle(token: str) -> bool:
    return token in PARTICLES


def _should_remove_token(
    token: str,
    index: int,
    tokens: list[str],
) -> bool:
    if _is_stop_word(token) and token not in CONTEXTUAL_PARTICLES:
        return True
    if _is_honorific(token):
        return True
    return False


def _abbreviated_permutations(tokens: list[str]) -> list[tuple[str, ...]]:
    if len(tokens) < 4:
        return list(set(permutations(tokens)))
    first = tokens[0]
    last = tokens[-1]
    middle = tokens[1:-1]
    results: set[tuple[str, ...]] = set()
    for m in middle:
        results.add((first, last))
        results.add((first, m, last))
    results.add((first, last))
    results.add(tuple(tokens))
    return list(results)


def _apply_phoneme_synonyms(token: str) -> str:
    for source, target in PHONEME_SYNONYMS.items():
        token = token.replace(source, target)
    return token


def compute_phonetic_keys(tokens: list[str]) -> list[str]:
    keys: list[str] = []
    for token in tokens:
        primary, secondary = doublemetaphone(token)
        if primary:
            keys.append(primary)
        if secondary:
            keys.append(secondary)
    return list(set(keys))


def normalize_name(
    raw_name: str,
    script_hint: str = "AUTO",
) -> dict:
    name = unicodedata.normalize("NFC", raw_name)

    if script_hint == "CYRILLIC" or (script_hint == "AUTO" and _is_cyrillic(name)):
        name = _cyrillic_to_latin(name)
    elif script_hint == "ARABIC" or (script_hint == "AUTO" and _is_arabic(name)):
        name = _arabic_to_latin(name)

    name = name.lower()
    name = re.sub(r"[^\w\s\-]", " ", name)

    tokens = [t for t in name.split() if t]

    filtered_tokens: list[str] = []
    for i, token in enumerate(tokens):
        if not _should_remove_token(token, i, tokens):
            filtered_tokens.append(token)

    if not filtered_tokens:
        filtered_tokens = tokens

    normalized_tokens = [_apply_phoneme_synonyms(t) for t in filtered_tokens]

    if len(normalized_tokens) <= 3:
        perms = list(set(permutations(normalized_tokens)))
    else:
        perms = _abbreviated_permutations(normalized_tokens)

    phonetic_keys = compute_phonetic_keys(normalized_tokens)

    return {
        "original": raw_name,
        "normalized": " ".join(normalized_tokens),
        "tokens": normalized_tokens,
        "permutations": [" ".join(p) for p in perms],
        "phonetic_keys": phonetic_keys,
    }
