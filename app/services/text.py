"""Word tokens for the rule-based classifier and semantic validator."""

import re
import unicodedata

_APOSTROPHES = str.maketrans("", "", "'\u2018\u2019\u02bc\u2032`")


def words(description: str) -> str:
    """Space-padded lowercase words, so that `" rent " in words(x)` is a whole-word test.

    Apostrophes join (McDonald's -> mcdonalds); all other punctuation separates.
    """
    text = unicodedata.normalize("NFKC", description).casefold().translate(_APOSTROPHES)
    joined = " ".join(re.split(r"[\W_]+", text)).strip()
    return f" {joined} "


def contains(text: str, phrases: tuple[str, ...]) -> bool:
    return any(f" {phrase} " in text for phrase in phrases)
