"""Shared fixtures. Every identifier, gene and number here is invented (accessions use the Q9ZZ.. / X0.. style of
made-up ids that UniProt's pattern accepts but which are not meant to name real proteins)."""
from pathlib import Path

import pandas as pd
import pytest

import ptmweave as pw

FIXTURES = Path(__file__).parent / "fixtures"
SHA = "0" * 64


def small_manifest(**over) -> dict:
    m = {
        "format": pw.FORMAT, "ptmweave_version": pw.__version__, "created": "2026-01-01T00:00:00+00:00",
        "input": {"file": "entities.csv", "sha256": SHA, "rows": 3},
        "sources": {"fake": {"title": "Fake", "status": "on", "version": "1", "licence": "CC BY 4.0",
                             "licence_url": "https://example.org/licence", "non_commercial": False,
                             "redistribution": "yes", "files": []}},
        "filters": {}, "unmapped": [{"entity": "NOPE1", "reason": "not found in the mapping table"}],
        "licences": {"licences": ["CC BY 4.0"], "non_commercial": False, "no_redistribution": False},
        "counts": {},
    }
    m.update(over)
    return m


@pytest.fixture
def small_net() -> pw.Network:
    nodes = pd.DataFrame([
        {"id": "Q9ZZA1", "kind": "protein", "uniprot": "Q9ZZA1", "gene": "KINA", "residue": None, "position": None, "ptm": None, "in_input": True},
        {"id": "Q9ZZB2", "kind": "protein", "uniprot": "Q9ZZB2", "gene": "SUBB", "residue": None, "position": None, "ptm": None, "in_input": False},
        {"id": "Q9ZZB2-S-10-phospho", "kind": "site", "uniprot": "Q9ZZB2", "gene": "SUBB", "residue": "S", "position": 10, "ptm": "phospho", "in_input": True},
        {"id": "Q9ZZB2-T-20-phospho", "kind": "site", "uniprot": "Q9ZZB2", "gene": "SUBB", "residue": "T", "position": 20, "ptm": "phospho", "in_input": True},
    ])
    edges = pd.DataFrame([
        {"source_id": "Q9ZZA1", "target_id": "Q9ZZB2-S-10-phospho", "edge_type": "enzyme->site", "sign": 1, "score": 0.9,
         "evidence_class": "curated", "source_db": "fake", "db_version": "1", "reference": "PMID:1", "licence": "CC BY 4.0"},
        {"source_id": "Q9ZZA1", "target_id": "Q9ZZB2-T-20-phospho", "edge_type": "enzyme->site", "sign": 1, "score": 0.2,
         "evidence_class": "predicted", "source_db": "fake", "db_version": "1", "reference": None, "licence": "CC BY 4.0"},
        {"source_id": "Q9ZZB2-S-10-phospho", "target_id": "Q9ZZB2-T-20-phospho", "edge_type": "ptm<->ptm", "sign": 0,
         "score": None, "evidence_class": "co-evolution", "source_db": "fake", "db_version": "1", "reference": None, "licence": "CC BY 4.0"},
        {"source_id": "Q9ZZA1", "target_id": "Q9ZZB2", "edge_type": "tf->gene", "sign": -1, "score": None,
         "evidence_class": "curated", "source_db": "fake", "db_version": "1", "reference": "PMID:2;PMID:3", "licence": "CC BY 4.0"},
    ])
    return pw.Network(nodes, edges, small_manifest())
