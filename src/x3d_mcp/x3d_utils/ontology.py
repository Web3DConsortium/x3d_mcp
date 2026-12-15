"""Loader for the X3D Ontology for Semantic Web (Turtle encoding).

Parses a bundled ontology into an rdflib Graph and provides local
SPARQL queries over that ontology and optional inline scene triples.
The ontology complements the X3DUOM: the X3DUOM
records each node's own metadata (fields, types, containerField), while
the ontology's property lattice (hasChild/hasParent with domains and
ranges) supports relationship queries such as "which node types may
parent a given node" that the X3DUOM index cannot answer directly.

Ontology answers are advisory; XSD and semantic validation remain the
ground truth for document validity.
"""

from functools import cache
from pathlib import Path
import re
from typing import Literal

import rdflib
from rdflib.plugins.sparql import prepareQuery
from rdflib.plugins.sparql.parserutils import CompValue


SCHEMAS_DIR = Path(__file__).resolve().parent.parent / "validation" / "schemas"
OntologyVersion = Literal["4.0", "4.1"]
ONTOLOGY_PATHS = {
    "4.0": SCHEMAS_DIR / "X3dOntology4.0.ttl",
    "4.1": SCHEMAS_DIR / "X3dOntology4.1.ttl",
}
ONTOLOGY_PATH = ONTOLOGY_PATHS["4.0"]

X3D_NS = "https://www.web3d.org/specifications/X3dOntology4.0#"
_STANDARD_PREFIXES = {
    "rdf": rdflib.RDF, "rdfs": rdflib.RDFS, "owl": rdflib.OWL,
    "xsd": rdflib.XSD, "dcterms": rdflib.DCTERMS,
}
# Prefix block for clients running queries against the 4.0 graph directly.
PREFIXES = "".join(f"PREFIX {k}: <{v}>\n"
                   for k, v in {"x3d": X3D_NS, **_STANDARD_PREFIXES}.items())


def _reject_remote_access(algebra: CompValue) -> None:
    """Refuse queries that would make rdflib fetch anything over the network.

    Queries arrive from MCP clients, possibly remote ones over HTTP. rdflib
    POSTs to any SERVICE endpoint and dereferences FROM / FROM NAMED graph
    URLs, which would turn query_ontology into an SSRF primitive. The
    ontology is entirely local, so neither feature is needed.
    """
    if algebra.name not in {"SelectQuery", "AskQuery"}:
        raise ValueError("Only SELECT and ASK queries are supported.")
    if algebra.get("datasetClause"):
        raise ValueError("FROM / FROM NAMED clauses are not allowed; "
                         "queries run against local triples only.")

    def walk(node) -> None:
        if isinstance(node, CompValue):
            if node.name == "ServiceGraphPattern":
                raise ValueError("SERVICE (federated) queries are not allowed; "
                                 "queries run against local triples only.")
            for value in node.values():
                walk(value)
        elif isinstance(node, (list, tuple)):
            for value in node:
                walk(value)

    walk(algebra)


class X3DOntology:
    """Parsed representation of the X3D Ontology."""

    def __init__(self, path: Path = ONTOLOGY_PATH):
        self._graph = rdflib.Graph()
        self._graph.parse(str(path), format="turtle")
        self._ns = rdflib.Namespace(dict(self._graph.namespaces())[""])

    @property
    def graph(self) -> rdflib.Graph:
        return self._graph

    def query(self, sparql: str, *, scene_ttl: str | None = None) -> list[dict]:
        """Run SELECT or ASK over the ontology and optional per-call scene."""
        # RDFLib binds just one prefix per namespace. Preserve x3d for
        # ontology queries and use the Web3D export convention for scenes.
        prefixes = dict(_STANDARD_PREFIXES)
        prefixes["x3d" if scene_ttl is None else "x3do"] = self._ns
        graph = self._graph
        if scene_ttl is not None:
            # Parse text only. A fixed base prevents relative IRIs from revealing
            # the working directory. Never add scene triples to the cached graph.
            graph = rdflib.Graph()
            try:
                graph.parse(data=scene_ttl, format="turtle", publicID="https://scene.invalid/")
            except Exception as exc:
                raise ValueError("Invalid scene_ttl. Supply inline Turtle text.") from exc
            if not graph:
                raise ValueError("scene_ttl must contain at least one triple.")
            namespaces = dict(graph.namespaces())
            if "x3do" in namespaces and str(namespaces["x3do"]) != str(self._ns):
                raise ValueError(f"Scene x3do prefix does not match <{self._ns}>. "
                                 "Choose the matching ontology_version.")
            if "" in namespaces:
                prefixes["scene"] = namespaces[""]

        # Bind prefixes as data so a scene namespace cannot inject query text.
        prepared = prepareQuery(sparql, initNs=prefixes)
        _reject_remote_access(prepared.algebra)
        if scene_ttl is not None:
            graph += self._graph
        result = graph.query(prepared)
        if result.type == "ASK":
            return [{"ask": bool(result.askAnswer)}]
        rows = []
        for binding in result:
            row = {}
            for var in result.vars:
                value = binding[var]
                row[str(var)] = self._render(value)
            rows.append(row)
        return rows

    def node_parents(self, node_type: str) -> list[dict]:
        """Return node types whose fields may contain the given node type.

        Walks properties that are subproperties of x3d:hasChild whose
        rdfs:range subsumes the node type, reporting each property's
        rdfs:domain as a candidate parent.
        """
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", node_type):
            return []
        sparql = """
SELECT DISTINCT ?parent ?field WHERE {
  ?field rdfs:subPropertyOf+ x3d:hasChild ;
         rdfs:range ?range ;
         rdfs:domain ?parent .
  x3d:%s rdfs:subClassOf* ?range .
  # Named, specific ranges only: the aggregate hasChildren-family
  # properties also carry a bare X3DNode range and anonymous union
  # ranges, which would admit every node type as a child.
  FILTER(isIRI(?range) && ?range != x3d:X3DNode)
}
ORDER BY ?parent
""" % node_type
        return self.query(sparql)

    def describe_term(self, term: str) -> dict:
        """Return labels, types, and super/sub relations for an ontology term."""
        uri = self._ns[term]
        g = self._graph
        if (uri, None, None) not in g:
            return {"error": f"Term not found in ontology: {term}"}

        def q(items):
            return sorted({self._render(x) for x in items})

        return {
            "term": term,
            "types": q(g.objects(uri, rdflib.RDF.type)),
            "labels": q(g.objects(uri, rdflib.RDFS.label)),
            "superClasses": q(g.objects(uri, rdflib.RDFS.subClassOf)),
            "subClasses": q(g.subjects(rdflib.RDFS.subClassOf, uri)),
            "superProperties": q(g.objects(uri, rdflib.RDFS.subPropertyOf)),
            "subProperties": q(g.subjects(rdflib.RDFS.subPropertyOf, uri)),
            "domains": q(g.objects(uri, rdflib.RDFS.domain)),
            "ranges": q(g.objects(uri, rdflib.RDFS.range)),
            "inverseOf": q(
                list(g.objects(uri, rdflib.OWL.inverseOf))
                + list(g.subjects(rdflib.OWL.inverseOf, uri))
            ),
        }

    def _render(self, value) -> str:
        """Render an rdflib term compactly (strip the x3d namespace)."""
        if isinstance(value, rdflib.URIRef):
            text = str(value)
            if text.startswith(self._ns):
                return text[len(self._ns):]
            return text
        if value is None:
            return ""
        return str(value)


@cache
def _load_ontology(path: Path) -> X3DOntology:
    return X3DOntology(path)


def get_ontology(version: OntologyVersion = "4.0") -> X3DOntology:
    """Cache each bundled ontology separately. Never interpret a version as a path."""
    if version not in ONTOLOGY_PATHS:
        raise ValueError("ontology_version must be 4.0 or 4.1")
    return _load_ontology(ONTOLOGY_PATHS[version])
