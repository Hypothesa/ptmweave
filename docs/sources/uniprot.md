# UniProt

**Status: on.** Used for identifier mapping and to check site residues; it contributes no edges.

## What it gives

The human reviewed entries (Swiss-Prot): accession, entry name, primary gene name(s), gene synonyms and the canonical
sequence. ptmweave uses them to map gene symbols, entry names and isoforms to accessions, and to check that each site's
residue is the one at that position of the canonical sequence (see [identifiers](../identifiers.md)).

## Licence

> We have chosen to apply the Creative Commons Attribution 4.0 International (CC BY 4.0) License to all copyrightable
> parts of our databases.

<https://www.uniprot.org/help/license>, read on 2026-12-20 through the REST help endpoint. The page was last modified
2024-12-18. Cite: The UniProt Consortium (2025), *Nucleic Acids Res* 53:D609–D617, doi:10.1093/nar/gkae1010.

## How it is fetched

```text
https://rest.uniprot.org/uniprotkb/stream?query=organism_id:9606 AND reviewed:true
    &fields=accession,id,gene_primary,gene_synonym,sequence&format=tsv&compressed=true
```

The result is a gzip TSV with the columns `Entry`, `Entry Name`, `Gene Names (primary)`, `Gene Names (synonym)`,
`Sequence`, which were checked on 2026-12-20. The release (for example `2026_04`) comes from the `X-UniProt-Release`
response header and is recorded as the file's version.

An entry with several primary gene names keeps the first as its gene and the others as synonyms. A synonym maps only
if it names one entry and is not another entry's primary symbol.

## Your own table instead

`build(mapping="table.csv")` or `--mapping` takes a CSV/TSV with `uniprot` and `gene` (optionally `entry_name`,
`synonyms`, `sequence`). Without `sequence`, site residues are not checked. The manifest then records the table's
sha256 in place of the UniProt source.

## What was not run

The tests use an invented table with UniProt's column format. `ptmweave fetch uniprot` against the real API is part of
the live tests.
