# KiNet

**Status: off.** ptmweave does not download KiNet, and a build that names it is refused (`SourceDisabled`).

| | |
|---|---|
| Homepage | <https://kinet.kinametrix.com/> (R Shiny portal) |
| Code | <https://github.com/GauravPandeyLab/KiNet> |
| Kind | edges (kinase-substrate) |
| Licence | not stated |
| Checked | 2026-12-20 |
| Citation | Sekar G et al. (2024) A web portal for exploring kinase-substrate interactions. npj Syst Biol Appl 10:113. doi:10.1038/s41540-024-00442-5 |

## What it would give

Kinase-substrate interactions (`enzyme->site` edges) collected from PhosphoSitePlus, iPTMnet and EPSD (October 2023).

## Why it is off

- **No data licence or terms of use** were found on 2026-12-20: not in the paper (the article is CC BY-NC-ND 4.0,
  which covers the article only), not in the portal's About and FAQ sources (`about.Rmd`, `faq.Rmd`), and the GitHub
  repository has no licence. Its upstream PhosphoSitePlus has non-commercial terms.
- **No documented download.** The full table is offered only as a button in the portal; there is no documented file
  URL or API, and ptmweave does not scrape. The table's column names were seen only in commented-out code, so its
  format is not confirmed and no parser is written.
- An older snapshot (KinAce v1, 2023-11-28) is on Zenodo under CC BY 4.0 (doi:10.5281/zenodo.10212985), but its data
  carry the same upstream terms.

## What would enable it

1. Terms of use for the data confirmed by the maintainers, recorded in `src/ptmweave/sources.toml` with the URL and
   the date read (non-commercial terms would make it `opt-in`).
2. A stable, documented download URL (or API) and a documented file format, so that `fetch` and `read` can be
   written against it.

## How it is (not) fetched

`kinet.fetch` and `kinet.read` raise `SourceDisabled` with the reason from `sources.toml`. Were the source switched
on without a download, they would raise `NotImplementedError("no documented download URL")`.

## What was not run

Nothing was downloaded from KiNet, and there is no reader to test. The tests only check that fetch, read and build
refuse the source.
