"""Compare the outputs of a previous obfuscation script with the outputs of this tool.

A development helper for migrating a repository, not part of the CLI.

The previous script wrote prefix + the full 64-character SHA-256 hex digest of
class + "\\0" + id, using the same class/id split as this tool, but it derived
its prefixes from each graph. Old hashes are therefore reversed generically: for
every IRI in the sources and every cut after a "#" or "/", the old-style
candidate is computed and mapped back to the source IRI.

Checks, for each output file:

(a) old and new outputs exist at the same relative paths;
(b) the source IRIs rewritten by the old script, minus `expected_readable`, are
    exactly the source IRIs rewritten by this tool; `expected_readable` IRIs were
    hashed by the old script and are left readable now;
(c) mapping hashes back to source IRIs gives, for both old and new output, a
    graph isomorphic to the source (empty sources give empty outputs);
(d) the old output contains no 64-hex IRIs that cannot be traced to a source IRI.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from rdflib import Graph, URIRef
from rdflib.compare import isomorphic

from iri_obfuscate.hashing import obfuscate

OLD_HASH_RE = re.compile(r"[#/][0-9a-f]{64}$")


def old_style(prefix: str, suffix: str) -> str:
    """The IRI the previous script wrote for prefix + suffix.

    It split the suffix at its first "/" or "#" and hashed class + zero byte + id.
    """
    cuts = [i for i in (suffix.find("/"), suffix.find("#")) if i >= 0]
    klass, ident = (suffix[: min(cuts)], suffix[min(cuts) + 1 :]) if cuts else ("", suffix)
    return prefix + hashlib.sha256(f"{klass}\0{ident}".encode("utf-8")).hexdigest()


def old_candidates(iri: str) -> Iterable[str]:
    """Every old-style hash this IRI could have become, one per possible prefix.

    The suffix may be empty: the old script hashed a bare namespace IRI too.
    """
    for i, char in enumerate(iri):
        if char in "#/":
            yield old_style(iri[: i + 1], iri[i + 1 :])


def iris(g: Graph) -> set[str]:
    return {str(t) for triple in g for t in triple if isinstance(t, URIRef)}


def _parse(text: str) -> Graph | None:
    """None for an empty document."""
    if not text.strip():
        return None
    return Graph().parse(data=text, format="turtle")


def _map_graph(g: Graph, mapping: Mapping[str, str]) -> Graph:
    def term(t):
        if isinstance(t, URIRef) and str(t) in mapping:
            return URIRef(mapping[str(t)])
        return t

    out = Graph()
    for s, p, o in g:
        out.add((term(s), term(p), term(o)))
    return out


@dataclass
class FileReport:
    path: str
    source_iris: int = 0
    old_rewritten: set[str] = field(default_factory=set)
    new_rewritten: set[str] = field(default_factory=set)
    problems: list[str] = field(default_factory=list)


@dataclass
class Report:
    files: list[FileReport] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems and all(not f.problems for f in self.files)

    def summary(self) -> str:
        lines = [f"parity: {'OK' if self.ok else 'DIFFERENCES FOUND'} ({len(self.files)} outputs)"]
        for f in self.files:
            lines.append(
                f"  {f.path}: source IRIs {f.source_iris}, "
                f"rewritten old {len(f.old_rewritten)} / new {len(f.new_rewritten)}"
            )
            lines += [f"    - {p}" for p in f.problems]
        lines += [f"  - {p}" for p in self.problems]
        return "\n".join(lines)


def _source_rel(output_rel: str, suffix: str) -> str:
    path = Path(output_rel)
    tail = f"{suffix}.ttl"
    if not path.name.endswith(tail):
        raise ValueError(f"{output_rel} does not end with {tail}")
    return str(path.with_name(path.name[: -len(tail)] + ".ttl"))


def compare_trees(
    source_root: Path,
    old_outputs: Mapping[str, str],
    new_output_root: Path,
    suffix: str,
    namespaces: Sequence[str],
    expected_readable: Iterable[str] = (),
) -> Report:
    """Compare old outputs (relative output path -> Turtle text) with the new output tree."""
    expected = set(expected_readable)
    report = Report()

    new_outputs = {
        p.relative_to(new_output_root).as_posix(): p.read_text(encoding="utf-8")
        for p in new_output_root.rglob(f"*{suffix}.ttl")
        if p.is_file()
    }
    only_old = sorted(set(old_outputs) - set(new_outputs))
    only_new = sorted(set(new_outputs) - set(old_outputs))
    if only_old:
        report.problems.append(f"missing in new output: {only_old}")
    if only_new:
        report.problems.append(f"not in old output: {only_new}")

    common = sorted(set(old_outputs) & set(new_outputs))
    sources = {
        rel: _parse((source_root / _source_rel(rel, suffix)).read_text(encoding="utf-8"))
        for rel in common
    }

    # Reverse maps over all sources, so cross-file references resolve too.
    old_map: dict[str, str] = {}
    new_map: dict[str, str] = {}
    for g in sources.values():
        for x in iris(g) if g is not None else ():
            for candidate in old_candidates(x):
                old_map.setdefault(candidate, x)
            hashed = obfuscate(x, namespaces)
            if hashed is not None:
                new_map.setdefault(hashed, x)

    all_old_rewritten: set[str] = set()
    all_new_rewritten: set[str] = set()
    for rel in common:
        entry = FileReport(rel)
        report.files.append(entry)
        src = sources[rel]
        old = _parse(old_outputs[rel])
        new = _parse(new_outputs[rel])
        if src is None:
            if old is not None or new is not None:
                entry.problems.append("source is empty but an output is not")
            continue
        if old is None or new is None:
            entry.problems.append("source has triples but an output is empty")
            continue

        src_iris = iris(src)
        old_iris = iris(old)
        new_iris = iris(new)
        entry.source_iris = len(src_iris)

        unresolved = sorted(i for i in old_iris if OLD_HASH_RE.search(i) and i not in old_map)
        if unresolved:
            entry.problems.append(f"(d) unresolved old hashes: {unresolved}")

        entry.old_rewritten = {old_map[i] for i in old_iris if i in old_map}
        entry.new_rewritten = {new_map[i] for i in new_iris if i in new_map}
        all_old_rewritten |= entry.old_rewritten
        all_new_rewritten |= entry.new_rewritten

        old_only = sorted(entry.old_rewritten - expected - entry.new_rewritten)
        new_only = sorted(entry.new_rewritten - entry.old_rewritten)
        if old_only:
            entry.problems.append(f"(b) hashed by the old script only: {old_only}")
        if new_only:
            entry.problems.append(f"(b) hashed by this tool only: {new_only}")

        if not isomorphic(_map_graph(old, old_map), src):
            entry.problems.append("(c) old output does not map back to the source graph")
        if not isomorphic(_map_graph(new, new_map), src):
            entry.problems.append("(c) new output does not map back to the source graph")

    if common:
        not_old = sorted(expected - all_old_rewritten)
        now_new = sorted(expected & all_new_rewritten)
        if not_old:
            report.problems.append(f"(b) expected-readable IRIs not hashed by the old script: {not_old}")
        if now_new:
            report.problems.append(f"(b) expected-readable IRIs hashed by this tool: {now_new}")
    return report
