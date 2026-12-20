# KiNet

**Status: opt-in, non-commercial.** Kinase–substrate interactions (`enzyme->site`, phosphorylation) aggregated by KiNet
(formerly KinAce) from PhosphoSitePlus, iPTMNet and EPSD.

| | |
|---|---|
| Homepage | <https://kinet.kinametrix.com/> (R Shiny portal) |
| Data used | Zenodo record [10212986](https://zenodo.org/records/10212986), `KinAce.zip`, 2023-11-28, 816,896 bytes, md5 `9e84ecabe9e33c4700b1a0e582700acd` |
| Licence | the deposit: CC BY 4.0; its rows: PhosphoSitePlus CC BY-NC-SA 3.0, iPTMNet CC BY-NC-SA 4.0, EPSD not stated |
| Read on | 2026-12-20 |
| Citation | Sekar JAP et al. (2024) A web portal for exploring kinase-substrate interactions. npj Syst Biol Appl 10:113. doi:10.1038/s41540-024-00442-5 |

## Licence, and why this file

- The paper's *Data availability* section says that the aggregated dataset "is maintained at
  https://github.com/GauravPandeyLab/KiNet and was also deposited at https://zenodo.org/doi/10.5281/zenodo.10212985 on
  November 28, 2023".
- The Zenodo deposit (record 10212986, the only version of that concept DOI) is licensed **CC BY 4.0** in its
  metadata. The GitHub repository has **no licence** (GitHub API, `license: null`), so its newer tables are not used.
- The article's own CC BY-NC-ND 4.0 covers the article ("material derived from this article"), not the dataset.
- A deposit's licence cannot lift the terms of what it aggregates. Each row names its `PrimarySource`:
  - PhosphoSitePlus: CC BY-NC-SA 3.0, as recorded in OmniPath's resource table (phosphosite.org blocks automated
    reading, so ptmweave could not read it there);
  - iPTMNet: "protected under the CC BY-NC-SA 4.0 ... license"
    (<https://research.bioinformatics.udel.edu/iptmnet/license>);
  - EPSD: no licence on its home, download or contact pages, whose footer says "All Rights Reserved"
    (<https://epsd.biocuckoo.cn/>).

So KiNet is **opt-in and non-commercial**, and every build that uses it warns. Rows whose primary source is EPSD are
left out (counted) unless you pass `include_unlicensed=True`. A network with them is marked no-redistribution.

## How it is fetched and read

`ptmweave fetch kinet` downloads `https://zenodo.org/records/10212986/files/KinAce.zip?download=1` into the cache. It
records URL, version, sha256 and licence, and checks the md5 against Zenodo's. `read` takes
`KinAce/data/ksi_source.csv` from the zip. Its columns are `Kinase, Substrate, Site, PrimarySource, SecondarySource`
(UniProt accessions; site as `S52`), checked on the deposited file. In it, 37,406 rows: 19,916 EPSD, 13,135
PhosphoSitePlus, 4,355 iPTMNet.

| column | from |
|---|---|
| `source_id` | `Kinase`, checked against the mapping table |
| `target_id` | `Substrate-<residue>-<position>-phospho` from `Site`, the residue checked against the canonical sequence |
| `edge_type`, `sign` | `enzyme->site`, `+1` |
| `score` | none (the deposit has none) |
| `evidence_class` | `curated`: ptmweave's classification. The paper describes PhosphoSitePlus as "expert-curated" and EPSD as "an annotated collection of multiple curated databases". iPTMNet also includes "information extracted by text-mining", which the deposit does not mark row by row. |
| `reference` | none (the deposit has no PMIDs) |
| `licence` | the licences of the rows' primary sources |

`read` also returns `resources`: the primary and secondary sources (e.g. `iPTMNet;HPRD`). Rows with the same
(kinase, site) are merged. Rows not used are counted by reason:
- a primary source whose terms ptmweave has not read;
- EPSD by default;
- an unmapped kinase;
- a site whose residue does not match the canonical sequence or lies beyond it.

On 2026-12-20, with the default, the whole table gave **14,301** edges (15,501 with `include_unlicensed=True`).

```python
net = pw.build("entities.csv", sources=["omnipath", "kinet"], expand="upstream:1")
net = pw.build("entities.csv", sources=["kinet"], source_options={"kinet": {"include_unlicensed": True}})
```

## Known limits

- The data are a 2023-11-28 snapshot. Newer KiNet tables exist only in the unlicensed GitHub repository.
- There are no references or scores per edge, and text-mined iPTMNet rows are not told apart.
- PhosphoSitePlus's terms were taken from OmniPath's record of them, not from phosphosite.org.
- The live test downloads the real deposit (`uv run pytest -m live -k kinet`). The offline tests use an invented
  table in the same format.
