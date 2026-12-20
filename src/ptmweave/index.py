"""A per-source index in the cache: the connector's full table, parsed and resolved once, as parquet.

Parsing a source (OmniPath: ~11 s, PTMcode 2: ~75 s) does not depend on the user's entities, so the first build
stores the result and later builds read only the rows they need. The index is sorted by ``target_id`` with small row
groups, so a read with a ``target_id`` filter skips almost the whole file (parquet row-group statistics).

The key covers everything the table depends on: the index format, the ptmweave version, the source, the sha256 of
every cached file of the source, a fingerprint of the identifier mapping table and the source options. Any change
gives a new key; the old index is not used (and the oldest are removed). An index is derived from cached files and
lives in the cache only: like them, it is never committed or packaged.

A connector takes part with ``INDEXABLE = True``: its ``read`` must give the same rows for an entity whatever
``sites`` and ``proteins`` it is passed (those may only speed it up).
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from . import __version__

FORMAT = 1
FOLDER = "_index"
KEEP = 4                      # index files kept per source (several option sets)
ROW_GROUP = 32_768
ATTRS_KEY = b"ptmweave.attrs"


def mapping_fingerprint(table: pd.DataFrame) -> str:
    """sha256 of an identifier mapping table's contents (column names and values)."""
    h = hashlib.sha256(json.dumps(list(map(str, table.columns))).encode())
    h.update(pd.util.hash_pandas_object(table.astype("string"), index=False).to_numpy().tobytes())
    return h.hexdigest()


def key(cache, name: str, mapping: str, options: dict) -> str:
    latest = {r["file"]: r.get("sha256") for r in cache.records(name) if "file" in r and "error" not in r}
    files = sorted(latest.items())
    doc = {"format": FORMAT, "ptmweave": __version__, "source": name, "files": files, "mapping": mapping,
           "options": options}
    return hashlib.sha256(json.dumps(doc, sort_keys=True, default=str).encode()).hexdigest()


def _path(cache, name: str, k: str) -> Path:
    return cache.folder(name) / FOLDER / f"{k[:24]}.parquet"


def _write(df: pd.DataFrame, path: Path, k: str, column: str = "target_id") -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    path.parent.mkdir(parents=True, exist_ok=True)
    df = df.sort_values([c for c in (column, "source_id") if c in df], kind="stable", ignore_index=True)
    obj = {c: (df[c].astype("string") if df[c].dtype == object else df[c]) for c in df.columns}
    table = pa.Table.from_pandas(pd.DataFrame(obj), preserve_index=False)
    attrs = {"key": k, "built": datetime.now(UTC).isoformat(timespec="seconds"), "rows": len(df),
             "attrs": df.attrs}
    table = table.replace_schema_metadata({**(table.schema.metadata or {}),
                                           ATTRS_KEY: json.dumps(attrs, default=str).encode()})
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    pq.write_table(table, tmp, row_group_size=ROW_GROUP, compression="zstd")
    os.replace(tmp, path)
    old = sorted(path.parent.glob("*.parquet"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in old[KEEP:]:
        p.unlink(missing_ok=True)


def to_frame(table, attrs: dict | None = None) -> pd.DataFrame:
    """An index table as the DataFrame a connector gives: strings as objects, missing values as None."""
    df = table.to_pandas()
    for c in df.columns:                 # back to the dtypes a connector gives
        if isinstance(df[c].dtype, pd.StringDtype):
            df[c] = df[c].astype(object).where(df[c].notna(), None)
    df.attrs = attrs or {}
    return df


def info_of(path: Path) -> dict:
    """The metadata ptmweave stored in an index file (key, built, rows, attrs)."""
    import pyarrow.parquet as pq

    return json.loads((pq.ParquetFile(path).schema_arrow.metadata or {}).get(ATTRS_KEY, b"{}"))


def _load(path: Path, targets, column: str = "target_id") -> tuple[pd.DataFrame, dict]:
    import pyarrow.parquet as pq

    f = pq.ParquetFile(path)
    info = json.loads((f.schema_arrow.metadata or {}).get(ATTRS_KEY, b"{}"))
    filters = None if targets is None else [(column, "in", sorted(targets))]
    if filters is not None and not targets:
        table = f.schema_arrow.empty_table()
    else:
        table = pq.read_table(path, filters=filters)
    return to_frame(table, info.get("attrs", {})), info


def ensure(cache, name: str, mod, resolver, mapping: str, options: dict, rebuild: bool = False,
           column: str = "target_id") -> tuple[Path, str, str]:
    """(path, key, "built" | "cached") of the source's index, built from the connector if missing."""
    k = key(cache, name, mapping, options)
    path = _path(cache, name, k)
    used = "cached"
    if rebuild or not path.exists():
        full = mod.read(cache, resolver, **options)
        _write(full, path, k, column)
        used = "built"
    return path, k, used


def read(cache, name: str, mod, resolver, mapping: str, options: dict, targets=None, rebuild: bool = False,
         column: str = "target_id") -> tuple[pd.DataFrame, dict]:
    """The source's rows whose ``column`` (edges: ``target_id``; sites: ``id``) is in ``targets`` (all if None), from
    its index; built on first use.

    Returns (edges, info) with info = {"key", "built", "rows", "used": "built" | "cached"}."""
    path, _, used = ensure(cache, name, mod, resolver, mapping, options, rebuild, column)
    df, info = _load(path, targets, column)
    info.pop("attrs", None)
    return df, {**info, "used": used}


def table(cache, name: str, file: str, parse) -> pd.DataFrame:
    """``parse(path)`` of one cached file, stored as parquet next to it (keyed by the file's sha256 and the ptmweave
    version) so that the next call reads the parquet instead of parsing again."""
    rec = cache.record(name, file) or {}
    src = cache.path(name, file)
    sha = rec.get("sha256")
    if not sha:
        return parse(src)
    k = hashlib.sha256(json.dumps([FORMAT, __version__, file, sha]).encode()).hexdigest()
    path = cache.folder(name) / FOLDER / f"table-{k[:24]}.parquet"
    if path.exists():
        return pd.read_parquet(path).astype(object).where(lambda d: d.notna(), None)
    df = parse(src)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    df.to_parquet(tmp, index=False, compression="zstd")
    os.replace(tmp, path)
    for p in path.parent.glob("table-*.parquet"):
        if p != path:
            p.unlink(missing_ok=True)
    return df


def clear(cache, name: str | None = None) -> int:
    """Remove the index files of one source (or all); returns how many."""
    folders = [cache.folder(name) / FOLDER] if name else list(Path(cache.root).glob(f"*/{FOLDER}"))
    n = 0
    for d in folders:
        for p in d.glob("*.parquet"):
            p.unlink()
            n += 1
    return n
