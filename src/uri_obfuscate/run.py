"""Building the expected outputs, comparing them and writing them."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from rdflib import Graph

from .config import Config


@dataclass
class Plan:
    outputs: dict[Path, Graph | str]  # output path -> graph, or "" for an empty input
    stale: set[Path] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)


def build_plan(cfg: Config) -> Plan:
    raise NotImplementedError


def diff(plan: Plan) -> list[Path]:
    """Outputs that are missing, different or stale."""
    raise NotImplementedError


def apply(plan: Plan) -> list[Path]:
    """Write changed outputs and delete stale ones. Returns the touched paths."""
    raise NotImplementedError
