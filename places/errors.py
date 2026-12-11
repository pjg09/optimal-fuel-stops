"""Why a start or finish location cannot be used. The API answers each one with 400 (ADR 0011)."""

from __future__ import annotations

EXAMPLE = "Use 'City, ST' or 'lat,lon', for example 'Dallas, TX' or '32.78,-96.80'."


class LocationError(ValueError):
    """A location the API cannot route from or to. The message is meant for the caller."""


class InvalidLocation(LocationError):
    pass


class OutsideContiguousUS(LocationError):
    def __init__(self, text: str) -> None:
        super().__init__(f"'{text}' is outside the contiguous United States.")


class UnknownPlace(LocationError):
    def __init__(self, text: str) -> None:
        super().__init__(
            f"'{text}' is not a place of the US Census Gazetteer. "
            "Check the spelling, or use 'lat,lon'."
        )
