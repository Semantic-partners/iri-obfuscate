"""Loading and validating .iri-obfuscate.yml."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

import yaml

DEFAULT_CONFIG = ".iri-obfuscate.yml"
DEFAULT_SUFFIX = "_obfuscated"
DEFAULT_INCLUDE = ("**/*.ttl",)

REQUIRED_KEYS = ("source-root", "output-root", "namespaces")
OPTIONAL_KEYS = ("include", "keep", "output-suffix")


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


def _string(data: dict, key: str, where: Path) -> str:
    value = data[key]
    if not isinstance(value, str):
        raise ConfigError(f"{where}: '{key}' must be a string")
    return value


def _string_list(data: dict, key: str, where: Path) -> tuple[str, ...]:
    value = data[key]
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ConfigError(f"{where}: '{key}' must be a list of non-empty strings")
    return tuple(value)


def _check_glob(pattern: str, where: Path) -> None:
    if PurePosixPath(pattern).is_absolute() or PureWindowsPath(pattern).is_absolute():
        raise ConfigError(f"{where}: include glob '{pattern}' must be relative to source-root")
    if ".." in pattern.replace("\\", "/").split("/"):
        raise ConfigError(f"{where}: include glob '{pattern}' must not contain '..'")


def _overlaps(a: Path, b: Path) -> bool:
    return a == b or a.is_relative_to(b) or b.is_relative_to(a)


def load_config(path: Path) -> tuple[Config, list[str]]:
    """Load a config file. Returns the config and any warnings.

    Paths in the file are relative to the file's own directory.
    Raises ConfigError with a readable message when something is wrong.
    """
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: expected a mapping at the top level")

    unknown = sorted(str(k) for k in data if k not in REQUIRED_KEYS + OPTIONAL_KEYS)
    if unknown:
        raise ConfigError(f"{path}: unknown key(s): {', '.join(unknown)}")
    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        raise ConfigError(f"{path}: missing required key(s): {', '.join(missing)}")

    base_dir = path.resolve().parent
    source_root = (base_dir / _string(data, "source-root", path)).resolve()
    output_root = (base_dir / _string(data, "output-root", path)).resolve()

    include = _string_list(data, "include", path) if "include" in data else DEFAULT_INCLUDE
    if not include:
        raise ConfigError(f"{path}: 'include' must list at least one glob")
    for pattern in include:
        _check_glob(pattern, path)

    namespaces = _string_list(data, "namespaces", path)
    if not namespaces:
        raise ConfigError(f"{path}: 'namespaces' must list at least one namespace")

    keep = frozenset(_string_list(data, "keep", path)) if "keep" in data else frozenset()

    output_suffix = DEFAULT_SUFFIX
    if "output-suffix" in data:
        output_suffix = data["output-suffix"]
        if not isinstance(output_suffix, str) or not output_suffix:
            raise ConfigError(f"{path}: 'output-suffix' must be a non-empty string")

    if not source_root.is_dir():
        raise ConfigError(f"{path}: source-root does not exist: {source_root}")
    if _overlaps(source_root, output_root):
        raise ConfigError(
            f"{path}: source-root ({source_root}) and output-root ({output_root}) "
            "must differ and must not contain each other"
        )

    warnings = [
        f"namespace '{ns}' does not end in '#' or '/'; it will match any IRI starting with it"
        for ns in namespaces
        if not ns.endswith(("#", "/"))
    ]

    cfg = Config(
        base_dir=base_dir,
        source_root=source_root,
        output_root=output_root,
        include=include,
        namespaces=namespaces,
        keep=keep,
        output_suffix=output_suffix,
    )
    return cfg, warnings
