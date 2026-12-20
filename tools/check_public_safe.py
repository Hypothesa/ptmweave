#!/usr/bin/env python3
"""Fail if a tracked file must not be in a public repository. Standard library only (Python 3.11+).

Run by CI (job `public-safety`) and as a pre-commit hook. It looks at the names of tracked files (`git ls-files`, so a
staged file counts), not at their content; gitleaks looks for secrets. Data files (parquet, compressed tables, source
downloads) are refused everywhere except tests/fixtures/, which holds small invented files only."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = "tests/fixtures/"
DATA = re.compile(r"\.(parquet|feather|arrow|tsv|tsv\.gz|txt\.gz|csv\.gz|gz|zip|bz2|xz|h5|hdf5|sqlite|db|cyjs|gml|graphml)$", re.IGNORECASE)
RULES = (
    (re.compile(r"(^|/)(private|cache|\.cache|ptmweave-cache|networks?)/", re.IGNORECASE), "private, cached or built data"),
    (re.compile(r"\.(xlsx|xls)$", re.IGNORECASE), "spreadsheet"),
    (re.compile(r"\.(dump|sql)$", re.IGNORECASE), "database dump"),
    (re.compile(r"(^|/)\.env(\.(?!example$)[^/]+)?$", re.IGNORECASE), "environment file"),
    (re.compile(r"\.(pem|key)$", re.IGNORECASE), "key file"),
    (re.compile(r"(^|/)manifest\.json$"), "a built network's manifest"),
)


def tracked() -> list[str]:
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], check=True, capture_output=True).stdout
    return [p for p in out.decode().split("\0") if p]


def problems(paths: list[str]) -> list[str]:
    found = []
    for p in paths:
        if p.startswith(FIXTURES):
            continue
        found += [f"{p}: {why}" for rule, why in RULES if rule.search(p)]
        if DATA.search(p):
            found.append(f"{p}: data file outside {FIXTURES} (fixtures must be small and invented)")
    return found


if __name__ == "__main__":
    paths = tracked()
    bad = problems(paths)
    print("\n".join([f"public-safety: {len(bad)} problem(s)", *("- " + b for b in bad)]) if bad
          else f"public-safety: {len(paths)} tracked files, none flagged")
    sys.exit(1 if bad else 0)
