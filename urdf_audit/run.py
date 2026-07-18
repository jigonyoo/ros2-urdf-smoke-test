"""Orchestrates parse + all checks -> findings list, and a small CLI.

Pure stdlib, no network. Deterministic: given the same URDF bytes and the
same mesh_root, output is byte-identical across runs (no timestamps, no
randomness, no unordered-set output).
"""
import argparse
import sys

from . import parse as parse_mod
from . import tree, names, meshes, inertial, limits, report


def audit_urdf(path, mesh_root=None):
    """Parse `path` and run every check module. Returns (parsed, findings)."""
    parsed = parse_mod.parse_urdf_file(path)
    findings = []
    findings += tree.run_all(parsed)
    findings += names.run_all(parsed)
    findings += meshes.run_all(parsed, mesh_root)
    findings += inertial.run_all(parsed)
    findings += limits.run_all(parsed)
    return parsed, findings


def audit_urdf_string(text, mesh_root=None, source_path=None):
    parsed = parse_mod.parse_urdf_string(text, source_path=source_path)
    findings = []
    findings += tree.run_all(parsed)
    findings += names.run_all(parsed)
    findings += meshes.run_all(parsed, mesh_root)
    findings += inertial.run_all(parsed)
    findings += limits.run_all(parsed)
    return parsed, findings


def build_report(path, mesh_root=None):
    parsed, findings = audit_urdf(path, mesh_root=mesh_root)
    label = parsed.robot_name or "<unnamed robot>"
    md = report.render_markdown(label, findings, source_path=path, mesh_root=mesh_root)
    csv_text = report.render_csv(findings)
    counts = report.section_counts(findings)
    return {
        "parsed": parsed,
        "findings": findings,
        "markdown": md,
        "csv": csv_text,
        "counts": counts,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="urdf_audit",
        description="Static structural smoke test for a URDF file. "
                     "Does not run the robot or require a ROS install.",
    )
    ap.add_argument("urdf", help="path to a .urdf file")
    ap.add_argument("--mesh-root", default=None,
                     help="directory to resolve mesh filenames against")
    ap.add_argument("--out-md", default=None, help="write markdown report to this path")
    ap.add_argument("--out-csv", default=None, help="write findings CSV to this path")
    args = ap.parse_args(argv)

    result = build_report(args.urdf, mesh_root=args.mesh_root)

    if args.out_md:
        with open(args.out_md, "w", encoding="utf-8") as f:
            f.write(result["markdown"])
    else:
        sys.stdout.write(result["markdown"])

    if args.out_csv:
        with open(args.out_csv, "w", encoding="utf-8", newline="") as f:
            f.write(result["csv"])

    fails = sum(1 for f in result["findings"] if f["severity"] == "fail")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
