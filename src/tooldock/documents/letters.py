"""Repairs text in Bangla, Hindi and similar scripts that some PDFs store as it looks.

There, a sign such as the Bangla "i" is written before its letter but spoken after it. Correct text
stores it after the letter. Many PDFs store it before, so no search would find the word.
"""

import re

# In each of these scripts, the letters have the same places inside a block of 128 characters.
BLOCKS = [0x0900, 0x0980, 0x0A00, 0x0A80]  # Devanagari, Bangla, Gurmukhi, Gujarati.


def _pattern(block: int) -> tuple[str, str]:
    """Return the signs written before their letter, and a letter with all that is joined to it."""
    signs = chr(block + 0x3F)
    if block == 0x0980:
        signs += "\u09c7\u09c8"
    # PDFs without the right letter table show joined letters as rare Latin ones.
    letter = f"[{chr(block + 0x15)}-{chr(block + 0x39)}{chr(block + 0x58)}-{chr(block + 0x5F)}\u0180-\u02af]"
    joined = f"{letter}{chr(block + 0x3C)}?(?:{chr(block + 0x4D)}{letter}{chr(block + 0x3C)}?)*"
    return signs, joined


PATTERNS = [_pattern(block) for block in BLOCKS]
INDIC = re.compile("[\u0900-\u0aff]")
RARE_LATIN = re.compile("[\u0180-\u02af]")


def repair_letters(text: str) -> str:
    """Put the signs behind their letters, but only if this text has them in front."""
    if not INDIC.search(text):
        return text
    for signs, joined in PATTERNS:
        # Correct text never starts a word with such a sign or puts it behind another vowel sign,
        # but it often ends a word with one.
        starts = rf"(?<![^\W\d_]|[\u0900-\u0aff])[{signs}]{joined}"
        doubled = rf"(?<=[\u093e-\u094c\u09be-\u09cc\u0a3e-\u0a4c\u0abe-\u0acc])[{signs}]{joined}"
        in_front = len(re.findall(starts, text)) + len(re.findall(doubled, text))
        behind = len(re.findall(rf"[{signs}](?![\w\u0900-\u0aff])", text))
        if in_front > behind:
            text = re.sub(rf"([{signs}])({joined})", r"\2\1", text)
    # The Bangla "o" and "au" are written around their letter, and are one sign in correct text.
    return text.replace("\u09c7\u09be", "\u09cb").replace("\u09c7\u09d7", "\u09cc")


def has_wrong_letters(text: str) -> bool:
    """Say whether joined letters are missing, which cannot be repaired."""
    letters = len(INDIC.findall(text))
    return letters > 20 and len(RARE_LATIN.findall(text)) > letters * 0.01
