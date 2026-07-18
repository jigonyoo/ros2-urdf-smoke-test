"""urdf_audit: static structural smoke-test for URDF robot descriptions.

Pure Python 3 standard library only. No network access. No ROS install
required. This package performs static XML-level structural checks over a
URDF file and reports findings sorted into the four-section method:

    1. Confirmed evidence      - directly measured facts, no interpretation
    2. Likely causes           - hedged hypotheses + evidence + what would confirm
    3. Unverified hypotheses   - consistent-with, but not confirmed
    4. Additional data required - concrete asks for more information

This tool only claims what it can measure. It does not run the robot,
simulate physics, or verify that any described robot behaves safely.
See README.md "Limitations" for the full disclaimer.
"""

__version__ = "1.0.0"
