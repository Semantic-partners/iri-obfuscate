"""The uri-obfuscate command line.

    uri-obfuscate check [--config PATH]   are the obfuscated files up to date?
    uri-obfuscate write [--config PATH]   regenerate them
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .config import DEFAULT_CONFIG, ConfigError, load_config
from .rewrite import CollisionError
from .run import ParseError, apply, build_plan, diff

OK, STALE, ERROR = 0, 1, 2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="uri-obfuscate",
        description="Generate copies of Turtle ontologies with hashed IRIs.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("check", "check that the obfuscated files are up to date; changes nothing"),
        ("write", "regenerate the obfuscated files and remove stale ones"),
    ):
        sub = commands.add_parser(name, help=help_text, description=help_text)
        sub.add_argument(
            "--config",
            type=Path,
            default=Path(DEFAULT_CONFIG),
            help=f"path to the config file (default: {DEFAULT_CONFIG})",
        )
    return parser


def _show(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def _summary(title: str, paths: list[str], warnings: list[str]) -> None:
    """Append a short Markdown report to the GitHub job summary, when running in Actions."""
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if not target:
        return
    lines = [f"### uri-obfuscate: {title}", ""]
    lines += [f"- `{p}`" for p in paths]
    if warnings:
        lines += ["", "**Warnings**", ""] + [f"- {w}" for w in warnings]
    with open(target, "a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n\n")


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        cfg, config_warnings = load_config(args.config)
        plan = build_plan(cfg)
    except (ConfigError, ParseError, CollisionError) as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return ERROR

    warnings = config_warnings + plan.warnings
    for warning in warnings:
        print(f"WARNING {warning}", file=sys.stderr)

    if args.command == "check":
        changed = [_show(p, cfg.base_dir) for p in diff(plan)]
        if not changed:
            print("Obfuscated files are up to date.")
            _summary("up to date", [], warnings)
            return OK
        print("Obfuscated files are out of date (run `uri-obfuscate write` and commit):")
        for path in changed:
            print(f"  {path}")
        _summary("out of date", changed, warnings)
        return STALE

    touched = [_show(p, cfg.base_dir) for p in apply(plan)]
    if touched:
        print("Updated:")
        for path in touched:
            print(f"  {path}")
    else:
        print("Nothing to update.")
    _summary("updated" if touched else "nothing to update", touched, warnings)
    return OK


if __name__ == "__main__":
    sys.exit(main())
