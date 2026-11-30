import re


def format_display_number(number_str: str | None, is_hidden: bool = False) -> str:
    if is_hidden or not number_str:
        return "Number Hidden"
    cleaned = number_str.strip()
    if "*" in cleaned:
        return cleaned
    has_plus = cleaned.startswith("+")
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) <= 3:
        return "***"
    split_idx = max(1, (len(digits) - 3) // 2)
    left = digits[:split_idx]
    right = digits[split_idx + 3 :]
    return f"{'+' if has_plus else ''}{left}***{right}"
