"""Mesh-file presence checks.

This ONLY checks whether a file exists at the resolved path. It does not
parse, validate, or open the mesh file's contents in any way -- a zero-byte
or corrupt .stl still counts as "present" here. See README Limitations.
"""
import os
from .util import make_finding

PACKAGE_PREFIX = "package://"


def resolve_mesh_path(filename, mesh_root):
    """Resolve a URDF mesh filename to a filesystem path under mesh_root.

    Supported forms:
      - "package://<pkg_name>/<rest>"  -> mesh_root/<rest>
        (the package name itself is stripped; this tool does not resolve
        ROS package names to filesystem locations -- see Limitations)
      - "file://<rest>"                -> mesh_root/<rest> (rest may be absolute)
      - any relative path              -> mesh_root/<relative path>
      - an absolute path               -> used as-is (not joined to mesh_root)

    Returns (resolved_path, note) where note explains ambiguity, or None.
    """
    if filename is None:
        return None, "no filename given"

    note = None
    raw = filename

    if raw.startswith(PACKAGE_PREFIX):
        rest = raw[len(PACKAGE_PREFIX):]
        parts = rest.split("/", 1)
        rest_path = parts[1] if len(parts) == 2 else ""
        note = ("package:// URI: package name '%s' was not resolved to a "
                "filesystem path (this tool does not query the ROS package "
                "index); resolved relative to the given --mesh-root instead"
                % (parts[0] if parts else ""))
        candidate = os.path.join(mesh_root, rest_path)
    elif raw.startswith("file://"):
        rest_path = raw[len("file://"):]
        candidate = rest_path if os.path.isabs(rest_path) else os.path.join(mesh_root, rest_path)
    elif os.path.isabs(raw):
        candidate = raw
        note = "absolute path used as-is, not joined to --mesh-root"
    else:
        candidate = os.path.join(mesh_root, raw)

    return os.path.normpath(candidate), note


def check_meshes(parsed, mesh_root):
    findings = []
    if mesh_root is None:
        findings.append(make_finding(
            "MESH-NO-ROOT", "additional_data", "missing_mesh", "info",
            "No mesh root directory was supplied; mesh file presence was not checked",
            request=["Provide the package/mesh root directory (--mesh-root) so "
                     "referenced mesh files can be checked for presence."],
        ))
        return findings

    seen = set()
    for link in parsed.links:
        lname = link["name"] or "<unnamed link>"
        for kind, filenames in (("visual", link["visual_meshes"]),
                                 ("collision", link["collision_meshes"])):
            for fn in filenames:
                key = (lname, kind, fn)
                if key in seen:
                    continue
                seen.add(key)
                resolved, note = resolve_mesh_path(fn, mesh_root)
                exists = resolved is not None and os.path.isfile(resolved)
                if exists:
                    continue
                evidence = [
                    "link '%s' %s geometry references mesh filename '%s'" % (lname, kind, fn),
                    "resolved path: %s" % resolved,
                    "os.path.isfile(resolved path) = False",
                ]
                if note:
                    evidence.append(note)
                findings.append(make_finding(
                    "MESH-MISSING-%s-%s-%s" % (lname, kind, fn), "confirmed",
                    "missing_mesh", "fail",
                    "Mesh file not found for link '%s' (%s): '%s'" % (lname, kind, fn),
                    evidence=evidence, links=[lname],
                ))
                findings.append(make_finding(
                    "MESH-MISSING-ASK-%s-%s-%s" % (lname, kind, fn), "additional_data",
                    "missing_mesh", "info",
                    "Confirm the correct mesh root / package path for '%s'" % fn,
                    request=[
                        "Provide the correct --mesh-root (package share directory) "
                        "this URDF is meant to be loaded alongside, or",
                        "Confirm mesh file '%s' should exist and supply it, or correct "
                        "the filename in the URDF if it was mistyped." % fn,
                    ],
                    links=[lname],
                ))
    return findings


def run_all(parsed, mesh_root):
    return check_meshes(parsed, mesh_root)
