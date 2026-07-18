"""Duplicate-name checks for links and joints.

Duplicate names are a directly countable, unambiguous fact from the XML --
they always go in "Confirmed evidence".
"""
from collections import Counter
from .util import make_finding


def _duplicates(names):
    counts = Counter(n for n in names if n is not None)
    return sorted(n for n, c in counts.items() if c > 1)


def check_duplicate_links(parsed):
    findings = []
    dupes = _duplicates(parsed.link_names())
    for name in dupes:
        count = parsed.link_names().count(name)
        findings.append(make_finding(
            "NAME-DUP-LINK-%s" % name, "confirmed", "duplicate_names", "fail",
            "Link name '%s' is declared %d times" % (name, count),
            evidence=["<link name=\"%s\"> appears %d times in the document" % (name, count)],
            links=[name],
        ))
    return findings


def check_duplicate_joints(parsed):
    findings = []
    dupes = _duplicates(parsed.joint_names())
    for name in dupes:
        count = parsed.joint_names().count(name)
        findings.append(make_finding(
            "NAME-DUP-JOINT-%s" % name, "confirmed", "duplicate_names", "fail",
            "Joint name '%s' is declared %d times" % (name, count),
            evidence=["<joint name=\"%s\"> appears %d times in the document" % (name, count)],
            joints=[name],
        ))
    return findings


def run_all(parsed):
    findings = []
    findings += check_duplicate_links(parsed)
    findings += check_duplicate_joints(parsed)
    return findings
