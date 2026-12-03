"""Maths vocabulary used to rescue short questions ("What is a ray?") that fall just under the
similarity cut-off. Very short questions embed weakly, so on-topic and off-topic scores overlap
between ~0.55 and ~0.69. A question in that band is accepted only if it names a maths term:
either a common school-maths word below, or a distinctive word from the books' own chapter and
section titles (e.g. "Kaprekar", "tiling").
"""
from __future__ import annotations

import re

MATHS_TERMS = set("""
acute addend addition adjacent algebra algebraic altitude angle angles arc area arithmetic average
axis bar base bisect bisector bodmas brackets capacity centimetre centre chord circle circumference
coefficient collinear common compass complementary composite compound cone congruence congruent
constant construct construction coordinate corresponding cube cubic cuboid curve cylinder data
decagon decimal decimals degree denominator diagonal diameter difference digit digits dimension
distributive dividend divisibility divisible division divisor edge equation equations equilateral
equivalent estimate estimation even exponent exponents expression expressions exterior face factor
factorisation factors formula fraction fractions frequency geometry graph hcf heptagon hexagon
histogram hypotenuse improper index inequality integer integers interior intersecting intersection
inverse isosceles kilogram kilometre kite lcm length like line linear lines litre mass mean measure
median metre millimetre minus mixed mode multiple multiples multiplication multiply natural negative
net number numbers numerator obtuse octagon odd operation operations order parallel parallelogram
pattern patterns pentagon per percent percentage perimeter perpendicular pictograph pie place plane
point polygon polyhedron positive power powers predecessor prime prism probability product profit
proper proportion proportional protractor pyramid pythagoras quadrant quadrilateral quotient radius
range rate ratio rational ray reciprocal rectangle reflex remainder rhombus right rotation rotational
round rounding ruler scale scalene segment sequence set side sides simplify slope solid solve
sphere square squares statistics subtraction successor sum supplementary surface symmetry tally
tessellation tiling transversal trapezium triangle triangles unlike unitary unknown value variable
variables vertex vertical vertices volume weight whole zero
""".split())

# Title words too general to mark a question as maths on their own.
_GENERIC = set("""
case study studies question questions mcq answer answers exercise exercises worksheet test chapter
about across after all among and another are around before between beyond but can change different
early ever find finding for from fun further given having history idea its large largest last lead
look making map mind more nature need not other paper part pick picking place play playing pretty
problem question quick quickly related relation reveal right share sharing simple some special story
system tale tell than that the their theme thing think thinking this time two three type using way
what when whole with wonder working yet you
""".split())

_WORD = re.compile(r"[a-z]+")


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 4 and word.endswith("s") else word


def build_vocab(catalog: list[dict]) -> set[str]:
    """MATHS_TERMS plus the distinctive words of every chapter and section title."""
    words = set(MATHS_TERMS)
    for grade in catalog:
        for ch in grade["chapters"]:
            for title in [ch["title"], *ch["sections"]]:
                words |= {w for w in _WORD.findall(title.lower()) if len(w) >= 4}
    generic = {_stem(w) for w in _GENERIC}
    return {_stem(w) for w in words} - generic


def names_maths_term(text: str, vocab: set[str]) -> bool:
    return any(_stem(w) in vocab for w in _WORD.findall(text.lower()) if len(w) >= 2)
