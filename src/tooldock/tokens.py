"""Estimates token counts. Real counts differ between AI models."""

ASCII_CHARS_PER_TOKEN = 3.8
OTHER_TOKENS_PER_CHAR = 0.75


def estimate_tokens(text: str) -> int:
    """Estimate how many tokens an AI needs for this text."""
    if not text:
        return 0
    ascii_chars = len(text.encode("ascii", "ignore"))
    other_chars = len(text) - ascii_chars
    return max(1, round(ascii_chars / ASCII_CHARS_PER_TOKEN + other_chars * OTHER_TOKENS_PER_CHAR))


def cut_to_tokens(text: str, max_tokens: int) -> int:
    """Return how many characters of the text fit in the token limit."""
    if estimate_tokens(text) <= max_tokens:
        return len(text)
    low, high = 1, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if estimate_tokens(text[:middle]) <= max_tokens:
            low = middle
        else:
            high = middle - 1
    return low
