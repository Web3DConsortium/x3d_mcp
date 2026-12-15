"""Scene state manager for granular X3D scene construction.

Wraps x3d.py objects to provide node-by-node scene building with
UUID-based node tracking, DEF/USE management, and ROUTE support.
"""

from copy import copy
import uuid
import x3d.x3d as x3d_mod
from x3d.x3d import X3D, Scene, head, meta, ROUTE

from .x3duom import get_x3duom
from .encoding import model_xml, xml_to_json
from x3d_mcp.validation.semantic import _type_ancestry, _field_accepts


class SceneError(Exception):
    """Raised for invalid scene operations."""


class SceneManager:
    """Manages in-memory X3D scene state for granular tool operations."""

    def __init__(self):
        self._nodes: dict[str, object] = {}
        self._def_to_id: dict[str, str] = {}
        self._id_to_def: dict[str, str] = {}
        self._children: dict[str, list[str]] = {}
        self._parent: dict[str, str] = {}
        self._container_field: dict[str, str] = {}   # explicit per-node overrides
        self._routes: list[dict] = []
        self._metas: list[dict] = []
        self._profile = "Interchange"
        self._uom = get_x3duom()

    def create_node(self, node_type: str, **fields) -> str:
        """Create an X3D node and return its tracking ID."""
        concrete = self._uom.get_concrete_nodes()
        if node_type not in concrete:
            raise SceneError(f"Unknown node type: {node_type}")

        cls = getattr(x3d_mod, node_type, None)
        if cls is None:
            raise SceneError(f"x3d.py has no class for: {node_type}")

        if fields.get("USE"):
            if len(fields) != 1:
                raise SceneError("A USE reference cannot also define fields")
            original = self._def_to_id.get(fields["USE"])
            if original is None or type(self._nodes[original]) is not cls:
                raise SceneError("USE must reference a DEF of the same type")
            return self.use_node(fields["USE"])
        name = fields.get("DEF")
        if name and name in self._def_to_id:
            raise SceneError(f"DEF name already in use: {name}")
        node = cls(**fields)
        node_id = str(uuid.uuid4())
        self._nodes[node_id] = node
        if name:
            self._id_to_def[node_id] = name
            self._def_to_id[name] = node_id
        self._children[node_id] = []
        return node_id

    def set_field(self, node_id: str, field_name: str, value) -> None:
        """Set a field value on an existing node."""
        node = self._get_node(node_id)
        node_type = type(node).__name__
        if field_name == "DEF":
            self.def_node(node_id, value)
            return
        if field_name == "USE" or node.USE:
            raise SceneError("Use use_node to create a reference, and edit its DEF")
        node_fields = self._uom.get_node_fields(node_type)
        field_names = {f["name"] for f in node_fields}

        if field_name not in field_names:
            raise SceneError(f"{node_type} has no field '{field_name}'")

        setattr(node, field_name, value)

    def add_child(self, parent_id: str, child_id: str,
                  container_field: str | None = None) -> None:
        """Add a child node to a parent node.

        container_field selects which of the parent's fields the child goes into.
        When omitted, the child's *default* containerField is used. Pass it
        explicitly for non-default placement -- e.g. a texture into a
        PhysicalMaterial ('baseTexture'), or an HAnim skeleton root ('skeleton').
        Placement is materialised at serialization time (see _collect_tree).
        """
        parent = self._get_node(parent_id)
        child = self._get_node(child_id)
        if parent.USE:
            raise SceneError("A USE reference cannot have children")
        # A USE also has an implicit edge to its original DEF.
        pending = [child_id]
        seen = set()
        while pending:
            current = pending.pop()
            if current == parent_id:
                raise SceneError("Cannot create a scene graph cycle")
            if current in seen:
                continue
            seen.add(current)
            pending.extend(self._children[current])
            original = self._def_to_id.get(self._nodes[current].USE)
            if original:
                pending.append(original)

        child_type = type(child).__name__
        parent_type = type(parent).__name__
        slot = container_field or self._uom.get_container_field(child_type)
        field = next((f for f in self._uom.get_node_fields(parent_type)
                      if f["name"] == slot), None)
        if not field:
            raise SceneError(f"{parent_type} has no field '{slot}'")
        ancestry = _type_ancestry(child_type, self._uom.get_concrete_nodes(),
                                  self._uom.get_abstract_types())
        if (field["accessType"] in {"inputOnly", "outputOnly"}
                or not _field_accepts(field, ancestry)):
            raise SceneError(f"{parent_type}.{slot} cannot contain {child_type}")
        if field["type"] == "SFNode" and any(
            cid != child_id and self._effective_cf(cid) == slot
            for cid in self._children[parent_id]
        ):
            raise SceneError(f"{parent_type}.{slot} already has a child")

        # Do all checks before detaching the child from its previous parent.
        self._container_field.pop(child_id, None)
        if container_field:
            self._container_field[child_id] = container_field

        if child_id in self._parent:
            old_parent = self._parent[child_id]
            self._children[old_parent].remove(child_id)

        self._children[parent_id].append(child_id)
        self._parent[child_id] = parent_id

    def _effective_cf(self, node_id: str) -> str | None:
        """The containerField a child will use: explicit override, else default."""
        return self._container_field.get(node_id) or \
            self._uom.get_container_field(type(self._nodes[node_id]).__name__)

    def _field_is_mfnode(self, parent_type: str, field_name: str) -> bool:
        for f in self._uom.get_node_fields(parent_type):
            if f["name"] == field_name:
                return f.get("type") == "MFNode"
        return False

    def def_node(self, node_id: str, def_name: str) -> None:
        """Assign a DEF name to a node."""
        node = self._get_node(node_id)

        if node.USE or not isinstance(def_name, str) or not def_name.strip():
            raise SceneError("DEF requires a nonempty name on a non-USE node")
        if self._id_to_def.get(node_id) == def_name:
            return
        if def_name in self._def_to_id:
            raise SceneError(f"DEF name already in use: {def_name}")

        node.DEF = def_name
        if node_id in self._id_to_def:
            old_def = self._id_to_def[node_id]
            del self._def_to_id[old_def]
            for ref in self._nodes.values():
                if ref.USE == old_def:
                    ref.USE = def_name
            for route in self._routes:
                for key in ("fromNode", "toNode"):
                    if route[key] == old_def:
                        route[key] = def_name

        # Workaround: x3d.py DEF setter sets USE=None, but XML() checks
        # USE=="" to decide whether to output attributes. Reset to "".
        node.USE = ""
        self._def_to_id[def_name] = node_id
        self._id_to_def[node_id] = def_name

    def use_node(self, def_name: str) -> str:
        """Create a USE reference to a DEF'd node. Returns new node ID."""
        if def_name not in self._def_to_id:
            raise SceneError(f"No node with DEF name: {def_name}")

        original_id = self._def_to_id[def_name]
        original = self._nodes[original_id]
        node_type = type(original).__name__

        cls = getattr(x3d_mod, node_type)
        use_node = cls(USE=def_name)

        node_id = str(uuid.uuid4())
        self._nodes[node_id] = use_node
        self._children[node_id] = []
        return node_id

    def add_route(self, from_node: str, from_field: str,
                  to_node: str, to_field: str) -> None:
        """Add a ROUTE between two node fields."""
        if from_node not in self._id_to_def:
            raise SceneError(f"Source node has no DEF name (node_id={from_node})")
        if to_node not in self._id_to_def:
            raise SceneError(f"Target node has no DEF name (node_id={to_node})")

        self._routes.append({
            "fromNode": self._id_to_def[from_node],
            "fromField": from_field,
            "toNode": self._id_to_def[to_node],
            "toField": to_field,
        })

    def remove_node(self, node_id: str) -> None:
        """Remove a node from the scene."""
        self._get_node(node_id)

        pending = [node_id]
        removed = set()
        while pending:
            current = pending.pop()
            removed.add(current)
            pending.extend(self._children[current])
        names = {self._id_to_def[nid] for nid in removed if nid in self._id_to_def}
        # USEs are leaves and may occur inside or outside the removed subtree.
        removed.update(nid for nid, node in self._nodes.items() if node.USE in names)
        self._routes = [r for r in self._routes
                        if r["fromNode"] not in names and r["toNode"] not in names]
        for nid in removed:
            parent = self._parent.pop(nid, None)
            if parent is not None and parent not in removed:
                self._children[parent].remove(nid)
            if nid in self._id_to_def:
                del self._def_to_id[self._id_to_def.pop(nid)]
            self._container_field.pop(nid, None)
            del self._children[nid]
            del self._nodes[nid]

    def add_meta(self, name: str, content: str) -> None:
        """Add a meta tag to the scene head."""
        self._metas.append({"name": name, "content": content})

    def set_profile(self, profile: str) -> None:
        """Set the X3D profile."""
        profiles = self._uom.get_profiles()
        if profile not in profiles:
            raise SceneError(f"Unknown profile: {profile}")
        self._profile = profile

    def get_model(self) -> X3D:
        """Build and return the complete X3D model."""
        head_children = [meta(name=m["name"], content=m["content"])
                         for m in self._metas]
        h = head(children=head_children) if head_children else None

        scene_children = []
        root_ids = [nid for nid in self._nodes if nid not in self._parent]
        for nid in root_ids:
            self._collect_tree(nid, scene_children)

        for r in self._routes:
            scene_children.append(ROUTE(
                fromNode=r["fromNode"], fromField=r["fromField"],
                toNode=r["toNode"], toField=r["toField"],
            ))

        return X3D(
            profile=self._profile,
            version="4.1",
            head=h,
            Scene=Scene(children=scene_children),
        )

    def _collect_tree(self, node_id: str, out: list) -> None:
        """Recursively collect a node and its children for scene assembly."""
        # Assemble into a fresh object. Writing child fields onto stored nodes
        # leaves stale values because some SFNode setters silently ignore None.
        node = copy(self._nodes[node_id])
        node_type = type(node).__name__
        child_ids = self._children.get(node_id, [])

        if child_ids:
            # group fully-assembled child subtrees by their (effective) containerField
            groups: dict[str, list] = {}
            for cid in child_ids:
                cf = self._effective_cf(cid)
                if not cf:
                    continue
                sub: list = []
                self._collect_tree(cid, sub)
                if sub:
                    groups.setdefault(cf, []).append(sub[0])
            for cf, child_nodes in groups.items():
                if self._field_is_mfnode(node_type, cf):
                    setattr(node, cf, child_nodes)         # MFNode -> list
                else:
                    setattr(node, cf, child_nodes[0])      # SFNode -> single

        out.append(node)

    def to_xml(self) -> str:
        """x3d.py 4.0.65.8 emits explicit non-default container fields."""
        return model_xml(self.get_model())

    def to_json(self) -> str:
        """Serialize scene to X3D JSON encoding."""
        return xml_to_json(self.to_xml())

    def to_vrml(self) -> str:
        """Serialize scene to ClassicVRML encoding."""
        return self.get_model().VRML()

    def reset(self) -> None:
        """Clear all scene state."""
        self.__init__()

    def _get_node(self, node_id: str) -> object:
        """Get a node by ID, raising SceneError if not found."""
        if node_id not in self._nodes:
            raise SceneError(f"No node with ID: {node_id}")
        return self._nodes[node_id]
