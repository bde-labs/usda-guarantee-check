import sys
from typing import List

from .checks import Finding, file_findings
from .model import InputError, read_loan

USAGE = "error: expected FILE..."


def main(argv: List[str]) -> int:
    if not argv or any(a == "" or a.startswith("--") for a in argv):
        print(USAGE, file=sys.stderr)
        return 2
    found: List[Finding] = []
    try:
        for name in argv:
            try:
                found += file_findings(name, read_loan(name))
            except InputError as exc:
                raise InputError("%s: %s" % (name, exc))
    except InputError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    for f in found:
        print(f.line())
    errors = sum(1 for f in found if f.severity == "error")
    warns = sum(1 for f in found if f.severity == "warn")
    print("files: %d, errors: %d, warnings: %d" % (len(argv), errors, warns))
    return 1 if errors else 0


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:])
