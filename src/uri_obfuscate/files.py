"""Choosing input files, output paths and stale outputs."""

from __future__ import annotations

from pathlib import Path

from .config import Config


def select_inputs(cfg: Config) -> list[Path]:
    """All .ttl files matched by the include globs, sorted.

    Every glob must match at least one file. Files that already carry the
    output suffix are never inputs.
    """
    raise NotImplementedError


def output_path(cfg: Config, src: Path) -> Path:
    """source-root/a/b.ttl -> output-root/a/b{suffix}.ttl"""
    raise NotImplementedError


def existing_outputs(cfg: Config) -> set[Path]:
    """All *{suffix}.ttl files currently under output-root."""
    raise NotImplementedError
