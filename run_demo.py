#!/usr/bin/env python3
"""Demo driver: audits the broken and clean sample URDFs and writes
sample_output/. Pure stdlib, no network, deterministic.

IMPORTANT: this script must never delete the output directory (no
shutil.rmtree, no os.unlink of the directory). It only creates the
directory if missing (os.makedirs(exist_ok=True)) and overwrites files in
place via open(path, "w"). This matters because some sandboxed/CI
environments block directory deletion but allow file overwrite -- the demo
must still work there.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from urdf_audit.run import build_report  # noqa: E402
from urdf_audit import __version__ as AUDIT_VERSION  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data")
OUT_DIR = os.path.join(HERE, "sample_output")

BROKEN_URDF = os.path.join(DATA_DIR, "broken_robot.urdf")
CLEAN_URDF = os.path.join(DATA_DIR, "clean_robot.urdf")


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def relpath(p):
    return os.path.relpath(p, HERE)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)  # never rmtree/unlink the dir itself

    broken = build_report(BROKEN_URDF, mesh_root=DATA_DIR)
    clean = build_report(CLEAN_URDF, mesh_root=DATA_DIR)

    # Illustrative primary artifact: the broken robot's four-section report.
    write_text(os.path.join(OUT_DIR, "smoke_test_report.md"), broken["markdown"])

    # findings.csv covers both robots so the "stays quiet on clean" claim is
    # independently checkable in the same artifact.
    csv_lines = broken["csv"].splitlines()
    clean_csv_lines = clean["csv"].splitlines()
    header = csv_lines[0]
    combined = [header]
    for line in csv_lines[1:]:
        combined.append("broken_field_bot," + line)
    for line in clean_csv_lines[1:]:
        combined.append("clean_arm_bot," + line)
    header_with_robot = "robot," + header
    combined[0] = header_with_robot
    write_text(os.path.join(OUT_DIR, "findings.csv"), "\n".join(combined) + "\n")

    summary_lines = []
    summary_lines.append("urdf_audit run summary")
    summary_lines.append("=======================")
    summary_lines.append("")
    summary_lines.append("urdf_audit version: %s" % AUDIT_VERSION)
    summary_lines.append("")
    summary_lines.append("This summary reports counts only. It does not assert that either")
    summary_lines.append("robot 'works' or is safe -- see smoke_test_report.md for the full")
    summary_lines.append("four-section report and its hedged language.")
    summary_lines.append("")
    for label, result, path in (
        ("broken_field_bot", broken, BROKEN_URDF),
        ("clean_arm_bot", clean, CLEAN_URDF),
    ):
        c = result["counts"]
        total = sum(c.values())
        fails = sum(1 for f in result["findings"] if f["severity"] == "fail")
        warns = sum(1 for f in result["findings"] if f["severity"] == "warn")
        infos = total - fails - warns
        summary_lines.append("robot: %s (%s)" % (label, relpath(path)))
        summary_lines.append("  total findings: %d" % total)
        summary_lines.append("  by severity: fail=%d warn=%d info=%d" % (fails, warns, infos))
        summary_lines.append("  by section: confirmed=%d likely=%d unverified=%d additional_data=%d" % (
            c["confirmed"], c["likely"], c["unverified"], c["additional_data"]))
        summary_lines.append("")
    write_text(os.path.join(OUT_DIR, "run_summary.txt"), "\n".join(summary_lines) + "\n")

    repro_lines = [
        "Repro steps",
        "===========",
        "",
        "1. Regenerate this sample_output/ directory:",
        "",
        "     python3 run_demo.py",
        "",
        "2. Run the audit directly on either sample URDF:",
        "",
        "     python3 -m urdf_audit.run data/broken_robot.urdf --mesh-root data --out-md /tmp/report.md --out-csv /tmp/findings.csv",
        "     python3 -m urdf_audit.run data/clean_robot.urdf  --mesh-root data --out-md /tmp/report.md --out-csv /tmp/findings.csv",
        "",
        "3. Run the test suite:",
        "",
        "     python3 -m unittest discover -s tests -v",
        "",
        "4. Confirm determinism (byte-identical output across runs):",
        "",
        "     python3 run_demo.py && md5sum sample_output/* > /tmp/run1.md5",
        "     python3 run_demo.py && md5sum sample_output/* > /tmp/run2.md5",
        "     diff /tmp/run1.md5 /tmp/run2.md5   # expect no diff",
        "",
        "5. Confirm no network dependency:",
        "",
        "     grep -RnE '^\\s*(import|from)\\s+(requests|urllib|socket|http|openai)' urdf_audit/",
        "     # expect no matches",
        "",
        "Notes:",
        "  - This script never deletes sample_output/; it only creates the",
        "    directory if missing and overwrites files in place. Safe to run",
        "    repeatedly, including in environments where directory deletion",
        "    is blocked.",
        "  - No network access is used or required anywhere in this project.",
        "  - No ROS installation is required; parsing uses only",
        "    xml.etree.ElementTree from the Python standard library.",
        "",
    ]
    write_text(os.path.join(OUT_DIR, "repro_steps.txt"), "\n".join(repro_lines))

    print("Wrote sample_output/ from:")
    print("  broken: %s (%d findings)" % (relpath(BROKEN_URDF), sum(broken["counts"].values())))
    print("  clean:  %s (%d findings)" % (relpath(CLEAN_URDF), sum(clean["counts"].values())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
