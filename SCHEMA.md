# SCHEMA

This document describes the data shapes used internally by `urdf_audit` and
emitted in `sample_output/`. It is documentation, not a machine-enforced
JSON Schema -- the actual validation is `urdf_audit.util.make_finding()`.

## Parsed URDF model (`urdf_audit/parse.py`)

`parse_urdf_file(path)` / `parse_urdf_string(text)` return a `ParsedURDF`:

```
ParsedURDF
  robot_name: str | None      # <robot name="...">
  links: list[dict]           # document order, duplicates preserved
  joints: list[dict]          # document order, duplicates preserved
  source_path: str | None
```

`link` dict:

```
{
  "name": str | None,
  "inertial": {
      "mass_raw": str | None,          # raw XML attribute, unconverted
      "inertia_raw": {"ixx","ixy","ixz","iyy","iyz","izz": str | None} | None,
      "has_mass_elem": bool,
      "has_inertia_elem": bool,
  } | None,                            # None if no <inertial> block at all
  "has_visual": bool,
  "has_collision": bool,
  "visual_meshes": list[str],          # filenames from <visual>/<geometry>/<mesh filename=...>
  "collision_meshes": list[str],
}
```

`joint` dict:

```
{
  "name": str | None,
  "type": str | None,                  # revolute | continuous | prismatic | fixed | floating | planar | None
  "parent": str | None,                # <parent link="..."> -- NOT validated to exist here
  "child": str | None,                 # <child link="...">  -- NOT validated to exist here
  "has_limit_elem": bool,
  "limit": {"lower","upper","velocity","effort": str | None} | None,
  "axis": str | None,
  "origin": {"xyz": str | None, "rpy": str | None},
}
```

Note: values under `*_raw` / `parent` / `child` / `limit` are kept as the
raw XML string (or `None` if absent). Numeric conversion and existence
checks are the job of the check modules, not the parser -- this keeps
`parse.py` a pure structural mirror of the XML, so a missing/unparseable
value is itself evidence a check module can report.

## Finding (`urdf_audit/util.py::make_finding`)

Every check module (`tree.py`, `names.py`, `meshes.py`, `inertial.py`,
`limits.py`) returns a list of finding dicts with this fixed shape:

```
{
  "id": str,                       # stable within one run, e.g. "TREE-REF-arm_joint-parent"
  "section": "confirmed" | "likely" | "unverified" | "additional_data",
  "category": "tree_integrity" | "duplicate_names" | "missing_mesh"
             | "inertial" | "joint_limits" | "visual_collision",
  "severity": "fail" | "warn" | "info",
  "summary": str,                  # one-line human-readable statement
  "evidence": list[str],           # directly measured facts backing the summary
  "would_confirm": str | None,     # only meaningful for "likely"/"unverified"
  "request": list[str] | None,     # only meaningful for "additional_data"
  "refs": {"links": list[str], "joints": list[str]},
}
```

`section` assignment rules (the four-section method):

1. **confirmed** -- a fact directly readable from the parsed XML with no
   interpretation (e.g. "joint X's parent link name is not declared
   anywhere in this document"). No hedging language.
2. **likely** -- a hypothesis that is well-supported by the confirmed
   evidence but requires interpretation to state as a cause (e.g. "the
   unreachable links are likely a downstream effect of the unresolved
   joint reference"). Always includes `would_confirm`.
3. **unverified** -- consistent with the evidence but this tool cannot
   confirm it one way or the other with only static XML checks (e.g. a
   triangle-inequality "violation" on a tensor with non-zero off-diagonal
   terms, where the raw diagonal values are not necessarily the principal
   moments).
4. **additional_data** -- not a finding about the URDF at all; a concrete
   request for information/files that would let a follow-up run resolve
   an open question (e.g. "provide the mesh package root").

## `sample_output/` artifacts

- `smoke_test_report.md` -- the four-section report for `data/broken_robot.urdf`
  (illustrative; deliberately has findings to show every section in use).
- `findings.csv` -- flat CSV of findings for **both** sample robots, one row
  per finding, with a leading `robot` column. Columns:
  `robot,id,section,category,severity,summary,evidence,would_confirm,request,links,joints`.
  `evidence` and `request` are `" | "`-joined when there are multiple items;
  `links`/`joints` are `","`-joined.
- `run_summary.txt` -- finding counts by severity and by section, for both
  robots. Counts only; does not repeat the hedged prose from the report.
- `repro_steps.txt` -- exact commands to regenerate `sample_output/`, run
  the tests, and independently verify determinism and the no-network claim.

## Determinism guarantee

For a fixed input URDF (+ mesh root), `build_report()` output (`markdown`,
`csv`) is byte-identical across repeated runs, processes, and machines:
no timestamps, no `os.urandom`/`random`, and every place a Python `set` is
used internally, the output is passed through `sorted()` before being
rendered or joined into a finding's evidence/summary text.
