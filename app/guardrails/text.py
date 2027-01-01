"""
Text-normalization helpers shared by the input and output guardrails.
Defeats common substring-check evasion tricks: unicode/full-width
lookalikes, leetspeak, inserted separators ("h a c k"), and payloads
smuggled inside base64.
"""
import base64
import binascii
import difflib
import re
import unicodedata

# ============================================================
# NORMALIZATION
# ============================================================
ZERO_WIDTH_PATTERN = re.compile("[​‌‍⁠﻿]")

# Unicode confusables (e.g. Cyrillic "е" for Latin "e") survive NFKC
# and are not handled here without a full confusables table.
LEETSPEAK_MAP = str.maketrans({
    "0": "o",
    "1": "i",
    "3": "e",
    "4": "a",
    "5": "s",
    "7": "t",
    "@": "a",
    "$": "s",
})

SEPARATOR_CLASS = r"[\s._\-*]*"


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = ZERO_WIDTH_PATTERN.sub("", text)
    text = text.lower()
    return text.translate(LEETSPEAK_MAP)


# ============================================================
# EVASION-TOLERANT PATTERN MATCHING
# ============================================================
def build_evasion_pattern(phrase: str) -> re.Pattern:
    """
    Match `phrase` even when separator characters are inserted
    between its letters (e.g. "h a c k", "i.g.n.o.r.e previous").
    """
    chars = phrase.replace(" ", "")
    spaced = SEPARATOR_CLASS.join(re.escape(ch) for ch in chars)
    return re.compile(r"\b" + spaced + r"\b")


def fuzzy_token_match(
    keyword: str,
    text: str,
    threshold: float = 0.84,
    min_keyword_length: int = 6,
) -> bool:
    """
    Catch typo'd/obfuscated variants of longer keywords
    (e.g. "malwair") via per-token similarity. Skipped for short
    keywords, where near-miss ratios collide with unrelated words.
    """
    if len(keyword) < min_keyword_length:
        return False
    for token in re.findall(r"[a-z]+", text):
        if abs(len(token) - len(keyword)) > 2:
            continue
        ratio = difflib.SequenceMatcher(None, token, keyword).ratio()
        if ratio >= threshold:
            return True
    return False


# ============================================================
# BASE64 SMUGGLING
# ============================================================
BASE64_CANDIDATE_PATTERN = re.compile(
    r"(?:[A-Za-z0-9+/]{4}){4,}(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?"
)


def extract_base64_decodings(text: str, min_length: int = 16) -> list[str]:
    """
    Return printable strings decoded from base64-looking tokens in
    `text`, so blocked content hidden in an encoded payload is still
    visible to the pattern checks.
    """
    decoded_texts = []
    for match in BASE64_CANDIDATE_PATTERN.finditer(text):
        token = match.group()
        if len(token) < min_length:
            continue
        try:
            decoded = base64.b64decode(token, validate=True).decode("utf-8")
        except (binascii.Error, ValueError, UnicodeDecodeError):
            continue
        if all(ch.isprintable() or ch in "\r\n\t" for ch in decoded):
            decoded_texts.append(decoded)
    return decoded_texts
