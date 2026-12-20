# dbPTM

**Status: off.** ptmweave does not download dbPTM, and a build that names it is refused (`SourceDisabled`).

| | |
|---|---|
| Homepage | <https://biomics.lab.nycu.edu.tw/dbPTM/> |
| Kind | sites (PTM sites, no regulator-substrate pairs) |
| Licence | not stated |
| Checked | 2026-12-20 |
| Citation | Chung CR et al. (2025) dbPTM 2025 update. Nucleic Acids Res 53:D377-D386. doi:10.1093/nar/gkae1005 |

## What it would give

Experimentally reported PTM sites of all species, one file per PTM type (phosphorylation, acetylation,
N-linked glycosylation, ...), each site with the PubMed ids that report it. dbPTM offers no download of
regulator-substrate (kinase-site) pairs, so it could not add edges to a network: at most it could annotate or check
the sites of a user's table.

## Why it is off

No licence or terms of use for the data were found on 2026-12-20, on the home, `download.php`, `kinase.php`,
`tutorial.php`, `statistics.php` and `portal.php` pages, nor in the dbPTM 2025 paper, which says only that the sites
are "freely accessed" and "could be downloaded in text format". dbPTM aggregates resources with non-commercial terms:
its own portal lists HPRD with "COMMERCIAL ENTITIES MAY NOT USE THIS SITE WITHOUT PRIOR LICENSING AUTHORIZATION", and
PhosphoSitePlus is non-commercial. Without stated terms ptmweave cannot say whether the data may be used,
redistributed or used commercially.

## What would enable it

Terms of use for the downloads confirmed by the maintainers (in writing, or published on the site), recorded in
`src/ptmweave/sources.toml` with the URL and the date read. Non-commercial terms would make it `opt-in`, not `on`.

## How it would be fetched

`ptmweave fetch dbptm` would download, per PTM type, `https://biomics.lab.nycu.edu.tw/dbPTM/download/experiment/<Type>.gz`
(the type name URL-encoded, e.g. `N-linked%20Glycosylation.gz`; default: `Phosphorylation` only) into the cache as
`<Type>.tar.gz`, recording URL, `Last-Modified` (as the version), sha256 and licence. On 2026-12-20
`Phosphorylation.gz` was 33,259,736 bytes, `Last-Modified` 2021-09-11. While the source is off, `fetch` raises before
any download.

## Format and mapping

Each file is a gzip-compressed tar with one member named like the type, tab-separated, no header, six columns:

1. UniProt entry name; 2. UniProt accession; 3. position (1-based); 4. PTM type (e.g. `Phosphorylation`);
5. PMIDs separated by `;`; 6. a 21-residue window centred on the site, `-`-padded at the termini.

`dbptm.read` takes the residue from the window's centre and resolves `(accession, residue, position, PTM)` to a
canonical site id (`Q9ZZA1-S-15-phospho`), checking the residue against the canonical UniProt sequence. It returns
`id, uniprot, residue, position, ptm, reference` (`PMID:n;...`). Rows not used are counted by reason in
`attrs["dropped"]`: accessions not in the human mapping table (other species), residue mismatches, unknown PTM types,
malformed lines; duplicate sites are merged with their references.

## What was not run

dbPTM was never downloaded by ptmweave, and no real dbPTM file is read by the tests. The reader is tested only on an
invented file in dbPTM's format (`tests/fixtures/dbptm/`), built into a tar.gz by the test. The format was confirmed
on a small sample of the real phosphorylation file, which was not kept.
