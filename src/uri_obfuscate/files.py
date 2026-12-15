"""Choosing input files, output paths and stale outputs."""

from __future__ import annotations

from pathlib import Path

from .config import Config, ConfigError


def select_inputs(cfg: Config) -> list[Path]:
    """All .ttl files matched by the include globs, sorted.

    Every glob must match at least one file. Files that already carry the
    output suffix are never inputs.
    """
    output_tail = f"{cfg.output_suffix}.ttl"
    root = cfg.source_root.resolve()
    selected: set[Path] = set()
    for pattern in cfg.include:
        matched = False
        for candidate in cfg.source_root.glob(pattern):
            if not candidate.is_file() or candidate.suffix != ".ttl":
                continue
            if candidate.name.endswith(output_tail):
                continue
            if not candidate.resolve().is_relative_to(root):
                continue
            selected.add(candidate)
            matched = True
        if not matched:
            raise ConfigError(f"include glob '{pattern}' matched no .ttl files under {cfg.source_root}")
    return sorted(selected)


def output_path(cfg: Config, src: Path) -> Path:
    """source-root/a/b.ttl -> output-root/a/b{suffix}.ttl"""
    rel = src.relative_to(cfg.source_root)
    return cfg.output_root / rel.with_name(f"{rel.stem}{cfg.output_suffix}.ttl")


def existing_outputs(cfg: Config) -> set[Path]:
    """All *{suffix}.ttl files currently under output-root."""
    if not cfg.output_root.is_dir():
        return set()
    tail = f"{cfg.output_suffix}.ttl"
    return {p for p in cfg.output_root.rglob(f"*{tail}") if p.is_file() and p.name.endswith(tail)}
