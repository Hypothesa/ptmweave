# ProteomicsDB

**Status: opt-in, treated as non-commercial.** Used only when a build asks for an expression filter
(`expressed_in=...`, with `expand="upstream:1"`); every such build warns and the manifest licence summary says so.

| | |
|---|---|
| Homepage | <https://www.proteomicsdb.org/> |
| Kind | expression (filters regulators; adds no edges) |
| Licence | CC BY 2.5 (data); service terms: use for research purposes |
| Terms | <https://www.proteomicsdb.org/disclaimer> (text served from `https://www.proteomicsdb.org/proteomicsdb/js/tumDisclaimer.fragment.xml`) |
| Checked | 2026-12-20 |
| Citation | Lautenbacher L et al. (2022) ProteomicsDB: toward a FAIR open-source resource for life-science research. Nucleic Acids Res 50:D1541-D1552. doi:10.1093/nar/gkab1026 |

## What it gives

Mass-spectrometry protein expression per tissue, body fluid or cell line. ptmweave uses it to decide whether a
regulator added by `expand="upstream:1"` is expressed in the tissue or cell line named by `expressed_in` (its name,
e.g. `adrenal gland`, or its BTO id, e.g. `BTO:0000047`, case ignored). The proteins of the input table are always
kept. A regulator with no expression data is kept and listed in the manifest (`filters.expression_no_data`). No
expression value is written into a network.

## Licence

Terms of use, section 6: "All proteomics data made available to You through the Service (other than Your
Contributions) are licensed under the terms of the Creative Commons Attribution License, Version 2.5". Section 3
grants "a limited, personal license to access and use the Service for research purposes" and forbids APIs "other
than those made available by TUM". ptmweave uses only the public API that TUM publishes. The terms do not say whether
commercial research is covered, so ptmweave treats the source as non-commercial and opt-in. Not legal advice.

## How it is fetched

Public API 1.1, no registration (<https://www.proteomicsdb.org/api>). One request per protein and tissue category,
sent one after another, and only for proteins not yet in the cache for that category:

```
https://www.proteomicsdb.org/proteomicsdb/logic/api/proteinexpression.xsodata/InputParams(PROTEINFILTER='<ACC>',
  MS_LEVEL=1,TISSUE_ID_SELECTION='',TISSUE_CATEGORY_SELECTION='<category>',SCOPE_SELECTION=1,GROUP_BY_TISSUE=1,
  CALCULATION_METHOD=0,EXP_ID=-1)/Results?$format=json
```

(one line, without the breaks). `<category>` is `tissue;fluid` (default) or `cell line` (sent as `cell%20line`). The
JSON answer (`{"d": {"results": [...]}}`, a few kB per protein) is cached as
`expression_<ACC>_<category>.json`, e.g. `expression_P04637_tissue-fluid.json`, with URL, sha256 and licence. The
responses carry no release or version header (checked 2026-12-20: only `Server`, `Date`, `Content-Type`,
`cache-control`, `expires`), so the version recorded is the retrieval date.

A protein whose request fails, or whose answer is not the expected JSON, is not cached: `fetch` warns
(`FetchWarning`), returns it as a record with `error`, and goes on with the others. In the build it then counts as
"no expression data".

## How rows are used

`read` gives one row per protein and tissue: `uniprot`, `tissue` (`TISSUE_NAME`), `tissue_id` (`TISSUE_ID`, a BTO id),
`intensity` (`NORMALIZED_INTENSITY`, a number sent as a string) and `expressed` (the protein has a result for that tissue with an intensity value). Duplicate
protein-tissue rows keep the highest intensity. Proteins with no cached answer are listed in `attrs["no_data"]`; a
protein whose answer has no results has no rows and is not listed (it was looked up and not found).

## Known limits

- `CALCULATION_METHOD=0` is the value that returned data; the codes are not documented on the API page, so its
  meaning is unconfirmed. `MS_LEVEL=1`, `SCOPE_SELECTION=1` and `GROUP_BY_TISSUE=1` are the values of the request
  checked on 2026-12-20 (one row per tissue); other values were not tried.
- `NORMALIZED_INTENSITY` appears to be on a log10 scale (values of about 2 to 5 in a real response); "expressed" means
  ProteomicsDB reports a value for the protein in that tissue; no intensity threshold is applied.
- Absence from ProteomicsDB is not evidence of absence from the tissue.
- decryptM data are not used: no documented API or bulk download was found.

## What was not run

The tests use small invented JSON files that copy the shape of an API answer; every accession, tissue, BTO id and
intensity in them is made up. They say nothing about the real service. The live test
(`uv run pytest -m live tests/test_proteomicsdb.py`) was not run.
