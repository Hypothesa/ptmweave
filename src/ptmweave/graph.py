"""A bidirectional CSR graph index of a source's edges, memory-mapped from the cache (opt-in; experimental).

Built from the source's sorted parquet index (``ptmweave.index``), which stays the source of truth and the default
path. One directory per key: ``<cache>/<source>/_graph/<key>/``

- ``edges.arrow``: the index's full edge table, uncompressed Arrow IPC (memory-mappable, zero-copy), rows in the
  index's order (``target_id``, then ``source_id``);
- ``nodes.arrow``: one column ``id``, the sorted unique node ids (``source_id`` and ``target_id``); a node's row number
  is its int id;
- ``in_indptr.npy`` (int64, n_nodes+1): edges ending at node i are rows ``in_indptr[i]:in_indptr[i+1]`` of
  ``edges.arrow``, contiguous because the rows are sorted by target;
- ``out_indptr.npy`` (int64, n_nodes+1) and ``out_rows.npy`` (int32, or int64 from 2**31 edges): the rows of the
  edges starting at node i are ``out_rows[out_indptr[i]:out_indptr[i+1]]``, ascending;
- ``manifest.json``: formats, versions, keys, counts, dtypes and the sha256 of every file above.

The key is the parquet index's content-addressed key plus ``GRAPH_FORMAT``, so any change of source files, mapping
table, options, ptmweave version or graph format gives a new directory. A graph is written to ``<key>.tmp-<pid>``,
synced and renamed into place; a ``.tmp-`` directory of a process that is gone is removed. Every open checks the
sha256 of every file (per 8 MB block, in parallel; the manifest also has each whole file's sha256): a mismatch raises ``GraphCorrupt`` (``graph_for`` then rebuilds, with a warning), never a
silent read. Like the index, a graph lives in the cache only and is never committed or packaged.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import warnings
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from . import __version__
from . import index as _index

GRAPH_FORMAT = 1
FORMAT = f"ptmweave-graph/{GRAPH_FORMAT}"
FOLDER = "_graph"
KEEP = 4                                   # graph directories kept per source, as for the parquet index
OPEN_KEEP = 4                              # graphs kept open per Python session
FILES = ("edges.arrow", "nodes.arrow", "in_indptr.npy", "out_indptr.npy", "out_rows.npy")
# name -> int id. Measured on PTMcode (112,195 nodes, 2026-12-20): open 10 ms with "searchsorted" vs 33 ms with "dict",
# 1000 names 2.2 ms vs 0.7 ms. A build opens a graph and looks up once, so "searchsorted" is the default; "dict" pays
# off from about 15 lookups of 1000 names per open.
LOOKUP = "searchsorted"
BLOCK = 8 << 20                            # bytes per verification block

_OPEN: dict[str, Graph] = {}


class GraphError(RuntimeError):
    """A graph cannot be built or opened."""


class GraphCorrupt(GraphError):
    """A graph's files do not match its manifest."""


# ---------- keys and paths ----------

def graph_key(index_key: str) -> str:
    return hashlib.sha256(json.dumps({"index_key": index_key, "graph_format": GRAPH_FORMAT},
                                     sort_keys=True).encode()).hexdigest()


def _dir(cache, source: str, key: str) -> Path:
    return cache.folder(source) / FOLDER / key[:24]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def _block_hashes(path: Path) -> list[str]:
    out = []
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(BLOCK), b""):
            out.append(hashlib.sha256(block).hexdigest())
    return out


def _verify(d: Path, manifest: dict) -> str | None:
    """The first file that does not match the manifest (block sha256s, checked in parallel), else None."""
    from concurrent.futures import ThreadPoolExecutor

    jobs = []
    for name in FILES:
        size = (d / name).stat().st_size
        blocks = manifest.get("blocks", {}).get(name)
        if blocks is None or size != blocks["bytes"] or len(blocks["sha256"]) != max(1, -(-size // BLOCK)):
            return name
        jobs += [(name, i, h) for i, h in enumerate(blocks["sha256"])]

    def check(job):
        name, i, want = job
        with open(d / name, "rb") as f:
            f.seek(i * BLOCK)
            return None if hashlib.sha256(f.read(BLOCK)).hexdigest() == want else name

    with ThreadPoolExecutor(max_workers=min(32, os.cpu_count() or 1)) as ex:
        bad = [r for r in ex.map(check, jobs) if r]
    return bad[0] if bad else None


def _fsync(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def clean_tmp(folder: Path) -> int:
    """Remove ``.tmp-<pid>`` directories whose process is gone (partial builds); returns how many."""
    n = 0
    for d in folder.glob("*.tmp-*"):
        try:
            pid = int(d.name.rsplit(".tmp-", 1)[1])
        except ValueError:
            pid = -1
        if pid != os.getpid() and (pid < 0 or not _alive(pid)):
            shutil.rmtree(d, ignore_errors=True)
            n += 1
    return n


# ---------- build ----------

def _layout(table):
    """One chunk per column (``take`` on a chunked column first concatenates every chunk), and string columns with
    few distinct values dictionary-encoded (still uncompressed and memory-mappable). Returns (table, encoded)."""
    import pyarrow as pa
    import pyarrow.compute as pc

    table = table.combine_chunks()
    arrays, encoded = [], []
    for name, col in zip(table.column_names, table.columns):
        arr = col.chunk(0) if col.num_chunks == 1 else pa.concat_arrays(col.chunks)
        if (pa.types.is_string(arr.type) or pa.types.is_large_string(arr.type)) and len(arr) \
                and pc.count_distinct(arr, mode="all").as_py() <= len(arr) // 2:
            arr = pc.dictionary_encode(arr)
            encoded.append(name)
        arrays.append(arr)
    return pa.Table.from_arrays(arrays, names=table.column_names, metadata=table.schema.metadata), encoded


def build_graph(cache, source: str, index_path: Path, index_key: str) -> Path:
    """Build the graph of one parquet index; returns its directory."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    key = graph_key(index_key)
    folder = cache.folder(source) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    clean_tmp(folder)
    final = _dir(cache, source, key)
    tmp = folder / f"{final.name}.tmp-{os.getpid()}"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    try:
        table = pq.read_table(index_path)
        for col in ("source_id", "target_id"):
            if col not in table.column_names:
                raise GraphError(f"{source}: the index has no {col} column; a graph needs edges")
            if table.column(col).null_count:
                raise GraphError(f"{source}: {col} has missing values")
        src = table.column("source_id").combine_chunks()
        tgt = table.column("target_id").combine_chunks()
        nodes = pc.unique(pa.concat_arrays([src, tgt.cast(src.type)]))
        nodes = nodes.take(pc.sort_indices(nodes))
        src_codes = pc.index_in(src, value_set=nodes).to_numpy().astype(np.int64)
        tgt_codes = pc.index_in(tgt.cast(src.type), value_set=nodes).to_numpy().astype(np.int64)
        if len(tgt_codes) and np.any(np.diff(tgt_codes) < 0):
            raise GraphError(f"{source}: the index rows are not grouped by target_id in node order")
        n, m = len(nodes), len(table)
        in_indptr = np.zeros(n + 1, dtype=np.int64)
        np.cumsum(np.bincount(tgt_codes, minlength=n), out=in_indptr[1:])
        out_indptr = np.zeros(n + 1, dtype=np.int64)
        np.cumsum(np.bincount(src_codes, minlength=n), out=out_indptr[1:])
        out_rows = np.argsort(src_codes, kind="stable").astype(np.int32 if m < 2**31 else np.int64)

        table, encoded = _layout(table)
        with pa.OSFile(str(tmp / "edges.arrow"), "wb") as f, pa.ipc.new_file(f, table.schema) as w:
            w.write_table(table)
        nodes_table = pa.table({"id": nodes})
        with pa.OSFile(str(tmp / "nodes.arrow"), "wb") as f, pa.ipc.new_file(f, nodes_table.schema) as w:
            w.write_table(nodes_table)
        np.save(tmp / "in_indptr.npy", in_indptr)
        np.save(tmp / "out_indptr.npy", out_indptr)
        np.save(tmp / "out_rows.npy", out_rows)
        for name in FILES:
            _fsync(tmp / name)
        manifest = {
            "format": FORMAT, "graph_format": GRAPH_FORMAT, "ptmweave_version": __version__, "source": source,
            "key": key, "index_key": index_key, "built": datetime.now(UTC).isoformat(timespec="seconds"),
            "n_nodes": n, "n_edges": m,
            "dtypes": {"in_indptr": "int64", "out_indptr": "int64", "out_rows": str(out_rows.dtype)},
            "dictionary_columns": encoded,
            "files": {name: _sha256(tmp / name) for name in FILES},
            "block_bytes": BLOCK,
            "blocks": {name: {"bytes": (tmp / name).stat().st_size, "sha256": _block_hashes(tmp / name) or
                              [hashlib.sha256(b"").hexdigest()]} for name in FILES},
        }
        (tmp / "manifest.json").write_text(json.dumps(manifest, indent=1))
        _fsync(tmp / "manifest.json")
        _fsync(tmp)
        _OPEN.pop(str(final), None)
        if final.exists():                      # a corrupt or stale graph under the same key
            shutil.rmtree(final)
        os.rename(tmp, final)
        _fsync(folder)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    graphs = sorted((d for d in folder.iterdir() if d.is_dir() and ".tmp-" not in d.name),
                    key=lambda d: d.stat().st_mtime, reverse=True)
    for d in graphs[KEEP:]:
        if d != final:
            _OPEN.pop(str(d), None)
            shutil.rmtree(d, ignore_errors=True)
    return final


# ---------- open and query ----------

class Graph:
    """A memory-mapped CSR graph of one source's edges. Node ids are ints; ``node_ids`` maps names to them."""

    def __init__(self, path: Path, manifest: dict, edges, nodes, in_indptr, out_indptr, out_rows,
                 lookup: str = LOOKUP):
        self.path, self.manifest = path, manifest
        self.edges, self.nodes = edges, nodes
        self.in_indptr, self.out_indptr, self.out_rows = in_indptr, out_indptr, out_rows
        self.n_nodes, self.n_edges = len(nodes), edges.num_rows
        self.lookup_method = lookup
        names = nodes.to_numpy(zero_copy_only=False)
        if lookup == "dict":
            self._ids = {s: i for i, s in enumerate(names.tolist())}
        elif lookup == "searchsorted":
            self._names = names
        else:
            raise ValueError(f"lookup={lookup!r}; dict or searchsorted")

    def __repr__(self):
        return f"<ptmweave.Graph {self.manifest['source']}: {self.n_nodes} nodes, {self.n_edges} edges>"

    @property
    def attrs(self) -> dict:
        meta = self.edges.schema.metadata or {}
        return json.loads(meta.get(_index.ATTRS_KEY, b"{}")).get("attrs", {})

    def lookup(self, names) -> tuple[np.ndarray, list]:
        """(int ids, the names not in the graph). Unknown names get -1; none is dropped and nothing raises."""
        names = list(names)
        if self.lookup_method == "dict":
            ids = np.fromiter((self._ids.get(s, -1) if isinstance(s, str) else -1 for s in names),
                              dtype=np.int64, count=len(names))
        else:
            arr = np.array([s if isinstance(s, str) else "" for s in names], dtype=object)
            pos = np.searchsorted(self._names, arr) if len(arr) else np.zeros(0, dtype=np.int64)
            ok = pos < self.n_nodes
            ok[ok] = self._names[pos[ok]] == arr[ok]
            ok &= np.array([isinstance(s, str) for s in names], dtype=bool)
            ids = np.where(ok, pos, -1).astype(np.int64)
        return ids, [s for s, i in zip(names, ids) if i < 0]

    def node_ids(self, names) -> np.ndarray:
        """Int ids of node names, -1 for unknown ones; ``self.last_unknown`` is how many were unknown."""
        ids, unknown = self.lookup(names)
        self.last_unknown = len(unknown)
        return ids

    def _valid(self, ids) -> np.ndarray:
        ids = np.asarray(ids, dtype=np.int64).ravel()
        return np.unique(ids[(ids >= 0) & (ids < self.n_nodes)])

    @staticmethod
    def _positions(indptr, ids) -> np.ndarray:
        starts, ends = indptr[ids], indptr[ids + 1]
        lens = ends - starts
        total = int(lens.sum())
        if total == 0:
            return np.zeros(0, dtype=np.int64)
        before = np.cumsum(lens) - lens
        return np.arange(total, dtype=np.int64) + np.repeat(starts - before, lens)

    def in_rows(self, ids) -> np.ndarray:
        """Row numbers of the edges ending at these nodes (ascending; each node once; -1 ignored)."""
        return self._positions(self.in_indptr, self._valid(ids))

    def out_rows_of(self, ids) -> np.ndarray:
        """Row numbers of the edges starting at these nodes, grouped by node (ascending node, then row)."""
        pos = self._positions(self.out_indptr, self._valid(ids))
        return np.asarray(self.out_rows[pos], dtype=np.int64)

    def _take(self, rows):
        """The rows, with dictionary-encoded columns decoded back to plain strings (only the rows taken)."""
        import pyarrow as pa

        t = self.edges.slice(0, 0) if len(rows) == 0 else self.edges.take(rows)
        cols = []
        for name, col in zip(t.column_names, t.columns):
            if pa.types.is_dictionary(col.type):
                vt = col.type.value_type
                col = pa.chunked_array([c.dictionary_decode() for c in col.chunks], type=vt)
            cols.append(col)
        return pa.Table.from_arrays(cols, names=t.column_names, metadata=self.edges.schema.metadata)

    def in_edges(self, ids):
        """The edges ending at these nodes, as a pyarrow Table with every column."""
        return self._take(self.in_rows(ids))

    def out_edges(self, ids):
        """The edges starting at these nodes, as a pyarrow Table with every column."""
        return self._take(self.out_rows_of(ids))

    def in_degree(self, ids) -> np.ndarray:
        ids = np.asarray(ids, dtype=np.int64).ravel()
        ok = (ids >= 0) & (ids < self.n_nodes)
        out = np.full(len(ids), -1, dtype=np.int64)
        out[ok] = self.in_indptr[ids[ok] + 1] - self.in_indptr[ids[ok]]
        return out

    def out_degree(self, ids) -> np.ndarray:
        ids = np.asarray(ids, dtype=np.int64).ravel()
        ok = (ids >= 0) & (ids < self.n_nodes)
        out = np.full(len(ids), -1, dtype=np.int64)
        out[ok] = self.out_indptr[ids[ok] + 1] - self.out_indptr[ids[ok]]
        return out


def open_graph(cache, source: str, key: str, lookup: str = LOOKUP, verify: bool = True) -> Graph:
    """Open a built graph (memory-mapped). Raises ``GraphError`` if missing, ``GraphCorrupt`` if a file does not
    match the manifest. The last few opened graphs are kept for the session."""
    import pyarrow as pa

    d = _dir(cache, source, key)
    cached = _OPEN.get(str(d))
    if cached is not None and cached.lookup_method == lookup:
        _OPEN[str(d)] = _OPEN.pop(str(d))          # most recent last
        return cached
    mf = d / "manifest.json"
    if not mf.is_file():
        raise GraphError(f"{source}: no graph {d.name}")
    try:
        manifest = json.loads(mf.read_text())
    except ValueError as e:
        raise GraphCorrupt(f"{source}: graph {d.name}: unreadable manifest ({e})") from e
    if manifest.get("format") != FORMAT or manifest.get("key") != key:
        raise GraphCorrupt(f"{source}: graph {d.name}: format or key does not match")
    for name in FILES:
        if not (d / name).is_file():
            raise GraphCorrupt(f"{source}: graph {d.name}: {name} is missing")
    if manifest.get("block_bytes") != BLOCK:
        raise GraphCorrupt(f"{source}: graph {d.name}: block size does not match")
    bad = _verify(d, manifest) if verify else None
    if bad:
        raise GraphCorrupt(f"{source}: graph {d.name}: {bad} does not match its sha256 in the manifest")
    edges = pa.ipc.open_file(pa.memory_map(str(d / "edges.arrow"), "r")).read_all()
    nodes = pa.ipc.open_file(pa.memory_map(str(d / "nodes.arrow"), "r")).read_all().column("id").combine_chunks()
    in_indptr = np.load(d / "in_indptr.npy", mmap_mode="r")
    out_indptr = np.load(d / "out_indptr.npy", mmap_mode="r")
    out_rows = np.load(d / "out_rows.npy", mmap_mode="r")
    n, m = manifest["n_nodes"], manifest["n_edges"]
    if (len(nodes), edges.num_rows, len(in_indptr), len(out_indptr), len(out_rows)) != (n, m, n + 1, n + 1, m) \
            or str(out_rows.dtype) != manifest["dtypes"]["out_rows"]:
        raise GraphCorrupt(f"{source}: graph {d.name}: sizes or dtypes do not match the manifest")
    g = Graph(d, manifest, edges, nodes, in_indptr, out_indptr, out_rows, lookup=lookup)
    _OPEN[str(d)] = g
    while len(_OPEN) > OPEN_KEEP:
        _OPEN.pop(next(iter(_OPEN)))
    return g


def graph_for(cache, source: str, mod, resolver, mapping: str, options: dict, lookup: str = LOOKUP
              ) -> tuple[Graph, dict]:
    """The source's graph, building its parquet index and then the graph on first use (and again if corrupt).

    Returns (graph, info) with info = {"index": "built" | "cached", "graph": "built" | "cached" | "rebuilt"}."""
    index_path, index_key, index_used = _index.ensure(cache, source, mod, resolver, mapping, options)
    key = graph_key(index_key)
    d = _dir(cache, source, key)
    used = "cached"
    if not (d / "manifest.json").is_file():
        build_graph(cache, source, index_path, index_key)
        used = "built"
    try:
        g = open_graph(cache, source, key, lookup=lookup)
    except GraphCorrupt as e:
        warnings.warn(f"{e}; rebuilding it from the parquet index", stacklevel=2)
        build_graph(cache, source, index_path, index_key)
        g = open_graph(cache, source, key, lookup=lookup)
        used = "rebuilt"
    return g, {"index": index_used, "graph": used, "key": key, "index_path": str(index_path)}


def read(cache, source: str, mod, resolver, mapping: str, options: dict, targets) -> tuple:
    """Like ``index.read(..., targets=...)``, from the graph: (edges ending at ``targets``, info)."""
    g, ginfo = graph_for(cache, source, mod, resolver, mapping, options)
    ids, unknown = g.lookup(sorted(targets))
    df = _index.to_frame(g.in_edges(ids), g.attrs)
    info = _index.info_of(Path(ginfo["index_path"]))
    info.pop("attrs", None)
    return df, {**info, "used": ginfo["index"],
                "graph": {"key": ginfo["key"], "used": ginfo["graph"], "targets_not_in_graph": len(unknown)}}
