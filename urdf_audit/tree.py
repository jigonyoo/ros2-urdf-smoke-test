"""Link/joint tree integrity checks: parent/child existence, single root,
cycles, orphan links, and multi-parent links.

All checks here operate purely on the parsed structure (link names, and
each joint's declared parent/child link names). Nothing here executes
kinematics or geometry -- it is graph structure only.
"""
from .util import make_finding


def _valid_edges(parsed):
    """Return joint edges (parent, child, joint_name) where BOTH parent and
    child refer to a link name that actually exists in the document. Edges
    with an unresolved endpoint are excluded here because they cannot
    contribute a graph edge; they are separately reported by
    check_parent_child_refs()."""
    link_names = set(parsed.link_names())
    edges = []
    for j in parsed.joints:
        if j["parent"] in link_names and j["child"] in link_names:
            edges.append((j["parent"], j["child"], j["name"]))
    return edges


def check_parent_child_refs(parsed):
    """Every joint's parent and child must name a link that is declared in
    the document. This is a direct, unambiguous string-membership check."""
    findings = []
    link_names = set(parsed.link_names())
    for j in parsed.joints:
        jname = j["name"] or "<unnamed joint>"
        missing = []
        if j["parent"] is None:
            missing.append(("parent", None))
        elif j["parent"] not in link_names:
            missing.append(("parent", j["parent"]))
        if j["child"] is None:
            missing.append(("child", None))
        elif j["child"] not in link_names:
            missing.append(("child", j["child"]))
        for role, value in missing:
            fid = "TREE-REF-%s-%s" % (jname, role)
            if value is None:
                summary = "Joint '%s' has no <%s> link element/attribute" % (jname, role)
                evidence = ["joint '%s': <%s> element or its 'link' attribute is absent" % (jname, role)]
            else:
                summary = "Joint '%s' references %s link '%s', which is not declared anywhere in this document" % (jname, role, value)
                evidence = [
                    "joint '%s' declares %s link name '%s'" % (jname, role, value),
                    "declared link names in document: %s" % (sorted(link_names) or "[]"),
                ]
            findings.append(make_finding(
                fid, "confirmed", "tree_integrity", "fail", summary,
                evidence=evidence, joints=[jname],
                links=[value] if value else [],
            ))
    return findings


def check_multi_parent(parsed):
    """A link named as the child of more than one joint cannot form a valid
    tree (a link would have two parents). This is directly countable."""
    findings = []
    child_to_joints = {}
    for j in parsed.joints:
        if j["child"]:
            child_to_joints.setdefault(j["child"], []).append(j["name"] or "<unnamed joint>")
    for child, jnames in sorted(child_to_joints.items()):
        if len(jnames) > 1:
            findings.append(make_finding(
                "TREE-MULTIPARENT-%s" % child, "confirmed", "tree_integrity", "fail",
                "Link '%s' is named as the child of %d joints: %s" % (child, len(jnames), jnames),
                evidence=["child link '%s' appears in joints: %s" % (child, jnames)],
                links=[child], joints=jnames,
            ))
    return findings


def find_roots(parsed):
    """Roots = declared links that are never a joint's child (using only
    edges whose child name resolves to a declared link)."""
    link_names = set(parsed.link_names())
    children = set(j["child"] for j in parsed.joints if j["child"] in link_names)
    return sorted(link_names - children)


def check_root(parsed):
    findings = []
    roots = find_roots(parsed)
    link_names = parsed.link_names()
    if len(link_names) == 0:
        findings.append(make_finding(
            "TREE-ROOT-EMPTY", "confirmed", "tree_integrity", "fail",
            "Document declares zero <link> elements",
            evidence=["<link> count = 0"],
        ))
    elif len(roots) == 0:
        findings.append(make_finding(
            "TREE-ROOT-NONE", "confirmed", "tree_integrity", "fail",
            "No root link found: every declared link is the child of some joint",
            evidence=["declared links: %s" % sorted(set(link_names)),
                      "every one of these appears as a <child> of some joint"],
        ))
        findings.append(make_finding(
            "TREE-ROOT-NONE-CAUSE", "additional_data", "tree_integrity", "info",
            "Cannot determine, from static structure alone, whether this is a "
            "cycle among declared links or the result of a chain rooted at an "
            "undeclared/misspelled link",
            request=["Confirm the intended root link name for this robot.",
                     "If a parent link name was misspelled, provide the corrected URDF."],
        ))
    elif len(roots) == 1:
        findings.append(make_finding(
            "TREE-ROOT-OK", "confirmed", "tree_integrity", "info",
            "Exactly one root link found: '%s'" % roots[0],
            evidence=["root link: %s" % roots[0]], links=roots,
        ))
    else:
        findings.append(make_finding(
            "TREE-ROOT-MULTI", "confirmed", "tree_integrity", "warn",
            "%d root links found (expected exactly 1): %s" % (len(roots), roots),
            evidence=["root links (never a joint child): %s" % roots],
            links=roots,
        ))
    return findings


def find_cycles(parsed):
    """DFS-based cycle detection over the valid-edge graph (parent -> child).
    Returns a list of cycles, each a list of link names forming the cycle."""
    edges = _valid_edges(parsed)
    adj = {}
    for parent, child, _jname in edges:
        adj.setdefault(parent, []).append(child)

    link_names = sorted(set(parsed.link_names()))
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {n: WHITE for n in link_names}
    cycles = []

    def dfs(node, stack):
        color[node] = GRAY
        stack.append(node)
        for nxt in sorted(adj.get(node, [])):
            if color.get(nxt, WHITE) == WHITE:
                dfs(nxt, stack)
            elif color.get(nxt) == GRAY:
                idx = stack.index(nxt)
                cycles.append(stack[idx:] + [nxt])
        stack.pop()
        color[node] = BLACK

    for n in link_names:
        if color[n] == WHITE:
            dfs(n, [])
    return cycles


def check_cycles(parsed):
    findings = []
    cycles = find_cycles(parsed)
    seen = set()
    for cycle in cycles:
        key = tuple(sorted(set(cycle)))
        if key in seen:
            continue
        seen.add(key)
        findings.append(make_finding(
            "TREE-CYCLE-%s" % "-".join(key), "confirmed", "tree_integrity", "fail",
            "Cycle detected in link/joint graph: %s" % " -> ".join(cycle),
            evidence=["cycle path: %s" % " -> ".join(cycle)],
            links=list(key),
        ))
    return findings


def find_orphans(parsed):
    """Links unreachable from any root, via valid edges only."""
    roots = find_roots(parsed)
    edges = _valid_edges(parsed)
    adj = {}
    for parent, child, _jname in edges:
        adj.setdefault(parent, []).append(child)

    reachable = set()
    stack = list(roots)
    while stack:
        n = stack.pop()
        if n in reachable:
            continue
        reachable.add(n)
        for nxt in adj.get(n, []):
            if nxt not in reachable:
                stack.append(nxt)

    all_links = set(parsed.link_names())
    orphans = sorted(all_links - reachable)
    return orphans


def check_orphans(parsed):
    findings = []
    orphans = find_orphans(parsed)
    if not orphans:
        return findings

    link_names = set(parsed.link_names())
    unresolved_joints = [
        j for j in parsed.joints
        if (j["parent"] not in link_names) or (j["child"] not in link_names)
    ]

    findings.append(make_finding(
        "TREE-ORPHAN", "confirmed", "tree_integrity", "warn",
        "%d link(s) are not reachable from any root link: %s" % (len(orphans), orphans),
        evidence=["unreachable links: %s" % orphans],
        links=orphans,
    ))

    if unresolved_joints:
        explaining = [j["name"] for j in unresolved_joints]
        findings.append(make_finding(
            "TREE-ORPHAN-LIKELY", "likely", "tree_integrity", "warn",
            "Unreachable link(s) are likely a downstream effect of the "
            "unresolved joint reference(s): %s" % explaining,
            evidence=[
                "joints with an unresolved parent/child in this document: %s" % explaining,
                "unreachable links: %s" % orphans,
            ],
            would_confirm="Fixing the unresolved parent/child reference(s) above "
                           "and re-running the audit; if the link(s) become "
                           "reachable, this was the cause.",
            joints=explaining, links=orphans,
        ))
    else:
        findings.append(make_finding(
            "TREE-ORPHAN-UNVERIFIED", "unverified", "tree_integrity", "warn",
            "Cause of disconnection for %s is not evident from this document alone "
            "(no unresolved joint references were found that would explain it)" % orphans,
            evidence=["unreachable links: %s" % orphans,
                      "no unresolved parent/child joint references detected"],
            links=orphans,
        ))
    return findings


def check_visual_collision(parsed):
    """Presence-only check: does each link declare a <visual> and/or
    <collision> element at all? This does NOT validate the geometry itself
    (mesh presence is checked separately in meshes.py). Missing visual
    and/or collision is common and often intentional (e.g. purely
    kinematic frames), so this is a warn, never a fail."""
    findings = []
    for link in parsed.links:
        lname = link["name"] or "<unnamed link>"
        if not link["has_visual"] and not link["has_collision"]:
            findings.append(make_finding(
                "GEOM-NONE-%s" % lname, "confirmed", "visual_collision", "warn",
                "Link '%s' declares neither <visual> nor <collision>" % lname,
                evidence=["<visual> present: False", "<collision> present: False"],
                links=[lname],
            ))
        elif not link["has_collision"]:
            findings.append(make_finding(
                "GEOM-NO-COLLISION-%s" % lname, "confirmed", "visual_collision", "warn",
                "Link '%s' has <visual> but no <collision>" % lname,
                evidence=["<visual> present: True", "<collision> present: False"],
                links=[lname],
            ))
        elif not link["has_visual"]:
            findings.append(make_finding(
                "GEOM-NO-VISUAL-%s" % lname, "confirmed", "visual_collision", "warn",
                "Link '%s' has <collision> but no <visual>" % lname,
                evidence=["<visual> present: False", "<collision> present: True"],
                links=[lname],
            ))
    return findings


def run_all(parsed):
    findings = []
    findings += check_parent_child_refs(parsed)
    findings += check_multi_parent(parsed)
    findings += check_root(parsed)
    findings += check_cycles(parsed)
    findings += check_orphans(parsed)
    findings += check_visual_collision(parsed)
    return findings
