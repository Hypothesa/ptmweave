"""Kinase Library: predicted kinase -> phosphosite edges, scored offline by the ``kinase-library`` package.

Nothing is downloaded: the position-specific matrices and the reference phosphoproteome ship inside the package.
The package is not a dependency of ptmweave (it pins old numpy/pandas and needs Python >=3.10,<3.14); install it
yourself with ``pip install kinase-library`` in a Python 3.11-3.13 environment. ``fetch`` only records which version
is installed. Licence: CC BY-NC-SA 3.0 (PyPI metadata and the package's LICENSE, read 2026-12-20): opt-in, non-commercial.

Each input phosphosite on S/T/Y is cut from the canonical UniProt sequence as a 15-mer (7 residues, the acceptor, 7
residues; ``_`` past the termini) and scored with ``PhosphoProteomics(...).predict(metric="percentile")``, the
ser_thr matrices for S/T and the tyrosine matrices for Y. Each kinase whose percentile is ``>= min_percentile``
(default 90) gives an edge kinase -> site with that percentile (0-100) as its score.
"""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd

from ..ids import parse_id
from ..network import EDGE_COLUMNS
from . import info, source_meta

NAME = "kinase_library"
PACKAGE = "kinase-library"
FILE = "kinase_library.json"
URL = "https://pypi.org/project/kinase-library/{version}/"
INSTALL_HINT = ("the Kinase Library source needs the kinase-library package, which is not a ptmweave dependency: "
                "`pip install kinase-library` (it requires Python >=3.10,<3.14)")
MIN_PERCENTILE = 90.0          # the package's own default percentile_promiscuity_threshold; a convenience only
FLANK = 7
KIN_TYPE = {"S": "ser_thr", "T": "ser_thr", "Y": "tyrosine"}


def _import():
    try:
        import kinase_library as kl
    except ImportError as e:
        raise ImportError(INSTALL_HINT) from e
    return kl


def _installed(kl) -> tuple[str, str | None]:
    """(version, licence) of the imported module: its ``__version__``, else its distribution metadata."""
    from importlib import metadata

    try:
        md = metadata.metadata(PACKAGE)
    except metadata.PackageNotFoundError:
        md = None
    version = getattr(kl, "__version__", None) or (md and md["Version"]) or "unknown"
    return str(version), (md.get("License") if md else None)


def meta(cache=None, **options) -> dict:
    return source_meta(NAME, cache)


def fetch(cache, **options) -> list[dict]:
    """Record the installed package (version, licence, PyPI URL) in the cache. No network access."""
    kl = _import()
    version, licence_text = _installed(kl)
    folder = cache.folder(NAME)
    folder.mkdir(parents=True, exist_ok=True)
    url = URL.format(version=version)
    record = {"package": PACKAGE, "version": version, "licence": licence_text or info(NAME)["licence"], "url": url,
              "recorded": dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat()}
    (folder / FILE).write_text(json.dumps(record, indent=1) + "\n")
    return [cache.add(NAME, FILE, url=url, licence=info(NAME)["licence"], version=version)]


def window(sequence: str, position: int, flank: int = FLANK) -> str:
    """The (2*flank+1)-mer centred on ``position`` (1-based), padded with ``_`` past the termini."""
    padded = "_" * flank + sequence + "_" * flank
    return padded[position - 1: position + 2 * flank]


def _kinase_table(kl, resolver) -> tuple[dict, dict, dict]:
    """Matrix name -> accession and gene label, from the package's kinome_information table; and the matrices that
    could not be mapped, by reason."""
    table = kl.get_kinome_info(columns=["MATRIX_NAME", "GENE_NAME", "UNIPROT_ID"])
    acc_of, gene_of, unmapped = {}, {}, {}
    for row in table.itertuples(index=False):
        matrix = str(row.MATRIX_NAME).upper()
        acc, why = resolver.protein(row.UNIPROT_ID)
        if acc is None:
            acc, _ = resolver.protein(row.GENE_NAME)
            why = why if acc is None else None
        if acc is None:
            unmapped[matrix] = why
            continue
        acc_of[matrix] = acc
        gene_of[matrix] = resolver.gene_of.get(acc) or row.GENE_NAME
    return acc_of, gene_of, unmapped


def _empty(dropped: dict) -> pd.DataFrame:
    df = pd.DataFrame(columns=EDGE_COLUMNS + ["source_gene", "target_gene"])
    df.attrs["dropped"] = dropped
    return df


def read(cache, resolver, sites=None, proteins=None, min_percentile: float = MIN_PERCENTILE, **options) -> pd.DataFrame:
    """Kinase -> site edges predicted for ``sites`` (canonical site ids). Without ``sites`` nothing is scored: the
    source predicts, it has no list of edges of its own."""
    kl = _import()
    version, _ = _installed(kl)
    licence = info(NAME)["licence"]
    dropped: dict[str, int] = {}

    def drop(reason, n=1):
        dropped[reason] = dropped.get(reason, 0) + n

    windows = {"ser_thr": {}, "tyrosine": {}}
    for s in sites or ():
        p = parse_id(s)
        if p["kind"] != "site":
            continue
        if p["ptm"] != "phospho":
            drop("site: not a phosphosite")
            continue
        if p["residue"] not in KIN_TYPE:
            drop("site: residue is not S, T or Y")
            continue
        seq = resolver.sequence_of.get(p["uniprot"])
        if seq is None:
            drop("site: no canonical sequence for its protein")
            continue
        if p["position"] > len(seq) or seq[p["position"] - 1] != p["residue"]:
            drop("site: residue does not match the canonical sequence")
            continue
        windows[KIN_TYPE[p["residue"]]][s] = window(seq, p["position"])
    if not any(windows.values()):
        return _empty(dropped)

    acc_of, gene_of, unmapped = _kinase_table(kl, resolver)
    rows, unmapped_used = [], set()
    for kin_type, subs in windows.items():
        if not subs:
            continue
        data = pd.DataFrame({"ptmweave_site": list(subs), "Sequence": list(subs.values())})
        pps = kl.PhosphoProteomics(data, seq_col="Sequence", pad=False, pp=False, drop_invalid_subs=True,
                                   suppress_warnings=True)
        omitted = getattr(pps, "omited_entries", [])
        if len(omitted):
            drop("site: rejected by kinase_library (invalid substrate)", len(omitted))
        if not len(pps.data):
            continue
        kinases = [k.upper() for k in kl.get_kinase_list(kin_type)]
        pred = pps.predict(metric="percentile", kin_type=kin_type, kinases=kinases, values_only=False)
        for kin in kinases:
            col = f"{kin}_percentile"
            hit = pred.loc[pd.to_numeric(pred[col], errors="coerce") >= min_percentile, ["ptmweave_site", col]]
            if hit.empty:
                continue
            if kin not in acc_of:
                unmapped_used.add(kin)
                continue
            for site, pct in zip(hit["ptmweave_site"], hit[col]):
                rows.append({"source_id": acc_of[kin], "target_id": site, "score": float(pct),
                             "source_gene": gene_of[kin], "target_gene": resolver.gene_of.get(parse_id(site)["uniprot"])})
    for kin in sorted(unmapped_used):
        drop(f"kinase: matrix not mapped to UniProt ({unmapped.get(kin) or 'not in kinome_information'})")
    if not rows:
        return _empty(dropped)

    df = pd.DataFrame(rows)
    df = df.sort_values("score", ascending=False).drop_duplicates(["source_id", "target_id"])   # two matrices, one kinase
    df = df.sort_values(["target_id", "source_id"]).reset_index(drop=True)
    df["edge_type"] = "enzyme->site"
    df["sign"] = 1
    df["evidence_class"] = "predicted"
    df["source_db"] = NAME
    df["db_version"] = version
    df["reference"] = None
    df["licence"] = licence
    df = df[EDGE_COLUMNS + ["source_gene", "target_gene"]]
    df.attrs["dropped"] = dropped
    return df
