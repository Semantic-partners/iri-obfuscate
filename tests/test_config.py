from pathlib import Path

import pytest
import yaml

from iri_obfuscate.config import ConfigError, load_config

NS = "https://example.org/ontology/shop#"


def write_config(dir_: Path, **overrides) -> Path:
    data = {
        "source-root": "src",
        "output-root": "out",
        "include": ["**/*.ttl"],
        "namespaces": [NS],
    }
    data.update(overrides)
    data = {k: v for k, v in data.items() if v is not ...}
    dir_.mkdir(parents=True, exist_ok=True)
    (dir_ / "src").mkdir(exist_ok=True)
    path = dir_ / ".iri-obfuscate.yml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def test_load_minimal(tmp_path):
    cfg, warnings = load_config(write_config(tmp_path))
    assert warnings == []
    assert cfg.source_root.is_absolute() and cfg.output_root.is_absolute()
    assert cfg.base_dir == tmp_path.resolve()
    assert cfg.source_root == tmp_path.resolve() / "src"
    assert cfg.output_root == tmp_path.resolve() / "out"
    assert cfg.include == ("**/*.ttl",)
    assert cfg.namespaces == (NS,)
    assert cfg.keep == frozenset()
    assert cfg.output_suffix == "_obfuscated"


def test_include_defaults_to_all_turtle_files(tmp_path):
    cfg, _ = load_config(write_config(tmp_path, include=...))
    assert cfg.include == ("**/*.ttl",)


def test_optional_keys(tmp_path):
    keep = NS + "LegacyThing"
    cfg, _ = load_config(write_config(tmp_path, keep=[keep], **{"output-suffix": "_pub"}))
    assert cfg.keep == frozenset({keep})
    assert cfg.output_suffix == "_pub"


def test_paths_relative_to_config_dir(tmp_path):
    cfg, _ = load_config(write_config(tmp_path / "sub"))
    assert cfg.source_root == (tmp_path / "sub" / "src").resolve()
    assert cfg.output_root == (tmp_path / "sub" / "out").resolve()


def test_missing_key(tmp_path):
    with pytest.raises(ConfigError, match="namespaces"):
        load_config(write_config(tmp_path, namespaces=...))


def test_unknown_key(tmp_path):
    with pytest.raises(ConfigError, match="output-sufix"):
        load_config(write_config(tmp_path, **{"output-sufix": "_x"}))


def test_missing_config_file(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "nope.yml")


def test_empty_namespaces(tmp_path):
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, namespaces=[]))


def test_same_roots(tmp_path):
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, **{"output-root": "src"}))


@pytest.mark.parametrize(
    ("source", "output"),
    [("src", "src/out"), ("src/inner", "src")],
    ids=["output-inside-source", "source-inside-output"],
)
def test_overlapping_roots(tmp_path, source, output):
    (tmp_path / "src" / "inner").mkdir(parents=True)
    with pytest.raises(ConfigError):
        load_config(write_config(tmp_path, **{"source-root": source, "output-root": output}))


def test_absolute_glob(tmp_path):
    with pytest.raises(ConfigError, match="include"):
        load_config(write_config(tmp_path, include=["/etc/*.ttl"]))


def test_dotdot_glob(tmp_path):
    with pytest.raises(ConfigError, match=r"\.\."):
        load_config(write_config(tmp_path, include=["../*.ttl"]))


def test_missing_source_root(tmp_path):
    with pytest.raises(ConfigError, match="source-root"):
        load_config(write_config(tmp_path, **{"source-root": "missing"}))


def test_empty_suffix(tmp_path):
    with pytest.raises(ConfigError, match="output-suffix"):
        load_config(write_config(tmp_path, **{"output-suffix": ""}))


def test_namespace_without_separator_warns(tmp_path):
    ns = "https://example.org/ontology/shop"
    cfg, warnings = load_config(write_config(tmp_path, namespaces=[ns]))
    assert cfg.namespaces == (ns,)
    assert len(warnings) == 1 and ns in warnings[0]
