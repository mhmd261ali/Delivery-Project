import re

from app.core.errors import AppError


def validate_password(password: str, confirmation: str | None = None) -> None:
    if confirmation is not None and password != confirmation:
        raise AppError("PASSWORD_MISMATCH", "Passwords do not match", 422)
    if len(password) < 10 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise AppError(
            "WEAK_PASSWORD",
            "Use at least 10 characters including a letter and a number",
            422,
        )
