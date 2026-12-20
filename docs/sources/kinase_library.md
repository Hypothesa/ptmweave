# Kinase Library

**Status: opt-in (non-commercial).** A build uses it only when it is named (`sources=["kinase_library"]`), and then
warns (`NonCommercialWarning`) and marks the network non-commercial in the manifest's licence summary.

| | |
|---|---|
| Homepage | <https://github.com/TheKinaseLibrary/kinase-library> |
| Package | `kinase-library` on PyPI, <https://pypi.org/project/kinase-library/> (1.8.0, uploaded 2026-09-03) |
| Kind | edges (`enzyme->site`, predicted) |
| Licence | CC BY-NC-SA 3.0 |
| Checked | 2026-12-20 |
| Citation | Johnson JL et al. (2023) Nature 613:759-766, doi:10.1038/s41586-022-05575-3; Yaron-Barir TM et al. (2024) Nature 629:1174-1181, doi:10.1038/s41586-024-07407-y |

## What it gives

Predicted kinase -> phosphosite edges for the S/T/Y phosphosites of your table. The Kinase Library's
position-specific matrices of 303 serine/threonine and 78 tyrosine kinases (plus 15 non-canonical tyrosine matrices,
not used) score each site's sequence window; the score is converted to a percentile against the package's own
reference phosphoproteome. Nothing is a measured or curated interaction: every edge is a sequence-based prediction.

## Licence

The package metadata on PyPI (`info.license`) and the `LICENSE` file in the 1.8.0 sdist both state:

> Creative Commons Attribution-NonCommercial-ShareAlike 3.0 Unported

read on 2026-12-20. Non-commercial and share-alike: a network that contains these edges inherits both terms.
Commercial terms are offered on kinase-library.phosphosite.org, but that page sits behind a login and could not be
read. This is not legal advice.

## How it is "fetched"

There is no download. The matrices and the reference phosphoproteome ship inside the package, and scoring runs
offline. The package is **not** a ptmweave dependency or extra: it requires Python >=3.10,<3.14 and pins old releases
of numpy (~=1.26.4), pandas (~=2.2.3), pyarrow (~=18.0.0) and others, which would hold back ptmweave's lock. Install it
yourself in a Python 3.11-3.13 environment:

```bash
pip install ptmweave kinase-library
ptmweave fetch kinase_library
```

`ptmweave fetch kinase_library` imports the package (or fails with the install hint), writes
`kinase_library.json` (package, installed version, licence, PyPI URL
`https://pypi.org/project/kinase-library/<version>/`) to the cache folder and records it in `provenance.json` with
the version. `read` uses the version installed at that time as `db_version`.

## How rows map to format v1

For each input site that is phospho on S, T or Y, and whose protein has a canonical sequence in the UniProt mapping
table, ptmweave cuts a 15-mer from that sequence: 7 residues, the acceptor, 7 residues, with `_` past the termini
(the package's own convention in `utils.sequence_to_substrate`). S/T sites are scored with
`PhosphoProteomics(df, seq_col="Sequence").predict(metric="percentile", kin_type="ser_thr")`, Y sites with
`kin_type="tyrosine"`, over the package's canonical kinase list (`get_kinase_list`).

| column | value |
|---|---|
| `source_id` | the kinase's UniProt accession (below) |
| `target_id` | the site id, e.g. `P04637-S-15-phospho` |
| `edge_type` | `enzyme->site` |
| `sign` | `+1` |
| `score` | the kinase's percentile for the site, 0-100 (`{KINASE}_percentile`) |
| `evidence_class` | `predicted` |
| `reference` | none |
| `db_version` | the installed package version |
| `licence` | `CC BY-NC-SA 3.0` |

An edge is kept when the percentile is at least `min_percentile` (default **90**, the package's own default
`percentile_promiscuity_threshold`). This default is a convenience for a readable network, **not a recommendation**:
choose the threshold for your question, e.g.
`build(..., sources=["kinase_library"], source_options={"kinase_library": {"min_percentile": 95}})`, or set it to 0
and filter with `min_score={"kinase_library": ...}`.

### Kinase names to UniProt

The package's matrices are named by `MATRIX_NAME` (e.g. `AAK1`). Its table
`databases/kinase_data/kinome_information.tsv` (read through `kinase_library.get_kinome_info()`) has one row per
matrix with the columns `MATRIX_NAME, KINASE, GENE_NAME, TYPE, SUBTYPE, FAMILY, UNIPROT_ID, UNIPROT_ENTRY_NAME,
PDB_ID, KL_LIBRARY, DUAL_SPECIFICITY, DISPLAY_NAME`. In 1.8.0 it has 404 rows (311 ser_thr, 93 tyrosine), every
matrix has a row and every row a single canonical accession (no isoforms). ptmweave resolves `UNIPROT_ID` with the
UniProt mapping table, falling back to `GENE_NAME`. Four accessions have two matrices (a ser_thr and a tyrosine one);
a site is scored by one type only, and if two matrices of one kinase hit a site, the higher percentile is kept.

## Rows not used

Counted by reason in the manifest (`sources.kinase_library.rows_not_used`), never dropped silently:

- `site: not a phosphosite`, `site: residue is not S, T or Y`;
- `site: no canonical sequence for its protein`, `site: residue does not match the canonical sequence`;
- `site: rejected by kinase_library (invalid substrate)` (the package's `omited_entries`, e.g. a `U` in the window);
- `kinase: matrix not mapped to UniProt (<reason>)`: one per kinase that passed the threshold for some site but
  whose accession and gene the mapping table does not know.

## Known limits

- Predictions only, from sequence alone: no information on expression, localisation or co-occurrence. A site gets an
  edge from every kinase above the threshold, often dozens; use a strict threshold or `min_evidence`.
- Only sites in the input are scored (`read` with no sites returns no edges), so `expand="upstream:1"` adds the
  predicted kinases of the input sites, nothing further.
- Sites on non-canonical isoforms are not mapped (see identifier resolution) and so not scored.
- Phospho-priming (`pp=True`) is not used: neighbouring phosphosites are scored as unmodified residues.
- Scoring loads the package's reference phosphoproteome at import, which takes a while and some memory.

## What was not run

The tests run on a fake `kinase_library` module injected into `sys.modules`, which copies only the calls ptmweave
makes, with invented kinases and percentiles; the real package was not installed (it cannot install on the
development environment's Python 3.14) and no real scoring was run. The API was checked by reading the 1.8.0 sdist
source (`objects/phosphoproteomics.py`, `utils/utils.py`, `modules/data.py`). The live test
(`uv run pytest -m live tests/test_kinase_library.py`) needs the package and the network (for UniProt), and was not run.
