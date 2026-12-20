"""ProteomicsDB connector, on invented fixtures (tissues, BTO ids and intensities are made up)."""
import json

import pytest

from ptmweave import check
from ptmweave.build import NonCommercialWarning, build
from ptmweave.cache import Cache, OfflineError
from ptmweave.connectors import proteomicsdb as pdb
from ptmweave.connectors import uniprot
from ptmweave.ids import Resolver

from . import fake_sources
from .helpers import FIXTURES, seed, seed_uniprot

ALPHA, BETA, GAMMA = "BTO:9900001", "BTO:9900002", "BTO:9900003"


def seed_pdb(cache, acc, fixture, category=pdb.CATEGORY):
    return seed(cache, pdb.NAME, pdb.file_name(acc, category), f"proteomicsdb/{fixture}.json", version="2026-12-20",
                licence="CC BY 2.5 (data); service terms: use for research purposes")


@pytest.fixture
def cache(tmp_path):
    c = Cache(tmp_path / "cache", offline=True)
    seed_uniprot(c)
    seed_pdb(c, "Q9ZZA1", "Q9ZZA1_tissue")
    seed_pdb(c, "Q9ZZD4", "Q9ZZD4_tissue")
    seed_pdb(c, "Q9ZZC3", "Q9ZZC3_tissue")
    seed_pdb(c, "Q9ZZD4", "Q9ZZD4_cell", category="cell line")
    return c


@pytest.fixture
def resolver(cache):
    return Resolver.from_table(uniprot.read(cache))


def test_file_names_and_url():
    assert pdb.file_name("Q9ZZA1") == "expression_Q9ZZA1_tissue-fluid.json"
    assert pdb.file_name("Q9ZZA1", "cell line") == "expression_Q9ZZA1_cell-line.json"
    assert pdb.url("Q9ZZA1") == (
        "https://www.proteomicsdb.org/proteomicsdb/logic/api/proteinexpression.xsodata/InputParams("
        "PROTEINFILTER='Q9ZZA1',MS_LEVEL=1,TISSUE_ID_SELECTION='',TISSUE_CATEGORY_SELECTION='tissue;fluid',"
        "SCOPE_SELECTION=1,GROUP_BY_TISSUE=1,CALCULATION_METHOD=0,EXP_ID=-1)/Results?$format=json")
    assert "TISSUE_CATEGORY_SELECTION='cell%20line'" in pdb.url("Q9ZZA1", "cell line")


def test_read_columns_values_and_no_data(cache, resolver):
    df = pdb.read(cache, resolver, proteins=["Q9ZZA1", "Q9ZZD4", "Q9ZZC3", "X0ZZF6"])
    assert list(df.columns) == ["uniprot", "tissue", "tissue_id", "intensity", "expressed"]
    got = {(r.uniprot, r.tissue_id): (r.tissue, r.intensity, r.expressed) for r in df.itertuples()}
    assert got[("Q9ZZA1", ALPHA)] == ("fixture organ alpha", 3.25, True)     # duplicate row: the higher one kept
    assert got[("Q9ZZA1", BETA)] == ("fixture organ beta", 0.0, True)      # a result with a value: detected (log scale)
    assert got[("Q9ZZD4", ALPHA)][1:] == (1.75, True)
    assert got[("Q9ZZD4", GAMMA)][2] is False                                 # no intensity: not expressed
    assert len(df) == 4 and df["expressed"].dtype == bool
    assert "Q9ZZC3" not in set(df["uniprot"])                                 # cached, zero results
    assert df.attrs["no_data"] == ["X0ZZF6"]


def test_read_category_and_all_cached(cache, resolver):
    cell = pdb.read(cache, resolver, proteins=["Q9ZZD4", "Q9ZZA1"], category="cell line")
    assert list(cell["tissue"]) == ["FIX-1 cell"] and cell.attrs["no_data"] == ["Q9ZZA1"]
    every = pdb.read(cache, resolver)                                         # no proteins: all cached, tissue;fluid
    assert set(every["uniprot"]) == {"Q9ZZA1", "Q9ZZD4"} and every.attrs["no_data"] == []
    assert pdb.read(cache, resolver, proteins=["NOPE1", "bad'id"]).attrs["no_data"] == ["NOPE1", "bad'id"]


def test_fetch_requests_only_missing_proteins_and_records_failures(tmp_path, monkeypatch):
    c = Cache(tmp_path / "c")
    seed_pdb(c, "Q9ZZA1", "Q9ZZA1_tissue")
    calls = []

    def download(source, url, file, *, licence, version=None, params=None, timeout=300, **kw):
        calls.append((source, url, file, params))
        if "Q9ZZC3" in url:
            raise ConnectionError("invented failure")
        out = c.folder(source) / file
        out.write_text("<html>not json</html>" if "Q9ZZE5" in url else (FIXTURES / "proteomicsdb/Q9ZZD4_tissue.json").read_text())
        return c.add(source, file, url=url, licence=licence, version=version)

    monkeypatch.setattr(c, "download", download)
    with pytest.warns(pdb.FetchWarning, match="3 protein"):
        recs = pdb.fetch(c, proteins={"Q9ZZA1", "Q9ZZD4", "Q9ZZC3", "Q9ZZE5", "x'); DROP"})
    assert [x[2] for x in calls] == [pdb.file_name(a) for a in ("Q9ZZC3", "Q9ZZD4", "Q9ZZE5")]   # sequential, sorted
    assert all(x[0] == "proteomicsdb" and x[3] is None and x[1] == pdb.url(a)
               for x, a in zip(calls, ("Q9ZZC3", "Q9ZZD4", "Q9ZZE5")))
    ok = [r for r in recs if "error" not in r]
    assert [r["file"] for r in ok] == [pdb.file_name("Q9ZZD4")] and len(ok[0]["sha256"]) == 64
    assert ok[0]["version"] and ok[0]["licence"].startswith("CC BY 2.5")
    failed = {r["protein"]: r["error"] for r in recs if "error" in r}
    assert set(failed) == {"Q9ZZC3", "Q9ZZE5", "x'); DROP"} and failed["x'); DROP"] == "not a UniProt accession"
    assert not (c.folder("proteomicsdb") / pdb.file_name("Q9ZZE5")).exists()  # invalid response is not kept
    assert pdb.read(c, None, proteins=["Q9ZZE5", "Q9ZZD4"]).attrs["no_data"] == ["Q9ZZE5"]
    assert pdb.fetch(c, proteins=["Q9ZZA1", "Q9ZZD4"]) == []                  # all cached: no request


def test_fetch_offline_raises(cache):
    with pytest.raises(OfflineError):
        pdb.fetch(cache, proteins=["Q9ZZE5"])


def test_meta(cache):
    m = pdb.meta(cache)
    assert m["title"] == "ProteomicsDB" and m["status"] == "opt-in" and m["non_commercial"]
    assert m["version"] == "2026-12-20" and len(m["files"]) == 4
    assert pdb.meta()["files"] == []


def test_build_filters_added_regulators_by_expression(tmp_path, monkeypatch):
    fake_sources.install(monkeypatch)
    c = Cache(tmp_path / "cache")
    seed_uniprot(c)
    seed_pdb(c, "Q9ZZD4", "Q9ZZD4_tissue")      # REGD: expressed in organ alpha
    seed_pdb(c, "Q9ZZC3", "Q9ZZC3_tissue")      # TFC: no results
    monkeypatch.setattr(c, "download", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("offline test")))
    with pytest.warns(NonCommercialWarning, match="ProteomicsDB"), pytest.warns(pdb.FetchWarning, match="X0ZZF6"):
        net = build(FIXTURES / "entities.csv", sources=["fake"], expand="upstream:1", expressed_in="Fixture Organ Alpha",
                    expression_source="proteomicsdb", cache=c)
    regulators = set(net.edges["source_id"]) - {"Q9ZZA1", "Q9ZZB2-S-8-phospho"}
    assert regulators == {"Q9ZZD4", "X0ZZF6"}   # TFC dropped; DUPF has no data (fetch failed): kept and listed
    assert net.manifest["filters"]["expression_no_data"] == ["X0ZZF6"]
    assert net.manifest["sources"]["proteomicsdb"]["non_commercial"]
    out = net.write(tmp_path / "n")
    assert check(out) == []
    assert "fixture organ" not in json.dumps(net.manifest)   # no expression value is written into the network


@pytest.mark.live
def test_live_fetch_and_read(tmp_path):
    c = Cache(tmp_path / "live")
    recs = pdb.fetch(c, proteins=["P04637"])
    assert recs and "error" not in recs[0]
    df = pdb.read(c, None, proteins=["P04637"])
    assert len(df) > 0 and df["tissue_id"].str.startswith("BTO:").any() and df["expressed"].any()
