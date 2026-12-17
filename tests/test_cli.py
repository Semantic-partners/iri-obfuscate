import shutil
from pathlib import Path

import pytest
from rdflib import Graph
from rdflib.compare import isomorphic

from conftest import REPO_ROOT
from uri_obfuscate import __version__
from uri_obfuscate.cli import main
from uri_obfuscate.hashing import obfuscate

SHOP = "https://example.org/ontology/shop#"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A fresh copy of examples/ as the working directory."""
    target = tmp_path / "repo"
    shutil.copytree(REPO_ROOT / "examples", target)
    monkeypatch.chdir(target)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    return target


PUBLISHED = Path("ontologies/published")


def test_examples_are_up_to_date(monkeypatch):
    monkeypatch.chdir(REPO_ROOT / "examples")
    assert main(["check"]) == 0


def test_write_then_check(repo):
    shutil.rmtree(repo / PUBLISHED)
    assert main(["write"]) == 0
    assert (repo / PUBLISHED / "shop/shop_obfuscated.ttl").exists()
    assert (repo / PUBLISHED / "shop-extra/extra_obfuscated.ttl").exists()
    assert (repo / PUBLISHED / "empty/empty_obfuscated.ttl").read_text() == ""
    assert main(["check"]) == 0


def test_check_detects_stale_source_change(repo, capsys):
    src = repo / "ontologies/approved/shop/shop.ttl"
    src.write_text(src.read_text().replace('"Product"@en', '"Article"@en'))
    assert main(["check"]) == 1
    assert "shop_obfuscated.ttl" in capsys.readouterr().out


def test_check_detects_missing_output(repo):
    (repo / PUBLISHED / "shop/shop_obfuscated.ttl").unlink()
    assert main(["check"]) == 1


def test_stale_output_removed(repo, capsys):
    stale = repo / PUBLISHED / "gone/gone_obfuscated.ttl"
    stale.parent.mkdir()
    stale.write_text("")
    notes = repo / PUBLISHED / "notes.md"
    notes.write_text("keep me")
    assert main(["check"]) == 1
    assert "gone_obfuscated.ttl" in capsys.readouterr().out
    assert main(["write"]) == 0
    assert not stale.exists()
    assert notes.exists()


def test_write_is_noop_when_unchanged(repo):
    # A blank node makes the serialisation order unstable; an unchanged graph must not be rewritten.
    src = repo / "ontologies/approved/shop/shop.ttl"
    assert "sh:property [" in src.read_text()
    out = repo / PUBLISHED / "shop/shop_obfuscated.ttl"
    before = (out.read_bytes(), out.stat().st_mtime_ns)
    assert main(["write"]) == 0
    assert (out.read_bytes(), out.stat().st_mtime_ns) == before


def test_idempotent_on_output(repo):
    """Running the tool on its own output gives the same output back."""
    config = repo / "again.yml"
    config.write_text(
        "source-root: ontologies/published\n"
        "output-root: again\n"
        "include: ['**/*.ttl']\n"
        "output-suffix: _again\n"
        f"namespaces: ['{SHOP}', 'https://example.org/ontology/shop-extra#']\n"
    )
    assert main(["write", "--config", str(config)]) == 0
    first = Graph().parse(repo / PUBLISHED / "shop/shop_obfuscated.ttl")
    second = Graph().parse(repo / "again/shop/shop_obfuscated_again.ttl")
    assert isomorphic(first, second)


def test_cross_file_reference(repo):
    order = obfuscate(SHOP + "Order", [SHOP])
    assert f"<{order}>" in Graph().parse(repo / PUBLISHED / "shop/shop_obfuscated.ttl").serialize(format="nt")
    assert f"<{order}>" in Graph().parse(repo / PUBLISHED / "shop-extra/extra_obfuscated.ttl").serialize(format="nt")


def test_protected_iris_stay_readable(repo):
    text = Graph().parse(repo / PUBLISHED / "shop-extra/extra_obfuscated.ttl").serialize(format="nt")
    assert "<https://example.org/ontology/shop-extra>" in text
    assert "<https://example.org/ontology/shop/1.0.0>" in text


def test_invalid_turtle(repo, capsys):
    broken = repo / "ontologies/approved/broken/broken.ttl"
    broken.parent.mkdir()
    broken.write_text("this is not turtle .")
    before = sorted(p.read_bytes() for p in (repo / PUBLISHED).rglob("*.ttl"))
    assert main(["write"]) == 2
    err = capsys.readouterr().err
    assert "ERROR" in err and "broken.ttl" in err
    assert sorted(p.read_bytes() for p in (repo / PUBLISHED).rglob("*.ttl")) == before
    assert not (repo / PUBLISHED / "broken").exists()


def test_config_error_exit_2(repo, capsys):
    cfg = repo / ".uri-obfuscate.yml"
    cfg.write_text(cfg.read_text() + "namspaces: []\n")
    assert main(["check"]) == 2
    assert "namspaces" in capsys.readouterr().err


def test_literal_warning_exit_0(repo, capsys):
    src = repo / "ontologies/approved/shop/shop.ttl"
    src.write_text(src.read_text() + f'\nshop:Order rdfs:seeAlso "{SHOP}Product" .\n')
    assert main(["write"]) == 0
    assert f"{SHOP}Product" in capsys.readouterr().err


def test_step_summary(repo, monkeypatch):
    summary = repo / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    (repo / PUBLISHED / "shop/shop_obfuscated.ttl").unlink()
    assert main(["check"]) == 1
    assert "shop_obfuscated.ttl" in summary.read_text()


def test_version(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_non_utf8_input(repo, capsys):
    bad = repo / "ontologies/approved/latin/latin.ttl"
    bad.parent.mkdir()
    bad.write_bytes('<https://example.org/x> <https://example.org/p> "caf\xe9" .\n'.encode("latin-1"))
    assert main(["check"]) == 2
    err = capsys.readouterr().err
    assert "ERROR" in err and "latin.ttl" in err and "not UTF-8" in err
