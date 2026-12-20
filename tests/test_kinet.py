"""KiNet connector, on an invented ksi_source.csv (tests/fixtures/kinet) zipped as in the Zenodo deposit."""
import io
import zipfile

import pytest

from ptmweave import connectors
from ptmweave.build import NonCommercialWarning, build
from ptmweave.cache import Cache
from ptmweave.connectors import kinet, uniprot
from ptmweave.ids import Resolver

from .helpers import FIXTURES, seed_uniprot


def zipped(csv: bytes, member: str = kinet.MEMBER) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(member, csv)
    return buf.getvalue()


def seed_kinet(cache, data: bytes | None = None):
    folder = cache.folder("kinet")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / kinet.FILE).write_bytes(data or zipped((FIXTURES / "kinet" / "ksi_source.csv").read_bytes()))
    cache.add("kinet", kinet.FILE, url="fixture://kinet", licence="fixture", version="fixture-2023-11-28")


@pytest.fixture
def cache(tmp_path):
    c = Cache(tmp_path / "cache", offline=True)
    seed_uniprot(c)
    seed_kinet(c)
    return c


@pytest.fixture
def resolver(cache):
    return Resolver.from_table(uniprot.read(cache))


def test_status_opt_in_non_commercial():
    i = connectors.info("kinet")
    assert i["status"] == "opt-in" and i["non_commercial"] is True and i["redistribution"] == "share-alike"
    assert "kinet" not in connectors.default_sources()
    assert kinet.URL == "https://zenodo.org/records/10212986/files/KinAce.zip?download=1"


def test_read_default_leaves_out_unlicensed(cache, resolver):
    df = kinet.read(cache, resolver)
    got = {(r.source_id, r.target_id): r for r in df.itertuples()}
    assert set(got) == {("Q9ZZA1", "Q9ZZB2-S-8-phospho"), ("Q9ZZD4", "Q9ZZB2-T-12-phospho")}
    k = got[("Q9ZZA1", "Q9ZZB2-S-8-phospho")]                     # two rows merged
    assert (k.edge_type, k.sign, k.evidence_class, k.source_db) == ("enzyme->site", 1, "curated", "kinet")
    assert k.licence == "CC BY-NC-SA 3.0; CC BY-NC-SA 4.0" and k.resources == "HPRD;PhosphoSitePlus;iPTMNet"
    assert (k.source_gene, k.target_gene, k.db_version) == ("KINA", "SUBB", "fixture-2023-11-28")
    d = df.attrs["dropped"]
    assert d.pop("primary source EPSD states no licence (include_unlicensed=False)") == 2
    assert d.pop("primary source 'Phospho.ELM' is not one ptmweave has read the terms of") == 1
    assert d.pop("site '12S' is not of the form S52") == 1
    assert d.pop("kinase: accession not in the mapping table (obsolete, secondary, or another species?)") == 1
    (rest,) = d
    assert rest.startswith("substrate: ") and "does not match" in rest
    assert df.attrs["licence_flags"] == {"non_commercial": True, "no_redistribution": False}


def test_include_unlicensed(cache, resolver):
    df = kinet.read(cache, resolver, include_unlicensed=True)
    pairs = set(zip(df.source_id, df.target_id))
    assert {("Q9ZZA1", "Q9ZZD4-S-3-phospho"), ("Q9ZZC3", "Q9ZZB2-S-19-phospho")} <= pairs and len(df) == 4
    assert df.set_index("target_id").loc["Q9ZZD4-S-3-phospho", "licence"] == "EPSD: licence not stated"
    assert df.attrs["licence_flags"]["no_redistribution"] is True
    assert "EPSD" in kinet.meta(include_unlicensed=True)["licence"]


def test_format_checks(tmp_path, resolver):
    c = Cache(tmp_path / "c", offline=True)
    seed_kinet(c, zipped(b"Kinase,Substrate,Site\nQ9ZZA1,Q9ZZB2,S8\n"))
    with pytest.raises(ValueError, match="columns"):
        kinet.read(c, resolver)
    seed_kinet(c, zipped(b"x", member="other.csv"))
    with pytest.raises(ValueError, match="has no KinAce/data/ksi_source.csv"):
        kinet.read(c, resolver)


def test_fetch_checks_md5(tmp_path, monkeypatch):
    c = Cache(tmp_path / "c")

    def fake_download(source, url, file, **kw):
        assert url == kinet.URL and file == kinet.FILE
        seed_kinet(c)
        return c.record(source, file)

    monkeypatch.setattr(c, "download", fake_download)
    with pytest.raises(ValueError, match="md5"):
        kinet.fetch(c)


def test_build_end_to_end(cache):
    with pytest.warns(NonCommercialWarning, match="KiNet"):
        net = build(FIXTURES / "entities.csv", sources=["kinet"], expand="upstream:1", cache=cache)
    assert ("Q9ZZA1", "Q9ZZB2-S-8-phospho") in set(zip(net.edges.source_id, net.edges.target_id))
    src = net.manifest["sources"]["kinet"]
    assert src["non_commercial"] is True and src["index"]["used"] == "built"
    assert net.manifest["licences"]["non_commercial"] is True


@pytest.mark.live
def test_live_fetch_and_read(tmp_path):
    c = Cache(tmp_path / "cache")
    uniprot.fetch(c)
    rec = kinet.fetch(c)[0]
    assert rec["version"] == kinet.VERSION
    df = kinet.read(c, Resolver.from_table(uniprot.read(c)))
    assert len(df) > 1000 and set(df.edge_type) == {"enzyme->site"}
