import re

from app.core.errors import AppError

_MOBILE_8 = ("70", "71", "76", "78", "79", "81")


def normalize_lb_phone(raw: str) -> str:
    """Normalize a Lebanese phone number to +961 when the national number is valid."""
    if raw is None:
        raise AppError("INVALID_PHONE", "Enter a Lebanese phone number", 422)
    text = raw.strip()
    text = re.sub(r"[\s\-().]", "", text)
    if text.startswith("00"):
        text = "+" + text[2:]
    if text.startswith("+"):
        digits = re.sub(r"\D", "", text)
        if digits.startswith("961"):
            national = digits[3:]
        else:
            raise AppError("INVALID_PHONE", "Only Lebanese +961 numbers are accepted", 422)
    else:
        digits = re.sub(r"\D", "", text)
        if digits.startswith("961") and len(digits) > 8:
            national = digits[3:]
        elif digits.startswith("0"):
            national = digits[1:]
        else:
            national = digits

    valid_7 = len(national) == 7 and national[0] in "13456789"
    valid_8 = len(national) == 8 and national[:2] in _MOBILE_8
    if not (valid_7 or valid_8):
        raise AppError(
            "INVALID_PHONE",
            "Enter a valid Lebanese mobile or landline number",
            422,
        )
    return "+961" + national
