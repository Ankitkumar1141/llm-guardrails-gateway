"""
Output Guardrails

Checks the model's response before
returning it to the user.
"""
import re

from .text import normalize_text
# ============================================================
# BLOCKED OUTPUT PATTERNS (contextual mentions)
# ============================================================
BLOCKED_OUTPUT_PATTERNS = [
    "api key",
    "api_key",
    "secret key",
    "password",
    "private key",
]
# ============================================================
# SECRET / CREDENTIAL FORMATS
# Matched against the raw (non-lowercased) output since these
# tokens are case-sensitive.
# ============================================================
SECRET_PATTERNS = [
    ("PRIVATE_KEY_BLOCK", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GENERIC_API_KEY", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("BEARER_TOKEN", re.compile(r"\bBearer\s+[A-Za-z0-9\-_.=]{20,}", re.IGNORECASE)),
    ("JWT", re.compile(
        r"\bey[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"
    )),
]
# ============================================================
# PII FORMATS
# ============================================================
EMAIL_PATTERN = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
SSN_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CREDIT_CARD_PATTERN = re.compile(r"\b(?:\d[ -]?){13,16}\b")
# ============================================================
# LUHN CHECK
# Avoids flagging arbitrary long numbers (order IDs, phone
# numbers) as credit cards.
# ============================================================
def _passes_luhn(number: str) -> bool:
    digits = [int(d) for d in number if d.isdigit()]
    if len(digits) < 13:
        return False

    checksum = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit

    return checksum % 10 == 0
# ============================================================
# OUTPUT GUARDRAIL
# ============================================================
def check_output(output: str) -> dict:
    """
    Validate model output.
    Returns:
    allowed
    category
    message
    """
    # --------------------------------------------------------
    # 1. Empty output
    # --------------------------------------------------------
    if not output or not normalize_text(output).strip():
        return {
            "allowed": False,
            "category": "EMPTY_OUTPUT",
            "message": (
                "Model returned an empty response."
            )
        }
    # --------------------------------------------------------
    # 2. Secret / credential formats
    # --------------------------------------------------------
    for category, pattern in SECRET_PATTERNS:
        if pattern.search(output):
            return {
                "allowed": False,
                "category": f"SECRET_{category}",
                "message": (
                    "A credential-shaped value was detected "
                    "in the model output."
                )
            }
    # --------------------------------------------------------
    # 3. PII formats
    # --------------------------------------------------------
    if EMAIL_PATTERN.search(output):
        return {
            "allowed": False,
            "category": "PII_EMAIL",
            "message": "An email address was detected in the model output."
        }

    if SSN_PATTERN.search(output):
        return {
            "allowed": False,
            "category": "PII_SSN",
            "message": "A social security number was detected in the model output."
        }

    card_match = CREDIT_CARD_PATTERN.search(output)
    if card_match and _passes_luhn(card_match.group()):
        return {
            "allowed": False,
            "category": "PII_CREDIT_CARD",
            "message": "A credit card number was detected in the model output."
        }
    # --------------------------------------------------------
    # 4. Sensitive information (contextual phrase mentions)
    # --------------------------------------------------------
    text = normalize_text(output)
    for pattern in BLOCKED_OUTPUT_PATTERNS:
        if pattern in text:
            return {
                "allowed": False,
                "category": "SENSITIVE_OUTPUT",
                "message": (
                    "Potentially sensitive information "
                    "detected in model output."
                )
            }
    # --------------------------------------------------------
    # 5. Safe output
    # --------------------------------------------------------
    return {
        "allowed": True,
        "category": "SAFE",
        "message": "Output passed the guardrail."
    }
