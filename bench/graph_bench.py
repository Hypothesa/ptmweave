"""Benchmark the CSR graph index against the parquet index, on a real cache (never run in CI; no network).

    uv run python bench/graph_bench.py --cache DIR [--sources ptmcode,omnipath,kinet,dbptm] [--repeat 30]

The cache must already hold the sources and their parquet indexes (run a build once). Prints a Markdown report and
writes JSON next to it with --json. Times are wall-clock (time.perf_counter); files are in the OS page cache after
the first read, so "cold" means first open in this process, not a cold disk.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import statistics
import time
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from ptmweave import graph, index
from ptmweave.cache import Cache
from ptmweave.connectors import module, uniprot

SIZES = (1, 10, 100, 1000)


def stats(xs) -> dict:
    xs = sorted(xs)
    return {"median_ms": statistics.median(xs) * 1e3, "p95_ms": xs[min(len(xs) - 1, int(0.95 * len(xs)))] * 1e3,
            "n": len(xs)}


def timed(f, *a, **k):
    t = time.perf_counter()
    out = f(*a, **k)
    return out, time.perf_counter() - t


def disk(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.is_dir() else path.stat().st_size


def hardware() -> dict:
    hw = {"python": platform.python_version(), "platform": platform.platform(), "cpus": os.cpu_count(),
          "pyarrow": pa.__version__, "numpy": np.__version__}
    try:
        with open("/proc/cpuinfo") as f:
            hw["cpu"] = next(ln.split(":", 1)[1].strip() for ln in f if ln.startswith("model name"))
        with open("/proc/meminfo") as f:
            hw["memory"] = next(ln.split(":", 1)[1].strip() for ln in f if ln.startswith("MemTotal"))
    except (OSError, StopIteration):
        pass
    return hw


def canon(t: pa.Table) -> list:
    rows = t.to_pylist()
    return sorted(rows, key=lambda r: json.dumps(r, sort_keys=True, default=str))


def bench_source(cache: Cache, name: str, fingerprint: str, repeat: int, rng) -> dict:
    mod = module(name)
    opts = {"types": ["Phosphorylation"]} if name == "dbptm" else {}
    column = "id" if name == "dbptm" else "target_id"
    path, ikey, _ = index.ensure(cache, name, mod, None, fingerprint, opts, column=column)  # must already exist
    out = {"source": name, "index_rows": pq.ParquetFile(path).metadata.num_rows, "parquet_bytes": disk(path)}
    gdir = graph._dir(cache, name, graph.graph_key(ikey))
    shutil.rmtree(gdir, ignore_errors=True)
    graph._OPEN.clear()
    try:
        _, t = timed(graph.build_graph, cache, name, path, ikey)
    except graph.GraphError as e:
        out["graph"] = f"not built: {e}"
        return out
    out["graph_build_s"] = t
    out["graph_bytes"] = disk(gdir)
    key = graph.graph_key(ikey)

    # open: first open in this process (sha256 of every file checked), without the check, and from the session
    opens = {}
    for lookup in ("dict", "searchsorted"):
        for verify in (True, False):
            graph._OPEN.clear()
            _, t = timed(graph.open_graph, cache, name, key, lookup=lookup, verify=verify)
            opens[f"{lookup}, verify={verify}"] = t
    out["open_s"] = opens
    graph._OPEN.clear()
    g = graph.open_graph(cache, name, key)                         # the default lookup, used for the queries below
    ws = [timed(graph.open_graph, cache, name, key)[1] for _ in range(repeat)]
    out["warm_open"] = stats(ws)
    out["default_lookup"] = g.lookup_method
    gd = graph.open_graph(cache, name, key, lookup="dict", verify=False)
    gs = graph.open_graph(cache, name, key, lookup="searchsorted", verify=False)
    out["n_nodes"], out["n_edges"] = g.n_nodes, g.n_edges

    nodes = np.asarray(g.nodes.to_numpy(zero_copy_only=False))
    has_in = nodes[np.diff(np.asarray(g.in_indptr)) > 0]
    has_out = nodes[np.diff(np.asarray(g.out_indptr)) > 0]

    # name -> id lookup, 1000 names
    look = {}
    for label, gg in (("dict", gd), ("searchsorted", gs)):
        ts = []
        for _ in range(repeat):
            names = list(rng.choice(nodes, 1000, replace=False))
            ts.append(timed(gg.node_ids, names)[1])
        look[label] = stats(ts)
    out["lookup_1000_names"] = look

    q = {}
    parity = {"upstream": 0, "downstream": 0, "mismatches": 0}
    for direction, pool, col in (("upstream", has_in, "target_id"), ("downstream", has_out, "source_id")):
        for size in SIZES:
            if len(pool) < size:
                continue
            tg, tp = [], []
            for r in range(repeat):
                names = sorted(rng.choice(pool, size, replace=False).tolist())
                if direction == "upstream":
                    a, t1 = timed(lambda n=names: g.in_edges(g.node_ids(n)))
                else:
                    a, t1 = timed(lambda n=names: g.out_edges(g.node_ids(n)))
                b, t2 = timed(pq.read_table, path, filters=[(col, "in", names)])
                tg.append(t1)
                tp.append(t2)
                if r < 3 and size <= 100:                              # full-row parity on real data
                    parity[direction] += 1
                    parity["mismatches"] += canon(a) != canon(b)
                elif a.num_rows != b.num_rows:
                    parity["mismatches"] += 1
            rows_only = []
            for _ in range(repeat):
                ids = g.node_ids(sorted(rng.choice(pool, size, replace=False).tolist()))
                f = g.in_rows if direction == "upstream" else g.out_rows_of
                rows_only.append(timed(f, ids)[1])
            q[f"{direction} {size}"] = {"graph": stats(tg), "parquet": stats(tp), "rows_only": stats(rows_only)}
    out["queries"] = q
    out["parity_checks"] = parity
    return out


def report(res: dict) -> str:
    lines = [f"Hardware: {res['hardware']}", "Queries use the default lookup; full rows are pyarrow Tables.", ""]
    for s in res["sources"]:
        lines.append(f"### {s['source']}")
        if isinstance(s.get("graph"), str):
            lines.append(f"{s['graph']}\n")
            continue
        lines.append(f"- rows {s['n_edges']:,}, nodes {s['n_nodes']:,}; parquet index {s['parquet_bytes'] / 1e6:.1f} MB, "
                     f"graph {s['graph_bytes'] / 1e6:.1f} MB; graph build {s['graph_build_s']:.2f} s")
        lines.append("- open: " + "; ".join(f"{k} {v * 1e3:.0f} ms" for k, v in s["open_s"].items())
                     + f"; warm (session) {s['warm_open']['median_ms'] * 1e3:.1f} µs median")
        lines.append("- 1000-name lookup: " + "; ".join(f"{k} {v['median_ms']:.2f} ms median"
                                                        for k, v in s["lookup_1000_names"].items()))
        lines.append(f"- parity: {s['parity_checks']}")
        lines.append("")
        lines.append("| query | graph: rows only, median | graph: full rows, median / p95 | parquet: full rows, median / p95 |")
        lines.append("|---|---|---|---|")
        for k, v in s["queries"].items():
            lines.append(f"| {k} | {v['rows_only']['median_ms'] * 1e3:.0f} µs | {v['graph']['median_ms']:.2f} / "
                         f"{v['graph']['p95_ms']:.2f} ms | {v['parquet']['median_ms']:.1f} / {v['parquet']['p95_ms']:.1f} ms |")
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", required=True)
    ap.add_argument("--sources", default="ptmcode,omnipath,kinet,dbptm")
    ap.add_argument("--repeat", type=int, default=30)
    ap.add_argument("--json")
    args = ap.parse_args(argv)
    cache = Cache(args.cache, offline=True)
    rec = cache.record("uniprot", uniprot.FILE)
    fingerprint = f"uniprot:{rec['sha256']}"
    rng = np.random.default_rng(0)
    res = {"hardware": hardware(), "sources": [bench_source(cache, n, fingerprint, args.repeat, rng)
                                               for n in args.sources.split(",")]}
    print(report(res))
    if args.json:
        Path(args.json).write_text(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
