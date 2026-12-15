"""Semantic-web query tools backed by the X3D Ontology.

Exposes the bundled X3D Ontology (Turtle encoding) for SPARQL queries
and canned relationship lookups. These tools answer questions about the
X3D type system that the X3DUOM index cannot, such as the closed set of
node types whose fields may legally contain a given node.

Ontology answers are advisory: the ontology's property ranges are in
places broader than the XSD content models, so XSD validation (level 3)
and semantic checks (level 4) remain the ground truth for validity.
"""

import json

from mcp.server.fastmcp import FastMCP

from x3d_mcp.x3d_utils.ontology import ONTOLOGY_PATHS, OntologyVersion, get_ontology


def _query(sparql: str, version: OntologyVersion, scene_ttl: str | None = None) -> str:
    try:
        rows = get_ontology(version).query(sparql, scene_ttl=scene_ttl)
    except Exception as e:
        return json.dumps({"error": f"SPARQL error: {e}"})
    return json.dumps({"rows": rows, "count": len(rows)}, indent=2)


def register(mcp: FastMCP):

    @mcp.resource("x3d://ontology/4.0", mime_type="text/turtle")
    def x3d_ontology() -> str:
        """Read the bundled Web3D X3D 4.0 ontology used by query_ontology."""
        return ONTOLOGY_PATHS["4.0"].read_text(encoding="utf-8")

    @mcp.resource("x3d://ontology/4.1", mime_type="text/turtle")
    def x3d_ontology_draft() -> str:
        """Read the optional Web3D X3D 4.1 draft ontology."""
        return ONTOLOGY_PATHS["4.1"].read_text(encoding="utf-8")

    @mcp.tool()
    def query_ontology(sparql: str, ontology_version: OntologyVersion = "4.0") -> str:
        """Run a SPARQL SELECT or ASK query against the X3D Ontology.

        Predeclared prefixes include x3d, owl, rdf, rdfs, xsd and dcterms.
        Use x3d for ontology classes such as x3d:Sphere. Containment uses
        x3d:hasChild / x3d:hasParent with per-field subproperties
        carrying rdfs:domain and rdfs:range.

        Args:
            sparql: The SPARQL query text (SELECT or ASK).
            ontology_version: Bundled ontology, 4.0 by default or 4.1 draft.
        """
        return _query(sparql, ontology_version)

    @mcp.tool()
    def query_scene_semantics(scene_ttl: str, sparql: str,
                              ontology_version: OntologyVersion = "4.0") -> str:
        """Query inline scene Turtle together with the local X3D ontology.

        Example Archives exports use :Name for DEF, :Name-USE-1 for reuse,
        positional names like :Shape_2_2_1 and styleSelection for FontStyle.style.
        Use scene: for the Turtle default namespace and x3do: for the
        selected ontology. Try SELECT ?s WHERE { ?s a x3do:Shape }.
        Only SELECT and ASK are allowed. No SERVICE, FROM or external retrieval.
        Scene triples are discarded after each call.

        Args:
            scene_ttl: The full text of a .ttl export. Paths, URLs and XML are unsupported.
            sparql: The SPARQL query. Use LIMIT for large result sets.
            ontology_version: Match the export's x3do prefix, 4.0 or 4.1 draft.
        """
        return _query(sparql, ontology_version, scene_ttl)

    @mcp.tool()
    def node_parents(node_type: str, ontology_version: OntologyVersion = "4.0") -> str:
        """List node types whose fields may contain the given node type.

        Answers "which node types may legally parent this node" from the
        X3D Ontology's containment property lattice. Each result names
        the candidate parent class and the field property that admits the
        child. Results are advisory; validate composed scenes with
        validate_x3d for ground truth.

        Args:
            node_type: The X3D node type name (e.g. "Sphere", "Material").
            ontology_version: Bundled ontology, 4.0 by default or 4.1 draft.
        """
        onto = get_ontology(ontology_version)
        rows = onto.node_parents(node_type)
        if not rows:
            return json.dumps({
                "error": f"No parents found; is '{node_type}' an X3D node type?"
            })
        return json.dumps({"nodeType": node_type, "parents": rows}, indent=2)

    @mcp.tool()
    def describe_ontology_term(term: str, ontology_version: OntologyVersion = "4.0") -> str:
        """Describe an X3D Ontology class or property.

        Returns labels, rdf types, super/sub classes and properties,
        domains, ranges, and inverse properties for the named term.

        Args:
            term: Ontology term name (e.g. "Sphere", "hasChild", "geometry").
            ontology_version: Bundled ontology, 4.0 by default or 4.1 draft.
        """
        onto = get_ontology(ontology_version)
        return json.dumps(onto.describe_term(term), indent=2)
