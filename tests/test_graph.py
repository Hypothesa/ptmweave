"""The CSR graph index (ptmweave.graph): parity with the parquet index, downstream against brute force, edge cases,
cache keys and invariants. Synthetic edge tables are generated here (invented ids); real sources use the invented
fixtures of their own tests."""
# ruff: noqa: RUF059  (each test unpacks the shared synth fixture and uses only some of it)
import json
import os
import warnings

import numpy as np
import pandas as pd
import pytest

from ptmweave import graph, index
from ptmweave.build import build
from ptmweave.cache import Cache
from ptmweave.connectors import kinet, omnipath, ptmcode, uniprot
from ptmweave.ids import Resolver

from .helpers import FIXTURES, seed, seed_uniprot
from .test_kinet import seed_kinet
from .test_omnipath import seed_omnipath

COLS = ["source_id", "target_id", "edge_type", "sign", "score", "evidence_class", "source_db", "db_version",
        "reference", "licence"]


def synthetic(n_nodes=400, n_edges=6000, seed_=7) -> pd.DataFrame:
    """Random edges with a hub target, a hub source, self-loops, exact duplicate rows, nulls in non-key columns,
    nodes with only in-edges and nodes with only out-edges."""
    rng = np.random.default_rng(seed_)
    ids = [f"Q{i:05d}" for i in range(n_nodes)]
    src = rng.integers(0, n_nodes - 20, n_edges)          # the last 20 nodes: never a source
    tgt = rng.integers(20, n_nodes, n_edges)              # the first 20 nodes: never a target
    rows = [(ids[s], ids[t]) for s, t in zip(src, tgt)]
    rows += [(ids[s], "Q00100") for s in range(30, 330)]            # hub target: 300 in-edges
    rows += [("Q00200", ids[t]) for t in range(40, 340)]            # hub source: 300 out-edges
    rows += [("Q00150", "Q00150"), ("Q00151", "Q00151")]            # self-loops
    rows += [("Q00010", "Q00300")] * 3                              # multi-edges, identical rows
    df = pd.DataFrame(rows, columns=["source_id", "target_id"])
    k = len(df)
    df["edge_type"] = rng.choice(["enzyme->site", "tf->gene", "protein-protein"], k)
    df["sign"] = rng.choice([-1, 0, 1], k)
    df["score"] = np.where(rng.random(k) < 0.3, np.nan, rng.random(k))
    df["evidence_class"] = "curated"
    df["source_db"] = "synth"
    df["db_version"] = "v1"
    df["reference"] = [None if r < 0.4 else f"PMID:{int(r * 1e6)}" for r in rng.random(k)]
    df["licence"] = [None if r < 0.1 else "CC BY 4.0" for r in rng.random(k)]
    df.loc[k - 3:k - 2, "reference"] = "PMID:1"
    df.loc[k - 1, "reference"] = None                               # one of the duplicates differs only by a null
    df.attrs["dropped"] = {"invented reason": 3}
    return df


class Synth:
    NAME = "synth"
    INDEXABLE = True

    def __init__(self, df):
        self.df = df

    def read(self, cache, resolver, **options):
        return self.df.copy()


def canon(df: pd.DataFrame) -> pd.DataFrame:
    d = df[COLS].astype(object).where(df[COLS].notna(), "<null>").astype(str)
    return d.sort_values(COLS, ignore_index=True)


def same_rows(a: pd.DataFrame, b: pd.DataFrame):
    assert len(a) == len(b)
    pd.testing.assert_frame_equal(canon(a), canon(b))


@pytest.fixture
def synth(tmp_path):
    cache = Cache(tmp_path / "cache", offline=True)
    df = synthetic()
    mod = Synth(df)
    g, info = graph.graph_for(cache, "synth", mod, None, "mapping-a", {})
    path, key, _ = index.ensure(cache, "synth", mod, None, "mapping-a", {})
    return cache, mod, df, g, path


def parquet_in(path, targets):
    return index._load(path, set(targets))[0]


# ---------- 1. parity with the parquet path ----------

def test_parity_synthetic_random_and_hubs(synth):
    cache, mod, df, g, path = synth
    rng = np.random.default_rng(1)
    nodes = g.nodes.to_pylist()
    sets = [["Q00100"], ["Q00100", "Q00300", "Q00150"], ["Q00200"], nodes[:20], nodes]
    sets += [list(rng.choice(nodes, size, replace=False)) for size in (1, 5, 50, 200) for _ in range(5)]
    for s in sets:
        got = index.to_frame(g.in_edges(g.node_ids(s)))
        same_rows(got, parquet_in(path, s))
    assert len(index.to_frame(g.in_edges(g.node_ids(["Q00100"])))) >= 300


@pytest.mark.parametrize("source", ["omnipath", "ptmcode", "kinet"])
def test_parity_real_connectors_on_fixtures(source, tmp_path):
    cache = Cache(tmp_path / "cache", offline=True)
    seed_uniprot(cache)
    mod = {"omnipath": omnipath, "ptmcode": ptmcode, "kinet": kinet}[source]
    if source == "omnipath":
        seed_omnipath(cache)
    elif source == "ptmcode":
        seed(cache, "ptmcode", ptmcode.FILES["within"], "ptmcode/within.txt", compress=True, version="fixture-v2")
        seed(cache, "ptmcode", ptmcode.FILES["between"], "ptmcode/between.txt", compress=True, version="fixture-v2")
    else:
        seed_kinet(cache)
    resolver = Resolver.from_table(uniprot.read(cache))
    fp = index.mapping_fingerprint(uniprot.read(cache))
    g, _ = graph.graph_for(cache, source, mod, resolver, fp, {})
    path, _, _ = index.ensure(cache, source, mod, resolver, fp, {})
    full = index._load(path, None)[0]
    targets = sorted(set(full["target_id"]))
    for s in [targets, targets[:1], targets[::2], ["Q9ZZA1", "Q9ZZB2-S-8-phospho", "NOT-A-NODE"]]:
        same_rows(index.to_frame(g.in_edges(g.node_ids(s))), parquet_in(path, s))


def test_build_with_graph_gives_the_same_network(tmp_path):
    cache = Cache(tmp_path / "cache", offline=True)
    seed_uniprot(cache)
    seed_omnipath(cache)
    kw = {"sources": ["omnipath"], "expand": "upstream:1", "cache": cache}
    a = build(FIXTURES / "entities.csv", use_graph=False, **kw)
    b = build(FIXTURES / "entities.csv", **kw)                                   # the graph is the default
    assert "graph" not in a.manifest["sources"]["omnipath"]["index"]
    pd.testing.assert_frame_equal(a.edges, b.edges)
    pd.testing.assert_frame_equal(a.nodes, b.nodes)
    ma, mb = a.manifest["sources"]["omnipath"], b.manifest["sources"]["omnipath"]
    assert mb["index"].pop("graph")["used"] == "built"
    assert (ma["index"].pop("used"), mb["index"].pop("used")) == ("built", "cached") and ma == mb
    assert build(FIXTURES / "entities.csv", **kw).manifest["sources"]["omnipath"]["index"]["graph"]["used"] == "cached"
    os.environ["PTMWEAVE_GRAPH"] = "0"
    try:
        c = build(FIXTURES / "entities.csv", **kw)
    finally:
        del os.environ["PTMWEAVE_GRAPH"]
    assert "graph" not in c.manifest["sources"]["omnipath"]["index"]
    pd.testing.assert_frame_equal(a.edges, c.edges)


# ---------- 2. downstream against brute force ----------

def test_out_edges_match_brute_force(synth):
    cache, mod, df, g, path = synth
    full = index._load(path, None)[0]
    rng = np.random.default_rng(2)
    nodes = g.nodes.to_pylist()
    for s in [["Q00200"], nodes[-20:]] + [list(rng.choice(nodes, k, replace=False)) for k in (1, 10, 100, 300)]:
        got = index.to_frame(g.out_edges(g.node_ids(s)))
        same_rows(got, full[full["source_id"].isin(s)])


# ---------- 3. edge cases ----------

def test_unknown_empty_one_sided_selfloops_duplicates_nulls(synth):
    cache, mod, df, g, path = synth
    ids = g.node_ids(["Q00100", "NOPE", None, "Q00100"])
    assert ids[1] == -1 and ids[2] == -1 and ids[0] == ids[3] >= 0 and g.last_unknown == 2
    assert g.lookup(["NOPE", "Q00001"])[1] == ["NOPE"]
    assert g.in_edges(np.array([], dtype=np.int64)).num_rows == 0
    assert g.out_edges(g.node_ids(["NOPE"])).num_rows == 0
    assert g.in_edges(g.node_ids([])).column_names == g.edges.column_names
    only_out, only_in = g.node_ids(["Q00000"]), g.node_ids([f"Q{399:05d}"])
    assert g.in_degree(only_out)[0] == 0 and g.out_degree(only_out)[0] > 0
    assert g.out_degree(only_in)[0] == 0 and g.in_degree(only_in)[0] > 0
    assert g.in_degree(np.array([-1]))[0] == -1
    loop = index.to_frame(g.in_edges(g.node_ids(["Q00150"])))
    assert ((loop.source_id == "Q00150") & (loop.target_id == "Q00150")).sum() == 1
    assert index.to_frame(g.out_edges(g.node_ids(["Q00150"]))).query("target_id == 'Q00150'").shape[0] == 1
    multi = index.to_frame(g.in_edges(g.node_ids(["Q00300"])))
    assert (multi.source_id == "Q00010").sum() == 3                       # multi-edges kept, not deduplicated
    dup = multi[multi.source_id == "Q00010"]
    assert dup["reference"].isna().sum() == 1 and (dup["reference"] == "PMID:1").sum() == 2   # nulls kept
    assert g.attrs == {"dropped": {"invented reason": 3}}


def test_lookup_methods_agree(synth):
    cache, mod, df, g, path = synth
    assert g.lookup_method == "searchsorted"                       # the default
    s = graph.open_graph(cache, "synth", g.manifest["key"], lookup="dict")
    names = ["Q00100", "nope", None, "Q00399", "Q00000", "", "Q0010"]
    assert g.node_ids(names).tolist() == s.node_ids(names).tolist()
    with pytest.raises(ValueError, match="lookup"):
        graph.Graph(g.path, g.manifest, g.edges, g.nodes, g.in_indptr, g.out_indptr, g.out_rows, lookup="bad")


# ---------- 4. cache ----------

def test_keys_change_with_mapping_options_and_release(tmp_path):
    cache = Cache(tmp_path / "cache", offline=True)
    mod = Synth(synthetic(400, 200))
    dirs = set()
    for mapping, opts in [("m1", {}), ("m2", {}), ("m1", {"licence": "academic"})]:
        g, info = graph.graph_for(cache, "synth", mod, None, mapping, opts)
        assert info["graph"] == "built"
        dirs.add(g.path)
    assert len(dirs) == 3
    folder = cache.folder("synth")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "f.txt").write_text("release 1")
    cache.add("synth", "f.txt", url="x", licence="y")
    g1, _ = graph.graph_for(cache, "synth", mod, None, "m1", {})
    (folder / "f.txt").write_text("release 2")
    cache.add("synth", "f.txt", url="x", licence="y")
    g2, info = graph.graph_for(cache, "synth", mod, None, "m1", {})
    assert g1.path != g2.path and info["graph"] == "built"
    assert graph.graph_for(cache, "synth", mod, None, "m1", {})[1]["graph"] == "cached"
    assert len([d for d in (folder / graph.FOLDER).iterdir()]) <= graph.KEEP


def test_stale_tmp_is_ignored_and_cleaned(tmp_path):
    cache = Cache(tmp_path / "cache", offline=True)
    mod = Synth(synthetic(400, 200))
    g, _ = graph.graph_for(cache, "synth", mod, None, "m", {})
    folder = g.path.parent
    stale = folder / f"{g.path.name}.tmp-999999999"           # a process that does not exist
    stale.mkdir()
    (stale / "edges.arrow").write_bytes(b"partial")
    mine = folder / f"other.tmp-{os.getpid()}"
    mine.mkdir()
    assert graph.clean_tmp(folder) == 1 and not stale.exists() and mine.exists()
    mine.rmdir()
    (folder / "x.tmp-999999998").mkdir()
    graph.build_graph(cache, "synth", *index.ensure(cache, "synth", mod, None, "m", {})[:2])
    assert not [d for d in folder.iterdir() if ".tmp-" in d.name]


def test_sha_mismatch_rebuilds_never_reads(synth):
    cache, mod, df, g, path = synth
    key = g.manifest["key"]
    graph._OPEN.clear()
    rows = g.out_rows.copy()
    del g
    target = cache.folder("synth") / graph.FOLDER / key[:24] / "out_rows.npy"
    arr = np.load(target)
    arr[[0, 1]] = arr[[1, 0]]
    np.save(target, arr)                                            # same size, different bytes
    with pytest.raises(graph.GraphCorrupt, match="sha256"):
        graph.open_graph(cache, "synth", key)
    with pytest.warns(UserWarning, match="rebuilding"):
        g2, info = graph.graph_for(cache, "synth", mod, None, "mapping-a", {})
    assert info["graph"] == "rebuilt" and np.array_equal(np.asarray(g2.out_rows), rows)
    mf = g2.path / "manifest.json"
    graph._OPEN.clear()
    m = json.loads(mf.read_text())
    m["key"] = "0" * 64
    mf.write_text(json.dumps(m))
    with pytest.raises(graph.GraphCorrupt, match="key"):
        graph.open_graph(cache, "synth", key)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert graph.graph_for(cache, "synth", mod, None, "mapping-a", {})[1]["graph"] == "rebuilt"


def test_missing_graph_and_sites_index_refused(tmp_path):
    cache = Cache(tmp_path / "cache", offline=True)
    with pytest.raises(graph.GraphError, match="no graph"):
        graph.open_graph(cache, "synth", "f" * 64)

    class Sites(Synth):
        def read(self, cache, resolver, **o):
            return pd.DataFrame({"id": ["Q00001-S-1-phospho"], "reference": [None]})

    path, key, _ = index.ensure(cache, "sites", Sites(None), None, "m", {}, column="id")
    with pytest.raises(graph.GraphError, match="needs edges"):
        graph.build_graph(cache, "sites", path, key)
    assert not [d for d in (cache.folder("sites") / graph.FOLDER).iterdir()]


# ---------- 5. invariants ----------

def test_invariants(synth):
    cache, mod, df, g, path = synth
    m = g.n_edges
    for indptr in (np.asarray(g.in_indptr), np.asarray(g.out_indptr)):
        assert indptr[0] == 0 and indptr[-1] == m and np.all(np.diff(indptr) >= 0)
        assert indptr.dtype == np.int64 and len(indptr) == g.n_nodes + 1
    rows = np.asarray(g.out_rows)
    assert rows.dtype == np.int32 and np.array_equal(np.sort(rows), np.arange(m))
    src = g.edges.column("source_id").to_pylist()
    tgt = g.edges.column("target_id").to_pylist()
    nodes = g.nodes.to_pylist()
    assert nodes == sorted(set(src) | set(tgt))
    for i in (0, 100, 150, 200, len(nodes) - 1):
        a, b = g.in_indptr[i], g.in_indptr[i + 1]
        assert all(t == nodes[i] for t in tgt[a:b]) and b - a == tgt.count(nodes[i])
        r = rows[g.out_indptr[i]:g.out_indptr[i + 1]]
        assert all(src[j] == nodes[i] for j in r) and list(r) == sorted(r) and len(r) == src.count(nodes[i])
    assert m == len(df)                                              # nothing deduplicated
    mf = json.loads((g.path / "manifest.json").read_text())
    assert mf["n_nodes"] == g.n_nodes and mf["n_edges"] == m and set(mf["files"]) == set(graph.FILES)
    assert mf["dtypes"] == {"in_indptr": "int64", "out_indptr": "int64", "out_rows": "int32"}
