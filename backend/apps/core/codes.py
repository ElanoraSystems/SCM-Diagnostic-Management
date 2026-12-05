"""Indicator codes are AREA-LENS, for example D01-C: area D01 (the first of 12 business areas) seen through the
Capability lens. Plain alphabetical order puts the lenses as C, E, G, I, SA, V, which reads as random, so every
list uses the order the methodology defines them in."""

LENS_ORDER = ("SA", "G", "C", "E", "I", "V")  # strategic alignment, governance, capability, execution, intelligence, value


def indicator_sort_key(code):
    area, _, lens = (code or "").partition("-")
    return (area, LENS_ORDER.index(lens) if lens in LENS_ORDER else len(LENS_ORDER), lens)
