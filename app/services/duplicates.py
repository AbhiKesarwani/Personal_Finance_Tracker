"""Conservative normalization for duplicate comparison. Not used for classification."""

import unicodedata


def normalize_for_duplicate(description: str) -> str:
    """NFKC, case folding, curly apostrophes, whitespace. Other punctuation is kept."""
    text = unicodedata.normalize("NFKC", description).casefold()
    text = text.replace("\u2019", "'").replace("\u2018", "'")
    return " ".join(text.split())
