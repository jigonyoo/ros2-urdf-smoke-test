"""Assemble check findings into the four-section smoke-test report
(Markdown) and a flat findings.csv.

This module does no checking itself -- it only sorts/renders findings that
were already produced (and already sectioned) by tree.py, names.py,
meshes.py, inertial.py, and limits.py. Report assembly must never upgrade a
"likely"/"unverified" finding into an unhedged claim, and never invents a
"the robot works/is correct/is safe" statement -- see tests/test_urdf_audit.py
for a check enforcing this.
"""
import csv
import io
from .util import SECTION_ORDER, SECTION_TITLES

DISCLAIMER = (
    "This is a freelance data/robotics-ops sample. It performs **static "
    "structural checks over the parsed URDF XML only** -- it does not run "
    "the robot, simulate physics, or verify kinematics/dynamics correctness. "
    "It does not confirm the robot behaves safely. This tool only claims "
    "what it can measure. A clean result below means \"likely structurally "
    "loadable\" -- not \"works\" and not \"safe\"."
)

CATEGORY_ORDER = (
    "tree_integrity", "duplicate_names", "missing_mesh",
    "inertial", "joint_limits", "visual_collision",
)


def _category_key(finding):
    cat = finding["category"]
    try:
        idx = CATEGORY_ORDER.index(cat)
    except ValueError:
        idx = len(CATEGORY_ORDER)
    return (idx, finding["id"])


def bucket_findings(findings):
    buckets = {s: [] for s in SECTION_ORDER}
    for f in findings:
        buckets[f["section"]].append(f)
    for s in buckets:
        buckets[s] = sorted(buckets[s], key=_category_key)
    return buckets


def _render_finding_md(f):
    lines = []
    lines.append("- **[%s] %s** (`%s`, severity=%s)" % (f["id"], f["summary"], f["category"], f["severity"]))
    if f["evidence"]:
        for e in f["evidence"]:
            lines.append("  - evidence: %s" % e)
    if f.get("would_confirm"):
        lines.append("  - what would confirm this: %s" % f["would_confirm"])
    if f.get("request"):
        for r in f["request"]:
            lines.append("  - request: %s" % r)
    refs = f.get("refs") or {}
    if refs.get("links"):
        lines.append("  - links: %s" % ", ".join(refs["links"]))
    if refs.get("joints"):
        lines.append("  - joints: %s" % ", ".join(refs["joints"]))
    return "\n".join(lines)


def render_markdown(robot_label, findings, source_path=None, mesh_root=None):
    buckets = bucket_findings(findings)
    lines = []
    lines.append("# URDF Smoke Test & Structural Audit Report")
    lines.append("")
    lines.append("Robot: **%s**" % robot_label)
    if source_path:
        lines.append("")
        lines.append("Source file: `%s`" % source_path)
    if mesh_root:
        lines.append("")
        lines.append("Mesh root: `%s`" % mesh_root)
    lines.append("")
    lines.append("> %s" % DISCLAIMER)
    lines.append("")

    total = len(findings)
    fails = sum(1 for f in findings if f["severity"] == "fail")
    warns = sum(1 for f in findings if f["severity"] == "warn")
    lines.append("Findings: %d total (%d fail, %d warn, %d info)" % (
        total, fails, warns, total - fails - warns))
    lines.append("")

    for section in SECTION_ORDER:
        lines.append("## %s" % SECTION_TITLES[section])
        lines.append("")
        items = buckets[section]
        if not items:
            lines.append("_None._")
            lines.append("")
            continue
        for f in items:
            lines.append(_render_finding_md(f))
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(
        "Method note: every finding above is filed into exactly one of the "
        "four sections. Section 1 states only what was directly measured "
        "from the XML. Sections 2 and 3 are hedged -- they state what is "
        "consistent with the evidence, not what is proven. Section 4 lists "
        "concrete information that would let a follow-up run resolve open "
        "questions. Nothing in this report should be read as confirming "
        "that the described robot is correct, complete, or safe to operate."
    )
    lines.append("")
    return "\n".join(lines)


def render_csv(findings):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["id", "section", "category", "severity", "summary",
                      "evidence", "would_confirm", "request", "links", "joints"])
    ordered = sorted(findings, key=lambda f: (SECTION_ORDER.index(f["section"]), _category_key(f)))
    for f in ordered:
        writer.writerow([
            f["id"], f["section"], f["category"], f["severity"], f["summary"],
            " | ".join(f["evidence"]),
            f.get("would_confirm") or "",
            " | ".join(f.get("request") or []),
            ",".join(f["refs"].get("links") or []),
            ",".join(f["refs"].get("joints") or []),
        ])
    return buf.getvalue()


def section_counts(findings):
    buckets = bucket_findings(findings)
    return {s: len(buckets[s]) for s in SECTION_ORDER}
