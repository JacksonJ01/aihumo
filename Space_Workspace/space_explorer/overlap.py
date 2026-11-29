"""Fast candidate selection; precise image alignment uses image WCS separately."""
from __future__ import annotations
from dataclasses import dataclass
import math
import re
from .models import Observation

@dataclass(frozen=True)
class OverlapCandidate:
    First: Observation
    Second: Observation
    SeparationDeg: float
    ApproxRadiusSumDeg: float | None
    Status: str


def SeparationDeg(ra1: float, dec1: float, ra2: float, dec2: float) -> float:
    a, b = map(math.radians, (dec1, dec2))
    dra = math.radians((ra1 - ra2 + 180) % 360 - 180)
    s = math.sin((a - b)/2)**2 + math.cos(a)*math.cos(b)*math.sin(dra/2)**2
    return math.degrees(2*math.asin(min(1.0, math.sqrt(max(0, s)))))


def RoughRadius(observation: Observation) -> float | None:
    """Conservative bounding-cap estimate for STC/S CIRCLE or POLYGON ICRS."""
    region = observation.Footprint.strip().upper().replace(',', ' ')
    if not region:
        return None
    nums = [float(n) for n in re.findall(r'[-+]?\d+(?:\.\d+)?(?:[Ee][-+]?\d+)?', region)]
    if region.startswith('CIRCLE') and len(nums) >= 3:
        return max(0, nums[2])
    if region.startswith('POLYGON') and len(nums) >= 6 and observation.Ra is not None and observation.Dec is not None:
        points = list(zip(nums[::2], nums[1::2]))
        return max(SeparationDeg(observation.Ra, observation.Dec, ra, dec)
                   for ra, dec in points)
    return None


def FindCandidates(observations: list[Observation], max_separation_deg: float = .15,
                   cross_mission_only: bool = True) -> list[OverlapCandidate]:
    results = []
    for i, first in enumerate(observations):
        if first.Ra is None or first.Dec is None:
            continue
        for second in observations[i+1:]:
            if second.Ra is None or second.Dec is None:
                continue
            if cross_mission_only and first.Mission == second.Mission:
                continue
            sep = SeparationDeg(first.Ra, first.Dec, second.Ra, second.Dec)
            r1, r2 = RoughRadius(first), RoughRadius(second)
            radius = r1+r2 if r1 is not None and r2 is not None else None
            if sep <= (radius if radius is not None else max_separation_deg):
                results.append(OverlapCandidate(first, second, sep, radius,
                    'Bounding-footprint candidate' if radius is not None else 'Center-distance candidate'))
    return sorted(results, key=lambda x: x.SeparationDeg)

