"""Rough token estimate (about 4 characters per token). Labelled as an estimate everywhere it is shown."""


def estimate_tokens(text: str) -> int:
    return max(0, round(len(text) / 4))
