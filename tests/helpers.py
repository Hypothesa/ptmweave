"""Helpers that put invented fixture files into a temporary cache, as `fetch` would."""
import gzip
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def seed(cache, source: str, file: str, fixture: str | Path, *, compress: bool = False, version: str = "fixture",
         licence: str = "fixture") -> Path:
    data = Path(FIXTURES / fixture).read_bytes()
    folder = cache.folder(source)
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / file
    out.write_bytes(gzip.compress(data) if compress else data)
    cache.add(source, file, url=f"fixture://{fixture}", licence=licence, version=version)
    return out


def seed_uniprot(cache):
    from ptmweave.connectors import uniprot
    return seed(cache, "uniprot", uniprot.FILE, "uniprot/uniprot_human_reviewed.tsv", compress=True, version="fixture-2026_01")
