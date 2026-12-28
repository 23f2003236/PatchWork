"""Exact token matches with a single contribution per category and term."""

import re
from typing import TypedDict

from .analysis import Module


class Match(TypedDict):
    path: str
    score: int
    reasons: list[str]


def tokens(text: str) -> set[str]:
    return set(re.findall("[a-z0-9]+", text.casefold()))


def rank(files: list[Module], terms: set[str], top_k: int) -> list[Match]:
    if not terms:
        return []
    matches = []
    for file in files:
        categories = (
            ("symbol", 4, " ".join(symbol["name"] for symbol in file["symbols"])),
            ("path", 2, file["path"]),
            ("import", 1, " ".join(file["imports"])),
        )
        score = 0
        reasons = []
        for category, weight, text in categories:
            hits = terms & tokens(text)
            score += weight * len(hits)
            reasons.extend(f"{category}:{term}" for term in hits)
        if score:
            matches.append(Match(path=file["path"], score=score, reasons=sorted(reasons)))
    matches.sort(key=lambda match: (-match["score"], match["path"]))
    return matches[:top_k]
