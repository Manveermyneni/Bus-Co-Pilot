"""PositionProvider abstraction so a live AIS-140 GPS feed can replace the CSV."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from fleet_engine.config import BUS_POSITIONS_PATH


@dataclass(frozen=True)
class BusPosition:
    bus_id: str
    timestamp: str
    lat: float
    lon: float
    speed_kmph: float


class PositionProvider(ABC):
    """Abstract interface for retrieving a bus's latest known GPS position."""

    @abstractmethod
    def get_last_position(self, bus_id: str) -> BusPosition | None:
        """Return the latest known position for bus_id, or None if unavailable."""

    @abstractmethod
    def get_all_positions(self) -> dict[str, BusPosition]:
        """Return a mapping of bus_id -> latest BusPosition."""


class CsvPositionProvider(PositionProvider):
    """CSV-backed PositionProvider reading data/bus_positions.csv."""

    def __init__(self, path: Path = BUS_POSITIONS_PATH) -> None:
        self.path = path
        self._positions: dict[str, BusPosition] = {}
        self.reload()

    def reload(self) -> None:
        self._positions = {}
        if not self.path.exists():
            return
        df = pd.read_csv(self.path).sort_values("timestamp")
        for row in df.itertuples(index=False):
            self._positions[str(row.bus_id)] = BusPosition(
                bus_id=str(row.bus_id),
                timestamp=str(row.timestamp),
                lat=float(row.lat),
                lon=float(row.lon),
                speed_kmph=float(row.speed_kmph),
            )

    def get_last_position(self, bus_id: str) -> BusPosition | None:
        return self._positions.get(bus_id)

    def get_all_positions(self) -> dict[str, BusPosition]:
        return dict(self._positions)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute approximate straight-line (great-circle) distance in km."""
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return r * c
