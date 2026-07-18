"""URDF -> structured model, using only xml.etree.ElementTree (stdlib).

No ROS install is required or used. This module does not expand xacro
macros; if the input is a xacro file it is expected to already have been
expanded upstream (e.g. by `xacro` on a machine that has ROS, or by
whatever pipeline produced the .urdf). This tool only ever reads plain
URDF/XML.
"""
import xml.etree.ElementTree as ET


class URDFParseError(Exception):
    """Raised only for XML that cannot be parsed at all (malformed XML,
    missing <robot> root). Structural problems *within* an otherwise
    well-formed URDF (bad joint refs, missing limits, etc.) are NOT
    parse errors -- they are findings, produced by the check modules."""


def _text_attr(elem, name, default=None):
    if elem is None:
        return default
    return elem.get(name, default)


def _parse_origin(elem):
    origin = elem.find("origin") if elem is not None else None
    if origin is None:
        return {"xyz": None, "rpy": None}
    return {"xyz": origin.get("xyz"), "rpy": origin.get("rpy")}


def _parse_inertial(link_elem):
    inertial = link_elem.find("inertial")
    if inertial is None:
        return None
    mass_elem = inertial.find("mass")
    mass = _text_attr(mass_elem, "value")
    inertia_elem = inertial.find("inertia")
    inertia = None
    if inertia_elem is not None:
        inertia = {
            k: inertia_elem.get(k)
            for k in ("ixx", "ixy", "ixz", "iyy", "iyz", "izz")
        }
    return {
        "mass_raw": mass,
        "inertia_raw": inertia,
        "has_mass_elem": mass_elem is not None,
        "has_inertia_elem": inertia_elem is not None,
    }


def _parse_geometry_meshes(container_elem, tag):
    """tag is 'visual' or 'collision'. Returns (present: bool, mesh_filenames: list)."""
    meshes = []
    present = False
    for g in container_elem.findall(tag):
        present = True
        geom = g.find("geometry")
        if geom is None:
            continue
        mesh = geom.find("mesh")
        if mesh is not None:
            fn = mesh.get("filename")
            if fn:
                meshes.append(fn)
    return present, meshes


def _parse_link(link_elem):
    name = link_elem.get("name")
    inertial = _parse_inertial(link_elem)
    visual_present, visual_meshes = _parse_geometry_meshes(link_elem, "visual")
    collision_present, collision_meshes = _parse_geometry_meshes(link_elem, "collision")
    return {
        "name": name,
        "inertial": inertial,
        "has_visual": visual_present,
        "has_collision": collision_present,
        "visual_meshes": visual_meshes,
        "collision_meshes": collision_meshes,
    }


def _parse_joint(joint_elem):
    name = joint_elem.get("name")
    jtype = joint_elem.get("type")
    parent_elem = joint_elem.find("parent")
    child_elem = joint_elem.find("child")
    parent = parent_elem.get("link") if parent_elem is not None else None
    child = child_elem.get("link") if child_elem is not None else None
    limit_elem = joint_elem.find("limit")
    limit = None
    if limit_elem is not None:
        limit = {
            "lower": limit_elem.get("lower"),
            "upper": limit_elem.get("upper"),
            "velocity": limit_elem.get("velocity"),
            "effort": limit_elem.get("effort"),
        }
    axis_elem = joint_elem.find("axis")
    axis = axis_elem.get("xyz") if axis_elem is not None else None
    return {
        "name": name,
        "type": jtype,
        "parent": parent,
        "child": child,
        "has_limit_elem": limit_elem is not None,
        "limit": limit,
        "axis": axis,
        "origin": _parse_origin(joint_elem),
    }


class ParsedURDF(object):
    """Structured, order-preserving representation of a URDF document.

    `links` and `joints` are lists (document order preserved -- ElementTree
    iterates elements in document order, which is itself deterministic)
    rather than dicts, because URDF permits duplicate names and detecting
    that duplication is one of this tool's checks; collapsing into a dict
    keyed by name would silently destroy the very evidence we need.
    """

    def __init__(self, robot_name, links, joints, source_path=None):
        self.robot_name = robot_name
        self.links = links
        self.joints = joints
        self.source_path = source_path

    def link_names(self):
        return [l["name"] for l in self.links]

    def joint_names(self):
        return [j["name"] for j in self.joints]


def parse_urdf_file(path):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    return parse_urdf_string(text, source_path=path)


def parse_urdf_string(text, source_path=None):
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise URDFParseError("XML is not well-formed: %s" % e)

    if root.tag != "robot":
        raise URDFParseError(
            "root element is <%s>, expected <robot>" % root.tag
        )

    robot_name = root.get("name")
    links = [_parse_link(l) for l in root.findall("link")]
    joints = [_parse_joint(j) for j in root.findall("joint")]

    return ParsedURDF(robot_name, links, joints, source_path=source_path)
