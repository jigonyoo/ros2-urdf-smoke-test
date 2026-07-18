"""Small shared helpers. No network, no wall-clock timestamps, no randomness.

Everything in this module is deterministic: same input bytes in, same
output every time, on every run, on every machine.
"""
import hashlib


def sha256_of_text(text):
    """Return a stable hex digest for a string. Used only for repro/debug
    output, never for anything security-sensitive."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def as_float(value, default=None):
    """Best-effort float conversion. Returns `default` (None unless given)
    if `value` is None or not parseable. Never raises."""
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def fmt_num(value):
    """Deterministic, compact numeric formatting for report text."""
    if value is None:
        return "None"
    if isinstance(value, float):
        if value == int(value) and abs(value) < 1e15:
            return str(int(value))
        return repr(value)
    return str(value)


def make_finding(fid, section, category, severity, summary, evidence=None,
                  would_confirm=None, request=None, links=None, joints=None):
    """Build a finding dict with a fixed, documented key order/shape.

    See SCHEMA.md for the authoritative field definitions.
    """
    if section not in ("confirmed", "likely", "unverified", "additional_data"):
        raise ValueError("bad section: %r" % (section,))
    if severity not in ("fail", "warn", "info"):
        raise ValueError("bad severity: %r" % (severity,))
    return {
        "id": fid,
        "section": section,
        "category": category,
        "severity": severity,
        "summary": summary,
        "evidence": list(evidence) if evidence else [],
        "would_confirm": would_confirm,
        "request": request,
        "refs": {
            "links": sorted(links) if links else [],
            "joints": sorted(joints) if joints else [],
        },
    }


SECTION_ORDER = ("confirmed", "likely", "unverified", "additional_data")
SECTION_TITLES = {
    "confirmed": "1. Confirmed Evidence",
    "likely": "2. Likely Causes",
    "unverified": "3. Unverified Hypotheses",
    "additional_data": "4. Additional Data Required",
}
