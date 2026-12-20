"""The local cache of downloaded source files, and the record of every download.

The cache is ``platformdirs.user_cache_dir("ptmweave")`` unless a folder is given (``--cache`` or ``PTMWEAVE_CACHE``).
Each source has a folder with its files and ``provenance.json``: one record per file with URL, version or date,
retrieval time, sha256 and licence. With ``offline=True`` nothing is downloaded and only cached files are used.

This module and the connectors are the only code that touches the network.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path

from . import __version__


class OfflineError(RuntimeError):
    """A file is needed that is not in the cache, and the cache is offline."""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class Cache:
    def __init__(self, root: str | Path | None = None, offline: bool = False):
        if root is None:
            root = os.environ.get("PTMWEAVE_CACHE")
        if root is None:
            from platformdirs import user_cache_dir

            root = user_cache_dir("ptmweave")
        self.root = Path(root)
        self.offline = offline

    def folder(self, source: str) -> Path:
        return self.root / source

    def _provenance_file(self, source: str) -> Path:
        return self.folder(source) / "provenance.json"

    def records(self, source: str) -> list[dict]:
        """The download records of a source, oldest first ([] if nothing was fetched)."""
        p = self._provenance_file(source)
        return json.loads(p.read_text()) if p.is_file() else []

    def record(self, source: str, file: str) -> dict | None:
        """The latest record of one cached file."""
        found = [r for r in self.records(source) if r["file"] == file]
        return found[-1] if found else None

    def path(self, source: str, file: str) -> Path:
        """A cached file; raises if it was never fetched."""
        p = self.folder(source) / file
        if not p.is_file() or self.record(source, file) is None:
            raise OfflineError(f"{source}: {file} is not in the cache {self.folder(source)}; run `ptmweave fetch {source}`")
        return p

    def add(self, source: str, file: str, *, url: str, licence: str, version: str | None = None, **extra) -> dict:
        """Record a file already written to ``folder(source)/file``."""
        p = self.folder(source) / file
        rec = {"file": file, "url": url, "version": version,
               "retrieved": dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat(),
               "sha256": sha256(p), "bytes": p.stat().st_size, "licence": licence, **extra}
        recs = [r for r in self.records(source) if r["file"] != file] + [rec]
        self._provenance_file(source).write_text(json.dumps(recs, indent=1) + "\n")
        return rec

    def download(self, source: str, url: str, file: str, *, licence: str, version: str | None = None,
                 params: dict | None = None, version_header: str | None = None, timeout: float = 300) -> dict:
        """Download ``url`` to the cache and record it. ``version_header`` names a response header holding the
        source's release (e.g. ``X-UniProt-Release``)."""
        if self.offline:
            raise OfflineError(f"{source}: offline, and {file} would have to be downloaded from {url}")
        import requests

        folder = self.folder(source)
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / (file + ".part")
        headers = {"User-Agent": f"ptmweave/{__version__} (+https://github.com/bibymaths/ptmweave)"}
        with requests.get(url, params=params, headers=headers, stream=True, timeout=timeout) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                f.writelines(r.iter_content(1 << 20))
            final_url = r.url
            if version_header and r.headers.get(version_header):
                version = r.headers[version_header]
            extra = {k.lower(): r.headers[k] for k in ("Last-Modified", "ETag") if k in r.headers}
        tmp.replace(folder / file)
        return self.add(source, file, url=final_url, licence=licence, version=version, **extra)
