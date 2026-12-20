# Identifiers

| entity | canonical id | example |
|---|---|---|
| protein | UniProt accession | `P04637` |
| site | `UNIPROT-RESIDUE-POSITION-PTM` | `P04637-S-15-phospho` |

The mapping table is the UniProt table of human reviewed entries (`ptmweave fetch uniprot`, CC BY 4.0), or your own
table passed as `mapping=` (columns `uniprot`, `gene`, optionally `entry_name`, `synonyms`, `sequence`).

| input | mapped by |
|---|---|
| `P04637` | accession; must be in the table |
| `P04637-2` | isoform → its protein `P04637` |
| `P53_HUMAN` | UniProt entry name |
| `TP53` | primary gene symbol |
| a synonym | only if it names one entry and is not another entry's primary symbol |

## Unmapped, with reasons

An input row is not used, and is listed in the manifest's `unmapped` with its reason, when:

- the name is not in the table, or names several entries (`ambiguous gene symbol: A, B`);
- a site's residue is not the residue at that position of the canonical sequence;
- the position lies beyond the sequence;
- a site is on a non-canonical isoform (`P04637-2`). Its position refers to another sequence, so it is not moved to
  the canonical one. `-1` is accepted as the canonical isoform;
- the residue is not a one-letter amino acid, or the position is not a positive integer;
- the PTM is not known, or a site has no `ptm`.

A source's own rows that cannot be resolved are counted by reason in the manifest (`sources.<name>.rows_not_used`).

## PTM names

| id | spellings accepted (any case) |
|---|---|
| `phospho` | phospho, phosphorylation, p, ph, phosphorylated, dephosphorylation |
| `acetyl` | acetyl, acetylation, ac, deacetylation |
| `ubiquitin` | ubiquitin, ubiquitination, ubiquitylation, ub, ubi, deubiquitination |
| `sumo` | sumo, sumoylation, desumoylation |
| `methyl` | methyl, methylation, me, demethylation |
| `glcnac` | glcnac, o-glcnac, o-glcnac glycosylation, o-linked glycosylation |
| `nglyco` | nglyco, n-linked glycosylation |
| others | `nitrosyl`, `palmitoyl`, `hydroxyl`, `succinyl`, `sulfation`, `crotonyl`, `malonyl`, `neddyl`, `citrullin`, `adpribosyl`, `carbonyl`, `cleavage` |

The full table is `ptmweave.ids.PTM_ALIASES`. The removing spellings (dephosphorylation…) name the same site. A
source's edge that removes a mark gets `sign = -1`.
