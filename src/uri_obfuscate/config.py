"""Loading and validating .uri-obfuscate.yml."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DEFAULT_CONFIG = ".uri-obfuscate.yml"
DEFAULT_SUFFIX = "_obfuscated"


class ConfigError(Exception):
    """The config file is missing, invalid or points at the wrong places."""


@dataclass(frozen=True)
class Config:
    base_dir: Path
    source_root: Path
    output_root: Path
    include: tuple[str, ...]
    namespaces: tuple[str, ...]
    keep: frozenset[str] = frozenset()
    output_suffix: str = DEFAULT_SUFFIX


def load_config(path: Path) -> tuple[Config, list[str]]:
    """Load a config file. Returns the config and any warnings.

    Paths in the file are relative to the file's own directory.
    Raises ConfigError with a readable message when something is wrong.
    """
    raise NotImplementedError
