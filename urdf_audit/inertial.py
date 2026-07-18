"""Inertial-block sanity heuristics.

IMPORTANT: these are heuristics over the numbers as written in the URDF,
not a physical validation. A URDF can pass every check here and still
describe a robot with wrong, made-up, or CAD-mismatched inertia. See
README Limitations.

The triangle-inequality check (Ixx <= Iyy + Izz, and permutations) is only
mathematically meaningful for the *principal* moments of inertia -- i.e.
when the inertia tensor is diagonal in the frame it's expressed in. This
tool does not perform eigenvalue decomposition (stdlib-only, no numpy), so
when off-diagonal terms (ixy, ixz, iyz) are non-zero, the triangle check on
the raw diagonal is not a confirmed result -- it is flagged as
unverified/additional-data instead of asserted.
"""
from .util import make_finding, as_float, fmt_num

OFFDIAG_ZERO_TOL = 1e-9


def _fmt_link(link):
    return link["name"] or "<unnamed link>"


def check_inertial(parsed):
    findings = []
    for link in parsed.links:
        lname = _fmt_link(link)
        inertial = link["inertial"]
        if inertial is None:
            # No <inertial> block at all is common for purely visual/fixed
            # links; not inherently an error, so this is informational only.
            continue

        findings.extend(_check_mass(lname, inertial))
        findings.extend(_check_inertia_tensor(lname, inertial))
    return findings


def _check_mass(lname, inertial):
    findings = []
    if not inertial["has_mass_elem"]:
        findings.append(make_finding(
            "INERTIAL-MASS-MISSING-%s" % lname, "confirmed", "inertial", "fail",
            "Link '%s' has an <inertial> block with no <mass> element" % lname,
            evidence=["<inertial> present, <mass> element absent"], links=[lname],
        ))
        return findings

    mass = as_float(inertial["mass_raw"])
    if mass is None:
        findings.append(make_finding(
            "INERTIAL-MASS-UNPARSEABLE-%s" % lname, "confirmed", "inertial", "fail",
            "Link '%s' <mass value=\"%s\"> is not a parseable number" % (lname, inertial["mass_raw"]),
            evidence=["mass value attribute = %r" % (inertial["mass_raw"],)], links=[lname],
        ))
    elif mass <= 0:
        findings.append(make_finding(
            "INERTIAL-MASS-NONPOSITIVE-%s" % lname, "confirmed", "inertial", "fail",
            "Link '%s' has non-positive mass: %s" % (lname, fmt_num(mass)),
            evidence=["mass value = %s (measured from <mass value=\"%s\">)" % (fmt_num(mass), inertial["mass_raw"])],
            links=[lname],
        ))
    return findings


def _check_inertia_tensor(lname, inertial):
    findings = []
    if not inertial["has_inertia_elem"]:
        findings.append(make_finding(
            "INERTIAL-TENSOR-MISSING-%s" % lname, "confirmed", "inertial", "fail",
            "Link '%s' has an <inertial> block with no <inertia> element" % lname,
            evidence=["<inertial> present, <inertia> element absent"], links=[lname],
        ))
        return findings

    raw = inertial["inertia_raw"]
    vals = {k: as_float(raw.get(k)) for k in ("ixx", "iyy", "izz", "ixy", "ixz", "iyz")}
    unparseable = [k for k, v in vals.items() if raw.get(k) is not None and v is None]
    missing = [k for k in ("ixx", "iyy", "izz", "ixy", "ixz", "iyz") if raw.get(k) is None]

    if unparseable:
        findings.append(make_finding(
            "INERTIAL-TENSOR-UNPARSEABLE-%s" % lname, "confirmed", "inertial", "fail",
            "Link '%s' <inertia> has non-numeric attribute(s): %s" % (lname, unparseable),
            evidence=["raw values: %s" % raw], links=[lname],
        ))
    if missing:
        findings.append(make_finding(
            "INERTIAL-TENSOR-INCOMPLETE-%s" % lname, "confirmed", "inertial", "fail",
            "Link '%s' <inertia> is missing attribute(s): %s" % (lname, missing),
            evidence=["raw values: %s" % raw], links=[lname],
        ))

    ixx, iyy, izz = vals["ixx"], vals["iyy"], vals["izz"]
    if None not in (ixx, iyy, izz):
        nonpositive = [k for k, v in (("ixx", ixx), ("iyy", iyy), ("izz", izz)) if v <= 0]
        if nonpositive:
            findings.append(make_finding(
                "INERTIAL-TENSOR-NONPOSITIVE-%s" % lname, "confirmed", "inertial", "fail",
                "Link '%s' has non-positive diagonal inertia term(s): %s" % (lname, nonpositive),
                evidence=["ixx=%s iyy=%s izz=%s" % (fmt_num(ixx), fmt_num(iyy), fmt_num(izz))],
                links=[lname],
            ))
        else:
            findings.extend(_check_triangle_inequality(lname, vals))

    return findings


def _check_triangle_inequality(lname, vals):
    findings = []
    ixx, iyy, izz = vals["ixx"], vals["iyy"], vals["izz"]
    ixy, ixz, iyz = vals.get("ixy"), vals.get("ixz"), vals.get("iyz")
    offdiag_present = any(
        v is not None and abs(v) > OFFDIAG_ZERO_TOL for v in (ixy, ixz, iyz)
    )

    triples = [("ixx", ixx, "iyy+izz", iyy + izz),
               ("iyy", iyy, "ixx+izz", ixx + izz),
               ("izz", izz, "ixx+iyy", ixx + iyy)]
    violations = [(name, val, other_name, other_val)
                  for name, val, other_name, other_val in triples if val > other_val]

    if offdiag_present:
        # Off-diagonal terms mean ixx/iyy/izz as written are NOT necessarily
        # the principal moments; the triangle-inequality check on raw
        # diagonal values is not a confirmed result in this case.
        findings.append(make_finding(
            "INERTIAL-OFFDIAG-%s" % lname, "additional_data", "inertial", "info",
            "Link '%s' inertia tensor has non-zero off-diagonal term(s) "
            "(ixy=%s, ixz=%s, iyz=%s); the principal-moment triangle-inequality "
            "heuristic assumes a diagonal tensor and was not applied" % (
                lname, fmt_num(ixy), fmt_num(ixz), fmt_num(iyz)),
            evidence=["ixy=%s ixz=%s iyz=%s" % (fmt_num(ixy), fmt_num(ixz), fmt_num(iyz))],
            request=["Provide the inertia tensor already expressed in its principal-axis "
                     "frame (off-diagonal terms zero), or supply eigenvalue-decomposition "
                     "tooling (e.g. numpy), to properly validate the triangle inequality "
                     "on the true principal moments."],
            links=[lname],
        ))
        if violations:
            findings.append(make_finding(
                "INERTIAL-TRIANGLE-UNVERIFIED-%s" % lname, "unverified", "inertial", "warn",
                "Link '%s' raw diagonal inertia terms fail the triangle-inequality "
                "heuristic (%s), but this is not confirmed because off-diagonal terms "
                "are non-zero for this link" % (
                    lname, ["%s(%s) > %s(%s)" % (n, fmt_num(v), on, fmt_num(ov)) for n, v, on, ov in violations]),
                evidence=["ixx=%s iyy=%s izz=%s (off-diagonal non-zero)" % (fmt_num(ixx), fmt_num(iyy), fmt_num(izz))],
                links=[lname],
            ))
        return findings

    if violations:
        findings.append(make_finding(
            "INERTIAL-TRIANGLE-FAIL-%s" % lname, "likely", "inertial", "warn",
            "Link '%s' inertia diagonal fails the triangle-inequality heuristic "
            "(%s), which is physically implausible for a rigid body and is "
            "likely a data-entry error (typo, wrong units, or mis-copied CAD values)" % (
                lname, ["%s(%s) > %s(%s)" % (n, fmt_num(v), on, fmt_num(ov)) for n, v, on, ov in violations]),
            evidence=["ixx=%s iyy=%s izz=%s" % (fmt_num(ixx), fmt_num(iyy), fmt_num(izz)),
                      "heuristic: each of ixx,iyy,izz should be <= sum of the other two "
                      "(only strictly true for principal moments; here off-diagonal "
                      "terms are zero/absent so ixx/iyy/izz are being treated as principal)"],
            would_confirm="Recomputing inertia from CAD/mesh (e.g. via a mesh-based "
                           "inertia calculator) and comparing against these values.",
            links=[lname],
        ))
    return findings


def run_all(parsed):
    return check_inertial(parsed)
