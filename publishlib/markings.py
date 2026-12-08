"""The handling markings and their order (design 3.3): TLP:CLEAR < TLP:GREEN < TLP:AMBER < TLP:AMBER+STRICT < TLP:RED.

A pure part. A word that is not one of the five, spelled exactly, is read as TLP:RED: the cautious reading (nothing is guessed
from case or spacing, so a marking that is not understood is never read as weaker than it may be).
"""

from .model import MARKINGS, STRICTEST


def known(word):
    return isinstance(word, str) and word in MARKINGS


def read(word):
    """The marking a word is read as: itself when it is one of the five, else TLP:RED."""
    return word if known(word) else STRICTEST


def rank(word):
    return MARKINGS.index(read(word))


def strictest(words):
    """The strictest of some words as they are read; None for none."""
    words = [read(w) for w in words]
    return max(words, key=rank) if words else None


def weaker(product, floor):
    """Whether the product's marking is weaker than the floor (both read as above)."""
    return rank(product) < rank(floor)
