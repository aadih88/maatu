"""Per-word pronunciation breakdown: splits a Kannada word into its
orthographic syllables (akshara clusters -- a base consonant or vowel, any
conjunct consonants joined to it by a virama, an optional vowel sign, and a
trailing anusvara/visarga) and romanizes each cluster with the same ISO
15919 scheme already used for whole-word romanization (indic-transliteration).

This is a transliteration SCHEME, not an authoritative pronunciation guide
(CLAUDE.md F4 / SPEC section 6): it shows how the written syllables map to
Latin letters under one documented standard, not how the word necessarily
sounds, and it is always labelled as such wherever it's shown in the UI.
"""

from indic_transliteration import sanscript

_VIRAMA = 0x0CCD
_ANUSVARA = 0x0C82
_VISARGA = 0x0C83
_NUKTA = 0x0CBC

_INDEPENDENT_VOWELS = (
    set(range(0x0C85, 0x0C8D))
    | set(range(0x0C8E, 0x0C91))
    | set(range(0x0C92, 0x0C95))
    | {0x0CE0, 0x0CE1}
)
_CONSONANTS = set(range(0x0C95, 0x0CB4)) | set(range(0x0CB5, 0x0CBA)) | {0x0CDE}
_VOWEL_SIGNS = (
    set(range(0x0CBE, 0x0CC5))
    | set(range(0x0CC6, 0x0CC9))
    | set(range(0x0CCA, 0x0CCD))
    | {0x0CD5, 0x0CD6, 0x0CE2, 0x0CE3}
)


def _is_consonant(cp: int) -> bool:
    return cp in _CONSONANTS


def _is_independent_vowel(cp: int) -> bool:
    return cp in _INDEPENDENT_VOWELS


def _is_vowel_sign(cp: int) -> bool:
    return cp in _VOWEL_SIGNS


def _cluster_spans(text: str) -> list[str]:
    clusters = []
    i, n = 0, len(text)
    while i < n:
        cp = ord(text[i])
        if not (_is_consonant(cp) or _is_independent_vowel(cp)):
            clusters.append(text[i])
            i += 1
            continue
        start = i
        i += 1
        if _is_consonant(cp):
            while i + 1 < n and ord(text[i]) == _VIRAMA and _is_consonant(ord(text[i + 1])):
                i += 2
            if i < n and ord(text[i]) == _VIRAMA:
                i += 1  # word-final halant, no vowel follows
            if i < n and ord(text[i]) == _NUKTA:
                i += 1
            if i < n and _is_vowel_sign(ord(text[i])):
                i += 1
        if i < n and ord(text[i]) in (_ANUSVARA, _VISARGA):
            i += 1
        clusters.append(text[start:i])
    return clusters


def break_down_word(text: str) -> list[dict]:
    if not text:
        return []
    return [
        {"text": c, "roman": sanscript.transliterate(c, sanscript.KANNADA, sanscript.ISO)}
        for c in _cluster_spans(text)
    ]
