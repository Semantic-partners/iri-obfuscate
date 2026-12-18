from pathlib import Path

import pytest

from iri_obfuscate.config import Config, ConfigError
from iri_obfuscate.files import existing_outputs, output_path, select_inputs


def make_config(tmp_path: Path, include=("**/*.ttl",), suffix="_obfuscated") -> Config:
    source = tmp_path / "source"
    source.mkdir(exist_ok=True)
    return Config(
        base_dir=tmp_path,
        source_root=source,
        output_root=tmp_path / "output",
        include=tuple(include),
        namespaces=("https://example.org/ontology/shop#",),
        output_suffix=suffix,
    )


def touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")
    return path


def test_select_inputs(tmp_path):
    cfg = make_config(tmp_path)
    a = touch(cfg.source_root / "a.ttl")
    b = touch(cfg.source_root / "sub" / "b.ttl")
    touch(cfg.source_root / "sub" / "b_obfuscated.ttl")
    touch(cfg.source_root / "c.txt")
    assert select_inputs(cfg) == [a, b]


def test_select_inputs_deduplicates(tmp_path):
    cfg = make_config(tmp_path, include=["**/*.ttl", "*.ttl"])
    a = touch(cfg.source_root / "a.ttl")
    assert select_inputs(cfg) == [a]


def test_glob_matches_nothing(tmp_path):
    cfg = make_config(tmp_path, include=["**/*.ttl", "nope/*.ttl"])
    touch(cfg.source_root / "a.ttl")
    with pytest.raises(ConfigError, match="nope/\\*.ttl"):
        select_inputs(cfg)


def test_output_path(tmp_path):
    cfg = make_config(tmp_path)
    src = cfg.source_root / "sub" / "b.ttl"
    assert output_path(cfg, src) == cfg.output_root / "sub" / "b_obfuscated.ttl"
    cfg_pub = make_config(tmp_path, suffix="_pub")
    assert output_path(cfg_pub, src) == cfg.output_root / "sub" / "b_pub.ttl"


def test_existing_outputs(tmp_path):
    cfg = make_config(tmp_path)
    assert existing_outputs(cfg) == set()  # output-root does not exist yet
    x = touch(cfg.output_root / "x_obfuscated.ttl")
    y = touch(cfg.output_root / "deep" / "y_obfuscated.ttl")
    touch(cfg.output_root / "plain.ttl")
    touch(cfg.output_root / "notes_obfuscated.txt")
    touch(cfg.output_root / "README.md")
    touch(cfg.source_root / "z_obfuscated.ttl")
    assert existing_outputs(cfg) == {x, y}
