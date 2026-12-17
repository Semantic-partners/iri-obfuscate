"""Building the expected outputs, comparing them and writing them."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from rdflib import Graph
from rdflib.compare import isomorphic

from .config import Config
from .files import existing_outputs, output_path, select_inputs
from .rewrite import check_collisions, protected_iris, rewrite_graph


class ParseError(Exception):
    """An input file is not valid Turtle."""


@dataclass
class Plan:
    outputs: dict[Path, Graph | str]  # output path -> graph, or "" for an empty input
    stale: set[Path] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)


def _parse(path: Path, name: str) -> Graph | str:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ParseError(f"{name}: not UTF-8 ({exc.reason} at byte {exc.start})") from exc
    if not text.strip():
        return ""
    try:
        return Graph().parse(data=text, format="turtle")
    except Exception as exc:  # rdflib raises several parser-specific types
        raise ParseError(f"{name}: {exc}") from exc


def display_path(cfg: Config, path: Path) -> str:
    """A path as people see it: relative to the config file where possible."""
    try:
        return str(path.relative_to(cfg.base_dir))
    except ValueError:
        return str(path)


def build_plan(cfg: Config) -> Plan:
    """Work out every output in memory. Nothing is written."""
    inputs = {src: _parse(src, display_path(cfg, src)) for src in select_inputs(cfg)}
    graphs = [g for g in inputs.values() if isinstance(g, Graph)]
    protected = protected_iris(graphs, cfg)

    plan = Plan(outputs={})
    results = []
    for src, parsed in inputs.items():
        target = output_path(cfg, src)
        if isinstance(parsed, str):
            plan.outputs[target] = ""
            continue
        result = rewrite_graph(parsed, cfg, protected, source=display_path(cfg, src))
        results.append(result)
        plan.warnings.extend(result.warnings)
        plan.outputs[target] = result.graph
    check_collisions(results)

    plan.stale = existing_outputs(cfg) - set(plan.outputs)
    plan.warnings.sort()
    return plan


def _up_to_date(path: Path, expected: Graph | str) -> bool:
    if not path.exists():
        return False
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return False
    if isinstance(expected, str):
        return text == expected
    try:
        current = Graph().parse(data=text, format="turtle")
    except Exception:
        return False
    return isomorphic(current, expected)


def diff(plan: Plan) -> list[Path]:
    """Outputs that are missing, different or stale."""
    changed = [path for path, expected in plan.outputs.items() if not _up_to_date(path, expected)]
    return sorted(changed + list(plan.stale))


def apply(plan: Plan) -> list[Path]:
    """Write changed outputs and delete stale ones. Returns the touched paths."""
    touched = []
    for path, expected in plan.outputs.items():
        if _up_to_date(path, expected):
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(expected, str):
            path.write_text(expected, encoding="utf-8")
        else:
            expected.serialize(destination=path, format="turtle", encoding="utf-8")
        touched.append(path)
    for path in sorted(plan.stale):
        path.unlink()
        touched.append(path)
    return sorted(touched)
