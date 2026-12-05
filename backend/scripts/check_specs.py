"""Spec acceptance check: every AC-x.y in specs/ has a test, and every test names a real AC.

python scripts/check_specs.py
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AC_IN_SPEC = re.compile(r"\*\*(AC-\d+\.\d+)\*\*")
AC_IN_TEST = re.compile(r"""mark\.ac\(\s*["'](AC-\d+\.\d+)["']""")


def main() -> int:
    specs = {
        ac for path in (ROOT / "specs").glob("*.md") for ac in AC_IN_SPEC.findall(path.read_text(encoding="utf-8"))
    }
    tests: dict[str, int] = {}
    for path in (ROOT / "backend" / "tests").glob("test_*.py"):
        for ac in AC_IN_TEST.findall(path.read_text(encoding="utf-8")):
            tests[ac] = tests.get(ac, 0) + 1

    untested = sorted(specs - tests.keys(), key=lambda a: [int(n) for n in a[3:].split(".")])
    unknown = sorted(tests.keys() - specs)
    for ac in sorted(specs, key=lambda a: [int(n) for n in a[3:].split(".")]):
        print(f"{ac}: {tests.get(ac, 0)} test(s)")
    for ac in untested:
        print(f"MISSING: {ac} has no test marked @pytest.mark.ac({ac!r})")
    for ac in unknown:
        print(f"UNKNOWN: tests reference {ac}, which is not in specs/")
    print(f"{len(specs)} acceptance criteria, {len(specs) - len(untested)} covered.")
    return 1 if untested or unknown else 0


if __name__ == "__main__":
    sys.exit(main())
