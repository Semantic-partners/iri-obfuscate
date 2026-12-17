"""Keep the README's examples true."""

import re

import yaml

from conftest import REPO_ROOT
from uri_obfuscate.hashing import obfuscate

README = (REPO_ROOT / "README.md").read_text(encoding="utf-8")


def code_blocks(language: str) -> list[str]:
    return re.findall(rf"```{language}\n(.*?)```", README, flags=re.S)


NAMESPACES = ["https://example.org/ontology/shop#", "https://example.org/data/shop/"]


def test_hash_table_rows():
    rows = re.findall(
        r"^\| `(https://[^`]+)` \| `([^`]+)` \| (?:`([^`]*)`|\(empty\)) \| `([^`]+)` \| `(https://[^`]+)` \|$",
        README,
        flags=re.M,
    )
    assert len(rows) == 4
    for iri, hashed_part, class_part, id_part, result in rows:
        assert obfuscate(iri, NAMESPACES) == result
        namespace = result[: -16]
        assert iri == namespace + hashed_part
        assert hashed_part == (f"{class_part}{hashed_part[len(class_part)]}{id_part}" if class_part else id_part)
    for namespace in NAMESPACES:
        assert f"`{namespace}`" in README


def test_intro_example():
    before, after = re.search(r"(https://example\.org/ontology/shop#Order)\s+→\s+(\S+)", README).groups()
    assert obfuscate(before, ["https://example.org/ontology/shop#"]) == after


def test_python_snippet_runs():
    (snippet,) = [b for b in code_blocks("python")]
    exec(snippet, {})


def test_workflow_block():
    (workflow,) = [b for b in code_blocks("yaml") if "runs-on" in b]
    parsed = yaml.safe_load(workflow)
    steps = parsed["jobs"]["obfuscate"]["steps"]
    assert steps[-1]["uses"] == "Semantic-partners/uri-obfuscate@v1"
    assert parsed["jobs"]["obfuscate"]["permissions"] == {"contents": "write", "statuses": "write"}


def test_workflow_matches_act_tests():
    """The act tests run exactly the workflow the README shows."""
    from acthelpers import WORKFLOW

    (workflow,) = [b for b in code_blocks("yaml") if "runs-on" in b]
    assert WORKFLOW.format(with_block="") == workflow


def test_config_block_is_valid(tmp_path):
    from uri_obfuscate.config import load_config

    (config,) = [b for b in code_blocks("yaml") if "source-root" in b]
    (tmp_path / "ontologies/approved").mkdir(parents=True)
    path = tmp_path / ".uri-obfuscate.yml"
    path.write_text(config)
    cfg, warnings = load_config(path)
    assert cfg.output_suffix == "_obfuscated"
    assert warnings == []
