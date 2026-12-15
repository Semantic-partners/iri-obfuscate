"""Rewriting the IRIs of one graph."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from rdflib import Graph

from .config import Config


class CollisionError(Exception):
    """Two different source IRIs produced the same obfuscated IRI."""


@dataclass
class RewriteResult:
    graph: Graph
    warnings: list[str] = field(default_factory=list)
    mapping: dict[str, str] = field(default_factory=dict)  # source IRI -> obfuscated IRI


def protected_iris(graphs: Iterable[Graph], cfg: Config) -> set[str]:
    """IRIs that are never rewritten: ontology, version and import IRIs, plus keep."""
    raise NotImplementedError


def rewrite_graph(g: Graph, cfg: Config, protected: set[str], source: str = "") -> RewriteResult:
    """Return a copy of g with listed-namespace IRIs obfuscated."""
    raise NotImplementedError


def check_collisions(results: Iterable[RewriteResult]) -> None:
    """Raise CollisionError when two source IRIs map to the same output."""
    raise NotImplementedError
