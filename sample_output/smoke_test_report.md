# URDF Smoke Test & Structural Audit Report

Robot: **broken_field_bot**

Source file: `/sessions/rcw-01fedgwqzqf8jbgtysxnkggx/mnt/Freelancer/Cashflow/samples/ros2-urdf-smoke-test/data/broken_robot.urdf`

Mesh root: `/sessions/rcw-01fedgwqzqf8jbgtysxnkggx/mnt/Freelancer/Cashflow/samples/ros2-urdf-smoke-test/data`

> This is a freelance data/robotics-ops sample. It performs **static structural checks over the parsed URDF XML only** -- it does not run the robot, simulate physics, or verify kinematics/dynamics correctness. It does not confirm the robot behaves safely. This tool only claims what it can measure. A clean result below means "likely structurally loadable" -- not "works" and not "safe".

Findings: 10 total (5 fail, 3 warn, 2 info)

## 1. Confirmed Evidence

- **[TREE-ORPHAN] 3 link(s) are not reachable from any root link: ['arm_base_link', 'arm_link1', 'camera_link']** (`tree_integrity`, severity=warn)
  - evidence: unreachable links: ['arm_base_link', 'arm_link1', 'camera_link']
  - links: arm_base_link, arm_link1, camera_link
- **[TREE-REF-chassis_to_arm_base-parent] Joint 'chassis_to_arm_base' references parent link 'chassis_link_typo', which is not declared anywhere in this document** (`tree_integrity`, severity=fail)
  - evidence: joint 'chassis_to_arm_base' declares parent link name 'chassis_link_typo'
  - evidence: declared link names in document: ['arm_base_link', 'arm_link1', 'base_link', 'camera_link', 'chassis_link', 'wheel_link']
  - links: chassis_link_typo
  - joints: chassis_to_arm_base
- **[TREE-ROOT-OK] Exactly one root link found: 'base_link'** (`tree_integrity`, severity=info)
  - evidence: root link: base_link
  - links: base_link
- **[NAME-DUP-LINK-wheel_link] Link name 'wheel_link' is declared 2 times** (`duplicate_names`, severity=fail)
  - evidence: <link name="wheel_link"> appears 2 times in the document
  - links: wheel_link
- **[MESH-MISSING-camera_link-visual-meshes/camera_lens.stl] Mesh file not found for link 'camera_link' (visual): 'meshes/camera_lens.stl'** (`missing_mesh`, severity=fail)
  - evidence: link 'camera_link' visual geometry references mesh filename 'meshes/camera_lens.stl'
  - evidence: resolved path: /sessions/rcw-01fedgwqzqf8jbgtysxnkggx/mnt/Freelancer/Cashflow/samples/ros2-urdf-smoke-test/data/meshes/camera_lens.stl
  - evidence: os.path.isfile(resolved path) = False
  - links: camera_link
- **[INERTIAL-MASS-NONPOSITIVE-arm_link1] Link 'arm_link1' has non-positive mass: 0** (`inertial`, severity=fail)
  - evidence: mass value = 0 (measured from <mass value="0.0">)
  - links: arm_link1
- **[LIMIT-MISSING-arm_base_to_arm1] revolute joint 'arm_base_to_arm1' has no <limit> element** (`joint_limits`, severity=fail)
  - evidence: joint type='revolute', <limit> element absent
  - joints: arm_base_to_arm1
- **[GEOM-NO-COLLISION-camera_link] Link 'camera_link' has <visual> but no <collision>** (`visual_collision`, severity=warn)
  - evidence: <visual> present: True
  - evidence: <collision> present: False
  - links: camera_link

## 2. Likely Causes

- **[TREE-ORPHAN-LIKELY] Unreachable link(s) are likely a downstream effect of the unresolved joint reference(s): ['chassis_to_arm_base']** (`tree_integrity`, severity=warn)
  - evidence: joints with an unresolved parent/child in this document: ['chassis_to_arm_base']
  - evidence: unreachable links: ['arm_base_link', 'arm_link1', 'camera_link']
  - what would confirm this: Fixing the unresolved parent/child reference(s) above and re-running the audit; if the link(s) become reachable, this was the cause.
  - links: arm_base_link, arm_link1, camera_link
  - joints: chassis_to_arm_base

## 3. Unverified Hypotheses

_None._

## 4. Additional Data Required

- **[MESH-MISSING-ASK-camera_link-visual-meshes/camera_lens.stl] Confirm the correct mesh root / package path for 'meshes/camera_lens.stl'** (`missing_mesh`, severity=info)
  - request: Provide the correct --mesh-root (package share directory) this URDF is meant to be loaded alongside, or
  - request: Confirm mesh file 'meshes/camera_lens.stl' should exist and supply it, or correct the filename in the URDF if it was mistyped.
  - links: camera_link

---

Method note: every finding above is filed into exactly one of the four sections. Section 1 states only what was directly measured from the XML. Sections 2 and 3 are hedged -- they state what is consistent with the evidence, not what is proven. Section 4 lists concrete information that would let a follow-up run resolve open questions. Nothing in this report should be read as confirming that the described robot is correct, complete, or safe to operate.
