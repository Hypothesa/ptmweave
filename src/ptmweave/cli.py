"""The `ptmweave` command line."""
import argparse

from . import __version__


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="ptmweave", description=__doc__)
    ap.add_argument("--version", action="version", version=f"ptmweave {__version__}")
    ap.parse_args(argv)
    return 0
