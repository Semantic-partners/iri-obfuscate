from pathlib import Path

import pytest
from rdflib import Graph, Literal, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import OWL, RDF, RDFS

from uri_obfuscate import rewrite
from uri_obfuscate.config import Config
from uri_obfuscate.hashing import obfuscate
from uri_obfuscate.rewrite import (
    CollisionError,
    check_collisions,
    protected_iris,
    rewrite_graph,
)

SHOP = "https://example.org/ontology/shop#"
ONTOLOGY = "https://example.org/ontology/shop"

PREFIXES = f"""
@prefix shop: <{SHOP}> .
@prefix other: <https://example.org/other#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix vaem: <http://www.linkedmodel.org/schema/vaem#> .
"""


def make_cfg(keep=()) -> Config:
    return Config(
        base_dir=Path("."),
        source_root=Path("."),
        output_root=Path("."),
        include=("**/*.ttl",),
        namespaces=(SHOP,),
        keep=frozenset(keep),
    )


def parse(body: str) -> Graph:
    return Graph().parse(data=PREFIXES + body, format="turtle")


def run(body: str, keep=()):
    g = parse(body)
    cfg = make_cfg(keep)
    return g, rewrite_graph(g, cfg, protected_iris([g], cfg), source="test.ttl")


def iris(g: Graph) -> set[str]:
    return {str(t) for triple in g for t in triple if isinstance(t, URIRef)}


def ob(iri: str) -> str:
    return obfuscate(iri, (SHOP,))


def test_rewrites_listed_namespace_only():
    _, res = run('shop:Order a owl:Class ; rdfs:label "Order"@en ; rdfs:seeAlso other:Thing .')
    found = iris(res.graph)
    assert SHOP + "Order" not in found
    assert ob(SHOP + "Order") in found
    assert {str(OWL.Class), str(RDFS.label), "https://example.org/other#Thing"} <= found
    assert res.mapping == {SHOP + "Order": ob(SHOP + "Order")}


def test_subject_predicate_object():
    _, res = run("shop:Order shop:hasLine shop:Line . shop:Line shop:hasLine shop:Order .")
    order, line, has = (URIRef(ob(SHOP + x)) for x in ("Order", "Line", "hasLine"))
    assert set(res.graph) == {(order, has, line), (line, has, order)}


def test_literals_untouched():
    g, res = run(
        'shop:Order rdfs:label "Order"@en ; shop:spec [ shop:width 3 ; shop:note [ rdfs:label "x" ] ] .'
    )
    assert (URIRef(ob(SHOP + "Order")), RDFS.label, Literal("Order", lang="en")) in res.graph
    back = {URIRef(v): URIRef(k) for k, v in res.mapping.items()}
    restored = Graph()
    for triple in res.graph:
        restored.add(tuple(back.get(t, t) for t in triple))
    assert isomorphic(restored, g)


def test_protected_ontology_iri():
    _, res = run(f"<{ONTOLOGY}> a owl:Ontology . shop:Order a owl:Class .")
    assert (URIRef(ONTOLOGY), RDF.type, OWL.Ontology) in res.graph


def test_protected_version_and_imports():
    _, res = run(
        f"""<{ONTOLOGY}> a owl:Ontology ;
            owl:versionIRI shop:0.1.0 ;
            owl:imports shop:base ;
            owl:priorVersion shop:0.0.9 .
        shop:Order a owl:Class ."""
    )
    found = iris(res.graph)
    assert {SHOP + "0.1.0", SHOP + "base", SHOP + "0.0.9"} <= found
    assert SHOP + "Order" not in found


def test_bare_namespace_ontology_iri():
    _, res = run(f"<{SHOP}> a owl:Ontology . shop:Order a owl:Class ; rdfs:isDefinedBy <{SHOP}> .")
    assert (URIRef(SHOP), RDF.type, OWL.Ontology) in res.graph
    assert (URIRef(ob(SHOP + "Order")), RDFS.isDefinedBy, URIRef(SHOP)) in res.graph


def test_protected_across_files():
    onto = SHOP + "core"
    a = parse(f"<{onto}> a owl:Ontology .")
    b = parse(f"shop:Order rdfs:isDefinedBy <{onto}> .")
    cfg = make_cfg()
    res = rewrite_graph(b, cfg, protected_iris([a, b], cfg))
    assert (URIRef(ob(SHOP + "Order")), RDFS.isDefinedBy, URIRef(onto)) in res.graph


def test_keep_list():
    _, res = run("shop:Order shop:hasLine shop:Line .", keep=[SHOP + "hasLine"])
    assert set(res.graph) == {
        (URIRef(ob(SHOP + "Order")), URIRef(SHOP + "hasLine"), URIRef(ob(SHOP + "Line")))
    }


def test_already_obfuscated_passthrough():
    _, first = run(
        f'<{ONTOLOGY}> a owl:Ontology . shop:Order shop:hasLine [ rdfs:label "x" ] ; shop:next shop:Line .'
    )
    cfg = make_cfg()
    second = rewrite_graph(first.graph, cfg, protected_iris([first.graph], cfg))
    assert isomorphic(second.graph, first.graph)
    assert iris(second.graph) == iris(first.graph)
    assert second.mapping == {}


def test_literal_warning():
    _, res = run(f'shop:Order rdfs:comment "See {SHOP}Order for details" .')
    assert len(res.warnings) == 1
    assert SHOP + "Order" in res.warnings[0]
    assert str(RDFS.comment) in res.warnings[0]
    assert res.warnings[0].startswith("test.ttl: ")


def test_literal_bare_namespace_no_warning():
    _, res = run(f'<{SHOP}> vaem:namespace "{SHOP}"^^xsd:anyURI .')
    assert res.warnings == []


def test_prefix_bindings_copied():
    _, res = run("shop:Order a owl:Class .")
    assert dict(res.graph.namespaces())["shop"] == URIRef(SHOP)
    assert "@prefix shop:" in res.graph.serialize(format="turtle")


def test_collision_detected(monkeypatch):
    def fake(iri, prefixes):
        return SHOP + "aaaaaaaaaaaaaaaa" if iri.startswith(SHOP) else None

    monkeypatch.setattr(rewrite.hashing, "obfuscate", fake)
    cfg = make_cfg()
    a = rewrite_graph(parse("shop:Order rdfs:label 'o' ."), cfg, set())
    b = rewrite_graph(parse("shop:Line rdfs:label 'l' ."), cfg, set())
    with pytest.raises(CollisionError) as exc:
        check_collisions([a, b])
    assert SHOP + "Order" in str(exc.value)
    assert SHOP + "Line" in str(exc.value)


def test_no_collision_for_same_iri_in_two_files():
    cfg = make_cfg()
    a = rewrite_graph(parse("shop:Order a owl:Class ."), cfg, set())
    b = rewrite_graph(parse("shop:Order rdfs:label 'x' ."), cfg, set())
    check_collisions([a, b])


def test_literal_with_protected_iri_no_warning():
    ttl = PREFIXES + f"""
    <{SHOP}> a owl:Ontology ;
        owl:versionIRI <{SHOP}1.0.0> ;
        rdfs:comment "Version IRI is {SHOP}1.0.0" .
    """
    g = Graph().parse(data=ttl, format="turtle")
    cfg = make_cfg()
    result = rewrite_graph(g, cfg, protected_iris([g], cfg))
    assert result.warnings == []


def test_literal_namespace_in_prose_no_warning():
    ttl = PREFIXES + f"""
    shop:Order rdfs:comment "Statuses live in a separate vocabulary ({SHOP})." .
    """
    g = Graph().parse(data=ttl, format="turtle")
    cfg = make_cfg()
    assert rewrite_graph(g, cfg, protected_iris([g], cfg)).warnings == []


def test_datatype_rewritten():
    ttl = PREFIXES + 'shop:Order shop:code "A1"^^shop:Code .\nshop:Code a rdfs:Datatype .\n'
    g = Graph().parse(data=ttl, format="turtle")
    cfg = make_cfg()
    out = rewrite_graph(g, cfg, protected_iris([g], cfg)).graph
    code = URIRef(obfuscate(SHOP + "Code", [SHOP]))
    literals = [o for o in out.objects() if isinstance(o, Literal)]
    assert literals == [Literal("A1", datatype=code)]
    assert (code, RDF.type, RDFS.Datatype) in out


def test_collision_with_hash_shaped_source():
    hashed = obfuscate(SHOP + "Order", [SHOP])
    ttl = PREFIXES + f"shop:Order rdfs:label \"a\" .\n<{hashed}> rdfs:label \"b\" .\n"
    g = Graph().parse(data=ttl, format="turtle")
    cfg = make_cfg()
    with pytest.raises(CollisionError):
        check_collisions([rewrite_graph(g, cfg, protected_iris([g], cfg))])
