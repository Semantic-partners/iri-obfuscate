"""parity.compare_trees against a small fabricated "old" output."""

from pathlib import Path

import pytest
from rdflib import Graph, URIRef

from uri_obfuscate.cli import main
from uri_obfuscate.parity import compare_trees, old_style

NS = "https://example.org/ontology/shop#"
SUFFIX = "_obfuscated"

SOURCE = f"""@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix shop: <{NS}> .

<{NS}> a owl:Ontology .
shop:Product a owl:Class ; rdfs:label "Product"@en ; rdfs:isDefinedBy <{NS}> .
shop:price a owl:DatatypeProperty ; rdfs:domain shop:Product .
<{NS}item/42> rdfs:seeAlso <https://example.org/elsewhere/x> .
"""

CONFIG = f"""source-root: approved
output-root: published
include: ["**/*.ttl"]
namespaces: ["{NS}"]
"""


def old_output(text: str) -> str:
    """What the previous script would have written: every namespace IRI, even the bare one, hashed in hex."""
    def term(t):
        if isinstance(t, URIRef) and str(t).startswith(NS):
            return URIRef(old_style(NS, str(t)[len(NS):]))
        return t

    g = Graph()
    for triple in Graph().parse(data=text, format="turtle"):
        g.add(tuple(term(t) for t in triple))
    return g.serialize(format="turtle")


@pytest.fixture
def tree(tmp_path, monkeypatch):
    (tmp_path / "approved/shop").mkdir(parents=True)
    (tmp_path / "approved/shop/shop.ttl").write_text(SOURCE)
    (tmp_path / "approved/empty.ttl").write_text("")
    (tmp_path / ".uri-obfuscate.yml").write_text(CONFIG)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert main(["write"]) == 0
    old = {"shop/shop_obfuscated.ttl": old_output(SOURCE), "empty_obfuscated.ttl": ""}
    return tmp_path, old


def compare(root: Path, old: dict):
    return compare_trees(root / "approved", old, root / "published", SUFFIX, [NS], {NS})


def test_matching_outputs_are_ok(tree):
    root, old = tree
    report = compare(root, old)
    assert report.ok, report.summary()
    shop = next(f for f in report.files if f.path == "shop/shop_obfuscated.ttl")
    assert shop.old_rewritten == {NS, NS + "Product", NS + "price", NS + "item/42"}
    assert shop.new_rewritten == shop.old_rewritten - {NS}
    assert "OK (2 outputs)" in report.summary()


def test_missing_rewrite_is_reported(tree):
    root, old = tree
    out = root / "published/shop/shop_obfuscated.ttl"
    g = Graph().parse(out)
    hashed = next(s for s, p, o in g if str(p).endswith("domain"))
    g2 = Graph()
    for triple in g:
        g2.add(tuple(URIRef(NS + "price") if t == hashed else t for t in triple))
    out.write_text(g2.serialize(format="turtle"))
    report = compare(root, old)
    assert not report.ok
    assert "hashed by the old script only" in report.summary()
    assert NS + "price" in report.summary()


def test_extra_output_is_reported(tree):
    root, old = tree
    (root / "published/extra_obfuscated.ttl").write_text("")
    report = compare(root, old)
    assert not report.ok
    assert "not in old output: ['extra_obfuscated.ttl']" in report.summary()


def test_unresolved_old_hash_is_reported(tree):
    root, old = tree
    old["shop/shop_obfuscated.ttl"] += f"\n<{NS}{'0' * 64}> a <{NS}{'1' * 64}> .\n"
    report = compare(root, old)
    assert not report.ok
    assert "unresolved old hashes" in report.summary()


def test_expected_readable_must_have_been_hashed(tree):
    root, old = tree
    report = compare_trees(root / "approved", old, root / "published", SUFFIX, [NS], {NS + "unused"})
    assert not report.ok
    assert "not hashed by the old script" in report.summary()
