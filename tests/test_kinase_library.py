"""Kinase Library connector, on a FAKE ``kinase_library`` module (the real package cannot install in the dev
environment). The fake copies only the parts of the package API the connector calls -- ``get_kinome_info``,
``get_kinase_list``, ``PhosphoProteomics(...)``, ``.omited_entries``, ``.predict(...)`` and its ``{KIN}_percentile``
columns -- with invented matrices named after the invented proteins of the uniprot fixture."""
import json
import sys
import types

import pandas as pd
import pytest

import ptmweave as pw
from ptmweave.build import NonCommercialWarning, build
from ptmweave.cache import Cache
from ptmweave.connectors import kinase_library as klc
from ptmweave.connectors import uniprot
from ptmweave.ids import Resolver

from .helpers import FIXTURES, seed_uniprot

# matrix name, gene, UniProt id, type -- all invented. KINA2 is a second matrix of KINA (dedup); NOPEK's accession is
# not in the mapping table; REGDY is REGD's tyrosine matrix; GHOST has a matrix but no kinome_information row.
KINOME = [("KINA", "KINA", "Q9ZZA1", "ser_thr"), ("KINA2", "KINA", "Q9ZZA1", "ser_thr"),
          ("REGD", "REGD", "Q9ZZD4", "ser_thr"), ("NOPEK", "NOPEK", "Q9ZZZ9", "ser_thr"),
          ("REGDY", "REGD", "Q9ZZD4", "tyrosine")]
MATRICES = {"ser_thr": ["KINA", "KINA2", "REGD", "NOPEK", "GHOST"], "tyrosine": ["REGDY"]}

# invented percentiles, by (matrix, 15-mer as the connector builds it); everything else scores 10
SUBB = "MPSLLKRSEEHTGGYDDLSTPQK"
KINA_SEQ = "MASTKLLSPEGRRTSAYKKV"
PCT = {
    ("KINA", klc.window(SUBB, 8)): 97.5, ("KINA2", klc.window(SUBB, 8)): 92.0,
    ("REGD", klc.window(SUBB, 8)): 91.0, ("REGD", klc.window(SUBB, 12)): 89.9,
    ("NOPEK", klc.window(SUBB, 8)): 99.0, ("GHOST", klc.window(SUBB, 8)): 95.0,
    ("REGD", klc.window(KINA_SEQ, 15)): 93.0, ("REGDY", klc.window(SUBB, 15)): 96.0,
}
VALID = set("PGACSTVILMFYWHKRQNDEstyXx-_*")


class FakePhosphoProteomics:
    def __init__(self, data, seq_col=None, pad=False, pp=False, drop_invalid_subs=True, new_seq_phos_res_cols=True,
                 suppress_warnings=False):
        seq_col = seq_col or "Sequence"
        ok = data[seq_col].map(lambda s: isinstance(s, str) and set(s) <= VALID and len(s) % 2 == 1
                               and s[len(s) // 2] in "SsTtYy")
        self.omited_entries = data[~ok]
        kept = data[ok].rename(columns={"Sequence": "ORIGINAL_Sequence"})
        subs = data.loc[ok, seq_col].map(lambda s: s[:7].upper() + s[7].lower() + s[8:].upper())
        kept["phos_res"] = subs.str[7]
        kept["Sequence"] = subs
        self.data = kept

    def predict(self, metric=("score", "percentile"), kin_type=None, kinases=None, values_only=False, **kw):
        assert metric == "percentile"
        assert set(kinases) <= set(MATRICES[kin_type])
        acceptors = {"ser_thr": "st", "tyrosine": "y"}[kin_type]
        data = self.data[self.data["phos_res"].isin(list(acceptors))]
        out = data.copy()
        for kin in kinases:
            pct = [PCT.get((kin, s[:7] + s[7].upper() + s[8:]), 10.0) for s in data["Sequence"]]
            out[f"{kin}_percentile"] = pct
            out[f"{kin}_percentile_rank"] = 1
        return out


@pytest.fixture
def fake_kl(monkeypatch):
    mod = types.ModuleType("kinase_library")
    mod.__version__ = "9.9.9-fake"
    mod.PhosphoProteomics = FakePhosphoProteomics
    mod.get_kinase_list = lambda kin_type, family=None, subtype=None, non_canonical=False: list(MATRICES[kin_type])

    def get_kinome_info(kin_type=None, columns=None):
        df = pd.DataFrame(KINOME, columns=["MATRIX_NAME", "GENE_NAME", "UNIPROT_ID", "TYPE"])
        if kin_type is not None:
            df = df[df["TYPE"] == kin_type]
        return df[columns] if columns is not None else df

    mod.get_kinome_info = get_kinome_info
    monkeypatch.setitem(sys.modules, "kinase_library", mod)
    return mod


@pytest.fixture
def cache(tmp_path):
    c = Cache(tmp_path / "cache", offline=True)
    seed_uniprot(c)
    return c


@pytest.fixture
def resolver(cache):
    return Resolver.from_table(uniprot.read(cache))


def test_read_edges(fake_kl, cache, resolver):
    sites = ["Q9ZZB2-S-8-phospho", "Q9ZZB2-T-12-phospho", "Q9ZZB2-Y-15-phospho", "Q9ZZA1-S-15-phospho"]
    df = klc.read(cache, resolver, sites=sites)
    assert list(df.columns[:10]) == pw.network.EDGE_COLUMNS
    got = sorted(zip(df["source_id"], df["target_id"], df["score"]))
    assert got == [
        ("Q9ZZA1", "Q9ZZB2-S-8-phospho", 97.5),     # KINA and KINA2: one edge, the higher percentile
        ("Q9ZZD4", "Q9ZZA1-S-15-phospho", 93.0),
        ("Q9ZZD4", "Q9ZZB2-S-8-phospho", 91.0),
        ("Q9ZZD4", "Q9ZZB2-Y-15-phospho", 96.0),    # tyrosine matrix for a Y site
    ]                                              # T12 at 89.9 is below 90
    assert set(df["edge_type"]) == {"enzyme->site"}
    assert set(df["sign"]) == {1}
    assert set(df["evidence_class"]) == {"predicted"}
    assert set(df["source_db"]) == {"kinase_library"}
    assert set(df["db_version"]) == {"9.9.9-fake"}
    assert df["reference"].isna().all()
    assert set(df["licence"]) == {"CC BY-NC-SA 3.0"}
    assert dict(zip(df["source_id"], df["source_gene"])) == {"Q9ZZA1": "KINA", "Q9ZZD4": "REGD"}
    assert df.attrs["dropped"] == {
        "kinase: matrix not mapped to UniProt (accession not in the mapping table (obsolete, secondary, or another species?))": 1,
        "kinase: matrix not mapped to UniProt (not in kinome_information)": 1,
    }


def test_min_percentile(fake_kl, cache, resolver):
    df = klc.read(cache, resolver, sites=["Q9ZZB2-S-8-phospho", "Q9ZZB2-T-12-phospho"], min_percentile=89.9,
                  unknown_option=1)
    assert ("Q9ZZD4", "Q9ZZB2-T-12-phospho") in set(zip(df["source_id"], df["target_id"]))
    assert klc.read(cache, resolver, sites=["Q9ZZB2-S-8-phospho"], min_percentile=99.5).empty


def test_sites_not_scored_are_counted(fake_kl, cache, resolver):
    resolver.sequence_of["Q9ZZC3"] = "MTTEUKLPQ"         # an invented sequence the package would reject (U)
    sites = ["Q9ZZB2-K-6-acetyl", "Q9ZZB2-H-11-phospho", "Q9ZZQ9-S-2-phospho", "Q9ZZB2-S-9-phospho",
             "Q9ZZC3-T-3-phospho", "Q9ZZB2"]
    df = klc.read(cache, resolver, sites=sites)
    assert df.empty
    assert list(df.columns) == pw.network.EDGE_COLUMNS + ["source_gene", "target_gene"]
    assert df.attrs["dropped"] == {
        "site: not a phosphosite": 1,
        "site: residue is not S, T or Y": 1,
        "site: no canonical sequence for its protein": 1,
        "site: residue does not match the canonical sequence": 1,
        "site: rejected by kinase_library (invalid substrate)": 1,
    }


def test_no_sites_scores_nothing(fake_kl, cache, resolver):
    df = klc.read(cache, resolver)
    assert df.empty and df.attrs["dropped"] == {}


def test_window_pads_the_termini():
    assert klc.window("MSTY", 2) == "______MSTY_____"
    assert len(klc.window(SUBB, 8)) == 15 and klc.window(SUBB, 8)[7] == "S"


def test_missing_package_says_how_to_install(monkeypatch, cache, resolver):
    monkeypatch.setitem(sys.modules, "kinase_library", None)
    with pytest.raises(ImportError, match="pip install kinase-library"):
        klc.read(cache, resolver, sites=["Q9ZZB2-S-8-phospho"])
    with pytest.raises(ImportError, match="pip install kinase-library"):
        klc.fetch(cache)


def test_fetch_records_the_installed_package(fake_kl, tmp_path, monkeypatch):
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: pytest.fail("fetch must not touch the network"))
    c = Cache(tmp_path / "c", offline=True)          # works offline: nothing is downloaded
    rec, = klc.fetch(c)
    assert rec["file"] == klc.FILE
    assert rec["version"] == "9.9.9-fake"
    assert rec["url"] == "https://pypi.org/project/kinase-library/9.9.9-fake/"
    assert rec["licence"] == "CC BY-NC-SA 3.0"
    written = json.loads(c.path("kinase_library", klc.FILE).read_text())
    assert written["package"] == "kinase-library" and written["version"] == "9.9.9-fake"
    m = klc.meta(c)
    assert m["status"] == "opt-in" and m["non_commercial"] is True
    assert m["licence"] == "CC BY-NC-SA 3.0" and m["version"] == "9.9.9-fake"


def test_build_end_to_end(fake_kl, tmp_path):
    c = Cache(tmp_path / "cache", offline=False)
    seed_uniprot(c)
    with pytest.warns(NonCommercialWarning, match="Kinase Library"):
        net = build(FIXTURES / "entities.csv", sources=["kinase_library"], cache=c, expand="upstream:1")
    pairs = set(zip(net.edges["source_id"], net.edges["target_id"]))
    assert pairs == {("Q9ZZA1", "Q9ZZB2-S-8-phospho"), ("Q9ZZD4", "Q9ZZB2-S-8-phospho"),
                     ("Q9ZZD4", "Q9ZZA1-S-15-phospho")}
    assert net.manifest["licences"]["non_commercial"] is True
    assert net.manifest["sources"]["kinase_library"]["version"] == "9.9.9-fake"
    pw.check(net.write(tmp_path / "n"))


@pytest.mark.live
def test_live_score_one_site(tmp_path):
    pytest.importorskip("kinase_library")
    c = Cache(tmp_path / "cache")
    uniprot.fetch(c)
    resolver = Resolver.from_table(uniprot.read(c))
    klc.fetch(c)
    df = klc.read(c, resolver, sites=["P04637-S-15-phospho"], min_percentile=0)
    assert len(df) > 100
    assert set(df["target_id"]) == {"P04637-S-15-phospho"}
    assert df["score"].between(0, 100).all()
