"""Decode the encoded polyline format that OSRM uses for route geometry (ADR 0026).

Each coordinate is stored as the difference from the previous one, multiplied by 10^precision
and rounded to an integer. Each integer is written in chunks of 5 bits, least significant first,
as printable characters (chunk + 63), with bit 0x20 set on every chunk except the last. The sign
is folded into the lowest bit: n becomes 2n, and a negative n becomes the complement of 2n.
OSRM's `polyline6` is this format with precision 6, about 0.1 m.

Plain Python with no Django imports.
"""

from __future__ import annotations


def decode(text: str, precision: int = 6) -> list[tuple[float, float]]:
    """The (lat, lon) points of an encoded polyline. Raises ValueError if it is cut short."""
    factor = 10**precision
    values = _integers(text)
    if len(values) % 2:
        raise ValueError("the polyline has a latitude without its longitude")
    points = []
    lat = lon = 0
    for index in range(0, len(values), 2):
        lat += values[index]
        lon += values[index + 1]
        points.append((lat / factor, lon / factor))
    return points


def _integers(text: str) -> list[int]:
    integers = []
    result = shift = 0
    for character in text:
        chunk = ord(character) - 63
        if not 0 <= chunk < 64:
            raise ValueError(f"{character!r} is not a polyline character")
        result |= (chunk & 0x1F) << shift
        shift += 5
        if chunk < 0x20:  # the last chunk of this integer
            integers.append(~(result >> 1) if result & 1 else result >> 1)
            result = shift = 0
    if shift:
        raise ValueError("the polyline ends in the middle of a number")
    return integers
