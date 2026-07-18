"""Test suite for urdf_audit.

Run with:
    python3 -m unittest discover -s tests -v

Covers: parsing, each check module catching its planted defect (and
staying quiet on the clean fixture), four-section bucketing, tree
cycle/orphan/root detection, CSV well-formedness, determinism (md5), and a
guard that the report text never contains an unhedged "the robot works /
is safe / is correct" style claim.
"""
import csv
import hashlib
import io
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from urdf_audit import parse as parse_mod  # noqa: E402
from urdf_audit import tree, names, meshes, inertial, limits, report, run  # noqa: E402
from urdf_audit.util import make_finding  # noqa: E402

DATA_DIR = os.path.join(ROOT, "data")
BROKEN_URDF = os.path.join(DATA_DIR, "broken_robot.urdf")
CLEAN_URDF = os.path.join(DATA_DIR, "clean_robot.urdf")


def audit(path, mesh_root=DATA_DIR):
    return run.audit_urdf(path, mesh_root=mesh_root)


def findings_by_id_prefix(findings, prefix):
    return [f for f in findings if f["id"].startswith(prefix)]


class ParseTests(unittest.TestCase):

    def test_parse_clean_urdf_basic_shape(self):
        parsed = parse_mod.parse_urdf_file(CLEAN_URDF)
        self.assertEqual(parsed.robot_name, "clean_arm_bot")
        self.assertEqual(len(parsed.links), 7)
        self.assertEqual(len(parsed.joints), 6)
        self.assertIn("base_link", parsed.link_names())

    def test_parse_broken_urdf_includes_duplicate_link(self):
        parsed = parse_mod.parse_urdf_file(BROKEN_URDF)
        # wheel_link is declared twice on purpose -> 2 entries with same name
        self.assertEqual(parsed.link_names().count("wheel_link"), 2)

    def test_parse_malformed_xml_raises(self):
        with self.assertRaises(parse_mod.URDFParseError):
            parse_mod.parse_urdf_string("<robot name='x'><link name='a'></robot>")

    def test_parse_non_robot_root_raises(self):
        with self.assertRaises(parse_mod.URDFParseError):
            parse_mod.parse_urdf_string("<not_a_robot></not_a_robot>")

    def test_parse_preserves_document_order(self):
        parsed = parse_mod.parse_urdf_file(CLEAN_URDF)
        self.assertEqual(parsed.link_names()[0], "base_link")
        self.assertEqual(parsed.joint_names()[0], "base_to_chassis")


class TreeIntegrityTests(unittest.TestCase):

    def test_missing_parent_link_detected_in_broken(self):
        _, findings = audit(BROKEN_URDF)
        refs = findings_by_id_prefix(findings, "TREE-REF-chassis_to_arm_base-parent")
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0]["section"], "confirmed")
        self.assertIn("chassis_link_typo", refs[0]["summary"])

    def test_clean_urdf_has_no_ref_errors(self):
        _, findings = audit(CLEAN_URDF)
        refs = findings_by_id_prefix(findings, "TREE-REF")
        self.assertEqual(refs, [])

    def test_clean_urdf_single_root(self):
        _, findings = audit(CLEAN_URDF)
        root_ok = findings_by_id_prefix(findings, "TREE-ROOT-OK")
        self.assertEqual(len(root_ok), 1)
        self.assertIn("base_link", root_ok[0]["summary"])

    def test_broken_urdf_orphans_detected(self):
        _, findings = audit(BROKEN_URDF)
        orphan_findings = findings_by_id_prefix(findings, "TREE-ORPHAN")
        self.assertTrue(any(f["id"] == "TREE-ORPHAN" for f in orphan_findings))
        main = [f for f in orphan_findings if f["id"] == "TREE-ORPHAN"][0]
        self.assertEqual(
            set(main["refs"]["links"]),
            {"arm_base_link", "arm_link1", "camera_link"},
        )

    def test_clean_urdf_has_no_orphans(self):
        _, findings = audit(CLEAN_URDF)
        self.assertEqual(findings_by_id_prefix(findings, "TREE-ORPHAN"), [])

    def test_cycle_detection_on_synthetic_urdf(self):
        xml = """<?xml version="1.0"?>
        <robot name="cyclic">
          <link name="a"/>
          <link name="b"/>
          <joint name="j1" type="fixed"><parent link="a"/><child link="b"/></joint>
          <joint name="j2" type="fixed"><parent link="b"/><child link="a"/></joint>
        </robot>"""
        parsed, findings = run.audit_urdf_string(xml)
        cycles = findings_by_id_prefix(findings, "TREE-CYCLE")
        self.assertEqual(len(cycles), 1)
        self.assertEqual(cycles[0]["section"], "confirmed")
        self.assertEqual(set(cycles[0]["refs"]["links"]), {"a", "b"})

    def test_multiple_roots_detected_on_synthetic_urdf(self):
        xml = """<?xml version="1.0"?>
        <robot name="tworoots">
          <link name="root1"/>
          <link name="root2"/>
          <link name="child1"/>
          <joint name="j1" type="fixed"><parent link="root1"/><child link="child1"/></joint>
        </robot>"""
        parsed, findings = run.audit_urdf_string(xml)
        multi = findings_by_id_prefix(findings, "TREE-ROOT-MULTI")
        self.assertEqual(len(multi), 1)
        self.assertEqual(set(multi[0]["refs"]["links"]), {"root1", "root2"})

    def test_no_root_case_reports_confirmed_and_additional_data(self):
        # Every declared link is somebody's child -> zero roots.
        xml = """<?xml version="1.0"?>
        <robot name="noroot">
          <link name="a"/>
          <link name="b"/>
          <joint name="j1" type="fixed"><parent link="a"/><child link="b"/></joint>
          <joint name="j2" type="fixed"><parent link="b"/><child link="a"/></joint>
        </robot>"""
        parsed, findings = run.audit_urdf_string(xml)
        none_found = findings_by_id_prefix(findings, "TREE-ROOT-NONE")
        self.assertTrue(any(f["id"] == "TREE-ROOT-NONE" for f in none_found))
        cause = [f for f in none_found if f["id"] == "TREE-ROOT-NONE-CAUSE"][0]
        self.assertEqual(cause["section"], "additional_data")

    def test_multi_parent_link_detected(self):
        xml = """<?xml version="1.0"?>
        <robot name="multiparent">
          <link name="root"/>
          <link name="mid1"/>
          <link name="mid2"/>
          <link name="shared"/>
          <joint name="j1" type="fixed"><parent link="root"/><child link="mid1"/></joint>
          <joint name="j2" type="fixed"><parent link="root"/><child link="mid2"/></joint>
          <joint name="j3" type="fixed"><parent link="mid1"/><child link="shared"/></joint>
          <joint name="j4" type="fixed"><parent link="mid2"/><child link="shared"/></joint>
        </robot>"""
        parsed, findings = run.audit_urdf_string(xml)
        multiparent = findings_by_id_prefix(findings, "TREE-MULTIPARENT")
        self.assertEqual(len(multiparent), 1)
        self.assertEqual(multiparent[0]["refs"]["links"], ["shared"])


class NameTests(unittest.TestCase):

    def test_duplicate_link_name_detected_in_broken(self):
        _, findings = audit(BROKEN_URDF)
        dupes = findings_by_id_prefix(findings, "NAME-DUP-LINK-wheel_link")
        self.assertEqual(len(dupes), 1)
        self.assertEqual(dupes[0]["section"], "confirmed")
        self.assertIn("2 times", dupes[0]["summary"])

    def test_clean_urdf_has_no_duplicate_links(self):
        _, findings = audit(CLEAN_URDF)
        self.assertEqual(findings_by_id_prefix(findings, "NAME-DUP-LINK"), [])

    def test_duplicate_joint_name_detected_on_synthetic_urdf(self):
        xml = """<?xml version="1.0"?>
        <robot name="dupjoint">
          <link name="a"/><link name="b"/><link name="c"/>
          <joint name="same" type="fixed"><parent link="a"/><child link="b"/></joint>
          <joint name="same" type="fixed"><parent link="b"/><child link="c"/></joint>
        </robot>"""
        parsed, findings = run.audit_urdf_string(xml)
        dupes = findings_by_id_prefix(findings, "NAME-DUP-JOINT-same")
        self.assertEqual(len(dupes), 1)


class MeshTests(unittest.TestCase):

    def test_missing_mesh_detected_in_broken(self):
        _, findings = audit(BROKEN_URDF)
        missing = [f for f in findings if f["id"].startswith("MESH-MISSING-") and "ASK" not in f["id"]]
        self.assertEqual(len(missing), 1)
        self.assertIn("camera_lens.stl", missing[0]["summary"])
        self.assertEqual(missing[0]["section"], "confirmed")

    def test_missing_mesh_also_produces_additional_data_request(self):
        _, findings = audit(BROKEN_URDF)
        asks = findings_by_id_prefix(findings, "MESH-MISSING-ASK")
        self.assertEqual(len(asks), 1)
        self.assertEqual(asks[0]["section"], "additional_data")

    def test_clean_urdf_all_meshes_present(self):
        _, findings = audit(CLEAN_URDF)
        missing = [f for f in findings if f["category"] == "missing_mesh"]
        self.assertEqual(missing, [])

    def test_no_mesh_root_yields_additional_data_only(self):
        parsed = parse_mod.parse_urdf_file(BROKEN_URDF)
        findings = meshes.run_all(parsed, mesh_root=None)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["section"], "additional_data")

    def test_resolve_mesh_path_handles_package_uri(self):
        resolved, note = meshes.resolve_mesh_path(
            "package://my_robot_description/meshes/tool.stl", "/some/mesh/root")
        self.assertEqual(resolved, os.path.normpath("/some/mesh/root/meshes/tool.stl"))
        self.assertIsNotNone(note)

    def test_resolve_mesh_path_handles_plain_relative(self):
        resolved, note = meshes.resolve_mesh_path("meshes/tool.stl", "/some/mesh/root")
        self.assertEqual(resolved, os.path.normpath("/some/mesh/root/meshes/tool.stl"))


class InertialTests(unittest.TestCase):

    def test_zero_mass_detected_in_broken(self):
        _, findings = audit(BROKEN_URDF)
        zero_mass = findings_by_id_prefix(findings, "INERTIAL-MASS-NONPOSITIVE-arm_link1")
        self.assertEqual(len(zero_mass), 1)
        self.assertEqual(zero_mass[0]["section"], "confirmed")

    def test_clean_urdf_has_no_inertial_fail_findings(self):
        _, findings = audit(CLEAN_URDF)
        bad = [f for f in findings if f["category"] == "inertial" and f["severity"] == "fail"]
        self.assertEqual(bad, [])

    def test_nonpositive_diagonal_detected_on_synthetic_link(self):
        xml = """<?xml version="1.0"?>
        <robot name="badinertia">
          <link name="a">
            <inertial>
              <mass value="1.0"/>
              <inertia ixx="-0.01" ixy="0" ixz="0" iyy="0.01" iyz="0" izz="0.01"/>
            </inertial>
          </link>
        </robot>"""
        parsed, findings = run.audit_urdf_string(xml)
        bad = findings_by_id_prefix(findings, "INERTIAL-TENSOR-NONPOSITIVE-a")
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0]["section"], "confirmed")

    def test_triangle_inequality_violation_is_likely_not_confirmed(self):
        # ixx way bigger than iyy+izz, no off-diagonal terms.
        xml = """<?xml version="1.0"?>
        <robot name="triangle">
          <link name="a">
            <inertial>
              <mass value="1.0"/>
              <inertia ixx="10.0" ixy="0" ixz="0" iyy="0.01" iyz="0" izz="0.01"/>
            </inertial>
          </link>
        </robot>"""
        parsed, findings = run.audit_urdf_string(xml)
        likely = findings_by_id_prefix(findings, "INERTIAL-TRIANGLE-FAIL-a")
        self.assertEqual(len(likely), 1)
        self.assertEqual(likely[0]["section"], "likely")
        self.assertIsNotNone(likely[0]["would_confirm"])

    def test_offdiagonal_terms_make_triangle_check_unverified(self):
        xml = """<?xml version="1.0"?>
        <robot name="offdiag">
          <link name="a">
            <inertial>
              <mass value="1.0"/>
              <inertia ixx="10.0" ixy="0.5" ixz="0" iyy="0.01" iyz="0" izz="0.01"/>
            </inertial>
          </link>
        </robot>"""
        parsed, findings = run.audit_urdf_string(xml)
        offdiag = findings_by_id_prefix(findings, "INERTIAL-OFFDIAG-a")
        self.assertEqual(len(offdiag), 1)
        self.assertEqual(offdiag[0]["section"], "additional_data")
        unverified = findings_by_id_prefix(findings, "INERTIAL-TRIANGLE-UNVERIFIED-a")
        self.assertEqual(len(unverified), 1)
        self.assertEqual(unverified[0]["section"], "unverified")
        # And crucially: no "likely"/"confirmed" triangle-fail claim was made
        # for this link once off-diagonal terms are present.
        self.assertEqual(findings_by_id_prefix(findings, "INERTIAL-TRIANGLE-FAIL-a"), [])


class LimitTests(unittest.TestCase):

    def test_missing_limit_detected_in_broken(self):
        _, findings = audit(BROKEN_URDF)
        missing = findings_by_id_prefix(findings, "LIMIT-MISSING-arm_base_to_arm1")
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0]["section"], "confirmed")
        self.assertEqual(missing[0]["severity"], "fail")

    def test_clean_urdf_all_revolute_limits_present(self):
        _, findings = audit(CLEAN_URDF)
        bad = [f for f in findings if f["category"] == "joint_limits" and f["severity"] == "fail"]
        self.assertEqual(bad, [])

    def test_inverted_limits_detected_on_synthetic_joint(self):
        xml = """<?xml version="1.0"?>
        <robot name="inverted">
          <link name="a"/><link name="b"/>
          <joint name="j" type="prismatic">
            <parent link="a"/><child link="b"/>
            <limit lower="1.0" upper="-1.0" velocity="1.0" effort="1.0"/>
          </joint>
        </robot>"""
        parsed, findings = run.audit_urdf_string(xml)
        bad = findings_by_id_prefix(findings, "LIMIT-INVERTED-j")
        self.assertEqual(len(bad), 1)

    def test_continuous_joint_without_limit_is_not_a_failure(self):
        xml = """<?xml version="1.0"?>
        <robot name="cont">
          <link name="a"/><link name="b"/>
          <joint name="j" type="continuous">
            <parent link="a"/><child link="b"/>
            <axis xyz="0 0 1"/>
          </joint>
        </robot>"""
        parsed, findings = run.audit_urdf_string(xml)
        bad = [f for f in findings if f["category"] == "joint_limits" and f["severity"] == "fail"]
        self.assertEqual(bad, [])


class VisualCollisionTests(unittest.TestCase):

    def test_missing_collision_warns_in_broken(self):
        _, findings = audit(BROKEN_URDF)
        warns = findings_by_id_prefix(findings, "GEOM-NO-COLLISION-camera_link")
        self.assertEqual(len(warns), 1)
        self.assertEqual(warns[0]["severity"], "warn")

    def test_clean_urdf_has_no_visual_collision_warnings(self):
        _, findings = audit(CLEAN_URDF)
        bad = [f for f in findings if f["category"] == "visual_collision"]
        self.assertEqual(bad, [])


class ReportBucketingTests(unittest.TestCase):

    def test_every_finding_lands_in_exactly_one_section(self):
        _, findings = audit(BROKEN_URDF)
        buckets = report.bucket_findings(findings)
        total_bucketed = sum(len(v) for v in buckets.values())
        self.assertEqual(total_bucketed, len(findings))
        for section, items in buckets.items():
            for f in items:
                self.assertEqual(f["section"], section)

    def test_report_has_all_four_section_headers(self):
        parsed, findings = audit(BROKEN_URDF)
        md = report.render_markdown("broken_field_bot", findings)
        for title in ("1. Confirmed Evidence", "2. Likely Causes",
                      "3. Unverified Hypotheses", "4. Additional Data Required"):
            self.assertIn(title, md)

    def test_csv_is_well_formed_and_matches_finding_count(self):
        _, findings = audit(BROKEN_URDF)
        csv_text = report.render_csv(findings)
        rows = list(csv.reader(io.StringIO(csv_text)))
        header, data_rows = rows[0], rows[1:]
        self.assertEqual(header[0], "id")
        self.assertEqual(len(data_rows), len(findings))

    def test_make_finding_rejects_bad_section(self):
        with self.assertRaises(ValueError):
            make_finding("X", "not-a-section", "tree_integrity", "fail", "summary")

    def test_make_finding_rejects_bad_severity(self):
        with self.assertRaises(ValueError):
            make_finding("X", "confirmed", "tree_integrity", "not-a-severity", "summary")


class HonestyGuardTests(unittest.TestCase):
    """These tests exist specifically to enforce the house philosophy: this
    tool must never claim, in its own generated report text, that a robot
    is correct, works, or is safe -- only what was measured."""

    FORBIDDEN_SUBSTRINGS = (
        "the robot works",
        "robot is safe",
        "is safe to operate",
        "guaranteed to work",
        "confirmed safe",
        "physically validated",
        "this robot is correct",
        "passes simulation",
        "verified kinematics",
    )

    def test_broken_report_contains_no_unhedged_safety_claims(self):
        _, findings = audit(BROKEN_URDF)
        md = report.render_markdown("broken_field_bot", findings, source_path=BROKEN_URDF, mesh_root=DATA_DIR)
        lowered = md.lower()
        for phrase in self.FORBIDDEN_SUBSTRINGS:
            self.assertNotIn(phrase, lowered)

    def test_clean_report_contains_no_unhedged_safety_claims(self):
        _, findings = audit(CLEAN_URDF)
        md = report.render_markdown("clean_arm_bot", findings, source_path=CLEAN_URDF, mesh_root=DATA_DIR)
        lowered = md.lower()
        for phrase in self.FORBIDDEN_SUBSTRINGS:
            self.assertNotIn(phrase, lowered)

    def test_report_explicitly_disclaims_safety_and_correctness(self):
        _, findings = audit(CLEAN_URDF)
        md = report.render_markdown("clean_arm_bot", findings)
        self.assertIn("does not confirm", md.lower())
        self.assertIn("does not run the robot", md.lower())


class DeterminismTests(unittest.TestCase):

    def test_repeated_report_generation_is_byte_identical(self):
        md1 = run.build_report(BROKEN_URDF, mesh_root=DATA_DIR)["markdown"]
        md2 = run.build_report(BROKEN_URDF, mesh_root=DATA_DIR)["markdown"]
        self.assertEqual(md1, md2)
        self.assertEqual(hashlib.md5(md1.encode("utf-8")).hexdigest(),
                          hashlib.md5(md2.encode("utf-8")).hexdigest())

    def test_repeated_csv_generation_is_byte_identical(self):
        csv1 = run.build_report(BROKEN_URDF, mesh_root=DATA_DIR)["csv"]
        csv2 = run.build_report(BROKEN_URDF, mesh_root=DATA_DIR)["csv"]
        self.assertEqual(hashlib.md5(csv1.encode("utf-8")).hexdigest(),
                          hashlib.md5(csv2.encode("utf-8")).hexdigest())

    def test_run_demo_output_is_byte_identical_across_runs(self):
        script = os.path.join(ROOT, "run_demo.py")
        out_dir = os.path.join(ROOT, "sample_output")
        watched = ["smoke_test_report.md", "findings.csv", "run_summary.txt", "repro_steps.txt"]

        def run_and_hash():
            subprocess.check_call([sys.executable, script], cwd=ROOT,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            digests = {}
            for name in watched:
                with open(os.path.join(out_dir, name), "rb") as f:
                    digests[name] = hashlib.md5(f.read()).hexdigest()
            return digests

        first = run_and_hash()
        second = run_and_hash()
        self.assertEqual(first, second)


class RunDemoTests(unittest.TestCase):

    def test_run_demo_writes_expected_files_without_deleting_directory(self):
        script = os.path.join(ROOT, "run_demo.py")
        out_dir = os.path.join(ROOT, "sample_output")
        os.makedirs(out_dir, exist_ok=True)
        sentinel = os.path.join(out_dir, ".sentinel_should_survive")
        with open(sentinel, "w") as f:
            f.write("still here\n")

        subprocess.check_call([sys.executable, script], cwd=ROOT,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        for name in ("smoke_test_report.md", "findings.csv", "run_summary.txt", "repro_steps.txt"):
            self.assertTrue(os.path.isfile(os.path.join(out_dir, name)))
        # run_demo.py must never delete the output directory or unrelated
        # files inside it -- only create-if-missing and overwrite its own
        # known files.
        self.assertTrue(os.path.isfile(sentinel))
        try:
            os.remove(sentinel)
        except OSError:
            pass


if __name__ == "__main__":
    unittest.main()
