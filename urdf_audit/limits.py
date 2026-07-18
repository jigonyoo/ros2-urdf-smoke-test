"""Joint limit checks.

Per the URDF spec, revolute and prismatic joints require a <limit> element
with lower/upper/effort/velocity. Continuous joints rotate without bound
and are not required to declare lower/upper. Fixed/floating/planar joints
have no <limit> requirement here.
"""
from .util import make_finding, as_float, fmt_num

REQUIRES_LIMIT_TYPES = ("revolute", "prismatic")
NO_LIMIT_REQUIRED_TYPES = ("fixed", "floating", "planar")


def check_joint_limits(parsed):
    findings = []
    for j in parsed.joints:
        jname = j["name"] or "<unnamed joint>"
        jtype = j["type"]

        if jtype in REQUIRES_LIMIT_TYPES:
            findings.extend(_check_required_limit(jname, jtype, j))
        elif jtype == "continuous":
            findings.extend(_check_continuous(jname, j))
        elif jtype in NO_LIMIT_REQUIRED_TYPES:
            continue
        elif jtype is None:
            findings.append(make_finding(
                "LIMIT-NO-TYPE-%s" % jname, "confirmed", "joint_limits", "fail",
                "Joint '%s' has no 'type' attribute" % jname,
                evidence=["<joint name=\"%s\"> has no type attribute" % jname],
                joints=[jname],
            ))
        else:
            findings.append(make_finding(
                "LIMIT-UNKNOWN-TYPE-%s" % jname, "confirmed", "joint_limits", "warn",
                "Joint '%s' has unrecognized type '%s'" % (jname, jtype),
                evidence=["type attribute = %r; expected one of revolute, continuous, "
                          "prismatic, fixed, floating, planar" % jtype],
                joints=[jname],
            ))
    return findings


def _check_required_limit(jname, jtype, j):
    findings = []
    if not j["has_limit_elem"]:
        findings.append(make_finding(
            "LIMIT-MISSING-%s" % jname, "confirmed", "joint_limits", "fail",
            "%s joint '%s' has no <limit> element" % (jtype, jname),
            evidence=["joint type='%s', <limit> element absent" % jtype],
            joints=[jname],
        ))
        return findings

    limit = j["limit"]
    for attr in ("lower", "upper", "velocity", "effort"):
        if limit.get(attr) is None:
            findings.append(make_finding(
                "LIMIT-ATTR-MISSING-%s-%s" % (jname, attr), "confirmed", "joint_limits", "fail",
                "%s joint '%s' <limit> is missing '%s' attribute" % (jtype, jname, attr),
                evidence=["<limit> attributes present: %s" % {k: v for k, v in limit.items() if v is not None}],
                joints=[jname],
            ))

    lower = as_float(limit.get("lower"))
    upper = as_float(limit.get("upper"))
    if lower is not None and upper is not None and lower > upper:
        findings.append(make_finding(
            "LIMIT-INVERTED-%s" % jname, "confirmed", "joint_limits", "fail",
            "%s joint '%s' has lower (%s) > upper (%s)" % (jtype, jname, fmt_num(lower), fmt_num(upper)),
            evidence=["lower=%s upper=%s" % (fmt_num(lower), fmt_num(upper))],
            joints=[jname],
        ))

    for attr in ("velocity", "effort"):
        v = as_float(limit.get(attr))
        if limit.get(attr) is not None and v is not None and v < 0:
            findings.append(make_finding(
                "LIMIT-NEGATIVE-%s-%s" % (jname, attr), "confirmed", "joint_limits", "fail",
                "%s joint '%s' has negative %s limit: %s" % (jtype, jname, attr, fmt_num(v)),
                evidence=["%s=%s" % (attr, fmt_num(v))],
                joints=[jname],
            ))
    return findings


def _check_continuous(jname, j):
    findings = []
    if not j["has_limit_elem"]:
        return findings  # fine: continuous joints may omit <limit> entirely
    limit = j["limit"]
    for attr in ("velocity", "effort"):
        if limit.get(attr) is None:
            findings.append(make_finding(
                "LIMIT-CONT-ATTR-MISSING-%s-%s" % (jname, attr), "unverified", "joint_limits", "info",
                "continuous joint '%s' declares a <limit> element but its '%s' "
                "attribute is absent; not required for continuous joints, noted "
                "for completeness" % (jname, attr),
                evidence=["<limit> present, %s attribute absent" % attr],
                joints=[jname],
            ))
    return findings


def run_all(parsed):
    return check_joint_limits(parsed)
