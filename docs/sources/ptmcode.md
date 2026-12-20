# PTMcode 2

**Status: opt-in (non-commercial terms).** PTMcode 2 is never used by default. A build uses it only when it is named
(`sources=[..., "ptmcode"]`), and then warns (`NonCommercialWarning`) and marks the manifest's licence summary
`non_commercial: true`.

| | |
|---|---|
| Homepage | <https://ptmcode.embl.de/> |
| Kind | edges (`ptm<->ptm`) |
| Licence | CC BY-NC-SA 3.0 |
| Terms read at | <https://ptmcode.embl.de/data.cgi>, on 2026-12-20 |
| Release | "Sept 17, 2014; PTMcode v2" (files Last-Modified 18 Sep 2014) |
| Citation | Minguez P et al. (2015) PTMcode v2: a resource for functional associations of post-translational modifications within and between proteins. Nucleic Acids Res 43:D494-502. doi:10.1093/nar/gku1081 |

## What it gives

Functional associations between pairs of PTM sites, within one protein and between interacting proteins, for 20
species. Each association carries 0/1 evidence flags: co-evolution, competition for the same residue (within
proteins only), manual curation from the literature, and distance in a 3D structure. ptmweave uses the human
associations as undirected PTM-PTM crosstalk edges.

## Licence

The download page says: "This data is available under a Creative Commons Attribution-Noncommercial-Share Alike 3.0
License . For commercial use, please contact biobyte solutions GmbH ." The help page carries the same licence for
the site ("Except as otherwise noted, this work is licensed under a Creative Commons Attribution-Noncommercial-Share
Alike 3.0 License"). A network that contains PTMcode edges is under these terms: no commercial use, attribution, and
share-alike if redistributed. Not legal advice.

## How it is fetched

`ptmweave fetch ptmcode` downloads, with `cache.download` (URL, version, date, sha256 and licence recorded):

| file | URL | size |
|---|---|---|
| within proteins | <https://ptmcode.embl.de/data/PTMcode2_associations_within_proteins.txt.gz> | 53,350,492 bytes |
| between proteins | <https://ptmcode.embl.de/data/PTMcode2_associations_between_proteins.txt.gz> | 63,146,095 bytes |

The version recorded is the release named on the file's first comment line ("Sept 17, 2014; PTMcode v2"), or the
`Last-Modified` header if that line is missing. Option `files` (`["within", "between"]` by default) fetches and reads
only some of them.

Format, checked against the first lines of both files on 2026-12-20: gzip, tab-separated; lines starting with `##` are
comments; the first names the release, the second says the propagated and evidence columns are 0/1, then a blank line,
then the column header as a `##` line:

- within: `Protein, Species, PTM1, Residue1, rRCS1, Propagated1, PTM2, Residue2, rRCS2, Propagated2,
  Coevolution_evidence, same_residue(competition)_evidence, Manual_evidence, Structure_distance_evidence`;
- between: `Protein1, Protein2, Species, PTM1, Residue1, rRCS1, Propagated1, PTM2, Residue2, rRCS2, Propagated2,
  Coevolution_evidence, Manual_evidence, Structure_distance_evidence`.

`read` refuses a file whose header differs. The files are read in chunks of 500,000 rows, rows of other species are
discarded first, and each gene and each site is resolved once.

## How rows map to format v1

| format v1 | from PTMcode |
|---|---|
| `source_id`, `target_id` | the two sites, `UNIPROT-RESIDUE-POSITION-PTM`: gene symbol (`Protein`) resolved with the UniProt table, residue such as `S379`, PTM name such as `phosphorylation`, checked against the canonical sequence. Stored once per pair with `source_id < target_id` (each pair is listed in both orders) |
| `edge_type` | `ptm<->ptm` |
| `sign` | 0 (an association has no direction or sign) |
| `score` | none: PTMcode gives no combined association score |
| `evidence_class` | from the flags, see below |
| `reference` | none (the files carry no PubMed ids) |
| `db_version` | the release of the cached file |
| `licence` | `CC BY-NC-SA 3.0` |

**Evidence class (ptmweave's proposal, not a statement of PTMcode).** `Manual_evidence` -> `curated`;
`Structure_distance_evidence` or `same_residue(competition)_evidence` -> `predicted`; `Coevolution_evidence` ->
`co-evolution`. An association with several flags takes the strongest (curated > predicted > co-evolution); when a
pair appears twice with different flags, the strongest is kept. A row with no flag set is not used.

**rRCS is not a score.** The help page (<https://ptmcode.embl.de/help.cgi>) defines rRCS, the relative Residue
Conservation Score, as a percentage that "measures the conservation of the modified residue compared with the same
type of amino acid in the same type of protein regions"; 0 means it could not be calculated. It describes one residue,
not the association, so ptmweave does not use it.

**Propagated PTMs.** The help page: "PTMcode v2 spreads the signal from experimental validated PTMs to the conserved
sites in orthologs from other species, we tag them as 'propagated PTMs'." The site of a propagated PTM was not
observed in that species. By default (`include_propagated=False`) a row in which either PTM is propagated is not used;
`source_options={"ptmcode": {"include_propagated": True}}` keeps them.

**Rows not used** are counted by reason in the manifest (`sources.ptmcode.rows_not_used`): other species, no evidence
flag, propagated PTM, protein not resolved (with the resolver's reason), outside the requested proteins (the build
keeps only edges between the input entities, so a row whose two proteins are not both among them is skipped early),
site not resolved (residue not matching the canonical UniProt sequence, PTM name unknown to ptmweave, malformed
residue), both PTMs mapping to the same site id, and duplicate pairs.

## Known limits

- The data are from 2014; the gene symbols and positions are those of that time. Renamed genes and positions that no
  longer match the current canonical UniProt sequence are not mapped (they are counted, not dropped silently).
- Only *Homo sapiens* is read.
- PTM names that ptmweave does not know (`ptmweave.ids.PTM_ALIASES`) are not mapped; PTMcode has about 70 PTM types.
- Edges are kept only between sites of the user's table: `expand="upstream:1"` does not add PTMcode edges, which are
  not regulator edges.

## What was not run

The tests use small invented fixtures (`tests/fixtures/ptmcode/`) that copy the file format; every row is made up.
They say nothing about the real files. The live test (`uv run pytest -m live tests/test_ptmcode.py`) was not run;
neither was a full download or read of the real files (only their first lines were checked, for the header).
