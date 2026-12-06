import random
import re
from typing import Any


def normalize_phone(phone: str, default_country_code: str = "62") -> str:
    """Normalize phone number to digits-only international format (e.g. 0812 -> 62812)."""
    digits = re.sub(r"\D+", "", str(phone or "").strip())
    if not digits:
        return ""
    if digits.startswith("0"):
        digits = default_country_code + digits[1:]
    return digits


def resolve_spintax(text: str) -> str:
    """Resolve {opt1|opt2|opt3} spintax expressions randomly (supports nesting)."""
    pattern = re.compile(r"\{([^{}]*\|[^{}]*)\}")
    result = text
    while True:
        match = pattern.search(result)
        if not match:
            break
        options = match.group(1).split("|")
        choice = random.choice(options)
        result = result[: match.start()] + choice + result[match.end() :]
    return result


def render_template(template: str, variables: dict[str, Any]) -> str:
    """Replace {var} placeholders and resolve {a|b} spintax expressions."""
    if not template:
        return ""

    lower_map = {str(k).strip().lower(): "" if v is None else str(v) for k, v in variables.items()}

    def _replacer(match: re.Match[str]) -> str:
        key = match.group(1).strip().lower()
        return lower_map.get(key, match.group(0))

    # Replace {var} placeholders that do not contain '|'
    rendered = re.sub(r"\{([^{}|]+)\}", _replacer, template)
    # Then resolve {a|b} spintax
    return resolve_spintax(rendered)
