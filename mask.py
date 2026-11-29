import re


def mask_with_country_code(num_str: str) -> str:
    cleaned = num_str.strip()
    has_plus = cleaned.startswith("+")
    digits = re.sub(r"\D", "", cleaned)

    if not digits:
        return "***"

    if has_plus and digits.startswith("1") and len(digits) == 11:
        cc_len = 1
    elif len(digits) >= 11:
        cc_len = 2
    elif len(digits) > 4:
        cc_len = 2
    else:
        cc_len = 1

    country_code = digits[:cc_len]
    rest_stars = "*" * max(0, len(digits) - cc_len)
    prefix = "+" if has_plus else ""
    return f"{prefix}{country_code}{rest_stars}"
