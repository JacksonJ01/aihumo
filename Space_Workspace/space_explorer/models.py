"""Typed, serializable data models for NASA Space Explorer."""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any


def Number(value: Any, default: float | None = None) -> float | None:
    try:
        return float(value) if value is not None and str(value).strip() != "" else default
    except (TypeError, ValueError):
        return default


@dataclass
class Observation:
    Source: str
    Identifier: str
    Mission: str
    Target: str = ""
    Instrument: str = ""
    Waveband: str = ""
    Filter: str = ""
    Kind: str = ""
    ReleaseMjd: float | None = None
    ObservedMjd: float | None = None
    Ra: float | None = None
    Dec: float | None = None
    Footprint: str = ""
    PreviewUrl: str = ""
    Public: bool = True
    ArchiveUrl: str = ""
    Extra: dict[str, Any] = field(default_factory=dict)

    @property
    def Key(self) -> str:
        return f"{self.Source}:{self.Identifier}"

    def ToDict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def FromDict(cls, data: dict[str, Any]) -> "Observation":
        allowed = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in data.items() if k in allowed})


@dataclass
class Product:
    Source: str
    ObservationKey: str
    Identifier: str
    Filename: str
    Size: int | None = None
    Kind: str = ""
    Subgroup: str = ""
    Description: str = ""
    Url: str = ""
    Downloadable: bool = False
    Selected: bool = False
    LocalPath: str = ""

    @property
    def Key(self) -> str:
        return f"{self.Source}:{self.Identifier}"

    def ToDict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def FromDict(cls, data: dict[str, Any]) -> "Product":
        allowed = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in data.items() if k in allowed})


@dataclass
class Query:
    Source: str = "MAST"
    Mission: str = "ALL"
    Target: str = ""
    Instrument: str = ""
    Filter: str = ""
    Kind: str = "ALL"
    ReleasedWithinDays: int = 30
    Page: int = 1
    PageSize: int = 100
    Ra: float | None = None
    Dec: float | None = None
    RadiusDeg: float = 0.1


@dataclass
class SearchPage:
    Items: list[Observation]
    Page: int
    PageSize: int
    Total: int | None = None
    Note: str = ""

