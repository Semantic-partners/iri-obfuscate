"""Rewriting the IRIs of one graph."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF

from . import hashing
from .config import Config

# Objects of these predicates name ontologies or their versions and stay readable.
PROTECTED_OBJECT_PREDICATES = (
    OWL.versionIRI,
    OWL.imports,
    OWL.priorVersion,
    OWL.backwardCompatibleWith,
    OWL.incompatibleWith,
)


class CollisionError(Exception):
    """Two different source IRIs produced the same obfuscated IRI."""


@dataclass
class RewriteResult:
    graph: Graph
    warnings: list[str] = field(default_factory=list)
    mapping: dict[str, str] = field(default_factory=dict)  # source IRI -> obfuscated IRI
    kept_hashes: set[str] = field(default_factory=set)  # listed-namespace IRIs that already look hashed


def protected_iris(graphs: Iterable[Graph], cfg: Config) -> set[str]:
    """IRIs that are never rewritten: ontology, version and import IRIs, plus keep."""
    protected = set(cfg.keep)
    for g in graphs:
        for s in g.subjects(RDF.type, OWL.Ontology):
            if isinstance(s, URIRef):
                protected.add(str(s))
        for p in PROTECTED_OBJECT_PREDICATES:
            for o in g.objects(None, p):
                if isinstance(o, URIRef):
                    protected.add(str(o))
    return protected


def rewrite_graph(g: Graph, cfg: Config, protected: set[str], source: str = "") -> RewriteResult:
    """Return a copy of g with listed-namespace IRIs obfuscated."""
    out = Graph(bind_namespaces="none")
    for prefix, ns in g.namespaces():
        out.bind(prefix, ns, override=True, replace=True)

    result = RewriteResult(graph=out)
    cache: dict[URIRef, URIRef] = {}

    def rewrite(term):
        if isinstance(term, Literal) and term.datatype is not None:
            datatype = rewrite(term.datatype)  # e.g. "A1"^^shop:Code
            if datatype == term.datatype:
                return term
            return Literal(str(term), datatype=datatype)
        if not isinstance(term, URIRef):
            return term
        if term not in cache:
            iri = str(term)
            new = None if iri in protected else hashing.obfuscate(iri, cfg.namespaces)
            if new is None:
                cache[term] = term
                if iri not in protected and _looks_hashed(iri, cfg.namespaces):
                    result.kept_hashes.add(iri)
            else:
                cache[term] = URIRef(new)
                result.mapping[iri] = new
        return cache[term]

    literal_patterns = [re.compile(re.escape(ns) + r"[^\s<>\"'{}|\\^`]+") for ns in cfg.namespaces]
    warned: set[tuple[str, str]] = set()

    for s, p, o in g:
        out.add((rewrite(s), rewrite(p), rewrite(o)))
        if isinstance(o, Literal):
            text = str(o)
            for pattern in literal_patterns:
                for found in pattern.findall(text):
                    found = found.rstrip(".,;:!?)]")  # prose punctuation after an IRI
                    key = (found, str(p))
                    if found in protected or hashing.obfuscate(found, cfg.namespaces) is None:
                        continue  # would stay readable anyway, e.g. a version IRI
                    if key not in warned:
                        warned.add(key)
                        result.warnings.append(
                            f"{source}: literal on {p} contains {found}, "
                            "which is obfuscated elsewhere but not inside literals"
                        )
    return result


def _looks_hashed(iri: str, namespaces) -> bool:
    prefix = hashing.match_prefix(iri, namespaces)
    return prefix is not None and hashing.is_hash_shaped(iri[len(prefix):])


def check_collisions(results: Iterable[RewriteResult]) -> None:
    """Raise CollisionError when two source IRIs map to the same output.

    IRIs that were already hashed in the source count too: a new hash equal
    to one of them would silently merge two different terms.
    """
    results = list(results)
    seen: dict[str, str] = {iri: iri for result in results for iri in result.kept_hashes}
    for result in results:
        for src, obf in result.mapping.items():
            other = seen.setdefault(obf, src)
            if other != src:
                raise CollisionError(f"{other} and {src} both map to {obf}")
