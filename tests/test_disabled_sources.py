"""The sources that are off (dbPTM, KiNet): they refuse to fetch and cannot be built from. dbPTM's reader is tested
on an invented file in dbPTM's format (a gzip-compressed tar with one tab-separated member, no header)."""
import io
import tarfile

import pytest

from ptmweave import connectors
from ptmweave.build import build
from ptmweave.cache import Cache
from ptmweave.connectors import SourceDisabled, dbptm, kinet, uniprot
from ptmweave.ids import Resolver

from .helpers import FIXTURES, seed_uniprot


@pytest.fixture
def cache(tmp_path):
    c = Cache(tmp_path / "cache")
    seed_uniprot(c)
    return c


def no_network(*args, **kwargs):
    raise AssertionError("no download may happen for a disabled source")


def seed_dbptm(cache, ptm_type="Phosphorylation"):
    data = (FIXTURES / "dbptm" / f"{ptm_type}.tsv").read_bytes()
    folder = cache.folder("dbptm")
    folder.mkdir(parents=True, exist_ok=True)
    with tarfile.open(folder / dbptm.file(ptm_type), "w:gz", format=tarfile.PAX_FORMAT) as tar:
        member = tarfile.TarInfo(ptm_type)
        member.size = len(data)
        tar.addfile(member, io.BytesIO(data))
    cache.add("dbptm", dbptm.file(ptm_type), url=f"fixture://dbptm/{ptm_type}.tsv", licence="fixture", version="fixture")


@pytest.mark.parametrize("mod", [dbptm, kinet])
def test_status_off(mod):
    assert connectors.info(mod.NAME)["status"] == "off"
    assert mod.NAME not in connectors.default_sources()
    m = mod.meta()
    assert m["status"] == "off" and m["licence"] == "not stated" and m["redistribution"] == "unknown"


@pytest.mark.parametrize("mod", [dbptm, kinet])
def test_fetch_refuses(mod, cache, monkeypatch):
    monkeypatch.setattr(cache, "download", no_network)
    with pytest.raises(SourceDisabled, match=f"^{mod.NAME} is off: No "):
        mod.fetch(cache)


def test_kinet_read_refuses(cache):
    with pytest.raises(SourceDisabled):
        kinet.read(cache, Resolver())


@pytest.mark.parametrize("name", ["dbptm", "kinet"])
def test_build_refuses(name, cache, monkeypatch):
    monkeypatch.setattr(cache, "download", no_network)
    with pytest.raises(SourceDisabled):
        build(FIXTURES / "entities.csv", sources=[name], cache=cache)


def test_dbptm_url_and_file():
    assert dbptm.url("Phosphorylation") == "https://biomics.lab.nycu.edu.tw/dbPTM/download/experiment/Phosphorylation.gz"
    assert dbptm.url("N-linked Glycosylation").endswith("/experiment/N-linked%20Glycosylation.gz")
    assert dbptm.file("N-linked Glycosylation") == "N-linked_Glycosylation.tar.gz"


def test_dbptm_read(cache):
    seed_dbptm(cache)
    resolver = Resolver.from_table(uniprot.read(cache))
    df = dbptm.read(cache, resolver)
    assert list(df.columns) == dbptm.COLUMNS
    assert df["reference"].isna().tolist() == [False, False, True]      # no PMID: no reference
    assert df.fillna({"reference": "none"}).to_dict("records") == [
        {"id": "Q9ZZA1-S-15-phospho", "uniprot": "Q9ZZA1", "residue": "S", "position": 15, "ptm": "phospho",
         "reference": "PMID:11;PMID:22;PMID:33"},
        {"id": "Q9ZZB2-S-8-phospho", "uniprot": "Q9ZZB2", "residue": "S", "position": 8, "ptm": "phospho",
         "reference": "PMID:44"},
        {"id": "Q9ZZB2-T-12-phospho", "uniprot": "Q9ZZB2", "residue": "T", "position": 12, "ptm": "phospho",
         "reference": "none"},
    ]
    dropped = df.attrs["dropped"]
    assert dropped["duplicate site (references merged)"] == 1
    assert dropped["accession not in the mapping table (obsolete, secondary, or another species?)"] == 1
    assert dropped["not 6 tab-separated columns"] == 1
    assert sum(v for k, v in dropped.items() if k.startswith("residue S")) == 1    # S9 is E9 in the sequence
    assert sum(dropped.values()) == 4


def test_dbptm_read_restricted_to_proteins(cache):
    seed_dbptm(cache)
    resolver = Resolver.from_table(uniprot.read(cache))
    df = dbptm.read(cache, resolver, proteins=["Q9ZZB2"])
    assert set(df["uniprot"]) == {"Q9ZZB2"}
    assert df.attrs["dropped"]["protein not among the requested proteins"] == 2


@pytest.mark.live
def test_live_dbptm_still_off(tmp_path):
    """While dbPTM is off, even a live run must not download it."""
    with pytest.raises(SourceDisabled):
        dbptm.fetch(Cache(tmp_path))
