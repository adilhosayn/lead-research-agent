"""Explainable ICP scoring: every point comes from a named rule."""
from __future__ import annotations

from .models import Research, Score


def score(r: Research, icp: dict) -> Score:
    c = r.company
    b: dict[str, int] = {}
    b[f"industry:{c.industry}"] = icp["industries"].get(c.industry, 0)
    e = icp["employees"]
    b["size_in_range"] = e["points"] if e["min"] <= c.employees <= e["max"] else 0
    b[f"city:{c.city}"] = icp["cities"].get(c.city, 0)
    for f in r.facts:
        b[f"signal:{f.signal}"] = icp["signals"][f.signal]["points"]
    return Score(sum(b.values()), b)
