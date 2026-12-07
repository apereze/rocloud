"""Unit conversions used by the track readers."""

KMH_TO_MS = 1.0 / 3.6
KT_TO_MS = 1852.0 / 3600.0  # 1 kt = 1 nautical mile (1852 m) per hour

TO_MS = {"ms": 1.0, "kmh": KMH_TO_MS, "kt": KT_TO_MS}


def to_ms(values, unit: str):
    """Wind speed in m/s from ``unit`` (``"ms"``, ``"kmh"`` or ``"kt"``)."""
    try:
        return values * TO_MS[unit]
    except KeyError:
        raise ValueError(f"unknown wind unit {unit!r}") from None
